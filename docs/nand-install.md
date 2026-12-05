# 从原厂系统永久安装到 NAND

本指南适用于仍使用原厂启动槽和原厂分区布局的创维 SK-D840N。安装完成后，iStoreOS 将保存在路由器闪存里。**从原厂布局首次安装 RC4 的流程已离线校验，仍待原厂状态真机验证。** 一台运行 RC3 的 SK-D840N 已成功升级 RC4，从 NAND 冷启动并保留了原配置卷。已经在 NAND 运行 iStoreOS 的机器，请先看[适用范围](#已经装过-istoreos或启动遇到问题)。

## 1. 在电脑上准备文件

先在 Linux 或 WSL2 Ubuntu 联网准备工具。下面的电脑命令请在同一个终端中执行，以便后面的步骤能找到前面设置的目录。

**使用 Release 的机主**从同一下载页取文件，放进一个专用目录。备份和安装用到以下附件。[RC4 下载页](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/tag/v0.1.0-rc.4)

| 用途 | 文件 |
|---|---|
| 备份原厂系统 | `d840n-maintenance-ro.itb` |
| 生成本机安装器 | `d840n-storage-ro.itb`、`d840n-nand-inner.itb`、`d840n-root.squashfs`、`d840n-rootfs.ubi` |
| 安装器内使用的两个工具包 | `nand-utils_2.2.1-r1_aarch64_cortex-a53.ipk`、`ubi-utils_2.2.1-r1_aarch64_cortex-a53.ipk` |

在终端进入刚才的下载目录后执行。每个下载的文件都应显示 `OK`。这里从 GitHub 获取的是备份和打包脚本，电脑无需安装交叉编译器。

```sh
images=$PWD
sudo apt-get update
sudo apt-get install -y ca-certificates curl git python3 openssh-client device-tree-compiler u-boot-tools
curl -fL https://raw.githubusercontent.com/Lvara1024/SK-D840N-iStoreOS/main/reference/v0.1.0-rc.4-downloads.sha256 -o SHA256SUMS
sha256sum -c SHA256SUMS
repo="$HOME/sk-d840n-rc4-tools"
git clone --branch v0.1.0-rc.4 --depth 1 https://github.com/Lvara1024/SK-D840N-iStoreOS.git "$repo"
mkdir -p "$images/tools"
cp "$images/nand-utils_2.2.1-r1_aarch64_cortex-a53.ipk" "$images/ubi-utils_2.2.1-r1_aarch64_cortex-a53.ipk" "$images/tools/"
```

**自行构建的机主**可跳过上面的下载和复制。在构建时使用的终端继续，`repo` 指向源码目录，`images` 指向已校验的 `delivery` 目录。

两条路线都请在电脑仍可联网时运行以下命令。它会提前下载并校验备份工具，之后可把电脑直连路由器。

```sh
python3 "$repo/build/d840n_backup_padbad.py" --prepare-only
```

## 2. 启动只读维护系统，备份自己的机器

先看[拆机和串口接线实拍](../README.md#拆机和串口接线)，再在电脑上[开启 TFTP 服务器](../README.md#在电脑上开启-tftp-服务器)。把 `d840n-maintenance-ro.itb` 放进 TFTP 根目录，按[第一次加载的串口命令](../README.md#从-tftp-加载安装所需的镜像)启动只读维护系统。用 `wc -c "$images/d840n-maintenance-ro.itb"` 查看本地文件字节数，并与串口显示的传输大小核对。

进入维护系统后，在路由器串口执行 `cat /proc/mtd`，应看到从 `boot` 到 `awifi` 的 14 个只读分区。把电脑有线网卡切回自动获取 IP。SSH 登录使用串口显示的本次随机密码；可在串口用 `dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key` 核对主机指纹（按实际密钥类型调整）。切换镜像后，若电脑提示 SSH 主机密钥变更，请先从串口确认新指纹，再更新电脑上该地址的旧记录。

在**电脑**上运行备份。

```sh
python3 "$repo/build/d840n_backup_padbad.py" 192.168.9.1 --output "$HOME/d840n-backups"
```

工具会打印新建的备份目录。把下一行的目录名换成实际值，再校验。

```sh
backup="$HOME/d840n-backups/D840N-OEM-实际目录名"
python3 "$repo/build/d840n_check_slots.py" "$backup"
```

看到 `BACKUP OK: 14 partitions, 268435456 bytes` 后，连同 `manifest.json` 留两份离线副本。工具会核对每份分区文件的长度和 SHA-256，并记录坏块和 ECC 读取情况。如果读出错、校验失败或布局不匹配，请停在这一步。备份含设备身份信息，请保存在自己手中。

## 3. 在电脑上生成这台机器的安装器

脚本用备份中 `kernel1` 的原厂头封装已编译的内核，并把安装器与这台机器的备份关联。即使两台路由器型号相同，也各用各的备份生成。`private` 必须指向新的输出目录。

```sh
private="$HOME/d840n-install-rc4"
python3 "$repo/build/d840n_prepare_install.py" --images "$images" --backup "$backup" --out "$private"
(cd "$private/d840n-flash" && sha256sum -c SHA256SUMS)
```

确认输出 `INSTALLER READY`，安装目录里的所有文件均显示 `OK`。生成的 `d840n-install-ram.itb` 用于从内存启动安装器，`d840n-flash/` 存放接下来要写入的内容。两者配套使用。

## 4. 从内存启动安装器，分步写入

**从这里开始会涉及实际写入。** 此流程会覆盖原厂的两个启动槽及 NAND 尾部。保留本机备份、串口、TFTP 和只读救援镜像；确认备份可读，而且安装期间能持续供电。

1. 把刚生成的 `d840n-install-ram.itb` 放入电脑的 TFTP 根目录。若使用 Windows 上的 Tftpd64 和 WSL2，可在刚才的 WSL2 终端运行 `cp "$private/d840n-install-ram.itb" /mnt/c/D840N-TFTP/`（以自己的目录为准）。原生 Ubuntu 的示例为 `sudo install -m 0644 "$private/d840n-install-ram.itb" /srv/tftp/`。重启时在串口终端按住空格持续发送；若重新上电，先按住再上电，看到 `=>` 后松手。按[第二次加载的串口命令](../README.md#从-tftp-加载安装所需的镜像)传输文件，用 `wc -c "$private/d840n-install-ram.itb"` 核对字节数，再启动安装器。
2. 电脑网卡切回自动获取 IP。在**电脑**上运行 `scp -O -r "$private/d840n-flash" root@192.168.9.1:/tmp/`，输入这一次串口显示的密码。
3. 在**路由器串口**输入 `cd /tmp/d840n-flash`。按表格逐行操作，看到本行成功标志再执行下一行。遇到报错请停下并保存串口日志。

| 顺序 | 路由器串口命令 | 成功标志 |
|---|---|---|
| 先检查文件、机器和分区，全程只读 | `sh install.sh check` | `CHECK OK (no flash writes)` |
| 写入内核启动槽并读回核对 | `sh install.sh kernel` | `KERNEL1 VERIFIED` |
| 写入根文件系统，核对内容并检查数据卷 | `sh install.sh ubi` | `NAND VERIFIED: kernel1 + rootfs hash + writable UBIFS` |

全部通过后重启，让原厂 U-Boot 用 `zxboot` 自动启动。在**路由器**上确认内核和挂载情况。

```sh
uname -r
cat /proc/1/comm
awk '$2=="/rom" || $2=="/overlay" {print $1, $2, $3, $4}' /proc/mounts
```

预期内核为 `7.3.4-d840n-public3`，第一个进程是 `procd`，`/rom` 来自 `/dev/ubiblock0_0`（只读 SquashFS），`/overlay` 来自 `ubi0:rootfs_data`（可写 UBIFS）。用 `passwd` 设置自己的管理密码。

## 已经装过 iStoreOS，或启动遇到问题

- **已经从 NAND 运行 iStoreOS。** 上面的挂载命令可以用来确认当前系统。若 `/overlay` 是 `ubi0:rootfs_data`，请保留正在使用的 UBI。这套首次安装器会检查原厂槽。RC3 升级 RC4 的真机测试是先从 RAM 启动，再只更新启动槽和静态根卷。请勿对已有配置卷执行上面的首次安装步骤。[升级实测记录](verification.md)
- **先从只读救援开始。** 用 `d840n-storage-ro.itb` 经 TFTP 启动，可以检查串口日志、闪存分区和坏块。如果已经看到完整的 `NAND VERIFIED` 标志，但自动启动失败，可用 `d840n-nand-inner.itb` 经 TFTP 测试能否挂载已安装的 NAND 系统；这一步会挂载可写数据卷。
- **恢复原厂。** 需要该机自己的完整备份和适配它的恢复流程。目前没有从零还原整机的实测记录。[完整验证范围](verification.md)

<details>
<summary>核对 RC4 安装器的 NAND 布局</summary>

原厂 `kernel1` 位于 `0x02200000`，大小 32 MiB。文件系统使用一块 196 MiB 的拼接区，由 `0x00200000` 起的 32 MiB（原厂 `kernel0`）和 `0x05c00000` 起的 164 MiB 组成。擦除块大小 128 KiB，页大小 2048 字节。安装器会核对几何参数、写保护、备份关联以及写入后的数据。

</details>
