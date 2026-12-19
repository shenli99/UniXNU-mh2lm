# Device agent guide — LG G8X ThinQ (`mh2lm`, SM8150)

This repository is a **UniXNU Format 2** device repository (`schema_version = 2` in `board.toml`, `schema_version = 1` in `porting.toml`, CI in `.github/workflows/porting-record.yml`), aligned with the active full-source development repository [`https://github.com/shenli99/ios-mh2lm`](https://github.com/shenli99/ios-mh2lm).

## Ownership map

| What | Location |
|---|---|
| Format 2 board config & local iOS 16.7.16 profile | `board.toml`, `os-profiles/ios-16.7.16-20H392/profile.toml` |
| Structured subsystem porting record (15 areas) | `porting.toml` |
| External OSS commit pins (no third-party trees committed) | `feeds.toml`, `unixnu.lock`, `local.toml.example` |
| Layered XNU 8796.141.3 patches (L0–L7, 27 patches) | `patches/xnu/series`, `patches/xnu/*.patch`, `patches/xnu/README.md` |
| Adreno 640 `hakios-metal` patch | `patches/hakios-metal/0001-mh2lm-adreno640-and-ios16-bundle.patch` |
| DarwinBoot panel & xnu-8796 patches | `boot-support/` |
| Kernel defconfig & hardware reference DTS | `configs/mh2lm_defconfig`, `dts/mh2lm.dts` |
| OSS stager, ADT, build, power & log tools | `scripts/` (`stage-oss-sources.py`, `mkadt.py`, `mk-mh2lm-mdss-adt.py`, ...) |
| Proprietary local input inventory (SHA-256 only) | `proprietary-files.txt` |

## Read first

- [README.md](README.md) / [README.zh-CN.md](README.zh-CN.md)
- [patches/xnu/README.md](patches/xnu/README.md)
- [DEVIATIONS.md](DEVIATIONS.md)
- [UniXNU: device repository](https://unixnu.com/porting/device-repository) & [UniXNU: porting records](https://unixnu.com/porting/records)

## Hard rules

1. **Non-destructive `fastboot boot` only** — never `fastboot flash` / `erase` / `format` stock partitions without explicit user approval.
2. **Never commit proprietary blobs or third-party OSS trees** — no IPSW, kernelcache, DeviceTree, `scripts/base-d22ap.adt`, vendor firmware, Apple OSS trees, BearSSL trees, or `hakios-metal` trees. Pin upstream commits in `feeds.toml` and stage via `scripts/stage-oss-sources.py`.
3. **Update `porting.toml` with every code change** — `.github/workflows/porting-record.yml` runs `porting-record.py check --device device --base "$BASE"`. Every modified non-Markdown path must match an area's `paths` glob and update that area's `findings` or `evidence`.
4. **Keep `board.toml` `[components] include` strictly catalog-valid** — `porting-record.py check` validates every listed component ID against `UniXNU/components.toml`.
5. **Verify patch replay before committing** — run `scripts/stage-oss-sources.py --output <tmp> --apply` so `patches/xnu/series` always applies cleanly in order.

## Common commands

```sh
# 1. Stage upstream OSS feeds and replay all 27 layered XNU patches
python3 scripts/stage-oss-sources.py --output /tmp/mh2lm-xnu --apply

# 2. Validate UniXNU Format 2 porting record
python3 ../UniXNU/scripts/porting-record.py check --device .

# 3. Generate mh2lm ADT (requires locally unwrapped scripts/base-d22ap.adt)
python3 scripts/mkadt.py out.adt --device mh2lm --dram-size 0x130000000
```
