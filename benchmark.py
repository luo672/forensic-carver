"""Compare both modes on the demo and two low-density padded copies."""

import argparse
from collections import Counter
import json
from pathlib import Path
import platform
from shutil import copyfileobj
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import PIL

from forensic_carver.demo import make_demo
from forensic_carver.engine import MIB, SearchOptions, scan


def padded_image(source: Path, destination: Path, size: int) -> None:
    padding = b"\x6d" * MIB
    remaining = size - source.stat().st_size
    with source.open("rb") as src, destination.open("xb") as dst:
        copyfileobj(src, dst, MIB)
        while remaining:
            chunk = padding[:min(remaining, MIB)]
            dst.write(chunk)
            remaining -= len(chunk)


def run_benchmark(root: Path, trials: int) -> dict:
    demo_dir = root / "demo"
    truth = make_demo(demo_dir)
    demo_image = demo_dir / truth["image"]
    modes = ("contiguous", "bgc")
    expected = {
        mode: Counter(item["sha256"] for item in truth["expected_files"] if mode == "bgc" or not item["gap_blocks"])
        for mode in modes
    }

    results = []
    for size in (demo_image.stat().st_size, 16 * MIB, 64 * MIB):
        image = demo_image
        if size > demo_image.stat().st_size:
            image = root / f"{size}.img"
            padded_image(demo_image, image, size)
        with image.open("rb") as stream:
            while stream.read(MIB):
                pass

        samples: dict[str, list[float]] = {mode: [] for mode in modes}
        validations: dict[str, list[int]] = {mode: [] for mode in modes}
        for trial in range(trials):
            for mode in (modes if trial % 2 == 0 else modes[::-1]):
                output = root / f"{size}-{trial}-{mode}"
                options = SearchOptions(mode=mode)
                start = perf_counter()
                result = scan(image, output, options)
                samples[mode].append(perf_counter() - start)
                found = Counter(artifact["sha256"] for entry in result["findings"] for artifact in entry["artifacts"])
                if found != expected[mode]:
                    raise RuntimeError(f"recovery changed for size={size}, mode={mode}, trial={trial + 1}")
                if result["summary"]["limited_headers"] or any(row["header_limit_reached"] for row in result["format_scans"]):
                    raise RuntimeError(f"search limits reached for size={size}, mode={mode}, trial={trial + 1}")
                validations[mode].append(sum(entry["validations"] for entry in result["findings"]))

        for mode in modes:
            elapsed = median(samples[mode])
            results.append({
                "mode": mode, "image_bytes": size, "seconds": samples[mode],
                "median_seconds": elapsed, "mib_per_second": size / MIB / elapsed,
                "validation_counts": validations[mode], "originals_matched": sum(expected[mode].values()),
            })
    return {"python": platform.python_version(), "pillow": PIL.__version__, "os": platform.platform(),
            "trials_per_mode_and_size": trials, "demo_sha256": truth["image_sha256"], "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=9, help="repeats per size and mode")
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    with TemporaryDirectory(prefix="forensic-carver-") as workspace:
        result = run_benchmark(Path(workspace), args.trials)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
