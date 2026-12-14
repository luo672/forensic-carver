# 磁盘镜像文件雕刻工具

从原始磁盘镜像中按文件特征恢复 JPEG 和 ZIP。对应课程中的文件头尾雕刻、双片段间隙雕刻（Bi-fragmentation Gap Carving，BGC）和哈希验证。输入为 `.img`、`.raw`、`.dd` 等原始字节镜像，扩展名不限。

## 安装与复现实验

在项目目录使用 Python 3.11 或更新版本。除 Pillow 外，软件只使用 Python 标准库。

```powershell
python -m pip install -r requirements.txt
python -m forensic_carver demo runs/demo
python -m forensic_carver scan runs/demo/demo.img --mode contiguous --out runs/contiguous
python -m forensic_carver scan runs/demo/demo.img --mode bgc --out runs/bgc
python -m forensic_carver verify runs/bgc --image runs/demo/demo.img
python -m unittest discover -s tests -v
python benchmark.py --trials 9
```

`demo` 生成一份镜像、4 个已知原件和 `truth.json`。镜像内含两份连续文件、两份双片段文件、一份 CRC 错误的 ZIP 和一个无效 JPEG 特征。实验测试把每个导出文件与已知原件逐字节比对，并检查报告中的源偏移。JPEG 编码器版本变动可能影响重新生成的镜像哈希，比较时使用同一次 `demo` 生成的原件。

`benchmark.py` 对同一组文件在原始样本及补齐到 16、64 MiB 的低密度镜像上交替运行两种模式。计时覆盖镜像双哈希、扫描、候选验证和产物写入。脚本输出每次耗时、中位数和按镜像大小计算的吞吐量，并核对每轮恢复的哈希集合。

使用实际镜像时，可依据数据来源设置块大小和间隙上限。每次扫描指定一个新输出目录。

```powershell
python -m forensic_carver scan disk.img --out runs/case01 --format jpeg --block-size 4096 --max-gap-blocks 12
python -m forensic_carver scan --help
```

## 工作原理

1. 以只读方式打开镜像。扫描前后分别计算 SHA-256，发现镜像变化时终止，成功时最后写入 `report.json`。
2. 找到 JPEG 或 ZIP 文件头后，先测试窗口内的连续候选。BGC 模式下，如果连续候选均未通过，再试拼两个顺序片段。枚举对齐到镜像起点的块边界，跳过限定数量的整块并拼接前后内容。ZIP 可以用中央目录的相对位置推算间隙长度，从而减少枚举。
3. JPEG 检查标记、段长度和扫描数据边界，再用 Pillow 解码。ZIP 检查中央目录，逐个读取成员核对 CRC-32，成员内容保留在压缩包内。
4. 把候选写入 `recovered/`。`report.json` 记录输入镜像哈希、搜索参数、每个文件头的判断、导出哈希和源字节范围。字节范围从 0 开始，结束偏移为开区间。一个文件头得到多个不同内容时标为 `ambiguous`。同一文件头下字节相同的候选共享一个导出文件，报告保留各自的源范围。
5. `verify` 核对输出文件大小和 SHA-256。提供 `--image` 时，还会核对镜像指纹并从记录的字节范围重组每个候选。核对失败时退出码为 `1`，读写或参数错误时为 `2`。

## 适用范围

- 输入应是已准备好的静态原始镜像。工具直接扫描字节，文件名、时间和删除状态需要其他文件系统证据。E01、VHD 等容器须先导出原始字节流。
- BGC 适用于头尾完整、顺序正确、只有一个整块间隙的两个片段。默认块大小为 512 字节，间隙上限 8 块，候选文件上限 8 MiB。命中搜索预算时，报告列出触发的限制。已被覆盖的内容无法通过拼接恢复。
- ZIP 支持带普通中央目录的非空、未加密单卷归档，支持 Stored 和 Deflate，解压后总大小上限为 64 MiB。JPEG 解码上限为 1,600 万像素。损坏对象、截断尾部及不符合范围的格式可能没有候选。
- 可解码的 JPEG 存在内容不唯一的情况。`verify` 核对导出与指定镜像的字节一致性。有已知原件时，应进一步核对原件 SHA-256 或逐字节比对。

## 格式参考

- [ITU-T T.81，附录 B，JPEG 压缩数据格式](https://www.w3.org/Graphics/JPEG/itu-t81.pdf)
- [PKWARE APPNOTE 6.3.10，第 4 节，ZIP 文件格式](https://pkware.cachefly.net/webdocs/casestudies/APPNOTE.TXT)
