from __future__ import annotations

import socket
from pathlib import Path

from poptrie import IpSearcher


def main() -> None:
    bin_path = Path("geo-cn.dat")
    searcher = IpSearcher(bin_path)

    ip = "1.0.1.1"
    print(searcher.contains(ip))
    print(searcher.lookup(ip))
    print(searcher.matches(ip, "CN"))
    print(searcher.format_version())

    ips = ["1.0.1.1", "8.8.8.8", "240e::1", "2001:db8::"]
    print(searcher.contains_many(ips))
    print(searcher.lookup_many(ips))

    v4_ips = ["1.0.1.1", "8.8.8.8", "110.16.0.1", "127.0.0.1"]
    packed_v4 = b"".join(socket.inet_pton(socket.AF_INET, ip) for ip in v4_ips)
    print(searcher.contains_packed(packed_v4, family="ipv4"))
    print(searcher.lookup_packed(packed_v4, family="ipv4"))


if __name__ == "__main__":
    main()
