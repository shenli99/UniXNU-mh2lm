# Third-Party Licenses & Provenance

This repository follows UniXNU's source-hygiene rule: **no third-party Apple Open Source trees, BearSSL trees, `hakios-metal` trees, or proprietary firmware binaries are copied into this repository.** External open-source dependencies are pinned by immutable commit SHA in [`feeds.toml`](feeds.toml) and staged locally at build time by [`scripts/stage-oss-sources.py`](scripts/stage-oss-sources.py).

## License Boundaries

| Scope | License | Notes |
|---|---|---|
| Original UniXNU-mh2lm configuration, `porting.toml`, DTS, scripts, and original SM8150/MH2LM driver code | **BSD-2-Clause-Patent** | See [`LICENSE`](LICENSE); aligns with `UniXNU/CONTRIBUTING.md`. |
| Patches modifying upstream Apple XNU, `libpthread`, `hfs`, and `IOHIDFamily` files (`patches/xnu/0001..0204`, `0701`) | **APSL 2.0** | Modifications to Apple Open Source projects remain governed by the Apple Public Source License 2.0 (`https://www.opensource.apple.com/apsl/`). |
| `patches/hakios-metal/0001-mh2lm-adreno640-and-ios16-bundle.patch` | **MIT** | Patch against `oosexgang/hakios-metal` (MIT); Adreno PM4/A6xx register definitions reference Mesa (`freedreno`, MIT). |
| `bearssl-mh2lm-mirror` (pinned in `feeds.toml`) | **MIT** | Mirror of Thomas Pornin's BearSSL subset (`7bea48e5e850ab4cafbe68d3765cdaba13a86d6f`). |
| `blacktop/darwin-xnu-build` (pinned in `feeds.toml`) | **MIT** | macOS XNU build automation reference. |
| `Project-Aloha/mu_aloha_platforms` & `Project-Silicium/Mu-Silicium` | **BSD-2-Clause-Patent** | UEFI firmware platform reference (external, not vendored here). |
| `LineageOS/android_kernel_lge_sm8150` | **GPL-2.0** (reference only) | Consulted solely as published hardware/register/DT documentation for LG G8X / Qualcomm SM8150; no Linux kernel source code is copied into XNU. |

## Pinned External Open-Source Feeds (`feeds.toml`)

| Feed | Upstream Repository | Tag / Ref | Pinned Commit | License |
|---|---|---|---|---|
| `xnu` | `https://github.com/apple-oss-distributions/xnu` | `xnu-8796.141.3` | `1b191cb58250d0705d8a51287127505aa4bc0789` | APSL 2.0 |
| `libpthread` | `https://github.com/apple-oss-distributions/libpthread` | `libpthread-514.100.2` | `a6c70ca0e544347a0377babf748f831577ec24f9` | APSL 2.0 |
| `hfs` | `https://github.com/apple-oss-distributions/hfs` | `hfs-627.100.6` | `31d5ec238dfab485e78a9a30b8b92d13e8914f03` | APSL 2.0 |
| `IOHIDFamily` | `https://github.com/apple-oss-distributions/IOHIDFamily` | `IOHIDFamily-1915.140.3` | `2365347f5147a1e2a46de21acd08d27fe0906e85` | APSL 2.0 |
| `bearssl-mirror` | `https://github.com/shenli99/bearssl-mh2lm-mirror` | `main` | `48f9ebc5de5299ead582b69c34dc18a817ea1c69` | MIT |
| `hakios-metal` | `https://github.com/oosexgang/hakios-metal` | `main` | `9d52b5142542a253b7263a0d7889ad278e5c7693` | MIT |
| `darwin-xnu-build` | `https://github.com/blacktop/darwin-xnu-build` | `main` | `663906528d1cd5ea8fde7de6f16de73db9511549` | MIT |

## Proprietary Materials Policy

No Apple IPSW files, kernelcaches, DeviceTrees (`base-d22ap.adt`), TrustCaches, iOS root filesystems, or Qualcomm/LG vendor UEFI/DSP/GPU/modem firmware binaries are stored in or distributed by this repository. Required local inputs are listed with SHA-256 hashes in [`proprietary-files.txt`](proprietary-files.txt) and [`board.toml`](board.toml).
