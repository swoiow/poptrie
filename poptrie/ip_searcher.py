from __future__ import annotations

import ipaddress
import socket
import warnings
from collections.abc import Iterable
from pathlib import Path
from typing import Union


IpLike = Union[str, ipaddress.IPv4Address, ipaddress.IPv6Address]


class PoptrieError(Exception):
    """Base exception for Poptrie operations."""


def _load_native_ip_searcher():
    from ._native import IpSearcher as NativeIpSearcher

    return NativeIpSearcher


def _deprecated(old: str, new: str) -> None:
    warnings.warn(
        f"{old} is deprecated since poptrie 0.8.0; use {new} instead",
        DeprecationWarning,
        stacklevel=3,
    )


class IpSearcher:
    """Semantic Python facade for the Rust-backed Poptrie searcher.

    Primary API (since 0.8.0): one question, one method.

    - ``lookup(ip)`` -> two-letter country code or ``None``
    - ``contains(ip)`` -> whether any prefix covers the IP
    - ``matches(ip, country_code)`` -> whether the IP belongs to a country
    - ``lookup_many(ips)`` / ``contains_many(ips)`` for batches
    - ``lookup_packed(data, family=...)`` / ``contains_packed(...)``
      for packed byte batches, with the address family named

    An invalid IP or country code raises ``ValueError``; it is never
    silently folded into a ``False``/``None`` result. The pre-0.8.0
    methods (``contains_ip``, ``lookup_country``, ``matches_country``,
    the ``*_strings``-backed batch forms, ``is_china``) remain as
    deprecated wrappers.
    """

    def __init__(self, bin_path: str | Path) -> None:
        """Load a pre-built binary database file.

        Args:
            bin_path: Path to the `.dat` or `.bin` database file.
        """
        self.path = Path(bin_path)
        if not self.path.exists():
            raise FileNotFoundError(f"Binary file not found: {self.path}")

        try:
            NativeIpSearcher = _load_native_ip_searcher()
            self._searcher = NativeIpSearcher(str(self.path))
        except ImportError as exc:
            raise PoptrieError(f"Failed to import Poptrie native module: {exc}") from exc
        except Exception as exc:
            raise PoptrieError(f"Failed to load Poptrie database: {exc}") from exc

        self._country_map: dict[int, str] | None = None
        # The native module gained the string-based API in 0.8.0.
        # With an older native wheel the facade falls back to the
        # legacy u16 methods and decodes country codes itself.
        self._native_has_new_api = hasattr(self._searcher, "lookup")

    # ---- country code helpers ----

    @property
    def country_map(self) -> dict[int, str]:
        """Return the lazy-built u16 -> country string map.

        Kept for compatibility; the 0.8.0 API decodes country codes
        arithmetically and does not need the table.
        """
        if self._country_map is None:
            self._country_map = self._build_country_map()
        return self._country_map

    @staticmethod
    def _build_country_map() -> dict[int, str]:
        """Build the A-Z two-letter country lookup table."""
        return {
            (first << 8) | second: f"{chr(first)}{chr(second)}"
            for first in range(65, 91)
            for second in range(65, 91)
        }

    @staticmethod
    def _country_code_to_u16(country_code: str) -> int:
        """Convert a 2-letter country code like 'CN' into u16.

        Raises ValueError for anything that is not exactly two
        ASCII letters; the pre-0.8.0 version silently returned 0.
        """
        normalized = country_code.upper() if isinstance(country_code, str) else ""
        if len(normalized) != 2 or not normalized.isascii() or not normalized.isalpha():
            raise ValueError(f"Invalid country code: {country_code!r}")
        return (ord(normalized[0]) << 8) | ord(normalized[1])

    @staticmethod
    def _country_from_u16(country_code: int) -> str | None:
        """Convert a u16 country code into its 2-letter string."""
        if country_code <= 0:
            return None
        first, second = country_code >> 8, country_code & 0xFF
        if not (65 <= first <= 90 and 65 <= second <= 90):
            return None
        return f"{chr(first)}{chr(second)}"

    # ---- input handling ----

    @staticmethod
    def _validate_ip(ip: IpLike) -> str:
        """Return the canonical string form of an IP, or raise."""
        try:
            return str(ipaddress.ip_address(ip))
        except ValueError as exc:
            raise ValueError(f"Invalid IP address format: {ip}") from exc

    @staticmethod
    def _pack_ip(ip: IpLike) -> bytes:
        """Pack an IPv4 or IPv6 address into bytes."""
        return ipaddress.ip_address(ip).packed

    @staticmethod
    def _family_of(packed_len: int, family: str | None, is_v6: bool) -> str:
        """Resolve the effective family name for a packed batch."""
        if family is not None:
            if family not in ("ipv4", "ipv6"):
                raise ValueError(f"family must be 'ipv4' or 'ipv6', got: {family!r}")
            return family
        return "ipv6" if is_v6 else "ipv4"

    # ---- primary API (since 0.8.0) ----

    def __contains__(self, ip: IpLike) -> bool:
        """Support `ip in searcher` syntax."""
        try:
            return self.contains(ip)
        except ValueError:
            return False

    def contains(self, ip: IpLike) -> bool:
        """Check whether an IP is covered by any prefix in the database."""
        ip_str = self._validate_ip(ip)
        if self._native_has_new_api:
            return self._searcher.contains(ip_str)
        return self._searcher.contains_ip(self._pack_ip(ip_str))

    def lookup(self, ip: IpLike) -> str | None:
        """Look up the two-letter country code for one IP, or None."""
        ip_str = self._validate_ip(ip)
        if self._native_has_new_api:
            return self._searcher.lookup(ip_str)
        return self._country_from_u16(self._searcher.lookup_country(self._pack_ip(ip_str)))

    def matches(self, ip: IpLike, country_code: str) -> bool:
        """Check whether an IP belongs to the given country."""
        ip_str = self._validate_ip(ip)
        if self._native_has_new_api:
            # Validate here as well so an invalid code raises the
            # same ValueError on every native version.
            self._country_code_to_u16(country_code)
            return self._searcher.matches(ip_str, country_code.upper())
        return self._searcher.matches_country(
            self._pack_ip(ip_str), self._country_code_to_u16(country_code)
        )

    def contains_many(self, ips: Iterable[IpLike]) -> list[bool]:
        """Check coverage for multiple IPs."""
        ip_strs = [self._validate_ip(ip) for ip in ips]
        if self._native_has_new_api:
            return self._searcher.contains_many(ip_strs)
        return self._searcher.contains_strings(ip_strs)

    def lookup_many(self, ips: Iterable[IpLike]) -> list[str | None]:
        """Look up country codes for multiple IPs."""
        ip_strs = [self._validate_ip(ip) for ip in ips]
        if self._native_has_new_api:
            return self._searcher.lookup_many(ip_strs)
        return [
            self._country_from_u16(country_code)
            for country_code in self._searcher.lookup_countries_strings(ip_strs)
        ]

    def format_version(self) -> int | None:
        """Return the on-disk format: 0 legacy, 2 PTV2, 3 PTV3, 4 PTV4.

        Returns None when the native module predates 0.8.0 and
        cannot report the format.
        """
        database_format = getattr(self._searcher, "database_format", None)
        return database_format() if database_format is not None else None

    def lookup_packed(self, packed_ips: bytes, *, family: str = "ipv4") -> list[str | None]:
        """Look up countries for a packed same-family byte batch."""
        family = self._family_of(len(packed_ips), family, False)
        if self._native_has_new_api:
            return self._searcher.lookup_packed(packed_ips, family)
        is_v6 = self._family_of(len(packed_ips), family, False) == "ipv6"
        return [
            self._country_from_u16(country_code)
            for country_code in self._searcher.lookup_countries_packed(packed_ips, is_v6)
        ]

    def contains_packed(
        self,
        packed_ips: bytes,
        is_v6: bool = False,
        *,
        family: str | None = None,
    ) -> list[bool]:
        """Check a packed byte batch.

        Since 0.8.0 the family can be named with the keyword-only
        ``family="ipv4"|"ipv6"`` argument, which takes precedence
        over the legacy positional ``is_v6`` flag.
        """
        resolved = self._family_of(len(packed_ips), family, is_v6)
        if self._native_has_new_api:
            return self._searcher.contains_packed_family(packed_ips, resolved)
        return self._searcher.contains_packed(packed_ips, resolved == "ipv6")

    # ---- deprecated pre-0.8.0 API (kept, thin wrappers) ----

    def contains_ip(self, ip: IpLike) -> bool:
        """Deprecated: use `contains`."""
        _deprecated("contains_ip", "contains")
        return self.contains(ip)

    def lookup_country(self, ip: IpLike) -> str | None:
        """Deprecated: use `lookup`."""
        _deprecated("lookup_country", "lookup")
        return self.lookup(ip)

    def matches_country(self, ip: IpLike, country_code: str) -> bool:
        """Deprecated: use `matches`."""
        _deprecated("matches_country", "matches")
        return self.matches(ip, country_code)

    def contains_ips(self, ips: Iterable[IpLike]) -> list[bool]:
        """Deprecated: use `contains_many`."""
        _deprecated("contains_ips", "contains_many")
        return self.contains_many(ips)

    def lookup_countries(self, ips: Iterable[IpLike]) -> list[str | None]:
        """Deprecated: use `lookup_many`."""
        _deprecated("lookup_countries", "lookup_many")
        return self.lookup_many(ips)

    def matches_countries(self, ips: Iterable[IpLike], country_code: str) -> list[bool]:
        """Deprecated: compare `lookup_many` results, or use `matches` per IP."""
        _deprecated("matches_countries", "lookup_many")
        self._country_code_to_u16(country_code)
        target = country_code.upper()
        return [code == target for code in self.lookup_many(ips)]

    def lookup_countries_packed(
        self,
        packed_ips: bytes,
        is_v6: bool = False,
        *,
        family: str | None = None,
    ) -> list[str | None]:
        """Deprecated: use `lookup_packed` with a named family."""
        _deprecated("lookup_countries_packed", "lookup_packed")
        resolved = self._family_of(len(packed_ips), family, is_v6)
        return self.lookup_packed(packed_ips, family=resolved)

    def matches_country_packed(
        self,
        packed_ips: bytes,
        country_code: str,
        is_v6: bool = False,
        *,
        family: str | None = None,
    ) -> list[bool]:
        """Deprecated: use `lookup_packed` and compare, or `contains_packed`."""
        _deprecated("matches_country_packed", "lookup_packed")
        self._country_code_to_u16(country_code)
        target = country_code.upper()
        resolved = self._family_of(len(packed_ips), family, is_v6)
        return [code == target for code in self.lookup_packed(packed_ips, family=resolved)]

    def is_china(self, ip: IpLike) -> bool:
        """Deprecated: use `matches(ip, "CN")`.

        This shortcut baked one country's code into a generic
        library; it stays only as a compatibility wrapper.
        """
        _deprecated("is_china", 'matches(ip, "CN")')
        return self.matches(ip, "CN")


if __name__ == "__main__":
    db_path = Path("bgp-geoip.dat")
    searcher = IpSearcher(db_path)

    sample_ips = ["1.0.1.1", "8.8.8.8", "240e::1"]
    print("Single IP checks:")
    for ip in sample_ips:
        print(ip, searcher.contains(ip), searcher.lookup(ip), searcher.matches(ip, "CN"))

    print("\nBatch checks:")
    print(searcher.contains_many(sample_ips))
    print(searcher.lookup_many(sample_ips))

    print("\nPacked IPv4 checks:")
    v4_ips = ["1.0.1.5", "110.16.0.1"]
    packed_v4 = b"".join(socket.inet_pton(socket.AF_INET, ip) for ip in v4_ips)
    print(searcher.contains_packed(packed_v4, family="ipv4"))
    print(searcher.lookup_packed(packed_v4, family="ipv4"))
