#!/usr/bin/env python3
"""Rebuild UniXNU's Linux `iig` binary with auto-IORPC detection for xnu-8796.

UniXNU's scripts/linux/setup-toolchain.py builds Nyktis/iig-port @ ea6d147 with
iig-port-darwin-target.patch, which unconditionally emits IORPC.kernelContent
(present in xnu-10063+ but absent in xnu-8796.141.3).

This script applies patches/toolchain/0001-iig-port-auto-iorpc.patch on top of
iig-port + UniXNU's iig-port-darwin-target.patch and replaces
<toolchain>/XcodeDefault.xctoolchain/usr/bin/iig (idempotent via stamp hash).
"""
import argparse
import hashlib
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
IIG_PORT_URL = "https://github.com/Nyktis/iig-port.git"
IIG_PORT_COMMIT = "ea6d147d668ca15d490da638012243fcd705f30d"
AUTO_IORPC_PATCH = REPO_ROOT / "patches/toolchain/0001-iig-port-auto-iorpc.patch"


def find_llvm_config(explicit: str | None) -> str:
    if explicit:
        return explicit
    for cand in ("llvm-config", "llvm-config-19", "llvm-config-18", "llvm-config-20"):
        path = shutil.which(cand)
        if path:
            return path
    raise SystemExit("ERROR: llvm-config not found (install llvm-dev and libclang-dev)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--toolchain",
        type=Path,
        default=Path(os.environ.get("UNIXNU_TOOLCHAIN", "/opt/unixnu-linux")),
        help="UniXNU Linux toolchain prefix",
    )
    parser.add_argument(
        "--unixnu-dir",
        type=Path,
        required=True,
        help="Path to UniXNU checkout containing scripts/linux/iig-port-darwin-target.patch",
    )
    parser.add_argument("--llvm-config", help="Explicit llvm-config binary")
    parser.add_argument("--local-iig-port", type=Path, help="Optional local Nyktis/iig-port checkout")
    parser.add_argument("--force", action="store_true", help="Rebuild even if stamp matches")
    args = parser.parse_args()

    toolchain = args.toolchain.resolve()
    darwin_patch = args.unixnu_dir.resolve() / "scripts/linux/iig-port-darwin-target.patch"
    if not darwin_patch.is_file():
        raise SystemExit(f"Missing UniXNU iig patch: {darwin_patch}")
    if not AUTO_IORPC_PATCH.is_file():
        raise SystemExit(f"Missing MH2LM iig patch: {AUTO_IORPC_PATCH}")

    iig_bin = toolchain / "XcodeDefault.xctoolchain/usr/bin/iig"
    stamp = iig_bin.parent / ".iig-auto-iorpc.sha256"
    expected_stamp = hashlib.sha256(
        IIG_PORT_COMMIT.encode() + darwin_patch.read_bytes() + AUTO_IORPC_PATCH.read_bytes()
    ).hexdigest()

    if not args.force and iig_bin.is_file() and stamp.is_file() and stamp.read_text().strip() == expected_stamp:
        print(f"[patch-linux-iig] Adaptive iig already up to date ({iig_bin})")
        return

    llvm_cfg = find_llvm_config(args.llvm_config)
    bindir = subprocess.check_output([llvm_cfg, "--bindir"], text=True).strip()
    libdir = subprocess.check_output([llvm_cfg, "--libdir"], text=True).strip()
    cxx_cand = Path(bindir) / "clang++"
    cxx = str(cxx_cand) if cxx_cand.is_file() else (shutil.which("clang++") or "clang++")
    resource = subprocess.check_output([cxx, "-print-resource-dir"], text=True).strip()
    flags = shlex.split(subprocess.check_output([llvm_cfg, "--cxxflags", "--ldflags"], text=True))

    with tempfile.TemporaryDirectory(prefix="mh2lm-iig-") as td:
        src = Path(td) / "iig-port"
        if args.local_iig_port is not None:
            shutil.copytree(args.local_iig_port.resolve(), src, ignore=shutil.ignore_patterns(".git"))
        else:
            subprocess.check_call(["git", "init", "-q", str(src)])
            subprocess.check_call(["git", "-C", str(src), "fetch", "-q", "--depth", "1", IIG_PORT_URL, IIG_PORT_COMMIT])
            subprocess.check_call(["git", "-C", str(src), "checkout", "-q", "FETCH_HEAD"])

        subprocess.check_call(["patch", "-d", str(src), "-p1", "--batch", "--forward", "-i", str(darwin_patch)])
        subprocess.check_call(["patch", "-d", str(src), "-p1", "--batch", "--forward", "-i", str(AUTO_IORPC_PATCH)])

        iig_bin.parent.mkdir(parents=True, exist_ok=True)
        if iig_bin.is_file() and not (iig_bin.parent / "iig.upstream").exists():
            shutil.copy2(iig_bin, iig_bin.parent / "iig.upstream")

        subprocess.check_call(
            [
                cxx,
                *flags,
                "-std=c++17",
                f'-DUNIXNU_CLANG_RESOURCE_DIR="{resource}"',
                str(src / "iig.cpp"),
                f"-Wl,-rpath,{libdir}",
                "-lclang",
                "-ldl",
                "-o",
                str(iig_bin),
            ]
        )

    stamp.write_text(expected_stamp + "\n", encoding="utf-8")
    print(f"[patch-linux-iig] Built adaptive iig -> {iig_bin} ({iig_bin.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
