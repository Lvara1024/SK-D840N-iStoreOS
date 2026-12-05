# v0.1.0-rc.3 · SK-D840N iStoreOS 固件（内建 FAT32）

适用于创维 SK-D840N（ZX279133、512 MiB RAM、256 MiB SPI NAND）。用户空间为 iStoreOS 24.10.8，内核为 `7.3.4-d840n-public2`。本版将 FAT32 和所需字符集编进内核，安装后可直接挂载 FAT32 U 盘、读取中文文件名，无需另装 USB 模块。从原厂系统安装时，先用只读维护固件备份，再用本机备份生成安装器写入 NAND。[中文安装指南](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/main/README.md#从-release-安装) · [拆机与串口实拍](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/main/README.md#拆机和串口接线) · [开启 TFTP 服务器](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/main/README.md#在电脑上开启-tftp-服务器)

| 要做的事 | 下载文件 |
|---|---|
| 备份原厂分区 | [d840n-maintenance-ro.itb](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.3/d840n-maintenance-ro.itb)。使用原厂 14 分区布局，均为只读。 |
| 检查拼接分区 | `d840n-storage-ro.itb`，通过 TFTP 启动只读救援环境。 |
| 生成本机 NAND 安装器 | `d840n-storage-ro.itb`、`d840n-nand-inner.itb`、`d840n-root.squashfs`、`d840n-rootfs.ubi`、两个工具 IPK 和 `SHA256SUMS`。准备该机自己的 OEM 备份，按[README 的备份与安装步骤](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/main/README.md#备份原厂分区)在电脑上离线生成。 |

**校验下载。** 把 [SHA256SUMS](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/download/v0.1.0-rc.3/SHA256SUMS) 放在下载目录。Linux 可执行 `sha256sum -c --ignore-missing SHA256SUMS`，Windows 可用 `Get-FileHash -Algorithm SHA256 .\d840n-maintenance-ro.itb` 对照清单。RC3 只读维护固件为 48,107,684 字节，SHA-256 为 `0c93778a50a009698ffb9abf403bdf87c637a51635e864012cf75bb4ab26d5b8`。

**验证范围。** RC3 已在 QEMU 启动并完成 FAT32 写入、卸载、重新挂载和中文文件名读取，全程无需加载模块。一台已装 iStoreOS 的 SK-D840N 在保留数据卷的情况下写入 RC3，断电后从 NAND 自动启动，并在面板 USB 口只读挂载了 FAT32 U 盘。这台机器在安装环境中执行软件重启时停在 `Restarting system`，写入和读回校验完成、UBI 卸载后，通过断电再上电完成冷启动。从原厂布局首次安装的流程已离线校验，仍待原厂状态真机验证。已安装旧版的机主可继续使用 RC2 中与内核匹配的 USB 模块。[验证记录](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/main/docs/verification.md#rc3-真机-nand-启动与-fat32-u-盘) · [RC2 模块下载](https://github.com/Lvara1024/SK-D840N-iStoreOS/releases/tag/v0.1.0-rc.2)

固件使用 woodnaonly 的板级适配及 cnjn 的 SoC 驱动。内核包含该板原厂以太网 PPU 微码，来源及许可核查结果见审查记录。镜像已清除历史救援私钥、样机 MAC 和代理订阅，首启管理密码在本机串口显示。[板级适配](https://github.com/woodnaonly/zx279133-ponwrt-build/tree/b13463311c883b873fd3545ee6d270f066ceb585)
