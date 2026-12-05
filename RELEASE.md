# v0.1.0-rc.2 · SK-D840N iStoreOS 固件和 USB 模块

适用于创维 SK-D840N（ZX279133、512 MiB RAM、256 MiB SPI NAND）。用户空间为 iStoreOS 24.10.8，内核为 `7.3.4-d840n-public1`。从原厂系统安装时，先用只读维护固件备份，再用本机备份生成安装器写入 NAND。[中文安装指南](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/main/README.md#从-release-安装) · [拆机与串口实拍](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/main/README.md#拆机和串口接线) · [开启 TFTP 服务器](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/main/README.md#在电脑上开启-tftp-服务器)

| 要做的事 | 下载文件 |
|---|---|
| 备份原厂分区 | [d840n-maintenance-ro.itb](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/d840n-maintenance-ro.itb)。使用原厂 14 分区布局，均为只读。 |
| 检查拼接分区 | `d840n-storage-ro.itb`，通过 TFTP 启动只读救援环境。 |
| 生成本机 NAND 安装器 | `d840n-storage-ro.itb`、`d840n-nand-inner.itb`、`d840n-root.squashfs`、`d840n-rootfs.ubi`、两个工具 IPK 和 `SHA256SUMS`。准备该机自己的 OEM 备份，按[README 的备份与安装步骤](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/main/README.md#备份原厂分区)在电脑上离线生成。 |
| 给本次固件添加 FAT32 U 盘支持 | [d840n-vfat.tar.gz](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/d840n-vfat.tar.gz)，适用 `7.3.4-d840n-public1`。 |
| 给原测试版添加 FAT32 U 盘支持 | [d840n-vfat-7.3.4-d840n-tproxy.tar.gz](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/d840n-vfat-7.3.4-d840n-tproxy.tar.gz)，适用 `7.3.4-d840n-tproxy`。 |

**校验下载。** 把 [SHA256SUMS](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.2/SHA256SUMS) 放在下载目录。Linux 可执行 `sha256sum -c --ignore-missing SHA256SUMS`，Windows 可用 `Get-FileHash -Algorithm SHA256 .\d840n-maintenance-ro.itb` 对照清单。只读维护固件为 48,078,528 字节，SHA-256 为 `290e66b80c3d37780a1feacf1b4a738d223ef11f720d199d2f1233e3ba44d741`。

**实测范围。** RAM 启动、直连 LAN 的 DHCP/SSH 和 FAT32 U 盘只读挂载已在一台 SK-D840N 上通过。NAND 安装器经过离线校验，公开内核尚无真机写入记录。这些文件不能通过 LuCI 的 sysupgrade 页面直接刷写。[实机与隐私审查记录](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/v0.1.0-rc.2/docs/verification.md)

固件使用 woodnaonly 的板级适配及 cnjn 的 SoC 驱动。内核包含该板原厂以太网 PPU 微码，来源及许可核查结果见审查记录。镜像已清除历史救援私钥、样机 MAC 和代理订阅，首启管理密码在本机串口显示。[板级适配](https://github.com/woodnaonly/zx279133-ponwrt-build/tree/b13463311c883b873fd3545ee6d270f066ceb585)
