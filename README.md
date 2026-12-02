# poptrie

| staging | cron | production |
| --- | --- | --- |
| [![Release](https://github.com/swoiow/poptrie/actions/workflows/release.yml/badge.svg)](https://github.com/swoiow/poptrie/actions/workflows/release.yml) | [![Release: Cron](https://github.com/swoiow/poptrie/actions/workflows/release.yml/badge.svg?event=schedule)](https://github.com/swoiow/poptrie/actions/workflows/release.yml) | [![Prod-Publish PyPI](https://github.com/swoiow/poptrie/actions/workflows/publish-pypi.yml/badge.svg)](https://github.com/swoiow/poptrie/actions/workflows/publish-pypi.yml) |

High-performance IP lookup backed by Rust. This public repository owns the final Python facade and publishes wheels.

Stable public contract:
- `from poptrie import IpSearcher`
- `IpSearcher` resolves to `poptrie.ip_searcher.IpSearcher`
- native extension details are intentionally hidden behind the facade

> [API Migration: pre-0.8.0 → 0.8.x](MIGRATION-v0.8.x.md)

## Installation

Install from PyPI:

```bash
pip install poptrie
```

## Usage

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
print(searcher.format_version())  # 0 legacy, 2 PTV2, 3 PTV3, 4 PTV4

ips = ["1.0.1.1", "8.8.8.8", "240e::1", "2001:db8::"]
print(searcher.contains_many(ips))
print(searcher.lookup_many(ips))

v4_ips = ["1.0.1.1", "8.8.8.8", "110.16.0.1", "127.0.0.1"]
packed_v4 = b"".join(socket.inet_pton(socket.AF_INET, ip) for ip in v4_ips)
print(searcher.contains_packed(packed_v4, family="ipv4"))
print(searcher.lookup_packed(packed_v4, family="ipv4"))
```

Since 0.8.0 an invalid IP or country code raises `ValueError`
instead of being silently folded into a `False`/`None` result.
The pre-0.8.0 methods (`contains_ip`, `lookup_country`,
`matches_country`, `contains_ips`, `lookup_countries`,
`matches_countries`, `lookup_countries_packed`,
`matches_country_packed`, `is_china`) are kept as deprecated
wrappers; `contains_packed` also accepts the new keyword-only
`family="ipv4"|"ipv6"` argument alongside the legacy `is_v6` flag.

## Example

```bash
python example.py
```

## Tests

Public facade verification:

```bash
python -m unittest discover tests
```

## Notes

- Country lookups are resolved in Rust and exposed as 2-letter strings in Python.
- `*_packed` methods are intended for high-throughput byte-oriented workloads.
- The public Python facade lives in `poptrie/__init__.py` and `poptrie/ip_searcher.py`.
- Files such as `*-overlap.csv` are input conflict audit reports, not evidence that the final `.dat` files still contain overlapping CIDRs.
