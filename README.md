# 创维 SK-D840N · iStoreOS

适用于创维 SK-D840N（ZX279133、512 MiB 内存、256 MiB 闪存）。当前公开版是 iStoreOS 24.10.8，内核为 `7.3.4-d840n-public1`。

[从 Release 安装](#从-release-安装) · [从头构建](#从头构建)

## 从 Release 安装

**普通机主直接下载固件即可，无需编译。** 先按用途选文件。`SHA256SUMS` 是下载校验清单，和所选文件放在同一目录。[v0.1.0-rc.2 下载页][release] · [下载校验清单][sums]

| 我想做什么 | 下载什么 | 接下来做什么 |
|---|---|---|
| 先试用，保留当前系统 | [RAM 试用固件][ram] | [从内存启动](#在内存中试用)，重启后回到原系统 |
| 把原厂系统换成 iStoreOS，断电后仍保留 | 先下载[只读维护固件][maint]，用来备份自己的机器 | 按[永久安装指南](docs/nand-install.md)准备文件和写入闪存 |
| 已有 iStoreOS，只想读取 FAT32 U 盘 | [公开内核 USB 模块][usb]或[原测试内核 USB 模块][usb-old] | [按内核版本选包](#给现有系统加-fat32-u-盘支持)，无需刷机 |

这版已在一台 SK-D840N 上验证 RAM 启动、直连 LAN 的 DHCP 和 SSH，以及 FAT32 U 盘只读挂载。永久安装器已离线校验，公开版尚未在真机上验证写入 NAND。**请勿把这些附件上传到 LuCI 或原厂网页的升级窗口。** [实测记录](docs/verification.md)

### 在内存中试用

1. **电脑上校验下载。** 在下载目录，Linux 或 WSL 可运行 `sha256sum -c --ignore-missing SHA256SUMS`，确认所选文件显示 `OK`。Windows PowerShell 可运行 `Get-FileHash .\d840n-rehearsal.itb -Algorithm SHA256`，与清单中同名文件那一行比较。RC2 试用固件的大小是 **40,030,456 字节**。
2. **接线并准备 TFTP。** 用网线把电脑直连路由器的 LAN 口（实测为 `lan3`），连接串口，设为 **115200、8N1**。打开串口终端，上电时按提示打断自动启动。看到 `=>` 后运行 `printenv ipaddr serverip bootcmd`。`ipaddr` 是路由器的引导地址，`serverip` 是它要访问的电脑地址。把电脑有线网卡临时设为 `serverip`，确认两端在同一网段。在这块网卡上启动 TFTP 服务，选择二进制传输，把试用固件放到 TFTP 根目录。
3. **在路由器的 U-Boot 串口输入下列命令。** 这些参数只在本次启动生效。地址已在原厂 U-Boot `2021.01-svn358179` 上验证。

```text
setenv autostart no
setenv verify yes
setenv initrd_high 0x91000000
setenv fdt_high 0x91000000
tftpboot 0x89000000 d840n-rehearsal.itb
```

等 TFTP 报告传输成功，核对字节数与电脑上的文件一致。再在串口执行启动命令。

```text
bootm 0x89000000#conf@133
```

4. **登录并确认正在试用。** 把电脑有线网卡切回自动获取 IP。浏览器访问 `http://192.168.9.1`，用户名为 `root`，本次启动的随机密码显示在串口。也可用 SSH 登录后执行以下只读命令。

```sh
uname -r
awk '$2=="/rom" || $2=="/overlay" {print $1, $2, $3}' /proc/mounts
```

试用时应看到 `7.3.4-d840n-public1`、`/rom` 为 `squashfs`、`/overlay` 为 `tmpfs`。试用期间的设置保存在内存。要退出，先卸载 U 盘再执行 `reboot`。实测有一次串口停在 `Restarting system`；遇到这种情况，断电 5 秒再上电，让 U-Boot 自动启动原系统。

固件预设 `lan1` 为 WAN、`lan2–4` 为 LAN。接入 WAN 前先核对本机端口、管理登录和实际收发。需要代理时，在 LuCI「服务 → Nikki」导入自己的配置再启用。内置 Nikki 1.26.2 和 Mihomo 1.19.32，默认关闭代理，订阅为空。

### 给现有系统加 FAT32 U 盘支持

先在**路由器**运行 `uname -r`。内核为 `7.3.4-d840n-public1` 就下载 [d840n-vfat.tar.gz][usb]，内核为 `7.3.4-d840n-tproxy` 就下载 [d840n-vfat-7.3.4-d840n-tproxy.tar.gz][usb-old]。这两个包只适用于各自的内核。

在**电脑的下载目录**执行。旧内核把下面两处归档文件名换成对应的下载名。

```sh
scp -O d840n-vfat.tar.gz root@192.168.9.1:/tmp/
```

在**路由器**执行。看到 `VFAT ready` 后插入 U 盘。

```sh
cd /tmp
tar -xzf d840n-vfat.tar.gz
cd d840n-vfat
sh load.sh
cat /proc/partitions
```

用 `block info` 核对 FAT32 所在的设备。常见的是 `/dev/sda1`，也有 U 盘直接格式化在整盘 `/dev/sda`。把下方第一行改为自己确认的设备名，再只读挂载。用完先卸载，再拔盘。

```sh
usbdev=/dev/sda1
mkdir -p /mnt/usb
mount -t vfat -o ro,nosuid,nodev,noexec "$usbdev" /mnt/usb
ls /mnt/usb
umount /mnt/usb
```

<details>
<summary>已安装到 NAND，想在重启后保留 USB 模块</summary>

先确认临时加载成功，并且 `/overlay` 是可写的 `ubi0:rootfs_data`。再在路由器上运行以下命令。重启后可用 `grep -w vfat /proc/filesystems` 检查。重启自动加载和 U 盘自动挂载尚待真机验证。

```sh
cd /tmp/d840n-vfat
mkdir -p "/lib/modules/$(uname -r)" /etc/modules.d
cp ./*.ko "/lib/modules/$(uname -r)/"
cut -d' ' -f1 modules.list > /etc/modules.d/60-d840n-vfat
```

</details>

## 从头构建

想修改配置或自行生成固件时再走这条路线。准备 x86-64 Linux 或 WSL2 Ubuntu、Python 3.12 或更新版本，以及约 12 GiB 可用空间。首次构建需要联网。WSL2 用户请在 Linux 家目录中构建，以保留文件权限和设备节点。

**1. 在 Ubuntu 安装构建工具。**

```sh
sudo apt-get update
sudo apt-get install -y git curl ca-certificates python3 python3-requests build-essential \
  gcc-aarch64-linux-gnu libc6-dev-arm64-cross bc bison flex libelf-dev libssl-dev \
  dwarves device-tree-compiler u-boot-tools mtd-utils squashfs-tools \
  cpio rsync fakeroot kmod patch xz-utils zstd pkg-config openssh-client
```

**2. 取出与 Release 对应的源码，在新的空目录中构建。** 如果已经解压了该版本的源码，进入源码目录后从 `repo=$PWD` 那一行开始。

```sh
cd "$HOME"
git clone --branch v0.1.0-rc.2 --depth 1 https://github.com/Lvara1024/SK-D840N-iStoreOS.git
cd SK-D840N-iStoreOS
repo=$PWD
build_dir="$HOME/d840n-public-rc2"
fakeroot -- bash "$repo/build/rebuild-storage.sh" "$build_dir"
```

内存不足时，可以用 `JOBS=4 fakeroot -- bash "$repo/build/rebuild-storage.sh" "$build_dir"` 限制并行任务数。重试时请选一个新的空目录。

**3. 校验产物。** 脚本会生成 `delivery` 目录，里面包含启动镜像、根文件系统、配套 USB 模块、安装工具和本次构建的校验清单。

```sh
images="$build_dir/delivery"
(cd "$images" && sha256sum -c SHA256SUMS)
fakeroot -- python3 "$repo/build/verify-images.py" "$images"
```

校验通过后，可用自己的 `d840n-rehearsal.itb` [从内存启动](#在内存中试用)，或带着同一批产物继续[永久安装](docs/nand-install.md)。本地生成的时间戳可能不同，核对文件大小和摘要时请用本次构建的文件及清单。

板级适配固定在 woodnaonly 的 `b1346331` 提交，内核为 Linux 7.3.4。本指南使用 `build/rebuild-storage.sh`；仓库中的 `build/rebuild.sh` 是较早的 RAM 构建入口。[板级源码](https://github.com/woodnaonly/zx279133-ponwrt-build/tree/b13463311c883b873fd3545ee6d270f066ceb585) · [MTD 拼接补丁](https://api.github.com/repos/fxfall/ZWRT/git/blobs/d6c3c70ce9ea84b4151b9cff92187407705aaacc) · [iStoreOS 源码](https://github.com/istoreos/istoreos) · [ARM64 发行镜像](https://fw.koolcenter.com/iStoreOS/armsr/) · [Nikki](https://github.com/nikkinikki-org/OpenWrt-nikki/releases/tag/v1.26.2) · [Mihomo](https://github.com/MetaCubeX/mihomo)

[release]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/tag/v0.1.0-rc.2
[sums]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/SHA256SUMS
[ram]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/d840n-rehearsal.itb
[maint]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/d840n-maintenance-ro.itb
[usb]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/d840n-vfat.tar.gz
[usb-old]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/d840n-vfat-7.3.4-d840n-tproxy.tar.gz
