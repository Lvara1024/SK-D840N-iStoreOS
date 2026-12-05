# 实测范围与发布前检查

## 两套构建的验证范围

| 功能 | 原存储内核 `7.3.4-d840n-tproxy` | 源码预发行版 `7.3.4-d840n-public1` |
|---|---|---|
| 启动 | 一台 SK-D840N 用原厂 `zxboot` 进入 NAND 系统，PID 1 为 procd，SquashFS 挂在 `/rom`，UBIFS 挂在 `/overlay`。 | 在 512 MiB、双核 Cortex-A53 的 QEMU virt 中，从生成的演练 FIT 提取相同内核和 ramdisk，启动至 procd，验证只读 SquashFS 和 tmpfs overlay。 |
| 有线网络、代理 | 机主确认电口 LAN/WAN、Mihomo 可用，并报告四次重启后网口正常。是否四次均为冷启动没有记录。 | 更新了设备树的地址处理。每个物理口、重启后 MAC、实际协商速率及转发能力须在本机检查。 |
| USB | 面板 USB 3.0 口接 SanDisk Cruzer Blade，临时加载 FAT、VFAT 和 NLS 模块后可用。 | 离线构建、模块依赖和 vermagic 已检查。面板 USB 2.0、USB 3.x 实际速率、重启自动加载和自动挂载待验证。 |
| 光口 | 可见 OMCI 设备，未验证运营商光线路接入。 | 未验证光口、硬件 NAT 或 2.5G 满速。 |
| NAND 安装与恢复 | 单机完成原测试版安装；可进入只读救援。 | 已离线生成并校验本机专属安装器。尚无此版的真机 NAND 写入或整机回原厂实测。 |

早期资料中的“一次首次 NAND 启动缺少 br-lan”没有完整日志。另一次测试镜像记录了以太网驱动 `error -12`。两次故障的关联尚不确定。

## 原实测件指纹

以下指纹用于比对历史文件。已重新读取 WSL 产物，拆开 FIT，按卷表与 LEB 顺序重组 UBI，并与归档中的 SquashFS 比较。设备专属的槽位候选也与本地构建报告吻合，只保存在机主侧。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `d840n-split.itb` | 47,627,028 | `fe70bee410e71aee2a709853e5c949c05ed95a5b1af5cb7a32175471f37a6259` |
| `d840n-maintenance-ro-v2.itb` | 47,627,608 | `ea9b3eaaeedc4248c9b153de2420b205fe9866d373f91dbdaf03b797c2ef2c32` |
| `d840n-storage-ro.itb` | 47,971,320 | `1c412372a10878caf80192ecd4044d931194cbca8b22f9c15716836249bf58bb` |
| `d840n-root.squashfs` | 33,255,424 | `93aec0dbda460ffdfa8fbe8a18cd57216a5f67d19884197cec2543c94cca2a45` |
| `d840n-rootfs.ubi` | 34,603,008 | `4f0613a201a22de271ba376317cc4c62ae59c5427289a2042c81b7e229e0cb4a` |
| `d840n-rehearsal.itb` | 40,116,500 | `947c135189ff956521563f292445354a7c20b32c75cb53a24433ca56ca3f4334` |
| `d840n-nand-inner.itb` | 6,856,636 | `c1e8903c6af0d404bcb3879bbbb2c140b924aec949feb9b6354efbcbf08b931c` |
| `d840n-vfat-7.3.4.tar.gz` | 220,056 | `e438a62820fc58e36bf99d10ee4bcf0c2f63379cea2067980d0635ad309bd645` |

历史 VFAT 归档的加载器缺少 OpenWrt `insmod` 需要的按版本搜索目录。本版加载器在解包目录创建临时搜索路径，同时检查本版内核后缀。第三方在线 opkg kmod 不作为此内核的模块来源。

## 镜像与设备身份

拆开的历史只读维护、存储、演练、inner 和安装 FIT 覆盖了三种不同的 initramfs。维护与存储镜像的完整 RAM 用户空间共有 1,373 个普通文件，与历史 SquashFS 的普通文件逐个比对一致。演练 ramdisk 内嵌的是同一份 SquashFS，inner 仅用早期 init 挂载 NAND。发布前核查了以下项目：

| 项目 | 历史镜像检查结果 | 公开构建的处理 |
|---|---|---|
| SSH | `/etc/dropbear/dropbear_failsafe_host_key` 为可解析的 Dropbear RSA 主机私钥，救援启动钩子会复制并使用它。 | 移除该文件和使用它的快速启动钩子，保留启动时生成临时救援密钥的机制。打包前锁定 root 的初始 shadow 字段，由原首启脚本从 urandom 生成串口密码。 |
| MAC 和设备身份 | DTB 中两处 `local-mac-address` 与上游 DTS 中的同一样机地址一致。检查的 DT 属性和用户配置中未发现已填 SN/LOID 或用户 SSH 授权密钥。 | 从各用途 DTB 删除固定地址和序列号属性，解包复查。原厂 dumps、身份与校准分区、已用 overlay、原厂包装头及安装目录均留在机主本机。 |
| 私人代理 | Nikki 关闭，订阅栏是 `example.com` 示例，未检出私人节点或订阅、控制器 secret。原只读用户空间和空数据卷未包含机主运行后的代理设置。 | 清空订阅和选中配置，控制器绑定回环地址。检查 Dropbear 的 LAN 接口、uHTTPd 的 LAN 地址和防火墙 WAN 入站策略。 |
| 存储与模块 | UBI 是静态 `rootfs` 加动态 autoresize 的 `rootfs_data`；原始镜像只初始化了静态数据块。 | 校验 EC、VID、卷表及其 CRC，重组 SquashFS；比较 cpio 和 SquashFS 文件内容与模式，验证模块清单、SHA-256 和 vermagic。 |

复核环境为 WSL2 Ubuntu 26.04.1 x86-64、Python 3.14.4、AArch64 GCC 15.2.0、mkimage 2025.10、squashfs-tools 4.7.5 和 mtd-utils 2.3.0。完整编译及验证可按 README 在空的 Linux 构建目录执行。安装包生成只读取本机备份，按本次构建清单与 FIT/UBI 结构进行校验。设备端 `check` 另外比较本机身份分区、两个槽的状态和写保护，保留各写入阶段的读回检查。历史镜像摘要不能用作新版的安装摘要。

## 第三方材料

上游作者记录，103,456 字节的以太网 PPU 微码来自该型号原厂闪存的 `/etc/mcode/mcode_133.bin`。实测内核和重建内核均包含与上游 `mcode_intel.bin` 逐字节相同的微码，SHA-256 为 `251acd2858aa1486dac66386842285a3e4aef55a5335891da5d595b937084db0`。固定提交中未找到明确覆盖这份二进制的再分发许可，因此本次 Release 只附构建源码和说明，由机主在本地取得依赖并生成固件。[上游微码来源与测量](https://github.com/woodnaonly/zx279133-ponwrt-build/blob/b13463311c883b873fd3545ee6d270f066ceb585/docs/75-the-board-s-own-microcode-and-the-dsa-dispatch-20261024.md)

Linux 内核、板级补丁、iStoreOS/OpenWrt 用户空间、Nikki 和 Mihomo 各自保留上游许可。软件包版本与下载摘要位于构建脚本，选入的基础包记录在构建目录的 `base-packages.txt` 中。固定提交携带的 SoC 补丁来自 cnjn/ImmortalWrt 的 `31e2ac4ded9c8896c7aefd3dcb9a46ef77440fbd`。[内核源码](https://www.kernel.org/) · [SoC 源码](https://github.com/cnjn/ImmortalWrt/tree/31e2ac4ded9c8896c7aefd3dcb9a46ef77440fbd) · [Nikki 许可](https://github.com/nikkinikki-org/OpenWrt-nikki/blob/v1.26.2/LICENSE) · [Mihomo 源码](https://github.com/MetaCubeX/mihomo)
