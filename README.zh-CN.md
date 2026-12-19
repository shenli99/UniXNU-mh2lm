# UniXNU-mh2lm — LG G8X ThinQ（`mh2lm`，高通 SM8150）

[English README](README.md) · [分层 XNU 补丁导览](patches/xnu/README.md) · [适配记录 (`porting.toml`)](porting.toml) · [路线偏离说明](DEVIATIONS.md) · [第三方许可证](THIRD-PARTY-LICENSES.md)

**UniXNU Format 2** 规范设备仓库：将 LG G8X ThinQ（`LM-G850` / `mh2lm`，高通 SM8150 / 骁龙 855）上运行原版 **iPhone X（`D22AP`）iOS 16.7.16（`20H392`）** 的 16 KiB 单体 `xnu-8796.141.3` 内核，拆解为清晰有序的 **8 层 / 27 个补丁序列**，并遵循 UniXNU Format 2 与 `porting-record` 自动同步规范。

> **活跃完整源码开发主仓：** 日常开发提交、完整工程计划文档、本地 Linux 4–15 秒增量编译及完整验证套件均托管在 **[`https://github.com/shenli99/ios-mh2lm`](https://github.com/shenli99/ios-mh2lm)**，欢迎直接查看主仓了解最新进展。  
> 本 `UniXNU-mh2lm` 仓库与 [`ios-mh2lm`](https://github.com/shenli99/ios-mh2lm)（`full-source` @ `47a6e6b1`，即 `0408` 全子系统闭环 + `V0–V1` DW7800 震动基线）严格字节级对齐，并将全部修改按架构依赖分层拆解为纯净补丁，方便社区按模块阅读、复用与审查。

---

## 实机闭环能力总览（`0408` + `V0–V1`）

| 子系统 | 状态 | 核心进展 |
|---|---|---|
| 启动、CPU、DVFS 与 PSCI | **实机闭环** | LG ABL → Aloha/Mu-Silicium UEFI → UniXNU / DarwinBoot → 16 KiB XNU（`4.75 GiB` 单镜像内存、8 核 Kryo 485 `sched_amp` `4E+4P`）、零轮询 `IOQcomCpuOsm` CPU/L3 调频、`PSCI-2b` 全 8 核 `C4`/`D1+C4` 掉电 + QTimer Frame 0 唤醒（4G+Wi-Fi 息屏 `97.9%–98.9%` C4） |
| 时钟、RPMh、SMMU 与 PMIC | **实机闭环** | `C0–C9` 单写者 `GCC`/`DispCC`/`GpuCC`/`RPMhCC`、双 APPS/Display RSC SLEEP/WAKE TCS、VRM/ARC/BCM、多实例 SMMU-500（`apps-smmu` + `gpu-smmu`）、SPMI/ADC5/RTC、PM8150B SMB5 充电（PC 500 mA 稳充 + 墙充 `+1.99 A` 快充、息屏 `21.0 °C`） |
| 显示与面板 | **实机闭环** | `D1–D4` R66456（`PV`）`1080×2340` OLED：MDSS 冷重建与 GDSC 塌缩、**VIG0 QSEED3 硬件双线性缩放**（`1125×2436 → 1080×2340`）、60 Hz `PP0_TX_DONE` **100% 零拷贝 `IOSurface` 直扫**、vblank 对齐调光、自动息屏、亮屏零残影纯黑淡入 |
| 存储、USB 与触控/HID | **实机闭环** | 统一 `IOQcomUFS`（`U0–U4`：双通道 HS-G3B 11.6 Gbps、SPI 265、`QD=32`、98.5% SG-PRDT、LUN 4/5 硬件 `UTRLDBR` 写保护）、`IOQcomDWC3` SUSPHY 与 3/3 热插拔无错、400 kHz GPI DMA `Synaptics TCM` 触控 + `PM8150` 按键 + `SweetHID` |
| 异核 IPC 与 PIL | **实机闭环** | `H0–H5`（`SCM`/`TCSR`/`SMEM`/`APCS`/`QMP`/`SMP2P`/`GLINK`/`QRTR`/`QMI`）+ `P0–P4`/`0360a` SSR 加固 `IOQcomPIL`，从只读 LUN 4 `modem_a` 点亮 **ADSP（`PAS 1`）** 与 **MPSS（`PAS 4`）** + PD-Mapper/RMTFS/TFTP（`LUN 4/5 disk-writes=0`） |
| GPU 与原生 Metal | **实机闭环** | `G0–G6` 100% 原生 **Adreno 640（`0x06040001`）** + GMU HFI v2 + ZAP（`PAS 13`）+ `HakiosMetal.bundle`（基于 `oosexgang/hakios-metal` 补丁 + 裁剪 Mesa 25.0.7 `ir3`，零 LinuxKPI/Vulkan）：探针 `282/282` 全绿，60 Hz 驱动 `backboardd`/`SpringBoard`/`MobileSafari` |
| 原生 Wi-Fi（WCN3990） | **实机闭环** | `W0–W8` 全自包含 XNU C++ `IOQcomICNSS` + `IOQcomWcn3990` + `IO80211` `en0`：802.11ac VHT80（`866 Mbps`）、WPA2/WPA3-SAE + 802.11w PMF、128 MiB 压测 `82.3 / 64.5 Mbps` 0 错、`SweetKeyStore` 自动重连、STA PS/DTIM 省电 |
| 基带、4G LTE 与 VoLTE/IMS | **实机闭环** | `B0–B7` 原生 `IOQcomIPA`（IPA v4.1 / GSI v2.0 / QMAP v1）+ `IOQcomBaseband`（22 子服务）+ BSD `pdp_ip0..3` + 原版 iOS 16.7.16 `CommCenter`：**`57.79 Mbps`** 4G LTE Safari 下载、3GPP IPsec-AKA VoLTE `SIP/2.0 200 OK` `active (sms,voice)`、双向通话信令与双向短信全通、3 格实心信号 |
| 线性马达震动（`V0–V1`） | **已实现** | 共享 `QUPv3_0` GENI FIFO I2C（SPI 605）+ 原生 Dongwoon `DW7800`（`0x59`）PCM-FIFO 线性马达与 `AppleSPUHapticsAudioDriver` |
| 音频与蓝牙 | **推进中** | 正于 [`ios-mh2lm`](https://github.com/shenli99/ios-mh2lm) 持续推进：ADSP APR、双 `CS35L41`（`0x40`/`0x41`）、`WCD934x`、VoLTE 语音媒体通路、可选 `ES9218P` Quad DAC 及 WCN3990 蓝牙 |

---

## 零第三方源码拷贝：如何一键复现完整内核树

严格遵循 UniXNU 规范：**本仓库不直接拷贝 Apple 开源源码树、BearSSL 或 `hakios-metal` 源码**，全部通过 [`feeds.toml`](feeds.toml) 锁定不可变 40 位上游 commit SHA，并在构建前由 [`scripts/stage-oss-sources.py`](scripts/stage-oss-sources.py) 自动拉取/暂存，再按 [`patches/xnu/series`](patches/xnu/series) 顺序应用我们的 27 个分层补丁：

- `apple-oss-distributions/xnu` @ `xnu-8796.141.3`（`1b191cb58250d0705d8a51287127505aa4bc0789`）
- `apple-oss-distributions/libpthread` @ `libpthread-514.100.2`（`a6c70ca0e544347a0377babf748f831577ec24f9`）
- `apple-oss-distributions/hfs` @ `hfs-627.100.6`（`31d5ec238dfab485e78a9a30b8b92d13e8914f03`）
- `apple-oss-distributions/IOHIDFamily` @ `IOHIDFamily-1915.140.3`（`2365347f5147a1e2a46de21acd08d27fe0906e85`）
- `shenli99/bearssl-mh2lm-mirror` @ `48f9ebc5de5299ead582b69c34dc18a817ea1c69`（BearSSL `7bea48e5` 30 文件镜像，MIT）
- `oosexgang/hakios-metal` @ `9d52b5142542a253b7263a0d7889ad278e5c7693`（配 `patches/hakios-metal/0001-mh2lm-adreno640-and-ios16-bundle.patch`）

### 1. 暂存外部开源树并重放 27 个分层补丁

```sh
python3 scripts/stage-oss-sources.py --output /tmp/mh2lm-xnu --apply
```

离线构建可传 `--local-xnu` / `--local-bearssl`（参考 `local.toml.example`），`-nostdinc` 编译可加 `--target-conditionals /path/to/macos-sdk/usr/include/TargetConditionals.h`。全部 27 个补丁的分层说明见 [`patches/xnu/README.md`](patches/xnu/README.md)。

### 1b. Linux 本地或 GitHub Actions 全开源编译内核

[`scripts/build-linux-kernel.py`](scripts/build-linux-kernel.py)（本地封装见 `scripts/build-local-linux.sh`，云端 CI 见 [`.github/workflows/build-linux.yml`](.github/workflows/build-linux.yml)）使用 UniXNU 开源 Linux Mach-O 工具链 + **100% 开源 fakeroot**（无需 macOS SDK），直接从零编译 `DEVELOPMENT ARM64 MH2LM` 16 KiB 内核，并自动检查 `NO_KEXTD=1` 以及 `__TEXT_EXEC` 中 `PAUTH`/`RCPC`/`RCPC2` 非法指令数为 `0`：

```sh
bash scripts/build-local-linux.sh --clean -j"$(nproc)"
```

### 2. 生成设备树 ADT（需用户自备 iOS 16.7.16 IPSW）

Apple 的 `DeviceTree.d22ap.im4p` 不入库，请在本地自行解封：

```sh
python3 scripts/adt.py unwrap Firmware/all_flash/DeviceTree.d22ap.im4p scripts/base-d22ap.adt
python3 scripts/mkadt.py out.adt --device mh2lm --dram-size 0x130000000
```

### 3. 本地校验 UniXNU 适配记录

```sh
python3 ../UniXNU/scripts/porting-record.py check --device .
```

> **安全硬规则：** 所有真机测试务必仅使用非破坏性的 `fastboot boot`，**严禁随意 `fastboot flash` 覆盖原厂 boot/modem/system 分区**。

---

## 参考仓库致谢

本项目的每一步推进都离不开开源社区与前辈研究者的探索与分享，谨向以下上游与参考仓库致以诚挚感谢：

- **Apple Open Source** — [`apple-oss-distributions`](https://github.com/apple-oss-distributions)（`xnu-8796.141.3`、`libpthread-514.100.2`、`hfs-627.100.6`、`IOHIDFamily-1915.140.3`、`IOStorageFamily`、`libplatform`、`libdispatch`）
- **UniXNU 生态** — [`UniXNU/UniXNU`](https://github.com/UniXNU/UniXNU)（`DarwinBoot`、Format 2 适配记录与同步体系、`UniXNU-sheng`、`UniXNU-guacamole`、`UniXNU-cepheus`，以及 [`IssacL04/UniXNU-Pagani_SM8750`](https://github.com/IssacL04/UniXNU-Pagani_SM8750) 的高通时钟/RPMh 驱动架构参考）
- **SM8150 / Sweet XNU 移植先驱** — [`dipa-studio/ios-sweet`](https://github.com/dipa-studio/ios-sweet)、[`wochgn/ios-guacamole`](https://github.com/wochgn/ios-guacamole) 与 [`ekamalbekuulu-ai/ios-guacamole`](https://github.com/ekamalbekuulu-ai/ios-guacamole)
- **构建链与 UEFI 固件底座** — [`blacktop/darwin-xnu-build`](https://github.com/blacktop/darwin-xnu-build)、[`Project-Aloha/mu_aloha_platforms`](https://github.com/Project-Aloha/mu_aloha_platforms) 与 [`Project-Silicium/Mu-Silicium`](https://github.com/Project-Silicium/Mu-Silicium)
- **GPU 与密码学底座** — [`oosexgang/hakios-metal`](https://github.com/oosexgang/hakios-metal)、**Mesa（`freedreno` / `ir3` / NIR）**（Rob Clark 与 Mesa 贡献者）及 **BearSSL**（Thomas Pornin）
- **社区 iOS/XNU 与高通异核/基带参考** — [`yfl520/hackios-raphael`](https://github.com/yfl520/hackios-raphael)、[`printlndarling/hakios-thyme`](https://github.com/printlndarling/hakios-thyme)、[`xiongnemo/hakios-alioth`](https://github.com/xiongnemo/hakios-alioth)、[`akshaynexus/OneiOS`](https://github.com/akshaynexus/OneiOS) 与 [`Sr-0w/hotdog-linux-bringup`](https://github.com/Sr-0w/hotdog-linux-bringup)
- **硬件寄存器与设备树资料** — [`LineageOS/android_kernel_lge_sm8150`](https://github.com/LineageOS/android_kernel_lge_sm8150) 及高通/LG 公开硬件资料

---

## 许可证（License）

- 本仓库原创脚本、设备配置、DTS、文档及原创 SM8150/MH2LM 驱动代码采用 **BSD-2-Clause-Patent** 许可（见 [`LICENSE`](LICENSE)），与 UniXNU 规范保持一致。
- 面向 Apple 开源组件（XNU / `libpthread` / `hfs` / `IOHIDFamily`）的修改补丁遵循上游 **APSL 2.0**；`hakios-metal` 补丁、BearSSL 镜像与 Mesa 寄存器定义遵循 **MIT**。完整边界见 [`THIRD-PARTY-LICENSES.md`](THIRD-PARTY-LICENSES.md)。

---

## 免责声明与合规叠甲

1. **绝不分发任何专有固件或系统镜像：** 本仓库仅包含面向开源项目的源码补丁、构建/暂存脚本与硬件适配记录，**不包含也不分发**任何 iOS 系统、Apple IPSW、kernelcache、DeviceTree、TrustCache 或高通/LG 原厂专有二进制文件。使用本项目所需的任何固件均须由用户从自己合法拥有的设备或官方渠道自行获取。
2. **仅供学术研究与个人实验（AS-IS）：** 本项目仅面向操作系统内核研究、驱动架构学习以及个人合法拥有设备的实验性移植研究，按“现状（AS-IS）”提供，**不附带任何明示或暗示的担保**。任何刷写或底层硬件调试操作均可能存在数据丢失、基带异常或设备变砖风险，操作后果由操作者自行承担（强烈建议仅使用 `fastboot boot` 并提前完整备份）。
3. **非安全日用环境警告：** 本项目中的 AMFI、TrustCache 与 `SweetKeyStore` 适配仅为实验启动配置，**不提供原版 iOS 的安全启动（Secure Boot）、硬件钥匙串保护或完整沙盒/数据保护机制**。请勿在运行本实验系统的设备上登录重要账号、存放敏感个人数据或将其作为主力通信设备依赖。
4. **商标归属声明：** Apple、iOS、iPhone、XNU、Metal 为 Apple Inc. 注册商标；Qualcomm、Snapdragon、Kryo、Adreno 为 Qualcomm Incorporated 注册商标；LG、G8X ThinQ 为 LG Electronics Inc. 注册商标。本项目为独立开源社区研究项目，与上述任何公司均无官方关联、赞助或背书关系。
