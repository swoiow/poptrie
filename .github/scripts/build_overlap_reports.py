import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path


def _fetch(url: str) -> bytes:
    with urllib.request.urlopen(url) as response:
        return response.read()


def _source_record(dataset: str, url: str, data: bytes) -> dict:
    return {
        "dataset": dataset,
        "url": url,
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
    }


def _load_cidrs(content: bytes) -> list[str]:
    cidrs = []
    for line in content.decode("utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        cidrs.append(line)
    return cidrs


def _extract_zip(data: bytes, dest: Path) -> None:
    zip_path = dest / "archive.zip"
    zip_path.write_bytes(data)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(dest)


def _find_dir(root: Path, suffix: str) -> Path:
    # Deterministic: collect every match in sorted order instead of
    # taking whichever directory the filesystem traversal yields
    # first, and refuse to guess when the layout is ambiguous.
    candidates = sorted(
        path for path in root.rglob("*") if path.is_dir() and path.as_posix().endswith(f"/{suffix}")
    )
    if not candidates:
        raise SystemExit(f"Directory not found: {suffix}")
    if len(candidates) > 1:
        names = ", ".join(str(path) for path in candidates)
        raise SystemExit(f"Ambiguous directory for suffix {suffix}: {names}")
    return candidates[0]


def _resolve_private_src() -> Path:
    private_src = os.environ.get("POPTRIE_PRIVATE_SRC")
    if not private_src:
        raise SystemExit("POPTRIE_PRIVATE_SRC is required")
    return Path(private_src).resolve()


def _run_build_geoip(private_src: Path, *args: str) -> None:
    subprocess.run(
        ["cargo", "run", "--release", "--bin", "build_geoip", "--", *args],
        cwd=private_src,
        check=True,
    )


def _build_cn_overlap(output_dat: Path, output_csv: Path, url: str, private_src: Path) -> dict:
    data = _fetch(url)
    with tempfile.TemporaryDirectory() as temp_dir_name:
        temp_dir = Path(temp_dir_name)
        input_dir = temp_dir / "text"
        input_dir.mkdir(parents=True, exist_ok=True)
        cidrs = _load_cidrs(data)
        if not cidrs:
            raise SystemExit("No CIDR data found")
        (input_dir / "CN.txt").write_text("\n".join(cidrs) + "\n", encoding="utf-8")
        _run_build_geoip(
            private_src,
            "--input-dir",
            str(input_dir),
            "--output-dat",
            str(output_dat),
            "--overlap-report",
            str(output_csv),
        )
    return _source_record("cn", url, data)


def _build_geoip_overlap(
    output_dat: Path,
    output_csv: Path,
    zip_url: str,
    private_src: Path,
) -> dict:
    data = _fetch(zip_url)
    with tempfile.TemporaryDirectory() as temp_dir_name:
        temp_dir = Path(temp_dir_name)
        _extract_zip(data, temp_dir)
        text_dir = _find_dir(temp_dir, "text")
        _run_build_geoip(
            private_src,
            "--input-dir",
            str(text_dir),
            "--output-dat",
            str(output_dat),
            "--overlap-report",
            str(output_csv),
        )
    return _source_record("geoip", zip_url, data)


def _build_iana_overlap(
    output_dat: Path,
    output_csv: Path,
    zip_url: str,
    private_src: Path,
) -> dict:
    data = _fetch(zip_url)
    with tempfile.TemporaryDirectory() as temp_dir_name:
        temp_dir = Path(temp_dir_name)
        _extract_zip(data, temp_dir)
        ipv4_dir = _find_dir(temp_dir, "TXT/IPV4")
        ipv6_dir = _find_dir(temp_dir, "TXT/IPV6")
        _run_build_geoip(
            private_src,
            "--ipv4-dir",
            str(ipv4_dir),
            "--ipv6-dir",
            str(ipv6_dir),
            "--output-dat",
            str(output_dat),
            "--overlap-report",
            str(output_csv),
        )
    return _source_record("iana", zip_url, data)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build poptrie data artifacts and overlap csv reports"
    )
    parser.add_argument("--cn-url", required=True, help="CN CIDR list URL")
    parser.add_argument("--geoip-zip-url", required=True, help="GeoIP text zip URL")
    parser.add_argument("--iana-zip-url", required=True, help="IANA zip URL")
    parser.add_argument("--out-cn-dat", required=True, help="Output geo-cn.dat path")
    parser.add_argument("--out-cn-overlap", required=True, help="Output geo-cn overlap csv path")
    parser.add_argument("--out-geoip-dat", required=True, help="Output bgp-geoip.dat path")
    parser.add_argument(
        "--out-geoip-overlap", required=True, help="Output bgp-geoip overlap csv path"
    )
    parser.add_argument("--out-iana-dat", required=True, help="Output iana-geoip.dat path")
    parser.add_argument("--out-iana-overlap", required=True, help="Output iana overlap csv path")
    parser.add_argument(
        "--out-manifest", required=True, help="Output data sources manifest json path"
    )
    args = parser.parse_args()

    private_src = _resolve_private_src()
    sources = [
        _build_cn_overlap(
            Path(args.out_cn_dat),
            Path(args.out_cn_overlap),
            args.cn_url,
            private_src,
        ),
        _build_geoip_overlap(
            Path(args.out_geoip_dat),
            Path(args.out_geoip_overlap),
            args.geoip_zip_url,
            private_src,
        ),
        _build_iana_overlap(
            Path(args.out_iana_dat),
            Path(args.out_iana_overlap),
            args.iana_zip_url,
            private_src,
        ),
    ]

    # Provenance for an otherwise moving set of upstream sources: the
    # URLs track branch heads, so the manifest records exactly which
    # bytes this build consumed.
    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "sources": sources,
    }
    manifest_path = Path(args.out_manifest)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
