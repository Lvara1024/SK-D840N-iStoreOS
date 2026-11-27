# SK-D840N iStoreOS

创维 SK-D840N 有线版 RAM 测试镜像的构建脚本。目标硬件为中兴 ZX279133 和 512 MiB 内存。系统采用 iStoreOS 24.10.8（2026073111）ARM64 用户态和 Linux 7.3.4 板级内核，预装 Nikki 1.26.2、中文界面和 Mihomo Meta 1.19.32。Nikki 默认关闭，用户自行导入配置并启用。

## 构建

使用独立的 Linux x86_64 构建环境和支持 Unix 权限、符号链接的本地文件系统。解包时需要能够保留文件所有权和创建设备节点。准备 ARM64 交叉编译工具链、Linux 内核构建依赖，以及 `bc`、`bison`、`flex`、`libelf-dev`、`libssl-dev`、`device-tree-compiler`、`u-boot-tools`、`squashfs-tools`、`cpio`、`rsync`、`curl`、`xz-utils`、`patch` 和带 `requests` 的 Python 3.12。构建使用空目录，首次运行需联网获取源码和上游发行包。

```sh
bash build/rebuild.sh "$PWD/out"
```

生成的镜像为 `out/delivery/SK-D840N-iStoreOS-TPROXY-RAM.itb`。构建入口固定了板级源码提交和参考镜像校验值。已验证镜像的版本、内核配置和 SHA-256 在 [reference](reference/) 中，记录里的 Colab 绝对路径属于当次构建环境。

## 验证

安装 `qemu-system-aarch64` 和 Python 的 `pexpect` 后，可在同一构建环境测试生成的内核。

```sh
python3 out/vm-test.py
```

测试在 512 MiB ARM64 虚拟机中建立两个隔离网络，验证模拟 LAN 客户端的 HTTP 和 UDP DNS 请求经过 Nikki/Mihomo。通过时会输出 `guest check 0`。串口原始日志在 `out/vm.log` 中，含该次 RAM 启动的临时密码。已验证版本的[脱敏记录](reference/VM-EVIDENCE.txt)保留了 TCP、UDP 和退出状态。真机启动、电口协商和 Hysteria2 吞吐仍待验证。

## 实机试启动

本镜像仅用于 U-Boot 从 RAM 临时启动。请勿将其作为原厂升级、LuCI sysupgrade 或 NAND 分区镜像使用。先核对板型、引导程序的 FIT 支持、可用 RAM 范围和解压空间。使用本机确认可用的 TFTP 加载地址，校验 FIT 后用 `bootm` 选择 `config-1`。串口参数为 115200 8N1。RAM 内的配置在重启后清空。

面板 1 号口配置为 DHCP WAN，2 至 4 号口组成 LAN。管理地址为 `192.168.9.1`，用户名为 `root`，临时密码从串口读取。使用代理时，在 LuCI 的「服务 → Nikki」导入配置后启用。默认接管 LAN 客户端的 TCP 和 UDP，路由器自身流量直连。

## 上游

- [SK-D840N 板级适配与参考镜像](https://github.com/woodnaonly/zx279133-ponwrt-build)
- [ZX279133 的 ImmortalWrt 源码](https://github.com/cnjn/ImmortalWrt)
- [iStoreOS 官方 ARM64 镜像](https://fw.koolcenter.com/iStoreOS/armsr/)
- [Nikki v1.26.2 发布包](https://github.com/nikkinikki-org/OpenWrt-nikki/releases/tag/v1.26.2)
