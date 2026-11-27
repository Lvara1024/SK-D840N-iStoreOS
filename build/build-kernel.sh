#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
p=$PWD; k=$p/board/linux-7.3.4; o=$p/kernel-out
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
test -s reference.config
cp reference.config "$o/.config"
f=$p/soc/target/linux/zte/zx279133/firmware
python3 board/tools/check-sk-mcode.py --tree "$k" --blob "$f/zte/zx279133/mcode_intel.bin"
opts=(NETFILTER NETFILTER_ADVANCED NF_CONNTRACK NF_TABLES NF_TABLES_INET NF_TABLES_IPV4 NF_TABLES_IPV6 NF_NAT NFT_NAT NFT_MASQ NFT_REDIR NFT_CT NFT_COUNTER NFT_LIMIT NFT_REJECT NFT_REJECT_INET NFT_FIB_INET NFT_FIB_IPV4 NFT_FIB_IPV6 NFT_TPROXY NFT_SOCKET NF_TPROXY_IPV4 NF_TPROXY_IPV6 NF_SOCKET_IPV4 NF_SOCKET_IPV6 TUN DUMMY INET_DIAG INET_TCP_DIAG INET_UDP_DIAG IP_ADVANCED_ROUTER IP_MULTIPLE_TABLES IPV6_MULTIPLE_TABLES BLK_DEV_INITRD RD_GZIP DEVTMPFS TMPFS UNIX98_PTYS CGROUPS IKCONFIG IKCONFIG_PROC)
for key in "${opts[@]}"; do "$k/scripts/config" --file "$o/.config" -e "$key"; done
"$k/scripts/config" --file "$o/.config" --set-str INITRAMFS_SOURCE '' --set-str EXTRA_FIRMWARE_DIR "$f" --set-str LOCALVERSION '-d840n-tproxy' -d LOCALVERSION_AUTO -d DEBUG_INFO_BTF -d WERROR --set-str SYSTEM_TRUSTED_KEYS '' --set-str SYSTEM_REVOCATION_KEYS ''
make -C "$k" O="$o" olddefconfig
for key in TUN NFT_TPROXY NFT_SOCKET IP_MULTIPLE_TABLES NF_TPROXY_IPV4 NF_TPROXY_IPV6 ZTE_ZX279133_ETH ZTE_ZX279133_SWITCH BLK_DEV_INITRD; do grep -qx "CONFIG_$key=y" "$o/.config" || { echo "Missing CONFIG_$key"; exit 1; }; done
if [ "${CONFIG_ONLY:-0}" = 1 ]; then exit 0; fi
make -C "$k" O="$o" -j3 Image
ls -lh "$o/arch/arm64/boot/Image"
