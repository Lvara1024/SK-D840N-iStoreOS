# 创维 SK-D840N · iStoreOS

在 SK-D840N 上构建 iStoreOS 24.10.8 用户空间和 ZX279133 板级内核，可先用串口和 TFTP 从 RAM 启动，再用本机备份生成 NAND 安装包。适用的硬件为双核 Cortex-A53、512 MiB RAM、256 MiB SPI NAND 的 SK-D840N。本项目是社区适配。

**首次使用请从只读维护镜像开始。** 原实测版已在一台机器上完成 NAND 启动、电口 LAN/WAN、Mihomo 和 USB 存储测试。公开内核更换了 SSH 初始配置、设备树 MAC 处理和内核版本标识，已在一台 SK-D840N 上完成 RAM 启动、直连 LAN 的 DHCP/SSH 和 FAT32 U 盘只读挂载。本版 NAND 安装器已离线生成并校验，尚无该版真机写入记录。其他机主请先完成下文的 RAM 演练、电口检查和本机备份。[验证范围与镜像审查](docs/verification.md) · [本次 Release](RELEASE.md)

## 直接下载固件

[v0.1.0-rc.2 下载页](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/tag/v0.1.0-rc.2)提供完整 FIT、根文件系统、两种内核的 FAT32 模块和 `SHA256SUMS`。在 PC 的下载目录执行 `sha256sum -c --ignore-missing SHA256SUMS` 核对所选附件。用串口和 TFTP 试机只需 `d840n-rehearsal.itb`，从第 2 节开始，把 TFTP 文件名和核对大小的文件名均换成它。原厂备份使用 `d840n-maintenance-ro.itb`。本机重建才需要第 1 节的编译步骤。

若要用下载的文件制作本机 NAND 安装器，先下载 Release 表中列出的四个输入、两个 IPK 和校验清单。将 `images` 设为这个下载目录的绝对路径，`repo` 设为同版本源码目录，核验后执行以下命令，再按第 3 节生成安装器。

```sh
mkdir -p "$images/tools"
cp "$images/nand-utils_2.2.1-r1_aarch64_cortex-a53.ipk" "$images/ubi-utils_2.2.1-r1_aarch64_cortex-a53.ipk" "$images/tools/"
```

## 1. 在 Linux 或 WSL2 编译

使用 x86-64 Linux、Python 3.12 或更新版本，预留约 12 GiB 可用空间。以下命令在 Ubuntu 的 Linux 文件系统运行；将构建目录放在 Linux 家目录可保留软链接、设备节点和文件模式。首次编译需联网下载固定版本的输入。通过 Release 下载并解压源码的机主可跳过 git clone，直接进入解压目录，从 repo=$PWD 继续。

```sh
sudo apt-get update
sudo apt-get install -y git curl ca-certificates python3 python3-requests build-essential \
  gcc-aarch64-linux-gnu libc6-dev-arm64-cross bc bison flex libelf-dev libssl-dev \
  dwarves device-tree-compiler u-boot-tools mtd-utils squashfs-tools \
  cpio rsync fakeroot kmod patch xz-utils zstd pkg-config openssh-client
git clone --branch v0.1.0-rc.2 https://github.com/Lvara1024/SK-D840N-iStoreOS.git
cd SK-D840N-iStoreOS
repo=$PWD
build_dir="$HOME/d840n-public-rc2"
fakeroot -- bash build/rebuild-storage.sh "$build_dir"
images="$build_dir/delivery"
(cd "$images" && sha256sum -c SHA256SUMS)
fakeroot -- python3 build/verify-images.py "$images"
```

构建目录须为空。内存较少时可用 `JOBS=4 fakeroot -- bash build/rebuild-storage.sh "$build_dir"` 限制编译并行度。程序校验上游镜像、包、板级提交和 MTD concat 补丁，从同一内核树编译 FAT/VFAT 与字符集模块，并预取安装器需要的两个工具包。本机构建结束会生成 `delivery/SHA256SUMS`。FIT 的时间戳、UBI 的 image sequence 和文件系统时间可能随构建变化；下载与传输请使用自己这次构建的清单。

| 本地产物 | 用途 |
|---|---|
| `d840n-maintenance-ro.itb` | RAM 维护系统，按原厂顺序暴露 14 个只读 MTD，用于备份。 |
| `d840n-storage-ro.itb` | RAM 救援系统，展示只读 196 MiB 拼接区 `ubi-probe-ro`。 |
| `d840n-rehearsal.itb` | RAM 演练，内含 SquashFS，写入临时 tmpfs overlay。 |
| `d840n-root.squashfs`、`d840n-rootfs.ubi` | 同一根文件系统及其双卷 UBI 容器。 |
| `d840n-nand-inner.itb` | 从已装好的 NAND 挂根。可通过 TFTP 启动以单独排查引导层。 |
| `d840n-vfat.tar.gz` | 与此次内核配套的离线模块，含加载器和包内校验清单。 |
| `tools/*.ipk` | PC 端制作安装包时用，按固定 SHA-256 再校验。 |

## 2. 只读启动与本机备份

串口使用 **115200、8N1**。PC 运行二进制模式 TFTP 服务，在直连网卡上设置与 U-Boot 同网段的静态地址，把维护 FIT 置于 TFTP 根目录。在串口中断自动启动，先用 `printenv ipaddr serverip bootcmd` 核对板端和 PC 地址。以下 `setenv` 对本次引导有效。构建机先用 `wc -c "$images/d840n-maintenance-ro.itb"` 记下大小。

```text
setenv autostart no
setenv verify yes
setenv initrd_high 0x91000000
setenv fdt_high 0x91000000
tftpboot 0x89000000 d840n-maintenance-ro.itb
```

确认 TFTP 成功且传输字节数与本地一致，再执行 `bootm 0x89000000#conf@133`。本版上述 FIT 均用 `conf@133`，旧版文件可在 PC 用 `dumpimage -l 文件.itb` 看默认配置。上述地址组合来自原厂 U-Boot `2021.01-svn358179` 的单机记录。若 U-Boot 环境、可用 RAM 或板型不同，请先查明差异。

进入系统后，在串口核对 `cat /proc/mtd`，应看见从 `boot` 到 `awifi` 的 14 个分区。管理 LAN 为 `192.168.9.1/24`，固件设计为 lan1 接 DHCP WAN、lan2–4 组成 LAN；实际端口以本机直连测试为准。首启在串口显示随机 root 密码。先在隔离 LAN 验证管理登录、电口收发及 MAC，再接 WAN。此构建移除了上游样机的固定 MAC，应记录本机各口实际地址并检查重启后的稳定性。

在 PC 上执行下列命令。若需要切换到直连网络，第一条可提前联网执行。首次 SSH 连接时可在路由器串口用 `dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key` 查看主机指纹（按实际密钥类型调整）。

```sh
python3 "$repo/build/d840n_backup_padbad.py" --prepare-only
python3 "$repo/build/d840n_backup_padbad.py" 192.168.9.1 --output "$HOME/d840n-backups"
# 将此变量设为上一步实际输出的完整目录
backup="$HOME/d840n-backups/D840N-OEM-实际目录名"
python3 "$repo/build/d840n_check_slots.py" "$backup"
```

备份工具按坏块填充读取，记录 ECC 计数、偏移、长度和 SHA-256。应看到 `BACKUP OK: 14 partitions, 268435456 bytes`。保存两份离线副本，包括自己的 `manifest.json`。缺文件、哈希不符、ECC 增加或槽位布局不同，都应在此处停止。

## 3. RAM 演练与 NAND 安装

先把 TFTP 文件换成 `d840n-rehearsal.itb`，重复第 2 节的 RAM 启动和字节数核对。检查 `cat /proc/1/comm`、`cat /proc/mounts`、`ip link` 与实际收发。预期 PID 1 为 `procd`，`/rom` 为只读 SquashFS，`/overlay` 为 tmpfs。演练结束后重启即丢弃 RAM 改动。本次实机在卸载 U 盘并执行 `reboot` 后停在 `Restarting system`。串口持续没有新输出时，可断电 5 秒再上电，让原厂 U-Boot 自动引导。原先已从 NAND 运行 iStoreOS 的机器，可按本节下方的只读命令核对挂载。

**只有决定安装并确认备份可读时，才执行写入阶段。** 目标包括原厂 `kernel1`（偏移 `0x02200000`、32 MiB）及拼接区（`kernel0` 从 `0x00200000` 起 32 MiB，加上 `0x05c00000` 起 164 MiB）。擦除块 128 KiB，页大小 2048 字节。此操作会覆盖两个原厂启动槽及 NAND 尾部。公开版的 NAND 安装步骤尚待真机写入验证。请保留 UART、TFTP 和只读救援镜像，先确认自己的恢复条件。

在 PC **离线**生成该设备的安装器。程序逐个校验 14 份备份，验证原厂 kernel1 的 FIT、480 字节包装头和 CRC，然后用该机的头包装新 inner FIT。输出目录须为新目录。

```sh
private="$HOME/d840n-install-rc1"
python3 "$repo/build/d840n_prepare_install.py" --images "$images" --backup "$backup" --out "$private"
fakeroot -- python3 "$repo/build/verify-images.py" "$images" --installer "$private/d840n-install-ram.itb"
(cd "$private/d840n-flash" && sha256sum -c SHA256SUMS)
```

用 TFTP 启动刚生成的 `d840n-install-ram.itb`，核对字节数并选 `conf@133`。从 PC 把 **这一次生成的** 安装目录复制到安装器 RAM 系统。

```sh
scp -O -r "$private/d840n-flash" root@192.168.9.1:/tmp/
```

在路由器串口进入 `/tmp/d840n-flash`。逐行单独执行；每一步只在对应成功标志出现后继续。所有阶段都会检查当前安装 DT、分区几何、写保护、备份关联及载荷摘要。

| 顺序 | 串口命令 | 继续条件 |
|---|---|---|
| 1 | `sh install.sh check` | `CHECK OK (no flash writes)`，本机身份分区与备份匹配。 |
| 2 | `sh install.sh kernel` | `KERNEL1 VERIFIED`，已写 kernel1 并逐页读回校验。 |
| 3 | `sh install.sh ubi` | `NAND VERIFIED: kernel1 + rootfs hash + writable UBIFS`，已写 UBI、读回 SquashFS 并挂载验证数据卷。 |

某步失败时保留串口日志，停止后续步骤。成功后重启，用原厂 `bootcmd=zxboot` 启动。核验 `uname -r`、`cat /proc/1/comm` 和 `cat /proc/mounts`；预期为 `7.3.4-d840n-public1`、`procd`、来自 `/dev/ubiblock0_0` 的 `/rom` 以及来自 `ubi0:rootfs_data` 的可写 `/overlay`。用 `passwd` 设置自己的管理密码。

### 已在 NAND 运行 iStoreOS 的机器

SSH 可以用来查看当前挂载或操作已从 RAM 启动的安装器。先在现有系统执行以下只读命令：

```sh
uname -r
awk '$2=="/rom" || $2=="/overlay"' /proc/mounts
cat /proc/mtd
cat /sys/class/ubi/ubi0/mtd_num
```

若看到 `/dev/ubiblock0_0`、`ubi0:rootfs_data` 和 `istore-system`，说明正在使用 NAND。此时请保留活动 UBI 挂载。RC1 提供的安装器只处理匹配备份的原厂槽位；已安装的 iStoreOS 没有经验证的 SSH 原地升级流程，清空 overlay 还会丢失现有设置。要测试新版，可用第 2 节的 UART/TFTP 步骤启动 `d840n-rehearsal.itb`，随后通过 SSH 测电口和 USB。重启会暂时断网，复位后仍可从原 NAND 启动。

### 救援

- 引导失败时先用 `d840n-storage-ro.itb` 进入只读救援。可检查 UART 日志、MTD 几何及坏块计数。
- 若 UBI 阶段已完整通过而自动引导失败，用 `d840n-nand-inner.itb` 通过 TFTP 测试 NAND 挂根。它会挂载可写数据卷。
- 完整回原厂依赖本机隔离保存的备份和适配该机的恢复流程，目前没有从零还原整机的实测记录。勿将其他设备的备份、安装目录或候选槽位文件用于本机。请勿用 LuCI sysupgrade 写入上述 FIT 或 UBI。

## 4. Mihomo 与 USB

Nikki 1.26.2 默认关闭，订阅列表和当前配置为空，控制器绑定 `127.0.0.1:9090`。首次自行在 LAN 的 LuCI「服务 → Nikki」导入配置并启用。新构建沿用了管理 LAN 绑定和 WAN 入站拒绝设置。

先运行 `uname -r` 选择 USB 模块。公开固件 `7.3.4-d840n-public1` 用 `d840n-vfat.tar.gz`，原测试固件 `7.3.4-d840n-tproxy` 用 `d840n-vfat-7.3.4-d840n-tproxy.tar.gz`。将匹配的文件拷到路由器 `/tmp`。下面以公开版为例，原测试版把文件名换成对应的下载名。

```sh
cd /tmp
tar -xzf d840n-vfat.tar.gz
cd d840n-vfat
sh load.sh
grep -w vfat /proc/filesystems
```

加载器检查内核版本和包内 SHA-256。用 `block info`（若已安装）和 `/proc/partitions` 核对 FAT32 所在的块设备。有分区的 U 盘常见为 `/dev/sda1`，此次 SanDisk Cruzer Blade 的 FAT32 直接建在整盘 `/dev/sda` 上。把下面的设备名换成本机确认的值。读取成功后先卸载，再拔盘。

```sh
usbdev=/dev/sda1
mkdir -p /mnt/usb
mount -t vfat -o ro,nosuid,nodev,noexec "$usbdev" /mnt/usb
ls -A /mnt/usb >/dev/null
umount /mnt/usb
```

临时加载在重启后失效。若需持久化，仅在确认当前为 NAND 可写 overlay 且临时加载成功后，将本包的模块及加载次序写入 overlay。

```sh
cd /tmp/d840n-vfat
mkdir -p "/lib/modules/$(uname -r)" /etc/modules.d
cp ./*.ko "/lib/modules/$(uname -r)/"
cut -d' ' -f1 modules.list > /etc/modules.d/60-d840n-vfat
```

重启后复查 `/proc/filesystems` 并手动挂载；自动加载和自动挂载均待真机验证。

## 来源

板级适配固定在 `b13463311c883b873fd3545ee6d270f066ceb585`，Linux 为 7.3.4。内核配置来自原实测存储 FIT，公开构建使用独立版本后缀，避免与旧 kmod 混用。旧的一体式 RAM 构建入口为 `build/rebuild.sh`，本指南中的备份、演练和安装文件由 `build/rebuild-storage.sh` 生成。[板级提交](https://github.com/woodnaonly/zx279133-ponwrt-build/tree/b13463311c883b873fd3545ee6d270f066ceb585) · [MTD concat 补丁对象](https://api.github.com/repos/fxfall/ZWRT/git/blobs/d6c3c70ce9ea84b4151b9cff92187407705aaacc) · [iStoreOS 源码](https://github.com/istoreos/istoreos) · [iStoreOS ARM64 发行镜像](https://fw.koolcenter.com/iStoreOS/armsr/) · [Nikki v1.26.2](https://github.com/nikkinikki-org/OpenWrt-nikki/releases/tag/v1.26.2) · [Mihomo](https://github.com/MetaCubeX/mihomo)
