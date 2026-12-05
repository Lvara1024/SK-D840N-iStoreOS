# 实测范围与发布前检查

## RC3 保留配置升级 RC4 的真机记录

一台从 NAND 运行 RC3 的 SK-D840N 已升级到公开的 RC4。升级前备份了本机的 `kernel1`、静态根卷和可写配置。RC3 给静态根卷预留了 33,267,712 字节，RC4 的 `d840n-root.squashfs` 为 33,259,520 字节，可以沿用原有卷布局。

从串口和 TFTP 进入 RAM 安装环境，仅更新 `kernel1` 和静态 `rootfs`，两者写完均已读回校验。断电再上电后，原厂 U-Boot 自动启动 `7.3.4-d840n-public3`。`/rom` 挂载自 `/dev/ubiblock0_0`，`/overlay` 挂载自原有的 `ubi0:rootfs_data`。再次从 NAND 读回的两个摘要都匹配，未出现不可纠正的 ECC 错误。装插件前，升级前记录的 19 个配置、登录凭据及 SSH 主机密钥文件逐个比对一致。这次实测覆盖已有 RC3 的机器，原厂布局首次安装仍待真机验证。

这台路由器只直连电脑，测试时临时借用电脑访问 OpenWrt 和 iStore 软件源。四个插件装在同一台路由器上，未使用强制依赖选项。

| 插件 | 安装方式 | 真机验证 |
|---|---|---|
| Samba4 4.18.11-r1 | `opkg update` 后执行 `opkg install luci-app-samba4` | Windows 客户端从路由器的临时只读共享经网线读回 8 KiB 文件，内容逐字节一致。 |
| WireGuard 工具 1.0.20260223-r1 | `opkg install luci-proto-wireguard` | 两个隔离网络环境中的对端均完成握手，双向 ping 通过。 |
| ZeroTier 1.14.1-r3 | `is-opkg install app-meta-zerotier` | 本地实例响应 `zerotier-cli info`，返回状态码 200，另验证了内核 TAP 设备可用。 |
| Tailscale 1.104.1-r1 | `is-opkg install app-meta-tailscale` | `tailscaled` 成功创建 TUN 网卡，客户端可以通过本地套接字查询状态。 |

测试结束后清理了临时共享、网络接口和测试密钥。ZeroTier 和 Tailscale 均未加入外部网络。安装包给防火墙和 `ucitrack` 添加了 ZeroTier 条目，给 LuCI 添加了语言选项。复核时恢复了安装包改写的简体中文显示名称，原有 UCI 配置项、顺序和值均已核对。

## RC4 插件适配

RC4 使用 `7.3.4-d840n-public3` 内核和 iStoreOS 24.10.8 用户空间。构建时从同版基础镜像取出 `libatomic1` 及其 opkg 安装记录。内核配置启用 `CONFIG_TUN=y` 和 `CONFIG_WIREGUARD=y`。构建脚本核对内核版本和这两项配置后，通过 `d840n-kernel-features` 的 `Provides` 字段向 opkg 登记 `kmod-tun` 和 `kmod-wireguard`。通用用户态源使用 OpenWrt 24.10.8 官方地址，保留签名校验。

在 512 MiB、双核 Cortex-A53 的 QEMU 环境中，用 Release 镜像里的内核和 ramdisk 启动 iStoreOS，从 OpenWrt 和 iStore 软件源联网安装，结果如下。

| 插件 | 虚拟机检查 |
|---|---|
| Samba4 | 安装 LuCI 和服务端，启动 Samba 共享，用 `smbclient` 通过 SMB 读取测试文件并比对内容。 |
| WireGuard | 安装 LuCI 协议和 `wg`，创建两端，在独立网络命名空间之间完成握手并通过隧道传递 ICMP 数据包。 |
| ZeroTier | 通过 `is-opkg` 安装，启动独立服务实例，`zerotier-cli info` 得到本地服务响应。 |
| Tailscale | 通过 `is-opkg` 安装，启动 `tailscaled`、创建内核 TUN 接口，通过本地套接字查询客户端状态。 |

另外用一台全新的虚拟机，把可写层限制为 135 MiB，在同一系统中装齐上述四项，确认四个后端包均已安装。此时 `df` 显示可写层共用了约 75 MiB。这个数值包含系统在测试期间写入的数据，真机使用 UBIFS，实际占用会有差异。

ZeroTier 和 Tailscale 的测试未加入外部网络。RC4 还通过了 FAT32 写入、重新挂载和中文文件名读取的回归测试。本轮未测量 SMB 吞吐，也未进行公网组网测试。发布前另对四个通用 FIT、SquashFS、UBI 和本机安装器做了解包核验，检查了设备身份、SSH 密钥及私人代理配置。

## RC3 内建 FAT32

RC3 的四个公开 FIT 和用本机备份生成的安装器包含同一个 `7.3.4-d840n-public2` 内核。从镜像内核提取的配置确认 USB 存储、SCSI 磁盘、FAT、VFAT、CP437、ISO-8859-1 和 UTF-8 都为 `=y`。

在 512 MiB 的 AArch64 QEMU 中，从 RC3 固件提取内核和原始 ramdisk 启动，进入 iStoreOS 的 `procd`。启动后 `/proc/filesystems` 已有 `vfat`。禁用外部模块加载程序后，将一份 64 MiB FAT32 测试盘接到 loop 设备，按默认选项挂载，写入文件并卸载。以 `ro,utf8` 重新挂载，核对了写入内容，也成功读取了原有的 `中文读写.txt`。整个过程没有加载 FAT、VFAT 或 NLS 模块。

发布前逐一检查 FIT 的内核、设备树和 initramfs，核对独立 SquashFS 与 UBI 内的根文件系统，并检查 SSH 密钥、设备身份字段和 Nikki 配置。本机安装器单独离线生成和校验，仅通用镜像和工具随 Release 发布。

## RC3 真机 NAND 启动与 FAT32 U 盘

2026-12-06，一台已安装 `7.3.4-d840n-tproxy` 的 SK-D840N 保留原有 `rootfs_data`，更换了启动槽和静态根文件系统。刷前已在电脑备份当前槽位、根文件系统和可写配置，并用原厂身份分区核对了设备。经串口和 TFTP 启动 RAM 安装环境后，写入本机封装的 RC3 `kernel1` 和 Release 的 `d840n-root.squashfs`，分别从 NAND 和 UBI 读回，SHA-256 均相符。

软件重启停在 `Restarting system`。确认写入和读回完成、UBI 已卸载后，断电再上电，让原厂 `zxboot` 自动引导。通过直连 LAN 用原 SSH 主机密钥登录，确认 `uname -r` 为 `7.3.4-d840n-public2`，PID 1 为 `procd`，`/rom` 是来自 `/dev/ubiblock0_0` 的只读 SquashFS，`/overlay` 是来自 `ubi0:rootfs_data` 的可写 UBIFS。冷启动后再次核对启动槽和根文件系统的摘要，两个分区均未报告无法纠正的 ECC 错误。

启动串口显示 UBIFS 已完成日志恢复。通过 SSH 比对文件摘要，确认网络、防火墙、Dropbear 配置和登录密码文件与刷前备份一致。

面板 USB 口上的 FAT32 U 盘在开机后被识别为整盘 `/dev/sda`。以只读方式挂载后可以列出目录，随后成功卸载。整个过程中未加载外置 FAT、VFAT 或 NLS 模块。FAT32 写入与中文文件名另在 QEMU 中验证。

这次测试覆盖已有 iStoreOS 的单台机器。README 中从原厂布局首次安装、整机恢复和 LuCI 在线升级另需验证。

## RC1、RC2 与原测试内核的验证范围

| 功能 | 原存储内核 `7.3.4-d840n-tproxy` | 公开固件 `7.3.4-d840n-public1` |
|---|---|---|
| 启动 | 一台 SK-D840N 用原厂 `zxboot` 进入 NAND 系统，PID 1 为 procd，SquashFS 挂在 `/rom`，UBIFS 挂在 `/overlay`。 | 在 512 MiB QEMU virt 和一台真实 SK-D840N 上从 RAM 进入 procd。实机的 /rom 来自 /dev/loop0，/overlay 为 tmpfs。 |
| 有线网络、代理 | 使用记录显示，电口 LAN/WAN 和 Mihomo 可用，四次重启后网口正常。记录中没有区分冷启动和软件重启。 | 直连 lan3 报告 1,000 Mbit/s，DHCP 成功，三次 ICMP 均收到应答；使用串口核对的新 SSH 主机密钥登录成功，HTTP 返回 LuCI 登录表单。Nikki 默认关闭；本轮未测试代理转发、WAN 或其他电口。 |
| USB | 面板 USB 3.0 口接 SanDisk Cruzer Blade，临时加载 FAT、VFAT 和 NLS 模块后可用。 | 原包加载 FAT/VFAT 和 NLS 成功。面板 USB 3.0 口连接 SanDisk Cruzer Blade，USB 总线报告 480 Mbit/s；以只读方式挂载 FAT32、读取目录并卸载成功。面板 USB 2.0、SuperSpeed 协商和重启自动加载、自动挂载仍待验证。 |
| 光口 | 可见 OMCI 设备，未验证运营商光线路接入。 | 未验证光口、硬件 NAT 或 2.5G 满速。 |
| NAND 安装与恢复 | 单机完成原测试版安装；可进入只读救援。 | 已离线生成并校验本机专属安装器。尚无此版的真机 NAND 写入或整机回原厂实测。 |

## RC1 真机 RAM 演练记录

2026-12-05，原厂 U-Boot 2021.01-svn358179 经 TFTP 收到 40,030,456 字节。整包 CRC32 为 `877a1bca`，SHA-256 为 `859257deb3b2e775d48ad54182c7ef4c05e4d08a2ef1e41c283337e1c93024a5`。U-Boot 对 kernel、ramdisk、DTB 各自的校验通过，使用 `conf@133` 启动。演练中的 10 个 MTD 均没有可写标志。此摘要用于识别这一次实测，本地重建请使用各自的 SHA256SUMS。

通过 LAN SSH 再次读到内核 `7.3.4-d840n-public1`、PID 1 为 `procd`、只读 SquashFS 和临时 tmpfs。USB 模块取自同一次构建，校验清单通过，实际 FAT32 文件系统位于整盘 `/dev/sda`。本轮只读检查目录，没有读取或发布盘内文件内容。本轮没有执行 NAND 安装阶段。

退出演练前已卸载 U 盘。串口输出 `reboot: Restarting system` 后，观察期间没有出现 U-Boot。断电 5 秒再上电，原厂 U-Boot 自动启动演练前安装的 `7.3.4-d840n-tproxy`。通过直连 LAN 核对原 SSH 主机密钥并登录，确认 PID 1 为 `procd`，`/rom` 来自 `/dev/ubiblock0_0`（SquashFS，只读），`/overlay` 来自 `ubi0:rootfs_data`（UBIFS，可写）。

早期资料中的“一次首次 NAND 启动缺少 br-lan”没有完整日志。另一次测试镜像记录了以太网驱动 `error -12`。两次故障的关联尚不确定。

## RC2 直接下载的附件

RC2 发布 RC1 同一次构建的二进制。四个 FIT、SquashFS、UBI、公开内核的 VFAT 模块和两个工具 IPK 的 SHA-256 均与原始构建清单相同。正式上传前重新解开四个 FIT，检查 DTB 身份字段、SSH 私钥、初始 shadow 和 Nikki 配置，逐项比对 1,926 个根文件系统条目。固件没有机主的分区备份、运行后 overlay 或设备专属安装器。

公开内核的 FAT32 模块归档与 RAM 演练所用文件相同。原测试内核 `7.3.4-d840n-tproxy` 的单独附件采用历史模块，去掉含构建机路径的 ELF 调试信息，使用检查内核后缀和摘要的加载器。五个模块的可加载节和带重定位的反汇编均与原件相同。此旧版附件已做离线检查，本次没有在运行中的旧系统上重新加载。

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

历史 VFAT 归档的加载器缺少 OpenWrt `insmod` 需要的按版本搜索目录。RC2 模块包的加载器在解包目录创建临时搜索路径，同时检查对应的内核后缀。第三方在线 opkg kmod 不作为此内核的模块来源。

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

上游作者记录，103,456 字节的以太网 PPU 微码来自该型号原厂闪存的 `/etc/mcode/mcode_133.bin`。实测内核和重建内核均包含与上游 `mcode_intel.bin` 逐字节相同的微码，SHA-256 为 `251acd2858aa1486dac66386842285a3e4aef55a5335891da5d595b937084db0`。RC1 只发布源码；RC2、RC3 和 RC4 提供的 FIT 均内置上述微码。板级驱动由上游适配，微码取自厂商固件。此次核查未找到明确覆盖该微码的单独再分发许可。[上游微码来源与测量](https://github.com/woodnaonly/zx279133-ponwrt-build/blob/b13463311c883b873fd3545ee6d270f066ceb585/docs/75-the-board-s-own-microcode-and-the-dsa-dispatch-20261024.md)

Linux 内核、板级补丁、iStoreOS/OpenWrt 用户空间、Nikki 和 Mihomo 各自保留上游许可。软件包版本与下载摘要位于构建脚本，选入的基础包记录在构建目录的 `base-packages.txt` 中。固定提交携带的 SoC 补丁来自 cnjn/ImmortalWrt 的 `31e2ac4ded9c8896c7aefd3dcb9a46ef77440fbd`。[内核源码](https://www.kernel.org/) · [SoC 源码](https://github.com/cnjn/ImmortalWrt/tree/31e2ac4ded9c8896c7aefd3dcb9a46ef77440fbd) · [Nikki 许可](https://github.com/nikkinikki-org/OpenWrt-nikki/blob/v1.26.2/LICENSE) · [Mihomo 源码](https://github.com/MetaCubeX/mihomo)
