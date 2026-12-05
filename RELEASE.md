# v0.1.0-rc.4 · SK-D840N iStoreOS 固件（常用插件适配）

适用于创维 SK-D840N（ZX279133、512 MiB RAM、256 MiB SPI NAND）。用户空间为 iStoreOS 24.10.8，内核为 `7.3.4-d840n-public3`。RC4 内建 WireGuard、TUN/TAP 和 FAT32，带有 Samba4 与 ZeroTier 所需的原子操作运行库。从原厂系统安装时，先用只读维护固件备份，再用本机备份生成安装器写入 NAND。[中文安装指南](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/v0.1.0-rc.4/README.md#从-release-安装) · [拆机与串口实拍](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/v0.1.0-rc.4/README.md#拆机和串口接线) · [开启 TFTP 服务器](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/v0.1.0-rc.4/README.md#在电脑上开启-tftp-服务器)

| 要做的事 | 下载文件 |
|---|---|
| 备份原厂分区 | [d840n-maintenance-ro.itb](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.4/d840n-maintenance-ro.itb)。使用原厂 14 分区布局，均为只读。 |
| 检查拼接分区 | `d840n-storage-ro.itb`，通过 TFTP 启动只读救援环境。 |
| 生成本机 NAND 安装器 | `d840n-storage-ro.itb`、`d840n-nand-inner.itb`、`d840n-root.squashfs`、`d840n-rootfs.ubi`、两个工具 IPK 和 `SHA256SUMS`。准备该机自己的 OEM 备份，按[README 的备份与安装步骤](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/v0.1.0-rc.4/README.md#备份原厂分区)在电脑上离线生成。 |

**校验下载。** 把 [SHA256SUMS](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.4/SHA256SUMS) 放在下载目录。Linux 可执行 `sha256sum -c --ignore-missing SHA256SUMS`，Windows 可用 `Get-FileHash -Algorithm SHA256 .\d840n-maintenance-ro.itb` 对照清单。RC4 只读维护固件为 48,177,740 字节，SHA-256 为 `bea0aa819d709ae4d91df8c0ad39c53cbfe07b7d93a2d74cef2508f7cc285cec`。

**安装插件。** 路由器联网后执行一次 `opkg update`。Samba4 用 `opkg install luci-app-samba4`，WireGuard 用 `opkg install luci-proto-wireguard`。ZeroTier 和 Tailscale 可在 iStore 搜索安装，命令行分别使用 `is-opkg install app-meta-zerotier` 和 `is-opkg install app-meta-tailscale`。

**验证范围。** RC4 在 512 MiB ARM64 虚拟机内验证，安装器已离线生成并校验。此前一台真实 SK-D840N 从 NAND 冷启动并使用 FAT32 U 盘的记录对应 RC3。RC4 的真机 NAND 安装及公网组网仍待验证。[验证记录](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/v0.1.0-rc.4/docs/verification.md)

固件使用 woodnaonly 的板级适配及 cnjn 的 SoC 驱动。内核包含该板原厂以太网 PPU 微码，来源及许可核查结果见审查记录。镜像已清除历史救援私钥、样机 MAC 和代理订阅，首启管理密码在本机串口显示。[板级适配](https://github.com/woodnaonly/zx279133-ponwrt-build/tree/b13463311c883b873fd3545ee6d270f066ceb585)
