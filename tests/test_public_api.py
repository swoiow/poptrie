import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

from poptrie import IpSearcher


CN_CODE = (ord("C") << 8) | ord("N")
US_CODE = (ord("U") << 8) | ord("S")
KNOWN_PACKED = {
    b"\x01\x00\x01\x01",
    b"$\x0e" + b"\x00" * 13 + b"\x01",
}


def _build_new_native_double():
    class NativeDouble:
        pass

    native = NativeDouble()
    # 0.8.0 native surface: strings in, strings out.
    native.lookup = lambda ip: "CN" if ip in {"1.0.1.1", "240e::1"} else None
    native.contains = lambda ip: ip in {"1.0.1.1", "240e::1"}
    native.matches = lambda ip, code: native.lookup(ip) == code
    native.lookup_many = lambda ips: ["CN", None, "US"]
    native.contains_many = lambda ips: [True, False, True]
    native.lookup_packed = lambda packed, family: ["CN", None]
    native.contains_packed_family = lambda packed, family: [True, False]
    native.database_format = lambda: 4
    return native


def _build_legacy_native_double():
    class NativeDouble:
        pass

    native = NativeDouble()
    # Pre-0.8.0 native surface only: packed bytes + u16 codes.
    native.contains_ip = lambda packed_ip: packed_ip in KNOWN_PACKED
    native.lookup_country = lambda packed_ip: CN_CODE if packed_ip in KNOWN_PACKED else 0
    native.matches_country = lambda packed_ip, country_code: (
        native.lookup_country(packed_ip) == country_code
    )
    native.contains_strings = lambda ips: [True, False, True]
    native.lookup_countries_strings = lambda ips: [CN_CODE, 0, US_CODE]
    native.matches_country_strings = lambda ips, country_code: [True, False, False]
    native.contains_packed = lambda packed_ips, is_v6=False: [True, False]
    native.lookup_countries_packed = lambda packed_ips, is_v6=False: [CN_CODE, 0]
    native.matches_country_packed = lambda packed_ips, country_code, is_v6=False: [True, False]
    return native


class _FacadeTestBase(unittest.TestCase):
    native_factory_double = staticmethod(_build_new_native_double)

    @classmethod
    def setUpClass(cls):
        cls.bin_path = Path(__file__)

    def setUp(self):
        self.native_instance = self.native_factory_double()
        self.native_patcher = patch(
            "poptrie.ip_searcher._load_native_ip_searcher",
            return_value=lambda bin_path: self.native_instance,
        )
        self.native_patcher.start()
        self.searcher = IpSearcher(self.bin_path)

    def tearDown(self):
        self.native_patcher.stop()


class TestPublicApi(_FacadeTestBase):
    """The 0.8.0 primary API against a 0.8.0 native module."""

    def test_top_level_facade_module(self):
        self.assertEqual(IpSearcher.__module__, "poptrie.ip_searcher")

    def test_lookup_and_contains(self):
        self.assertEqual(self.searcher.lookup("1.0.1.1"), "CN")
        self.assertEqual(self.searcher.lookup("240e::1"), "CN")
        self.assertIsNone(self.searcher.lookup("8.8.8.8"))
        self.assertTrue(self.searcher.contains("1.0.1.1"))
        self.assertFalse(self.searcher.contains("8.8.8.8"))
        self.assertTrue("240e::1" in self.searcher)
        self.assertFalse("not-an-ip" in self.searcher)

    def test_matches(self):
        self.assertTrue(self.searcher.matches("1.0.1.1", "CN"))
        self.assertTrue(self.searcher.matches("1.0.1.1", "cn"))
        self.assertFalse(self.searcher.matches("8.8.8.8", "CN"))

    def test_invalid_inputs_raise(self):
        with self.assertRaises(ValueError):
            self.searcher.lookup("not-an-ip")
        with self.assertRaises(ValueError):
            self.searcher.contains("999.1.1.1")
        with self.assertRaises(ValueError):
            self.searcher.matches("1.0.1.1", "CHN")
        with self.assertRaises(ValueError):
            self.searcher.lookup_many(["1.0.1.1", "bogus"])

    def test_batch(self):
        ips = ["1.0.1.1", "8.8.8.8", "240e::1"]
        self.assertEqual(self.searcher.lookup_many(ips), ["CN", None, "US"])
        self.assertEqual(self.searcher.contains_many(ips), [True, False, True])

    def test_packed_with_named_family(self):
        self.assertEqual(
            self.searcher.lookup_packed(b"\x01\x00\x01\x01\x08\x08\x08\x08", family="ipv4"),
            ["CN", None],
        )
        self.assertEqual(
            self.searcher.contains_packed(b"\x01\x00\x01\x01\x08\x08\x08\x08", family="ipv4"),
            [True, False],
        )
        with self.assertRaises(ValueError):
            self.searcher.lookup_packed(b"\x01", family="ipx")

    def test_format_version(self):
        self.assertEqual(self.searcher.format_version(), 4)

    def test_deprecated_wrappers_still_work_and_warn(self):
        with self.assertWarns(DeprecationWarning):
            self.assertTrue(self.searcher.contains_ip("1.0.1.1"))
        with self.assertWarns(DeprecationWarning):
            self.assertEqual(self.searcher.lookup_country("240e::1"), "CN")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.assertTrue(self.searcher.is_china("240e::1"))
            self.assertEqual(
                self.searcher.lookup_countries(["1.0.1.1", "8.8.8.8", "240e::1"]),
                ["CN", None, "US"],
            )
            self.assertEqual(
                self.searcher.matches_countries(["1.0.1.1", "8.8.8.8", "240e::1"], "CN"),
                [True, False, False],
            )


class TestLegacyNativeFallback(_FacadeTestBase):
    """The 0.8.0 facade over a pre-0.8.0 native module."""

    native_factory_double = staticmethod(_build_legacy_native_double)

    def test_new_api_works_over_legacy_native(self):
        self.assertTrue(self.searcher.contains("1.0.1.1"))
        self.assertTrue(self.searcher.contains("240e::1"))
        self.assertFalse(self.searcher.contains("8.8.8.8"))
        self.assertEqual(self.searcher.lookup("1.0.1.1"), "CN")
        self.assertIsNone(self.searcher.lookup("8.8.8.8"))
        self.assertTrue(self.searcher.matches("240e::1", "CN"))

    def test_format_version_unknown_on_legacy_native(self):
        self.assertIsNone(self.searcher.format_version())


if __name__ == "__main__":
    unittest.main()
