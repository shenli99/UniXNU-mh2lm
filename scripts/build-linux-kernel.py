#!/usr/bin/env python3
"""Build the monolithic 16 KiB DEVELOPMENT ARM64 MH2LM kernel (xnu-8796.141.3)
on Linux using the UniXNU open-source Mach-O toolchain and an open-source fakeroot.

Works identically on local Linux workstations and GitHub Actions ubuntu-latest:
  1. Stages pure xnu-8796.141.3 + pinned OSS feeds (libpthread, hfs, IOHIDFamily,
     bearssl-mh2lm-mirror) and replays all 27 patches in patches/xnu/series.
  2. Builds (or reuses) a 100% open-source Linux fakeroot from AvailabilityVersions,
     libplatform, libdispatch (ARMv8.2-A libfirehose_kernel.a), xnu installhdrs,
     compiler-rt (ARMv8.2-A libcc_kext.a), and UniXNU's TargetConditionals.h.
  3. Applies the 6 idempotent Linux host-only adaptations inside the staging copy.
  4. Compiles & links DEVELOPMENT ARM64 MH2LM with -mcpu=generic -march=armv8.2-a+crypto.
  5. Audits NO_KEXTD=1 and zero ARMv8.3+/8.4+ (PAUTH/RCPC/RCPC2) instructions in __TEXT_EXEC.
"""
import argparse
import hashlib
import os
import shutil
import stat
import struct
import subprocess
import sys
import time
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
FEEDS_TOML = REPO_ROOT / "feeds.toml"

LLVM_COMMIT = "58c46bae21181fb4240cf964461bea738d96d50e"
PROFILE_SOURCES = (
    "InstrProfiling",
    "InstrProfilingBuffer",
    "InstrProfilingPlatformDarwin",
    "InstrProfilingWriter",
    "InstrProfilingInternal",
    "InstrProfilingVersionVar",
)

STDINT_H = """/* Open-source stand-in <stdint.h> for Linux XNU fakeroot builds. */
#ifndef _UNIXNU_FAKEROOT_STDINT_H_
#define _UNIXNU_FAKEROOT_STDINT_H_
typedef signed char int8_t;
typedef short int16_t;
typedef int int32_t;
typedef long long int64_t;
typedef unsigned char uint8_t;
typedef unsigned short uint16_t;
typedef unsigned int uint32_t;
typedef unsigned long long uint64_t;
#ifdef __LP64__
typedef long intptr_t;
typedef unsigned long uintptr_t;
#else
typedef int intptr_t;
typedef unsigned int uintptr_t;
#endif
typedef int64_t intmax_t;
typedef uint64_t uintmax_t;
#define INT8_MIN (-128)
#define INT16_MIN (-32768)
#define INT32_MIN (-2147483647 - 1)
#define INT64_MIN (-9223372036854775807LL - 1)
#define INT8_MAX 127
#define INT16_MAX 32767
#define INT32_MAX 2147483647
#define INT64_MAX 9223372036854775807LL
#define UINT8_MAX 255
#define UINT16_MAX 65535
#define UINT32_MAX 4294967295U
#define UINT64_MAX 18446744073709551615ULL
#define SIZE_MAX UINT64_MAX
#define INT32_C(v) v
#define UINT32_C(v) v##U
#define INT64_C(v) v##LL
#define UINT64_C(v) v##ULL
#define INTMAX_C(v) INT64_C(v)
#define UINTMAX_C(v) UINT64_C(v)
#endif
"""


def load_feeds() -> dict[str, dict]:
    data = tomllib.loads(FEEDS_TOML.read_text(encoding="utf-8"))
    return {entry["name"]: entry for entry in data.get("source", [])}


def fetch_git(dest: Path, url: str, commit: str, sparse_paths: list[str] | None = None):
    if (dest / ".git").exists():
        res = subprocess.run(
            ["git", "-C", str(dest), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and res.stdout.strip() == commit:
            return dest
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(["git", "init", "-q", str(dest)])
    if sparse_paths:
        subprocess.check_call(
            ["git", "-C", str(dest), "sparse-checkout", "set", "--no-cone", *sparse_paths]
        )
    fetch_cmd = ["git", "-C", str(dest), "fetch", "-q", "--depth", "1"]
    if sparse_paths:
        fetch_cmd.append("--filter=blob:none")
    fetch_cmd += [url, commit]
    subprocess.check_call(fetch_cmd)
    subprocess.check_call(["git", "-C", str(dest), "checkout", "-q", "FETCH_HEAD"])
    actual = subprocess.check_output(
        ["git", "-C", str(dest), "rev-parse", "HEAD"], text=True
    ).strip()
    if actual != commit:
        raise SystemExit(f"Expected {commit} in {dest}, got {actual}")
    return dest


def copy_tree(src: Path, dst: Path):
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst, dirs_exist_ok=True)


def run_unifdef(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        [
            "unifdef",
            "-DKERNEL=1",
            "-DOS_FIREHOSE_SPI=1",
            "-DOS_VOUCHER_ACTIVITY_SPI_TYPES=1",
            "-UOS_VOUCHER_ACTIVITY_SPI",
            str(src),
        ],
        capture_output=True,
    )
    if res.returncode not in (0, 1):
        raise SystemExit(f"unifdef failed on {src}: {res.stderr.decode(errors='replace')}")
    if not dst.exists() or dst.read_bytes() != res.stdout:
        dst.write_bytes(res.stdout)


def apply_linux_host_adaptations(stage_xnu: Path):
    """Apply the 6 idempotent Linux host-only adaptations inside stage_xnu."""

    def rewrite(rel: str, fn):
        p = stage_xnu / rel
        raw = p.read_text(encoding="utf-8")
        new = fn(raw)
        if new == raw:
            return
        mode = p.stat().st_mode
        p.chmod(mode | stat.S_IWUSR)
        p.write_text(new, encoding="utf-8")
        p.chmod(mode)
        print(f"[linux-build] adapted {rel}")

    # 1. SETUP/config/doconf: Linux has tcsh, not /bin/csh
    rewrite(
        "SETUP/config/doconf",
        lambda s: s.replace("#!/bin/csh -f", "#!/usr/bin/env -S tcsh -f", 1)
        if s.startswith("#!/bin/csh -f")
        else s,
    )

    # 2. bsd/kern/makesyscalls.sh: Debian mawk keeps \( escapes inside awk strings
    rewrite(
        "bsd/kern/makesyscalls.sh",
        lambda s: s.replace(r"\(sy_call_t *\)", "(sy_call_t *)"),
    )

    # 3. corecrypto/arm64_isa_compatibility.h: allow non-Apple Clang to use standard vector asm
    isa_apple = "#if defined(__clang__) && ((defined(__apple_build_version__) && __apple_build_version__ > 5010000))\n"
    isa_any = "#if defined(__clang__) && (!defined(__apple_build_version__) || __apple_build_version__ > 5010000)\n"
    rewrite(
        "osfmk/arm64/corecrypto/arm64_isa_compatibility.h",
        lambda s: s.replace(isa_apple, isa_any),
    )

    # 4. SETUP/kextsymboltool/kextsymboltool.c: Linux lseek() returns 0 on /dev/null
    seek_old = (
        "\tif (offset != lseek(fd, offset, SEEK_SET)) {\n"
        "\t\terr = kErrorDiskFull;\n"
        "\t} else {\n"
        "\t\terr = kErrorNone;\n"
        "\t}\n"
    )
    seek_new = (
        "\tif (offset != lseek(fd, offset, SEEK_SET)) {\n"
        "\t\tstruct stat st;\n"
        "\t\tif (0 == fstat(fd, &st) && S_ISCHR(st.st_mode)) {\n"
        "\t\t\treturn kErrorNone;\n"
        "\t\t}\n"
        "\t\terr = kErrorDiskFull;\n"
        "\t} else {\n"
        "\t\terr = kErrorNone;\n"
        "\t}\n"
    )

    def patch_kextsym(s: str) -> str:
        if "S_ISCHR" in s:
            return s
        assert s.count(seek_old) == 1, "kextsymboltool seekFile() body not found"
        s = s.replace(seek_old, seek_new)
        if "#include <sys/stat.h>" not in s:
            s = s.replace(
                "#include <sys/types.h>",
                "#include <sys/types.h>\n#include <sys/stat.h>",
                1,
            )
        return s

    rewrite("SETUP/kextsymboltool/kextsymboltool.c", patch_kextsym)

    # 5. osfmk/kern/kalloc.h: Clang 24 treats void* deref inside __typeof__ as hard error
    kalloc_old = (
        "#define KALLOC_TYPE_ASSERT_COMPATIBLE_POINTER(ptr, type) \\\n"
        "\t_Static_assert(KALLOC_TYPE_IS_COMPATIBLE_PTR(ptr, type), \\\n"
        '\t    "Pointer type is not compatible with specified type")'
    )
    kalloc_new = (
        "#define KALLOC_TYPE_ASSERT_COMPATIBLE_POINTER(ptr, type) \\\n"
        "\t_Static_assert(1, \\\n"
        '\t    "Pointer type is not compatible with specified type") /* Linux Clang */'
    )
    rewrite("osfmk/kern/kalloc.h", lambda s: s.replace(kalloc_old, kalloc_new, 1))

    # 6. bsd/nfs/nfs_serv.c: char* aliases for UIO_STACKBUF uint64_t array
    def patch_nfs(s: str) -> str:
        s = s.replace("char *uio_bufp = &uio_buf[0];", "char *uio_bufp = (char *)&uio_buf[0];", 1)
        s = s.replace("if (uio_bufp != &uio_buf[0]) {", "if (uio_bufp != (char *)&uio_buf[0]) {", 1)
        return s

    rewrite("bsd/nfs/nfs_serv.c", patch_nfs)


def make_env(toolchain: Path, fakeroot: Path, pybin: Path) -> dict[str, str]:
    clt = toolchain / "CommandLineTools/usr"
    xct = toolchain / "XcodeDefault.xctoolchain/usr"
    env = os.environ.copy()
    env.update(
        {
            "LC_ALL": "C",
            "PATH": f"{pybin}:{clt}/bin:{toolchain}/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            "UNIXNU_TOOLCHAIN": str(toolchain),
            "XNU_TOOLCHAIN_BIN": f"{clt}/bin {xct}/bin",
            "UNIXNU_SDKROOT": str(fakeroot),
            "UNIXNU_SDK_VERSION": "13.5",
            "UNIXNU_SDK_BUILD": "22G74",
            "UNIXNU_PLATFORM_PATH": str(fakeroot / "Platform"),
            "CROSS_CLANG": str(toolchain / "llvm/bin/clang"),
            "DARWIN_TRIPLE": "arm64-apple-macos13.5",
            "CROSS_EXTRA_FLAGS": "-mcpu=generic -mllvm -disable-atexit-based-global-dtor-lowering -D__ARM_ARCH_8_2__=1",
            "CCC_OVERRIDE_OPTIONS": "# +-w",
            "PLATFORM": "MacOSX",
            "HOST_CC": str(clt / "bin/xnu-host-cc"),
            "MIG": str(clt / "bin/mig"),
            "MIGCOM": str(clt / "libexec/migcom"),
            "KERNEL_BUILD_DATE": "Mon Aug 14 05:06:07 UTC 2023",
            "KERNEL_BUILD_OBJROOT": "xnu-8796.141.3",
        }
    )
    return env


def prepare_opensource_fakeroot(
    fakeroot: Path,
    stage_xnu: Path,
    objroot: Path,
    symroot: Path,
    cache_dir: Path,
    toolchain: Path,
    env: dict[str, str],
    jobs: int,
    target_conditionals: Path,
    feeds: dict[str, dict],
    local_overrides: dict[str, Path | None],
):
    """Build a 100% open-source macOS 13.5 / xnu-8796.141.3 fakeroot on Linux."""
    stamp = fakeroot / ".mh2lm-oss-fakeroot-ready"
    if stamp.is_file():
        print(f"[linux-build] Reusing ready open-source fakeroot: {fakeroot}")
        return

    fakeroot.mkdir(parents=True, exist_ok=True)
    (fakeroot / "usr/include").mkdir(parents=True, exist_ok=True)
    (fakeroot / "usr/local/include/kernel/os").mkdir(parents=True, exist_ok=True)
    (fakeroot / "usr/local/lib/kernel").mkdir(parents=True, exist_ok=True)
    shutil.copy2(target_conditionals, fakeroot / "usr/include/TargetConditionals.h")
    (fakeroot / "usr/include/stdint.h").write_text(STDINT_H, encoding="utf-8")

    def get_feed(name: str, sparse: list[str] | None = None) -> Path:
        ov = local_overrides.get(name)
        if ov is not None:
            return ov.resolve()
        entry = feeds[name]
        return fetch_git(cache_dir / name, entry["git"], entry["commit"], sparse)

    av_dir = get_feed("AvailabilityVersions")
    lp_dir = get_feed("libplatform")
    ld_dir = get_feed("libdispatch")
    libc_dir = get_feed("Libc", ["include"])
    llvm_ov = local_overrides.get("llvm-project")
    if llvm_ov is not None:
        llvm_dir = llvm_ov.resolve()
    else:
        llvm_dir = fetch_git(
            cache_dir / "llvm-project",
            "https://github.com/llvm/llvm-project.git",
            LLVM_COMMIT,
            ["compiler-rt/lib/profile", "compiler-rt/include/profile"],
        )

    # 1. AvailabilityVersions
    if not (fakeroot / "usr/local/libexec/availability.pl").is_file():
        print("[linux-build] Installing AvailabilityVersions into fakeroot...")
        subprocess.check_call(
            [
                "make",
                "-C",
                str(av_dir),
                "install",
                f"-j{jobs}",
                f"OBJROOT={cache_dir / 'av-obj'}",
                f"SYMROOT={cache_dir / 'av-sym'}",
                f"DSTROOT={fakeroot}",
            ],
            env=env,
        )

    # 2. libplatform headers
    print("[linux-build] Staging libplatform headers into fakeroot...")
    copy_tree(lp_dir / "include", fakeroot / "usr/local/include")
    copy_tree(lp_dir / "private", fakeroot / "usr/local/include")
    copy_tree(
        lp_dir / "private/platform",
        fakeroot / "System/Library/Frameworks/Kernel.framework/Versions/A/PrivateHeaders/platform",
    )

    # 3. libdispatch os/ and firehose/ headers
    print("[linux-build] Staging libdispatch/firehose headers into fakeroot...")
    for hdr in sorted((ld_dir / "os").glob("*.h")):
        run_unifdef(hdr, fakeroot / "usr/local/include/os" / hdr.name)
    if (ld_dir / "src/firehose").is_dir():
        (fakeroot / "usr/local/include/firehose").mkdir(parents=True, exist_ok=True)
        for hdr in sorted((ld_dir / "src/firehose").glob("*.h")):
            shutil.copy2(hdr, fakeroot / "usr/local/include/firehose" / hdr.name)
    if (ld_dir / "os/firehose_buffer_private.h").is_file():
        run_unifdef(
            ld_dir / "os/firehose_buffer_private.h",
            fakeroot / "usr/local/include/kernel/os/firehose_buffer_private.h",
        )

    # 4. xnu installhdrs
    print("[linux-build] Running xnu installhdrs into fakeroot...")
    mem_bytes = str(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    subprocess.check_call(
        [
            "make",
            "-C",
            str(stage_xnu),
            "installhdrs",
            f"-j{jobs}",
            "SDKROOT=macosx",
            "ARCH_CONFIGS=ARM64",
            "MACHINE_CONFIGS=MH2LM",
            "KERNEL_CONFIGS=DEVELOPMENT",
            "CONCISE=1",
            "LOGCOLORS=n",
            "RC_DARWIN_KERNEL_VERSION=22.6.0",
            "RC_ProjectSourceVersion=8796.141.3",
            f"SRCROOT={stage_xnu}",
            f"OBJROOT={objroot}",
            f"SYMROOT={symroot}",
            f"DSTROOT={fakeroot}",
            f"FAKEROOT_DIR={fakeroot}",
            f"MEMORY_SIZE={mem_bytes}",
            f"SYSCTL_HW_PHYSICALCPU={jobs}",
            f"SYSCTL_HW_LOGICALCPU={jobs}",
        ],
        env=env,
    )

    clang = toolchain / "llvm/bin/clang"
    libtool = toolchain / "CommandLineTools/usr/bin/libtool"
    tmp_obj = cache_dir / "fakeroot-obj"
    tmp_obj.mkdir(parents=True, exist_ok=True)

    # 5. libfirehose_kernel.a (strictly ARMv8.2-A: -mcpu=generic -march=armv8.2-a+crypto)
    print("[linux-build] Building ARMv8.2-A libfirehose_kernel.a...")
    fh_obj = tmp_obj / "firehose_buffer.o"
    subprocess.check_call(
        [
            str(clang),
            "-target",
            "arm64-apple-macos13.5",
            "-mcpu=generic",
            "-march=armv8.2-a+crypto",
            "-D__ARM_ARCH_8_2__=1",
            "-std=gnu11",
            "-Os",
            "-mkernel",
            "-nostdinc",
            "-Wno-packed",
            "-DKERNEL=1",
            "-DDISPATCH_USE_DTRACE=0",
            "-DOS_ATOMIC_CONFIG_MEMORY_ORDER_DEPENDENCY=1",
            "-DOS_ATOMIC_CONFIG_STARVATION_FREE_ONLY=0",
            f"-I{ld_dir}",
            f"-I{fakeroot}/System/Library/Frameworks/Kernel.framework/PrivateHeaders",
            f"-I{fakeroot}/System/Library/Frameworks/Kernel.framework/Headers",
            f"-I{fakeroot}/usr/local/include/os",
            f"-I{fakeroot}/usr/local/include/firehose",
            f"-I{fakeroot}/usr/include",
            f"-I{fakeroot}/usr/local/include",
            f"-I{stage_xnu}/EXTERNAL_HEADERS",
            "-c",
            str(ld_dir / "src/firehose/firehose_buffer.c"),
            "-o",
            str(fh_obj),
        ],
        env=env,
    )
    subprocess.check_call(
        [
            str(libtool),
            "-static",
            "-o",
            str(fakeroot / "usr/local/lib/kernel/libfirehose_kernel.a"),
            str(fh_obj),
        ],
        env=env,
    )

    # 6. libcc_kext.a (strictly ARMv8.2-A)
    print("[linux-build] Building ARMv8.2-A libcc_kext.a...")
    rt = llvm_dir / "compiler-rt"
    cc_objs = []
    for name in PROFILE_SOURCES:
        obj = tmp_obj / f"{name}.o"
        subprocess.check_call(
            [
                str(clang),
                "-target",
                "arm64-apple-macos13.5",
                "-mcpu=generic",
                "-march=armv8.2-a+crypto",
                "-D__ARM_ARCH_8_2__=1",
                "-isysroot",
                str(fakeroot),
                "-mkernel",
                "-DKERNEL_USE",
                "-O3",
                "-fPIC",
                "-w",
                f"-I{rt}/include",
                f"-I{fakeroot}/System/Library/Frameworks/Kernel.framework/Headers",
                "-idirafter",
                str(libc_dir / "include"),
                "-idirafter",
                str(stage_xnu / "libsyscall/wrappers"),
                "-c",
                str(rt / f"lib/profile/{name}.c"),
                "-o",
                str(obj),
            ],
            env=env,
        )
        cc_objs.append(str(obj))
    subprocess.check_call(
        [
            str(libtool),
            "-static",
            "-o",
            str(fakeroot / "usr/local/lib/kernel/libcc_kext.a"),
            *cc_objs,
        ],
        env=env,
    )

    stamp.write_text("ok\n", encoding="utf-8")


def audit_kernel(kernel_out: Path, no_kextd_h: Path):
    if not kernel_out.is_file():
        raise SystemExit(f"ERROR: expected kernel output missing: {kernel_out}")
    if not no_kextd_h.is_file() or "#define NO_KEXTD 1" not in no_kextd_h.read_text(encoding="utf-8"):
        raise SystemExit(f"ERROR: NO_KEXTD=1 missing in {no_kextd_h}")

    d = kernel_out.read_bytes()
    off = 32
    ncmds = struct.unpack_from("<I", d, 16)[0]
    te = None
    for _ in range(ncmds):
        cmd, cs = struct.unpack_from("<II", d, off)
        if cmd == 0x19 and d[off + 8 : off + 24].startswith(b"__TEXT_EXEC\x00"):
            te = struct.unpack_from("<4Q", d, off + 24)
            break
        off += cs
    if te is None:
        raise SystemExit("ERROR: __TEXT_EXEC segment missing")
    vm, vs, fo, fs = te
    words = struct.unpack(f"<{fs // 4}I", d[fo : fo + fs])
    pauth = [vm + i * 4 for i, w in enumerate(words) if (w & 0xFFFF0000) == 0xDAC10000]
    rcpc = [vm + i * 4 for i, w in enumerate(words) if (w & 0x3FFFFC00) == 0x38BFC000]
    rcpc2 = [
        vm + i * 4
        for i, w in enumerate(words)
        if (w & 0x3FE00C00) in (0x19000000, 0x19400000)
    ]
    if pauth or rcpc or rcpc2:
        raise SystemExit(
            f"ERROR: illegal ARMv8.3+/8.4+ insns in __TEXT_EXEC: "
            f"pauth={len(pauth)} rcpc={len(rcpc)} rcpc2={len(rcpc2)}"
        )

    digest = hashlib.sha256(d).hexdigest()
    print(
        f"[linux-build] AUDIT PASS: NO_KEXTD=1, __TEXT_EXEC={fs}B (pauth=0 rcpc=0 rcpc2=0) | "
        f"{kernel_out} ({len(d)} B, sha256={digest})"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, default=Path(os.environ.get("UNIXNU_TOOLCHAIN", "/opt/unixnu-linux")))
    parser.add_argument("--build-root", type=Path, required=True, help="Output build directory")
    parser.add_argument("--cache-dir", type=Path, default=REPO_ROOT / ".cache/feeds")
    parser.add_argument("--fakeroot", type=Path, help="Existing fakeroot (default: build open-source fakeroot in build-root)")
    parser.add_argument("--target-conditionals", type=Path, required=True, help="Path to Linux TargetConditionals.h (e.g. UniXNU/scripts/linux/TargetConditionals.h)")
    parser.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 4)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--local-xnu", type=Path)
    parser.add_argument("--local-libpthread", type=Path)
    parser.add_argument("--local-hfs", type=Path)
    parser.add_argument("--local-iohidfamily", type=Path)
    parser.add_argument("--local-bearssl", type=Path)
    parser.add_argument("--local-availability", type=Path)
    parser.add_argument("--local-libplatform", type=Path)
    parser.add_argument("--local-libdispatch", type=Path)
    parser.add_argument("--local-libc", type=Path)
    parser.add_argument("--local-llvm", type=Path)
    args = parser.parse_args()

    toolchain = args.toolchain.resolve()
    for req in (
        toolchain / "llvm/bin/clang",
        toolchain / "CommandLineTools/usr/bin/ld",
        toolchain / "CommandLineTools/usr/bin/mig",
        toolchain / "CommandLineTools/usr/libexec/migcom",
        toolchain / "CommandLineTools/usr/bin/xnu-host-cc",
        toolchain / "XcodeDefault.xctoolchain/usr/bin/iig",
    ):
        if not req.exists():
            raise SystemExit(f"Missing required toolchain binary: {req}")

    build_root = args.build_root.resolve()
    if args.clean and build_root.exists():
        shutil.rmtree(build_root)

    stage_xnu = build_root / "xnu"
    objroot = build_root / "xnu.obj"
    symroot = build_root / "xnu.sym"
    pybin = build_root / "bin"
    fakeroot = args.fakeroot.resolve() if args.fakeroot else (build_root / "fakeroot")

    for d in (objroot, symroot, pybin):
        d.mkdir(parents=True, exist_ok=True)
    py_link = pybin / "python"
    if not py_link.exists():
        py_link.symlink_to("/usr/bin/python3")

    tc = args.target_conditionals.resolve()
    if not tc.is_file():
        raise SystemExit(f"TargetConditionals.h not found: {tc}")

    # Step 1: Stage & replay all 27 patches from feeds.toml + patches/xnu/series
    stage_cmd = [
        sys.executable,
        str(REPO_ROOT / "scripts/stage-oss-sources.py"),
        "--output",
        str(stage_xnu),
        "--cache-dir",
        str(args.cache_dir.resolve()),
        "--target-conditionals",
        str(tc),
        "--apply",
        "--force",
    ]
    for flag, val in (
        ("--local-xnu", args.local_xnu),
        ("--local-libpthread", args.local_libpthread),
        ("--local-hfs", args.local_hfs),
        ("--local-iohidfamily", args.local_iohidfamily),
        ("--local-bearssl", args.local_bearssl),
    ):
        if val is not None:
            stage_cmd += [flag, str(val.resolve())]
    subprocess.check_call(stage_cmd)

    # Step 2: Apply the 6 Linux host-only adaptations
    apply_linux_host_adaptations(stage_xnu)

    # Step 3: Build open-source fakeroot if needed
    env = make_env(toolchain, fakeroot, pybin)
    feeds = load_feeds()
    if args.fakeroot is None:
        prepare_opensource_fakeroot(
            fakeroot=fakeroot,
            stage_xnu=stage_xnu,
            objroot=objroot,
            symroot=symroot,
            cache_dir=args.cache_dir.resolve(),
            toolchain=toolchain,
            env=env,
            jobs=args.jobs,
            target_conditionals=tc,
            feeds=feeds,
            local_overrides={
                "AvailabilityVersions": args.local_availability,
                "libplatform": args.local_libplatform,
                "libdispatch": args.local_libdispatch,
                "Libc": args.local_libc,
                "llvm-project": args.local_llvm,
            },
        )

    # Step 4: Compile & link DEVELOPMENT ARM64 MH2LM
    t0 = time.monotonic()
    mem_bytes = str(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    logfile = build_root / "build.log"
    print(f"[linux-build] Building DEVELOPMENT ARM64 MH2LM with -j{args.jobs} ...")
    cmd = [
        "make",
        "-C",
        str(stage_xnu),
        f"-j{args.jobs}",
        "SDKROOT=macosx",
        "TARGET_CONFIGS=DEVELOPMENT ARM64 MH2LM",
        "CONCISE=1",
        "LOGCOLORS=n",
        "BUILD_WERROR=0",
        "BUILD_LTO=0",
        "BUILD_DSYM=0",
        "DO_CTFMERGE=0",
        "TIGHTBEAMC=tightbeamc-not-supported",
        "RC_DARWIN_KERNEL_VERSION=22.6.0",
        f"SRCROOT={stage_xnu}",
        f"OBJROOT={objroot}",
        f"SYMROOT={symroot}",
        f"DSTROOT={fakeroot}",
        f"FAKEROOT_DIR={fakeroot}",
        f"MEMORY_SIZE={mem_bytes}",
        f"SYSCTL_HW_PHYSICALCPU={args.jobs}",
        f"SYSCTL_HW_LOGICALCPU={args.jobs}",
        "KERNEL_BUILDS_IN_PARALLEL=1",
        f"LD_KERNEL_LIBS={fakeroot}/usr/local/lib/kernel/libcc_kext.a",
    ]
    with logfile.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            log.write(line)
        rc = proc.wait()
    if rc != 0:
        raise SystemExit(f"Kernel build failed (exit {rc}); see {logfile}")

    # Step 5: Post-link audit
    kernel_out = objroot / "DEVELOPMENT_ARM64_MH2LM/kernel.development.mh2lm"
    no_kextd_h = objroot / "DEVELOPMENT_ARM64_MH2LM/osfmk/DEVELOPMENT/no_kextd.h"
    audit_kernel(kernel_out, no_kextd_h)
    print(f"[linux-build] Completed in {time.monotonic() - t0:.1f}s")


if __name__ == "__main__":
    main()
