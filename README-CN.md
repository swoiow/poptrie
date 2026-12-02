# poptrie

基于 Rust 的高性能 IP 查询库。这个公共仓负责最终 Python facade 与 wheel 发布。

稳定公开约定：
- `from poptrie import IpSearcher`
- `IpSearcher` 固定指向 `poptrie.ip_searcher.IpSearcher`
- native 扩展细节由 facade 封装，不再作为顶层公开语义

> [API Migration: pre-0.8.0 → 0.8.x](MIGRATION-v0.8.x.md)

## 安装

通过 PyPI 安装：

```bash
pip install poptrie
```

## 使用示例

```python
import socket
from pathlib import Path

from poptrie import IpSearcher


bin_path = Path("china-ip.bin")
searcher = IpSearcher(bin_path)

print("1.0.1.1" in searcher)
print(searcher.contains("1.0.1.1"))
print(searcher.lookup("1.0.1.1"))
print(searcher.matches("1.0.1.1", "CN"))
print(searcher.format_version())  # 0 旧格式, 2 PTV2, 3 PTV3, 4 PTV4

ips = ["1.0.1.1", "8.8.8.8", "240e::1", "2001:db8::"]
print(searcher.contains_many(ips))
print(searcher.lookup_many(ips))

v4_ips = ["1.0.1.1", "8.8.8.8", "110.16.0.1", "127.0.0.1"]
packed_v4 = b"".join(socket.inet_pton(socket.AF_INET, ip) for ip in v4_ips)
print(searcher.contains_packed(packed_v4, family="ipv4"))
print(searcher.lookup_packed(packed_v4, family="ipv4"))
```

0.8.0 起，无效 IP 或国家码直接抛 `ValueError`，不再静默折叠成
`False`/`None`。0.8.0 之前的方法（`contains_ip`、`lookup_country`、
`matches_country`、`contains_ips`、`lookup_countries`、
`matches_countries`、`lookup_countries_packed`、
`matches_country_packed`、`is_china`）全部保留为 deprecated 包装；
`contains_packed` 同时接受新的关键字参数 `family="ipv4"|"ipv6"`
（与旧的 `is_v6` 标志并存，`family` 优先）。

## 示例

```bash
python example.py
```

## 测试

公开 facade 验证：

```bash
python -m unittest discover tests
```

## 说明

- 国家查询由 Rust 层完成，Python 层以 2 位国家字符串形式返回。
- `*_packed` 方法适用于高吞吐的字节流处理场景。
- 公开 Python facade 位于 `poptrie/__init__.py` 和 `poptrie/ip_searcher.py`。
- `*-overlap.csv` 这类文件是输入数据冲突审计报告，不代表最终导出的 `.dat` 文件仍然存在重叠 CIDR。
