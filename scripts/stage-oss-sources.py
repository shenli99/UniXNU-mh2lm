#!/usr/bin/env python3
"""Stage pinned external open-source trees into an xnu-8796.141.3 checkout and
optionally replay patches/xnu/series in strict dependency order.

UniXNU device repositories do not vendor third-party Apple OSS or BearSSL trees.
Instead, feeds.toml pins each upstream Git repository and immutable commit SHA:
  - xnu             (apple-oss-distributions/xnu, xnu-8796.141.3)
  - libpthread      (apple-oss-distributions/libpthread, libpthread-514.100.2)
  - hfs             (apple-oss-distributions/hfs, hfs-627.100.6)
  - IOHIDFamily     (apple-oss-distributions/IOHIDFamily, IOHIDFamily-1915.140.3)
  - bearssl-mirror  (shenli99/bearssl-mh2lm-mirror, BearSSL 7bea48e5 subset)

Usage:
  python3 scripts/stage-oss-sources.py --output /path/to/xnu-work --apply
  python3 scripts/stage-oss-sources.py --output /path/to/xnu-work \\
      --local-xnu /path/to/xnu-8796 \\
      --local-bearssl ../bearssl-mh2lm-mirror --apply
"""
import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
FEEDS_TOML = REPO_ROOT / "feeds.toml"
SERIES_FILE = REPO_ROOT / "patches/xnu/series"

BEARSSL_EXPECTED_SHA256 = (
    "acb7defd7dffba7db5516894c58bf7371f3e95d63bb20eddf27c000cd55ceb49"
)

IOHID_STAGE_MAP = [
    ("IOHIDFamily/AppleHIDUsageTables.h", "AppleHIDUsageTables.h"),
    ("IOHIDFamily/IOHIDDebug.h", "IOHIDDebug.h"),
    ("IOHIDFamily/IOHIDDeviceKeys.h", "IOHIDDeviceKeys.h"),
    ("IOHIDFamily/IOHIDDeviceTypes.h", "IOHIDDeviceTypes.h"),
    ("IOHIDFamily/IOHIDEvent.cpp", "IOHIDEvent.cpp"),
    ("IOHIDFamily/IOHIDEvent.h", "IOHIDEvent.h"),
    ("IOHIDFamily/IOHIDEventData.h", "IOHIDEventData.h"),
    ("IOHIDFamily/IOHIDEventFieldDefs.h", "IOHIDEventFieldDefs.h"),
    ("IOHIDFamily/IOHIDEventMacroDefs.h", "IOHIDEventMacroDefs.h"),
    ("IOHIDFamily/IOHIDEventService.h", "IOHIDEventService.h"),
    ("IOHIDFamily/IOHIDEventServiceKeys.h", "IOHIDEventServiceKeys.h"),
    ("IOHIDFamily/IOHIDEventServiceKeys_Private.h", "IOHIDEventServiceKeys_Private.h"),
    ("IOHIDFamily/IOHIDEventServiceQueue.cpp", "IOHIDEventServiceQueue.cpp"),
    ("IOHIDFamily/IOHIDEventServiceQueue.h", "IOHIDEventServiceQueue.h"),
    ("IOHIDFamily/IOHIDEventServiceTypes.h", "IOHIDEventServiceTypes.h"),
    ("IOHIDFamily/IOHIDEventServiceUserClient.cpp", "IOHIDEventServiceUserClient.cpp"),
    ("IOHIDFamily/IOHIDEventServiceUserClient.h", "IOHIDEventServiceUserClient.h"),
    ("IOHIDFamily/IOHIDEventStructDefs.h", "IOHIDEventStructDefs.h"),
    ("IOHIDFamily/IOHIDEventTypes.h", "IOHIDEventTypes.h"),
    ("IOHIDFamily/IOHIDFamilyTrace.h", "IOHIDFamilyTrace.h"),
    ("IOHIDFamily/IOHIDKeys.h", "IOHIDKeys.h"),
    ("IOHIDFamily/IOHIDPrivateKeys.h", "IOHIDPrivateKeys.h"),
    ("IOHIDFamily/IOHIDProperties.h", "IOHIDProperties.h"),
    ("IOHIDFamily/IOHIDUsageTables.h", "IOHIDUsageTables.h"),
    ("IOHIDSystem/IOKit/hidsystem/IOHIDParameter.h", "IOHIDParameter.h"),
    ("IOHIDSystem/IOKit/hidsystem/IOHIDShared.h", "IOHIDShared.h"),
    ("IOHIDSystem/IOKit/hidsystem/IOHIDTypes.h", "IOHIDTypes.h"),
    ("IOHIDSystem/IOKit/hidsystem/IOLLEvent.h", "IOLLEvent.h"),
    ("IOHIDSystem/IOKit/hidsystem/ev_keymap.h", "ev_keymap.h"),
]


def load_feeds() -> dict[str, dict]:
    data = tomllib.loads(FEEDS_TOML.read_text(encoding="utf-8"))
    return {entry["name"]: entry for entry in data.get("source", [])}


def fetch_source(entry: dict, cache_dir: Path, local_override: Path | None) -> Path:
    name = entry["name"]
    expected_commit = entry["commit"]
    if local_override is not None:
        src = local_override.resolve()
        if not src.is_dir():
            raise SystemExit(f"{name}: local override does not exist: {src}")
        if (src / ".git").exists():
            # Allow local git repo to provide the pinned commit (or tag) even if HEAD differs
            check = subprocess.run(
                ["git", "-C", str(src), "cat-file", "-e", f"{expected_commit}^{{commit}}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if check.returncode != 0:
                head = subprocess.check_output(
                    ["git", "-C", str(src), "rev-parse", "HEAD"], text=True
                ).strip()
                raise SystemExit(
                    f"{name}: local git repo {src} does not contain pinned commit "
                    f"{expected_commit} (HEAD={head})"
                )
        return src

    dest = cache_dir / name
    if dest.is_dir() and (dest / ".git").exists():
        head = subprocess.check_output(
            ["git", "-C", str(dest), "rev-parse", "HEAD"], text=True
        ).strip()
        if head == expected_commit:
            return dest
        shutil.rmtree(dest)

    dest.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(["git", "init", "-q", str(dest)])
    subprocess.check_call(
        ["git", "-C", str(dest), "fetch", "-q", "--depth", "1", entry["git"], expected_commit]
    )
    subprocess.check_call(["git", "-C", str(dest), "checkout", "-q", "FETCH_HEAD"])
    actual = subprocess.check_output(
        ["git", "-C", str(dest), "rev-parse", "HEAD"], text=True
    ).strip()
    if actual != expected_commit:
        raise SystemExit(f"{name}: expected {expected_commit}, got {actual}")
    return dest


def export_git_or_copy(src: Path, commit: str, dst: Path):
    if (src / ".git").exists():
        dst.mkdir(parents=True, exist_ok=True)
        archive = subprocess.Popen(
            ["git", "-C", str(src), "archive", commit],
            stdout=subprocess.PIPE,
        )
        subprocess.check_call(["tar", "-x", "-C", str(dst)], stdin=archive.stdout)
        archive.stdout.close()
        if archive.wait() != 0:
            raise SystemExit(f"git archive failed for {src}@{commit}")
    else:
        shutil.copytree(src, dst, dirs_exist_ok=True)


def verify_bearssl_fingerprint(root: Path):
    h = hashlib.sha256()
    files = sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and ".git" not in p.parts
        and p.name not in ("README.md", ".gitattributes")
    )
    for p in files:
        rel = p.relative_to(root).as_posix()
        h.update(rel.encode("utf-8") + b"\0" + p.read_bytes())
    digest = h.hexdigest()
    if digest != BEARSSL_EXPECTED_SHA256:
        raise SystemExit(
            f"BearSSL fingerprint mismatch: expected {BEARSSL_EXPECTED_SHA256}, got {digest}"
        )


def read_series(series_file: Path) -> list[Path]:
    patches = []
    for raw in series_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        p = series_file.parent / line
        if not p.is_file():
            raise SystemExit(f"Missing patch listed in series: {p}")
        patches.append(p)
    return patches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="Output XNU working directory")
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=REPO_ROOT / ".cache/feeds",
        help="Cache directory for fetched upstream Git repositories",
    )
    parser.add_argument("--local-xnu", type=Path, help="Local xnu-8796.141.3 git repo or directory")
    parser.add_argument("--local-libpthread", type=Path, help="Local libpthread-514.100.2 checkout")
    parser.add_argument("--local-hfs", type=Path, help="Local hfs-627.100.6 checkout")
    parser.add_argument("--local-iohidfamily", type=Path, help="Local IOHIDFamily-1915.140.3 checkout")
    parser.add_argument("--local-bearssl", type=Path, help="Local bearssl-mh2lm-mirror checkout")
    parser.add_argument(
        "--target-conditionals",
        type=Path,
        help="Optional path to macOS SDK TargetConditionals.h (copied into sweet_libpthread/ and sweet_hfs/)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Replay patches/xnu/series in order after staging upstream OSS sources",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite --output if it already exists",
    )
    args = parser.parse_args()

    feeds = load_feeds()
    for required in ("xnu", "libpthread", "hfs", "IOHIDFamily", "bearssl-mirror"):
        if required not in feeds:
            raise SystemExit(f"feeds.toml is missing required source: {required}")

    out = args.output.resolve()
    if out.exists():
        if not args.force:
            raise SystemExit(f"Refusing to overwrite existing directory without --force: {out}")
        shutil.rmtree(out)

    args.cache_dir.mkdir(parents=True, exist_ok=True)
    xnu_src = fetch_source(feeds["xnu"], args.cache_dir, args.local_xnu)
    lp_src = fetch_source(feeds["libpthread"], args.cache_dir, args.local_libpthread)
    hfs_src = fetch_source(feeds["hfs"], args.cache_dir, args.local_hfs)
    hid_src = fetch_source(feeds["IOHIDFamily"], args.cache_dir, args.local_iohidfamily)
    bssl_src = fetch_source(feeds["bearssl-mirror"], args.cache_dir, args.local_bearssl)

    print(f"[1/6] Exporting xnu-8796.141.3 ({feeds['xnu']['commit'][:12]}) -> {out}")
    export_git_or_copy(xnu_src, feeds["xnu"]["commit"], out)

    with tempfile.TemporaryDirectory(prefix="mh2lm-stage-") as td:
        tmp = Path(td)

        print(f"[2/6] Staging libpthread-514.100.2 ({feeds['libpthread']['commit'][:12]})")
        lp_tree = tmp / "libpthread"
        export_git_or_copy(lp_src, feeds["libpthread"]["commit"], lp_tree)
        lp_dst = out / "bsd/pthread/sweet_libpthread"
        for sub in ("kern", "private", "include"):
            shutil.copytree(lp_tree / sub, lp_dst / sub)

        print(f"[3/6] Staging hfs-627.100.6 ({feeds['hfs']['commit'][:12]})")
        hfs_tree = tmp / "hfs"
        export_git_or_copy(hfs_src, feeds["hfs"]["commit"], hfs_tree)
        hfs_dst = out / "bsd/sweet_hfs"
        for sub in ("core", "hfs_encodings"):
            shutil.copytree(hfs_tree / sub, hfs_dst / sub)

        print(f"[4/6] Staging IOHIDFamily-1915.140.3 ({feeds['IOHIDFamily']['commit'][:12]})")
        hid_tree = tmp / "IOHIDFamily"
        export_git_or_copy(hid_src, feeds["IOHIDFamily"]["commit"], hid_tree)
        hid_dst = out / "iokit/Kernel/arm/hid"
        hid_dst.mkdir(parents=True, exist_ok=True)
        for src_rel, dst_name in IOHID_STAGE_MAP:
            shutil.copy2(hid_tree / src_rel, hid_dst / dst_name)

        print(f"[5/6] Staging BearSSL subset ({feeds['bearssl-mirror']['commit'][:12]})")
        bssl_tree = tmp / "bearssl"
        export_git_or_copy(bssl_src, feeds["bearssl-mirror"]["commit"], bssl_tree)
        verify_bearssl_fingerprint(bssl_tree)
        bssl_dst = out / "libkern/crypto/sweet_bearssl"
        bssl_dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bssl_tree / "LICENSE.txt", bssl_dst / "LICENSE.txt")
        shutil.copytree(bssl_tree / "inc", bssl_dst / "inc")
        shutil.copytree(bssl_tree / "src", bssl_dst / "src")

    if args.target_conditionals:
        tc = args.target_conditionals.resolve()
        if not tc.is_file():
            raise SystemExit(f"TargetConditionals.h not found: {tc}")
        shutil.copy2(tc, out / "bsd/pthread/sweet_libpthread/TargetConditionals.h")
        shutil.copy2(tc, out / "bsd/sweet_hfs/TargetConditionals.h")
        print(f"      Copied TargetConditionals.h from {tc}")

    if args.apply:
        patches = read_series(SERIES_FILE)
        print(f"[6/6] Replaying {len(patches)} layered patches from patches/xnu/series...")
        subprocess.check_call(["git", "-C", str(out), "init", "-q"])
        for idx, patch in enumerate(patches, 1):
            subprocess.check_call(
                ["git", "-C", str(out), "apply", "--whitespace=nowarn", str(patch)]
            )
            print(f"      [{idx:02d}/{len(patches):02d}] applied {patch.name}")
        shutil.rmtree(out / ".git")
        print(f"Done: reconstructed MH2LM xnu-8796.141.3 source tree at {out}")
    else:
        print(f"[6/6] Staged upstream OSS sources at {out} (pass --apply to replay patches/xnu/series)")


if __name__ == "__main__":
    main()
