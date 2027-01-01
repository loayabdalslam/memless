"""
Build a platform-specific PyPI wheel bundling the compiled native Blood binary
at memless/bin/memless(.exe), plus an optional universal source distribution.

Examples:
  python scripts/build_wheel.py --platform win_amd64 --binary blood/memless.exe
  python scripts/build_wheel.py --platform manylinux_2_27_x86_64 --binary blood/memless
  python scripts/build_wheel.py --platform manylinux_2_27_aarch64 --binary blood/memless
  python scripts/build_wheel.py --platform macosx_15_0_arm64 --binary blood/memless
  python scripts/build_wheel.py --sdist
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"


def _record_row(rel: str, data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
    return f"{rel},sha256={digest},{len(data)}"


def build_sdist() -> Path:
    DIST.mkdir(exist_ok=True)
    before = set(DIST.glob("*.tar.gz"))
    subprocess.run([sys.executable, "-m", "uv", "build", "--sdist", "--out-dir", str(DIST)], check=False)
    after = set(DIST.glob("*.tar.gz"))
    if after - before:
        return sorted(after - before)[-1]
    # Fallback via uv CLI directly
    subprocess.run(["uv", "build", "--sdist", "--out-dir", str(DIST)], check=True, cwd=str(ROOT))
    return sorted(DIST.glob("*.tar.gz"))[-1]


def build_platform_wheel(platform_tag: str, binary_path: Path) -> Path:
    if not binary_path.is_file():
        raise FileNotFoundError(f"Compiled Blood binary not found: {binary_path}")

    DIST.mkdir(exist_ok=True)
    # 1. Build base pure-Python wheel via uv
    base_dir = DIST / "_base"
    if base_dir.exists():
        shutil.rmtree(base_dir)
    base_dir.mkdir(parents=True)
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(base_dir)], check=True, cwd=str(ROOT))
    base_whl = next(base_dir.glob("*.whl"))

    # Parse name-version from base wheel filename (e.g., memless-0.5.0-py3-none-any.whl)
    stem = base_whl.name[: -len(".whl")]
    name_ver = stem.split("-py3-none-any")[0]
    new_tag = f"py3-none-{platform_tag}"
    out_whl = DIST / f"{name_ver}-{new_tag}.whl"
    bin_name = "memless.exe" if "win" in platform_tag else "memless"
    bin_arc = f"memless/bin/{bin_name}"

    dist_info_prefix = f"{name_ver}.dist-info/"
    records: list[str] = []

    with zipfile.ZipFile(base_whl, "r") as zin, zipfile.ZipFile(
        out_whl, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as zout:
        for info in zin.infolist():
            if info.filename.endswith("/RECORD"):
                continue
            data = zin.read(info.filename)
            if info.filename == f"{dist_info_prefix}WHEEL":
                lines = []
                for line in data.decode("utf-8").splitlines():
                    if line.startswith("Tag: "):
                        lines.append(f"Tag: {new_tag}")
                    elif line.startswith("Root-Is-Purelib: "):
                        lines.append("Root-Is-Purelib: false")
                    else:
                        lines.append(line)
                data = ("\n".join(lines) + "\n").encode("utf-8")
            zout.writestr(info, data)
            records.append(_record_row(info.filename, data))

        # Inject compiled native Blood binary
        bin_bytes = binary_path.read_bytes()
        zi = zipfile.ZipInfo(bin_arc)
        zi.compress_type = zipfile.ZIP_DEFLATED
        if "win" not in platform_tag:
            zi.external_attr = (stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH) << 16
        else:
            zi.external_attr = 0o644 << 16
        zout.writestr(zi, bin_bytes)
        records.append(_record_row(bin_arc, bin_bytes))

        # Write RECORD last
        rec_name = f"{dist_info_prefix}RECORD"
        records.append(f"{rec_name},,")
        zout.writestr(rec_name, ("\n".join(records) + "\n").encode("utf-8"))

    shutil.rmtree(base_dir)
    print(f"Built {out_whl} ({out_whl.stat().st_size:,} bytes) bundling {bin_arc}")
    return out_whl


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", help="Wheel platform tag (e.g. win_amd64, manylinux_2_27_x86_64)")
    parser.add_argument("--binary", type=Path, help="Path to compiled native Blood binary")
    parser.add_argument("--sdist", action="store_true", help="Also build universal sdist")
    args = parser.parse_args()

    if args.platform:
        if not args.binary:
            parser.error("--binary is required with --platform")
        build_platform_wheel(args.platform, args.binary)
    if args.sdist:
        sdist = build_sdist()
        print(f"Built {sdist} ({sdist.stat().st_size:,} bytes)")
    if not args.platform and not args.sdist:
        parser.error("Specify --platform and/or --sdist")


if __name__ == "__main__":
    main()
