# 创维 SK-D840N · iStoreOS

适用于创维 SK-D840N（ZX279133、512 MiB 内存、256 MiB 闪存）。当前公开版是 iStoreOS 24.10.8，内核为 `7.3.4-d840n-public1`。

[从 Release 安装](#从-release-安装) · [从头构建](#从头构建)

## 从 Release 安装

本节讲的是把 iStoreOS 安装到**仍使用原厂分区布局**的 SK-D840N。电脑无需编译固件。准备路由器原配电源、一根网线、支持 **3.3 V 信号电平**的 USB 转 TTL 串口模块和连接线。固件通过网线传输，串口用来查看启动信息和输入命令。

| 安装顺序 | 要做什么 |
|---|---|
| 1. 准备文件 | 在电脑仍能上网时，先按[文件清单](docs/nand-install.md#1-在电脑上准备文件)下载 RC2 附件和备份工具，对照[校验清单][sums]核对文件。[Release 下载页][release] |
| 2. 备份原厂系统 | 按下文接串口、开启 TFTP，加载[只读维护固件][maint]，然后[在电脑上备份这台机器](docs/nand-install.md#2-启动只读维护系统备份自己的机器)。 |
| 3. 永久安装 | 用刚才的备份[生成本机安装器并写入 NAND](docs/nand-install.md#3-在电脑上生成这台机器的安装器)。每台机器保留自己的备份和安装器。 |

**RC2 已验证串口启动、直连 LAN 和 FAT32 U 盘读取。安装器已离线校验，公开版尚无真机写入 NAND 的验证记录。** 原厂网页和 LuCI 升级窗口不适用这组附件。[实测记录](docs/verification.md)

### 拆机和串口接线

拔掉路由器电源及外接线。检查外壳固定处，卸下可见螺丝，用塑料撬片沿接缝逐段松开卡扣；遇到阻力先检查是否还有固定点。打开后按照片摆放主板，**黄色网口朝上，右下角已插彩色线的排针就是串口**。

![SK-D840N 主板实拍，黄色网口在上方，串口排针在右下角彩色线连接处](docs/images/sk-d840n-uart.jpg)

照片提供者确认，这组排针从上往下的丝印是 **GND → VCC → RX → TX**，串口信号电平为 **3.3 V**。图中这台机器接了四根线，包含 VCC。使用与 3.3 V 电平匹配的 USB 转 TTL 串口模块，接线时认主板和模块上的丝印。插拔或调整接线前，先断开路由器电源和模块的 USB。

接好后，把模块插到电脑。Windows「设备管理器 → 端口（COM 和 LPT）」可看到串口号。在 PuTTY 中选 **Serial**，填自己的 `COMx`，速度设为 **115200**；在 **Connection → Serial** 中选 **8 数据位、1 停止位、无校验、无流控**。[PuTTY 官方下载](https://www.chiark.greenend.org.uk/~sgtatham/putty/latest.html)

原生 Ubuntu 可用 `sudo apt-get install picocom` 安装串口终端，运行 `sudo picocom -b 115200 /dev/ttyUSB0` 打开串口。设备名以本机为准，可用 `ls -l /dev/serial/by-id/` 查看。[picocom 手册](https://manpages.debian.org/bookworm/picocom/picocom.1.en.html)

打开串口终端后，再给路由器接回原配电源。看到 U-Boot 倒计时时按提示打断，出现 `=>` 即可输入命令。

### 在电脑上开启 TFTP 服务器

趁电脑还能上网，先下载下文的 Windows 工具或安装 Ubuntu 软件包。用网线把电脑直连路由器 LAN 口（实测为 `lan3`）。在 **U-Boot 串口**输入 `printenv ipaddr serverip bootcmd`。`ipaddr` 是路由器此时的地址，`serverip` 是它要访问的电脑地址。实测分别为 `192.168.1.1` 和 `192.168.1.101`；如果你的输出不同，下文使用你自己的值。

**Windows（包括用 WSL2 运行备份脚本的电脑）**

1. 在 Windows 按 `Win+R`，输入 `ncpa.cpl`。右键直连路由器的「以太网」→「属性」→「Internet 协议版本 4」。先记下原设置，再把 IP 临时设为 `serverip`（本例 `192.168.1.101`），本例子网掩码为 `255.255.255.0`，网关和 DNS 留空。
2. 下载 Tftpd64 **Standard Edition**，在 Windows 安装或解压后打开。建一个专用目录，如 `C:\D840N-TFTP`，把 `d840n-maintenance-ro.itb` 放进去。[Tftpd64 官方下载](https://pjo2.github.io/tftpd64/)
3. 在 Tftpd64 的 **Current Directory → Browse** 选择该目录。该目录只放要传输的固件，本机备份另存。在 **Server Address**（部分版本显示 **Server interfaces**）选择直连网卡的 IPv4 地址。在 **Settings** 启用 **TFTP Server**，关闭该程序的 **DHCP Server**；在 TFTP 设置里选 **Read Only**；若有 **Bind TFTP to this address**，勾选后指定有线地址。保存，若提示重启程序则重新打开，并复查目录和网卡。保持程序运行，它会等待路由器取文件。
4. 若 Windows 防火墙提示，请允许 Tftpd64 在此次直连网络上通信。传输时可以在 Tftpd64 窗口看到文件名和进度。

<details>
<summary>原生 Ubuntu 上安装并开启 tftpd-hpa</summary>

先在系统网络设置里把**直连有线网卡**临时设为上面读到的 `serverip`（本例 `192.168.1.101/24`）。在装有固件文件的目录打开终端，执行以下命令。

```sh
sudo apt-get update
sudo apt-get install -y tftpd-hpa
sudo install -d -m 0755 /srv/tftp
sudo install -m 0644 d840n-maintenance-ro.itb /srv/tftp/
sudoedit /etc/default/tftpd-hpa
```

核对配置如下。`TFTP_ADDRESS` 换成你的直连网卡地址，末尾保留 `:69`。

```text
TFTP_USERNAME="tftp"
TFTP_DIRECTORY="/srv/tftp"
TFTP_ADDRESS="192.168.1.101:69"
TFTP_OPTIONS="--secure"
```

保存后运行以下命令。

```sh
sudo systemctl restart tftpd-hpa
systemctl is-active tftpd-hpa
ss -lun 'sport = :69'
```

应看到 `active`，并看到服务监听在指定的有线地址。若已启用主机防火墙，允许此直连链路上的 TFTP 流量。两次传输都结束后，可用 `sudo systemctl stop tftpd-hpa` 停止服务。[tftpd-hpa 手册](https://manpages.debian.org/bookworm/tftpd-hpa/in.tftpd.8.en.html)

</details>

### 从 TFTP 加载安装所需的镜像

**第一次加载只读维护固件，用来备份。** 在路由器的 `=>` 提示符下逐行输入。以下参数仅用于本次启动，已在原厂 U-Boot `2021.01-svn358179` 上验证。

```text
setenv autostart no
setenv verify yes
setenv initrd_high 0x91000000
setenv fdt_high 0x91000000
tftpboot 0x89000000 d840n-maintenance-ro.itb
```

等串口显示 `Bytes transferred`，核对它与电脑上该文件的字节数一致。RC2 发布的维护固件是 **48,078,528 字节**。遇到超时，先核对 `serverip`、有线网卡和防火墙；提示找不到文件，就检查 TFTP 目录、文件名和大小写。只有传输成功且大小相符时，才执行：

```text
bootm 0x89000000#conf@133
```

启动后将电脑有线网卡切回自动获取 IP。路由器现在的管理地址是 `192.168.9.1`，登录用户为 `root`，本次密码显示在串口。接下来[备份原厂分区，生成本机安装器](docs/nand-install.md#2-启动只读维护系统备份自己的机器)。

**第二次加载本机安装器，才进入写入流程。** 生成 `d840n-install-ram.itb` 后，把它复制到同一 TFTP 目录。重新进入 U-Boot，把电脑网卡切回 `serverip` 并重新确认 TFTP 服务在该地址监听。重复上面四行 `setenv`，传输命令改为：

```text
tftpboot 0x89000000 d840n-install-ram.itb
```

这次要核对**自己生成的安装器**的字节数，再执行同一条 `bootm`。进入安装系统后将电脑网卡切回自动获取 IP，按[分步写入与读回校验](docs/nand-install.md#4-从内存启动安装器分步写入)完成安装。最后一次传输结束后即可关闭 TFTP。安装完成后恢复电脑原来的网卡设置。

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

校验通过后，使用这一批产物，按[永久安装指南](docs/nand-install.md)完成备份和安装。本地生成的时间戳可能不同，核对文件大小和摘要时请用本次构建的文件及清单。

板级适配固定在 woodnaonly 的 `b1346331` 提交，内核为 Linux 7.3.4。本指南使用 `build/rebuild-storage.sh`；仓库中的 `build/rebuild.sh` 是较早的 RAM 构建入口。[板级源码](https://github.com/woodnaonly/zx279133-ponwrt-build/tree/b13463311c883b873fd3545ee6d270f066ceb585) · [MTD 拼接补丁](https://api.github.com/repos/fxfall/ZWRT/git/blobs/d6c3c70ce9ea84b4151b9cff92187407705aaacc) · [iStoreOS 源码](https://github.com/istoreos/istoreos) · [ARM64 发行镜像](https://fw.koolcenter.com/iStoreOS/armsr/) · [Nikki](https://github.com/nikkinikki-org/OpenWrt-nikki/releases/tag/v1.26.2) · [Mihomo](https://github.com/MetaCubeX/mihomo)

[release]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/tag/v0.1.0-rc.2
[sums]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/SHA256SUMS
[maint]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/d840n-maintenance-ro.itb
[usb]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/d840n-vfat.tar.gz
[usb-old]: https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/d840n-vfat-7.3.4-d840n-tproxy.tar.gz
