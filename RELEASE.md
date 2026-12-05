# v0.1.0-rc.1 · SK-D840N iStoreOS 源码预发行版

适用于创维 SK-D840N（ZX279133、512 MiB RAM、256 MiB SPI NAND）。本次提供构建源码、配置、中文安装与救援说明，以及源码包的 SHA-256 清单。机主可从固定上游在 Linux / WSL2 本地生成只读维护、RAM 演练、NAND 挂根镜像和配套 VFAT 模块。[中文构建与使用指南](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/v0.1.0-rc.1/README.md)

**版本和验证范围。** 用户空间取自 iStoreOS 24.10.8（2026073111），预装 Nikki 1.26.2 和 Mihomo Meta 1.19.32。原存储内核 `7.3.4-d840n-tproxy` 有一台机器的 NAND、电口、代理和 USB 使用记录。此版构建的内核为 `7.3.4-d840n-public1`，已验证从公开输入编译、FIT 解包、各根文件系统内容一致性、UBI 卷和模块版本，以及用自有 OEM 备份离线生成安装包。RAM 演练在 512 MiB ARM64 虚拟机和一台 SK-D840N 实机上启动至 procd。实机直连 lan3 的 DHCP、SSH 已通过；FAT32 U 盘经配套模块只读挂载、读取目录和卸载成功。演练结束后断电再上电，已通过原 SSH 主机密钥和 NAND 挂载确认回到原有 iStoreOS。RC1 的 NAND 写入、冷启动和完整回原厂仍待验证。[实测范围与审查记录](https://github.com/Lvara1024/SK-D840N-iStoreOS/blob/main/docs/verification.md)

**默认配置。** 已移除历史镜像里共用的 Dropbear 救援主机私钥和设备树里的样机 MAC，清空 Nikki 示例订阅，管理密码由首启脚本随机生成。请在隔离 LAN 上先完成 RAM 演练与本机独立备份。

**下载与校验。** 下载同一 Release 的 `SK-D840N-iStoreOS-v0.1.0-rc.1-source.zip` 和 `SHA256SUMS`，在下载目录运行 `sha256sum -c SHA256SUMS`。解压后从 README 第 1 节开始。源码包不含固件、原厂分区、已用 overlay 或 OEM 包装头。厂商以太网微码的来源及本次发行范围见审查记录；准备安装时，由脚本在本机从机主自己的备份生成槽位文件及分阶段安装器。
