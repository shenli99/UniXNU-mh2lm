# Layered XNU Patch Series — LG G8X ThinQ (`mh2lm`, SM8150)

This directory contains the complete, strictly ordered **8-layer / 27-patch** decomposition of the monolithic 16 KiB `xnu-8796.141.3` kernel for LG G8X ThinQ (`mh2lm`), aligned byte-for-byte with **[`shenli99/ios-mh2lm`](https://github.com/shenli99/ios-mh2lm)** (`full-source` @ `47a6e6b1c8130890ddfdc3aad4b88422af288571`, baseline `0408` + `V0–V1` DW7800 haptics).

## Clean Source Separation

No third-party Apple OSS or BearSSL trees are embedded in these patches. First stage the unmodified upstream feeds pinned in [`../../feeds.toml`](../../feeds.toml), then replay [`series`](series):

```sh
python3 scripts/stage-oss-sources.py --output /tmp/mh2lm-xnu --apply
```

For offline builds using local checkouts:

```sh
python3 scripts/stage-oss-sources.py --output /tmp/mh2lm-xnu --apply \
  --local-xnu /path/to/xnu-8796 \
  --local-bearssl /path/to/bearssl-mh2lm-mirror
```

Replaying all 27 patches onto pure `xnu-8796.141.3` (`1b191cb58250d0705d8a51287127505aa4bc0789`) + the 4 staged upstream OSS feeds (`libpthread-514.100.2`, `hfs-627.100.6`, `IOHIDFamily-1915.140.3`, `bearssl-mh2lm-mirror`) reproduces `ios-mh2lm/dxb/xnu` **100% byte-for-byte** (`5,441/5,441` non-SDK files verified).

## Patch Hierarchy (`series`)

| Layer | Patch | Files | Purpose & Key Subsystems | License |
|---|---|---:|---|---|
| **L0 Build** | `0001-build-toolchain-and-dxb-fixes.patch` | 12 | `makedefs/MakeInc.*`, Makefile templates, `Libsyscall.xcconfig`, `Private*.exports`, `syntax_checker.py` | APSL-2.0 |
| **L0 Config** | `0002-config-mh2lm-machine-configs.patch` | 10 | `MASTER.arm64.{mh2lm,guacamole,sweet}` and `pexpert/pexpert/arm64/{MH2LM.h,board_config.h,sweet_dev.h,...}` | APSL-2.0 / BSD-2-Clause-Patent |
| **L1 Core** | `0101-osfmk-arm64-boot-pmap-cpu-sleh.patch` | 24 | 16 KiB ARM64 boot (`start.s`, `sweet_early`), 4.75 GiB VM/pmap, Kryo 485 `sched_amp` (4E+4P), `PSCI-2b`, SLEH, `pe_fiq`/`pe_serial` | APSL-2.0 |
| **L1 Core** | `0102-osfmk-kern-console-debug-prng.patch` | 7 | `serial_console`, panic/exception diagnostics, locks/tasks, software PRNG entropy | APSL-2.0 |
| **L1 Core** | `0103-iokit-core-runtime-hooks.patch` | 6 | `IOInterruptController`, `IOLocks`, `IOService`, `IOUserClient`, `IOWorkLoop`, `IOKitBSDInit` | APSL-2.0 |
| **L1 Core** | `0104-bsd-core-vfs-net-skywalk-compat.patch` | 34 | `bsd_init.c` (`net_init_add` clean registration), VFS/MockFS/NFS, Skywalk, `rtsock`/`in.c`, VM/MAC compat | APSL-2.0 |
| **L1 Security** | `0105-security-amfi-trustcache-keystore.patch` | 6 | Bring-up AMFI (`sweet_amfi.c`), TrustCache, BlastDoor sandbox tracking (`sweet_sandbox_state.h`), `SweetEntitlements`, `SweetKeyStore` | APSL-2.0 / BSD-2-Clause-Patent |
| **L2 OSS Glue** | `0201-glue-libpthread-514.100.2.patch` | 7 | Minimal pointer-width casts & monolithic glue for staged `libpthread-514.100.2` | APSL-2.0 |
| **L2 OSS Glue** | `0202-glue-bearssl-and-corecrypto.patch` | 21 | Corecrypto glue for staged BearSSL (AES-CT/MD5/SHA-1/SHA-2) + `corecrypto_rand.c` `read_random()` fallback for VoLTE IPsec | APSL-2.0 / MIT |
| **L2 OSS Glue** | `0203-glue-hfs-627.100.6.patch` | 5 | `CONFIG_PROTECT` & rename/catalog glue for staged `hfs-627.100.6` writable HFS+ root | APSL-2.0 |
| **L2 OSS Glue** | `0204-glue-iohidfamily-1915.140.3.patch` | 16 | Include-path & minimal service glue for staged `IOHIDFamily-1915.140.3` | APSL-2.0 |
| **L3 Platform** | `0301-platform-cpu-osm-and-interrupts.patch` | 13 | `SweetPlatformExpert`, `SweetCPU`, `IOQcomCpuOsm` DVFS, `GenericInterruptController` (GICv3), `TLMMGPIOController`, `IOQcomPDC`, `SweetWatchdog` | BSD-2-Clause-Patent |
| **L3 Power** | `0302-clocks-rpmh-rsc-subsystem.patch` | 51 | `C0–C9` single-writer clocks (`GCC`/`DispCC`/`GpuCC`/`RPMhCC`), dual APPS/Display RSC, SLEEP/WAKE TCS, VRM/ARC/BCM | BSD-2-Clause-Patent |
| **L3 IOMMU** | `0303-iommu-smmu500.patch` | 4 | Multi-instance ARM SMMU-500 (`apps-smmu` + `gpu-smmu`): `IOQcomSMMU`, `IOQcomIommuDomain` | BSD-2-Clause-Patent |
| **L3 PMIC** | `0304-pmic-spmi-adc5-rtc-battery.patch` | 22 | `IOQcomSPMI`, `SweetSpmiInterruptMux`, `SweetPmic{Adc5,Power,Keys}`, `IOQcomRTC`, `SweetBattery` (PM8150B SMB5 +1.99 A) | BSD-2-Clause-Patent |
| **L4 Storage** | `0401-storage-ufs-and-ext4.patch` | 5 | Unified `IOQcomUFS` (`U0–U4`: HS-G3B, SPI 265, QD=32, SG-PRDT, LUN 4/5 write-guard), `sweet_ufs.c`, RO `IOQcomExt4` | BSD-2-Clause-Patent |
| **L4 USB** | `0402-usb-dwc3-gadget.patch` | 3 | `IOQcomDWC3` + `IOQcomDWC3Gadget` (SUSPHY + PHY-awake DCTL soft-reset on hot-replug) | BSD-2-Clause-Patent |
| **L4 Input** | `0403-qupv3-geni-i2c-touch-hid.patch` | 17 | `IOQcom{QupClock,GPIDMA,QUPv3,GeniI2C}` (DMA + FIFO SPI 605), `SweetTouchPanel`, `SweetSynapticsTCM`, `SweetHID` | BSD-2-Clause-Patent |
| **L4 Display** | `0404-display-mdss-framebuffer-surface.patch` | 37 | `D1–D4` `SweetMDSS` (R66456 OLED cold rebuild + VIG0 QSEED3 scaling + per-frame kickoff), `SweetFramebuffer`, zero-copy `SweetSurface` | BSD-2-Clause-Patent |
| **L5 IPC** | `0501-ipc-scm-tcsr-smem-apcs-qmp.patch` | 10 | `H0–H2` IPC primitives: `IOQcom{SCM,TcsrMutex,SMEM,APCS,QMP}` | BSD-2-Clause-Patent |
| **L5 IPC** | `0502-ipc-smp2p-glink-qrtr-qmi.patch` | 8 | `H3–H5` IPC fabric: `IOQcom{SMP2P,GLINK,QRTR,QMI}` | BSD-2-Clause-Patent |
| **L5 PIL** | `0503-pil-and-modem-services.patch` | 4 | `P0–P4` + `0360a` SSR-hardened `IOQcomPIL` (ADSP PAS 1 + MPSS PAS 4 from RO `modem_a`) & `IOQcomModemServices` (PD-Mapper/RMTFS/TFTP) | BSD-2-Clause-Patent |
| **L6 GPU** | `0601-gpu-adreno640-gmu-userclient.patch` | 9 | `G0–G6` native Adreno 640 (`0x06040001`), GMU HFI v2, ZAP PAS 13, PM4/SPI 300, Slumber/OPP, `IOQcomAdrenoUserClient` | BSD-2-Clause-Patent |
| **L6 Wi-Fi** | `0602-wifi-icnss-wcn3990-io80211.patch` | 17 | `W0–W8` native WCN3990 Wi-Fi (`IOQcomICNSS`, `IOQcomWcn3990`, WPA3-SAE/PMF, `IO80211` `en0`) | BSD-2-Clause-Patent |
| **L6 Cellular** | `0603-baseband-ipa-gsi-volte-pdp.patch` | 18 | `B0–B7` `IOQcomIPA` (IPA v4.1/GSI v2.0/QMAP v1), `IOQcomBaseband` (22 services + VoLTE/IMS), dual-stack `pdp_ip0..3` | BSD-2-Clause-Patent |
| **L6 Haptics** | `0604-haptics-dw7800-pcm-fifo.patch` | 3 | `V0–V1` native Dongwoon `DW7800` PCM-FIFO LRA haptics & `AppleSPUHapticsAudioDriver` | BSD-2-Clause-Patent |
| **L7 Wiring** | `0701-wiring-bsd-and-iokit-tables.patch` | 3 | `bsd/conf/files`, `iokit/conf/files.arm64`, `iokit/KernelConfigTables.cpp` final build & ADT personality registration | APSL-2.0 / BSD-2-Clause-Patent |
