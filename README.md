# UniXNU-mh2lm — LG G8X ThinQ (`mh2lm`, Qualcomm SM8150)

[中文文档 (README.zh-CN.md)](README.zh-CN.md) · [Layered XNU Patches](patches/xnu/README.md) · [Porting Record (`porting.toml`)](porting.toml) · [Deviations](DEVIATIONS.md) · [Third-Party Licenses](THIRD-PARTY-LICENSES.md)

**UniXNU Format 2** device repository for running stock **iPhone X (`D22AP`) iOS 16.7.16 (`20H392`)** on **LG G8X ThinQ (`LM-G850`, `mh2lm`, Qualcomm SM8150 / Snapdragon 855)** via a cleanly decomposed, 8-layer / 27-patch monolithic 16 KiB `xnu-8796.141.3` kernel series.

> **Active Full-Source Development Repository:** Day-to-day kernel bring-up, engineering plans, local Linux 4–15 s incremental builds, and full test suites live at **[`https://github.com/shenli99/ios-mh2lm`](https://github.com/shenli99/ios-mh2lm)**.  
> This `UniXNU-mh2lm` repository decomposes [`ios-mh2lm`](https://github.com/shenli99/ios-mh2lm) (`full-source` @ `47a6e6b1`, baseline `0408` + `V0–V1` DW7800 haptics) into clean, layered, reviewable patches against pure upstream open-source baselines in full compliance with UniXNU Format 2 & `porting-record` synchronization rules.

---

## Hardware-Verified Capabilities (`0408` + `V0–V1`)

| Subsystem | Status | Highlights |
|---|---|---|
| Boot, CPU, DVFS & PSCI | **Device-verified** | LG ABL → Aloha/Mu-Silicium UEFI → UniXNU / DarwinBoot → 16 KiB XNU (`4.75 GiB` RAM, 8-core Kryo 485 `sched_amp` `4E+4P`), zero-polling `IOQcomCpuOsm` CPU/L3 DVFS, `PSCI-2b` all-core `C4`/`D1+C4` + QTimer Frame 0 wake (`97.9%–98.9%` screen-off C4) |
| Clocks, RPMh, SMMU & PMIC | **Device-verified** | `C0–C9` single-writer `GCC`/`DispCC`/`GpuCC`/`RPMhCC`, dual APPS/Display RSC SLEEP/WAKE TCS, VRM/ARC/BCM, multi-instance SMMU-500 (`apps-smmu` + `gpu-smmu`), SPMI/ADC5/RTC, PM8150B SMB5 (`500 mA` USB hold + `+1.99 A` wall fast-charge, `21.0 °C` idle) |
| Display & Panel | **Device-verified** | `D1–D4` R66456 (`PV`) `1080×2340` OLED: full MDSS cold rebuild & GDSC collapse, **VIG0 QSEED3** hardware scaling (`1125×2436 → 1080×2340`), 60 Hz `PP0_TX_DONE` **100% zero-copy `IOSurface`** scanout, vblank-aligned brightness, Auto-Lock, artifact-free black-fade wake |
| Storage, USB & Touch/HID | **Device-verified** | Unified `IOQcomUFS` (`U0–U4`: dual-lane HS-G3B 11.6 Gbps, SPI 265, `QD=32`, 98.5% SG-PRDT, hardware `UTRLDBR` write-guard on LUN 4/5), `IOQcomDWC3` SUSPHY & clean 3/3 hot-replug, 400 kHz GPI DMA `Synaptics TCM` touch + `PM8150` keys + `SweetHID` |
| Hetero IPC & PIL | **Device-verified** | `H0–H5` (`SCM`/`TCSR`/`SMEM`/`APCS`/`QMP`/`SMP2P`/`GLINK`/`QRTR`/`QMI`) + `P0–P4`/`0360a` SSR-hardened `IOQcomPIL` booting **ADSP (`PAS 1`)** & **MPSS (`PAS 4`)** from read-only LUN 4 `modem_a` + PD-Mapper/RMTFS/TFTP (`LUN 4/5 disk-writes=0`) |
| GPU & Native Metal | **Device-verified** | `G0–G6` 100% native **Adreno 640 (`0x06040001`)** + GMU HFI v2 + ZAP (`PAS 13`) + `HakiosMetal.bundle` (patch against `oosexgang/hakios-metal`, stripped Mesa 25.0.7 `ir3`, zero LinuxKPI/Vulkan): `282/282` probes green, 60 Hz `backboardd`/`SpringBoard`/`MobileSafari` |
| Native Wi-Fi (WCN3990) | **Device-verified** | `W0–W8` self-contained XNU C++ `IOQcomICNSS` + `IOQcomWcn3990` + `IO80211` `en0`: 802.11ac VHT80 (`866 Mbps`), WPA2/WPA3-SAE + 802.11w PMF, `82.3 / 64.5 Mbps` over 128 MiB stress (0 errors), `SweetKeyStore` auto-reconnect, STA PS/DTIM |
| Baseband, 4G LTE & VoLTE/IMS | **Device-verified** | `B0–B7` native `IOQcomIPA` (IPA v4.1 / GSI v2.0 / QMAP v1) + `IOQcomBaseband` (22 child services) + BSD `pdp_ip0..3` + stock iOS 16.7.16 `CommCenter`: **`57.79 Mbps`** 4G LTE Safari download, 3GPP IPsec-AKA VoLTE `SIP/2.0 200 OK` `active (sms,voice)`, bidirectional call signaling & SMS, 3 solid signal bars |
| Haptics (`V0–V1`) | **Implemented** | Shared `QUPv3_0` GENI FIFO I2C (SPI 605) + native Dongwoon `DW7800` (`0x59`) PCM-FIFO LRA haptics & `AppleSPUHapticsAudioDriver` |
| Audio & Bluetooth | **Planned** | Active on [`ios-mh2lm`](https://github.com/shenli99/ios-mh2lm): ADSP APR, dual `CS35L41` (`0x40`/`0x41`), `WCD934x`, VoLTE voice media path, optional `ES9218P` Quad DAC, WCN3990 BT |

---

## Reconstructing the XNU Source Tree

Per UniXNU rules, **no third-party Apple OSS, BearSSL, or `hakios-metal` source trees are copied into this repository**. Every upstream dependency is pinned by immutable 40-character commit SHA in [`feeds.toml`](feeds.toml):

- `apple-oss-distributions/xnu` @ `xnu-8796.141.3` (`1b191cb58250d0705d8a51287127505aa4bc0789`)
- `apple-oss-distributions/libpthread` @ `libpthread-514.100.2` (`a6c70ca0e544347a0377babf748f831577ec24f9`)
- `apple-oss-distributions/hfs` @ `hfs-627.100.6` (`31d5ec238dfab485e78a9a30b8b92d13e8914f03`)
- `apple-oss-distributions/IOHIDFamily` @ `IOHIDFamily-1915.140.3` (`2365347f5147a1e2a46de21acd08d27fe0906e85`)
- `shenli99/bearssl-mh2lm-mirror` @ `48f9ebc5de5299ead582b69c34dc18a817ea1c69` (mirror of BearSSL `7bea48e5`, MIT)
- `oosexgang/hakios-metal` @ `9d52b5142542a253b7263a0d7889ad278e5c7693` (patched by `patches/hakios-metal/0001-mh2lm-adreno640-and-ios16-bundle.patch`)

### 1. Stage upstream feeds & replay all 27 layered XNU patches

```sh
python3 scripts/stage-oss-sources.py --output /tmp/mh2lm-xnu --apply
```

Add `--target-conditionals /path/to/macos-sdk/usr/include/TargetConditionals.h` when compiling with `-nostdinc`, or use `--local-xnu` / `--local-bearssl` for offline checkouts (see `local.toml.example`). See [`patches/xnu/README.md`](patches/xnu/README.md) for the full Layer 0–7 index.

### 1b. Build the 16 KiB MH2LM kernel natively on Linux (local or GitHub Actions)

`scripts/build-linux-kernel.py` (wrapped by `scripts/build-local-linux.sh` and automated in [`.github/workflows/build-linux.yml`](.github/workflows/build-linux.yml)) builds `DEVELOPMENT ARM64 MH2LM` on Linux using UniXNU's open-source Mach-O toolchain and a **100% open-source fakeroot** (no macOS SDK required), and verifies `NO_KEXTD=1` plus zero illegal ARMv8.3+/8.4+ (`PAUTH`/`RCPC`/`RCPC2`) instructions in `__TEXT_EXEC`:

```sh
bash scripts/build-local-linux.sh --clean -j"$(nproc)"
```

### 2. Generate ADT (requires user-supplied IPSW)

Apple's `DeviceTree.d22ap.im4p` is never committed. Unwrap it locally from your own iOS 16.7.16 IPSW:

```sh
python3 scripts/adt.py unwrap Firmware/all_flash/DeviceTree.d22ap.im4p scripts/base-d22ap.adt
python3 scripts/mkadt.py out.adt --device mh2lm --dram-size 0x130000000
```

### 3. Validate UniXNU Format 2 porting record

```sh
python3 ../UniXNU/scripts/porting-record.py check --device .
```

> **Safety rule:** Always boot test images non-destructively via `fastboot boot`. Do **not** `fastboot flash` over stock boot/modem/system partitions.

---

## Repository Layout

| Path | Responsibility |
|---|---|
| `board.toml`, `porting.toml`, `feeds.toml`, `unixnu.lock` | UniXNU Format 2 board config, structured porting record, and pinned external OSS feeds |
| `os-profiles/ios-16.7.16-20H392/` | Local iOS 16.7.16 (`20H392`, Darwin 22.6.0, `xnu-8796.141.3`) OS profile |
| `patches/xnu/` (`series`, `0001`–`0701`, `README.md`) | 8-layer / 27-patch XNU decomposition (100% byte-exact replay verified) |
| `patches/hakios-metal/` | MH2LM Adreno 640 (`0x06040001`) & iOS 16.7.16 `HakiosMetal.bundle` patch |
| `boot-support/` | DarwinBoot panel-selection & `xnu-8796` boot-args patches + panel handoff headers |
| `configs/mh2lm_defconfig`, `dts/mh2lm.dts` | Kernel config and SM8150/mh2lm hardware reference DTS |
| `scripts/` | `stage-oss-sources.py`, ADT generators (`mkadt.py`, `mk-mh2lm-mdss-adt.py`, `make-mh2lm-adt.py`), build & diagnostic CLI tools |
| `proprietary-files.txt` | SHA-256 inventory of user-supplied vendor UEFI / Apple IPSW inputs (never committed) |
| `.github/workflows/porting-record.yml` | Official UniXNU `Porting record` validation workflow |

---

## Acknowledgements & Reference Repositories

This port stands on the shoulders of many open-source projects and community researchers. Sincere thanks to:

- **Apple Open Source** — [`apple-oss-distributions`](https://github.com/apple-oss-distributions) (`xnu-8796.141.3`, `libpthread-514.100.2`, `hfs-627.100.6`, `IOHIDFamily-1915.140.3`, `IOStorageFamily`, `libplatform`, `libdispatch`)
- **UniXNU** — [`UniXNU/UniXNU`](https://github.com/UniXNU/UniXNU) (`DarwinBoot`, Format 2 porting-record framework, `UniXNU-sheng`, `UniXNU-guacamole`, `UniXNU-cepheus`, and [`IssacL04/UniXNU-Pagani_SM8750`](https://github.com/IssacL04/UniXNU-Pagani_SM8750) for SM-series clock/RPMh driver architecture references)
- **Early XNU-on-SM8150 / Sweet pioneers** — [`dipa-studio/ios-sweet`](https://github.com/dipa-studio/ios-sweet), [`wochgn/ios-guacamole`](https://github.com/wochgn/ios-guacamole), and [`ekamalbekuulu-ai/ios-guacamole`](https://github.com/ekamalbekuulu-ai/ios-guacamole)
- **Build & UEFI foundations** — [`blacktop/darwin-xnu-build`](https://github.com/blacktop/darwin-xnu-build), [`Project-Aloha/mu_aloha_platforms`](https://github.com/Project-Aloha/mu_aloha_platforms), and [`Project-Silicium/Mu-Silicium`](https://github.com/Project-Silicium/Mu-Silicium)
- **GPU & Cryptography** — [`oosexgang/hakios-metal`](https://github.com/oosexgang/hakios-metal), **Mesa (`freedreno` / `ir3` / NIR)** (Rob Clark & Mesa contributors), and **BearSSL** (Thomas Pornin)
- **Community iOS/XNU & Qualcomm bring-up references** — [`yfl520/hackios-raphael`](https://github.com/yfl520/hackios-raphael), [`printlndarling/hakios-thyme`](https://github.com/printlndarling/hakios-thyme), [`xiongnemo/hakios-alioth`](https://github.com/xiongnemo/hakios-alioth), [`akshaynexus/OneiOS`](https://github.com/akshaynexus/OneiOS), and [`Sr-0w/hotdog-linux-bringup`](https://github.com/Sr-0w/hotdog-linux-bringup)
- **Hardware register & DT reference** — [`LineageOS/android_kernel_lge_sm8150`](https://github.com/LineageOS/android_kernel_lge_sm8150) and Qualcomm/LG published open-source hardware definitions

---

## License

- Original code, scripts, DTS, and UniXNU metadata in this repository are licensed under **BSD-2-Clause-Patent** (see [`LICENSE`](LICENSE)).
- Patches against upstream Apple OSS components remain under **APSL 2.0**, and patches/feeds for `hakios-metal` / BearSSL / Mesa remain under **MIT**. See [`THIRD-PARTY-LICENSES.md`](THIRD-PARTY-LICENSES.md) for the complete breakdown.

---

## Disclaimer & Legal Notice

1. **No Proprietary Software Distributed:** This repository contains **only** source-code patches, build/staging scripts, and hardware porting documentation. It does **not** contain or distribute iOS, Apple IPSW restore images, kernelcaches, DeviceTrees, TrustCaches, or proprietary Qualcomm/LG firmware binaries. Users must obtain any required firmware legally from their own devices or official channels.
2. **Research & Experimental Use Only (AS-IS):** Provided strictly for operating-system kernel research, driver architecture study, and experimental bring-up on hardware you legally own, **WITHOUT ANY WARRANTY** of any kind. Improper flashing or hardware testing can cause data loss, modem corruption, or permanent device damage. Always use non-destructive `fastboot boot` and maintain backups.
3. **Not a Secure Daily-Driver Environment:** Bring-up AMFI, TrustCache, and `SweetKeyStore` adaptations exist solely to boot research images and **do NOT provide stock iOS Secure Boot, hardware Keychain protection, or sandbox/data-protection guarantees**. Do not store sensitive personal data, credentials, or payment information on a test device running this port.
4. **Trademarks:** Apple, iOS, iPhone, XNU, and Metal are trademarks of Apple Inc. Qualcomm, Snapdragon, Kryo, and Adreno are trademarks of Qualcomm Incorporated. LG and G8X ThinQ are trademarks of LG Electronics Inc. This independent community project is not affiliated with, sponsored by, or endorsed by any of these companies.
