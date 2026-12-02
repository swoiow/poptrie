# API Migration: pre-0.8.0 → 0.8.x

This guide covers the Python facade (`from poptrie import IpSearcher`) as
published before 0.8.0 and the current 0.8.x API. No pre-0.8.0 method was
removed: every old name still works as a deprecated wrapper and raises
`DeprecationWarning` naming its replacement. Migration is therefore a
rename at your own pace — except for the two behaviour changes in the
second table, which apply immediately, including through the old names.

## Method mapping

| Pre-0.8.0 | 0.8.x | Notes |
| --- | --- | --- |
| `contains_ip(ip)` | `contains(ip)` | Deprecated wrapper kept. |
| `lookup_country(ip)` | `lookup(ip)` | Deprecated wrapper kept. |
| `matches_country(ip, code)` | `matches(ip, code)` | Deprecated wrapper kept. |
| `contains_ips(ips)` | `contains_many(ips)` | Deprecated wrapper kept. |
| `lookup_countries(ips)` | `lookup_many(ips)` | Deprecated wrapper kept. |
| `matches_countries(ips, code)` | `[c == code for c in lookup_many(ips)]` | No batch form in the new API; the wrapper is kept and is implemented on top of `lookup_many`. |
| `contains_packed(packed, is_v6=False)` | `contains_packed(packed, family="ipv4" \| "ipv6")` | `is_v6` is still accepted as the second positional argument; the keyword-only `family` takes precedence when both are given. |
| `lookup_countries_packed(packed, is_v6=False)` | `lookup_packed(packed, family="ipv4")` | `family` is keyword-only on the new method and defaults to `"ipv4"`; `is_v6` is not accepted there — use `family=` or keep the wrapper. |
| `matches_country_packed(packed, code, is_v6=False)` | `[c == code for c in lookup_packed(packed, family=...)]` | No packed-match form in the new API; the wrapper is kept. Use `contains_packed` when only coverage is needed. |
| `is_china(ip)` | `matches(ip, "CN")` | Deprecated wrapper kept. |
| `ip in searcher` | `ip in searcher` | Unchanged; still returns `False` instead of raising for an unparsable IP. |
| `country_map` property | — | Kept for compatibility. New code does not need it: country codes are decoded arithmetically, not through the table. |
| — | `format_version()` | New in 0.8.0. Returns the on-disk database format: `0` legacy, `2` PTV2, `3` PTV3, `4` PTV4. Returns `None` when the installed native wheel predates 0.8.0. |

## Behaviour changes

| Area | Pre-0.8.0 | 0.8.x |
| --- | --- | --- |
| Invalid country code | Silently folded to code `0`: `matches_*` quietly returned `False` and lookups returned `None`, so a typo was indistinguishable from a miss. | Raises `ValueError` from every entry point, including the deprecated wrappers, before any lookup happens. |
| IP arguments | `str` only. | `str`, `ipaddress.IPv4Address`, and `ipaddress.IPv6Address` are all accepted. An unparsable IP raises `ValueError` (unchanged for strings). |
| Country code case | Upper-cased internally in most paths. | Normalised with `upper()` everywhere; matching is case-insensitive, as before. |
| Packed family selection | Boolean `is_v6` flag. | Named `family="ipv4" \| "ipv6"`. An unknown family name raises `ValueError`. |
| `matches_countries` result | Computed by the native u16 comparison. | Derived from `lookup_many`; results are identical for valid country codes, and an invalid code now raises first (see above). |

## Compatibility notes

- The 0.8.x facade also runs against pre-0.8.0 native wheels: it detects
  the older native surface and falls back to the legacy packed/u16
  methods. Only `format_version()` degrades, returning `None`.
- Database files published with current data builds use the PTV4 format
  (`format_version() == 4`). Readers that predate PTV4 cannot open them;
  upgrade the wheel together with the data files.
- Deprecated wrappers raise `DeprecationWarning` with the replacement
  named in the message, for example:
  `contains_ip is deprecated since poptrie 0.8.0; use contains instead`.

## Example

Before:

```python
searcher.contains_ip("1.0.1.1")
searcher.lookup_country("1.0.1.1")
searcher.matches_countries(ips, "CN")
searcher.lookup_countries_packed(packed_v4, is_v6=False)
searcher.is_china("1.0.1.1")
```

After:

```python
searcher.contains("1.0.1.1")
searcher.lookup("1.0.1.1")
[c == "CN" for c in searcher.lookup_many(ips)]
searcher.lookup_packed(packed_v4, family="ipv4")
searcher.matches("1.0.1.1", "CN")
```
