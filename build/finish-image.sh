#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
p=$PWD; k=$p/board/linux-7.3.4; o=$p/kernel-out
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
# The kernel carries the RAM filesystem. Use the verified board DTB and upstream FIT load/entry metadata.
ln -sfn ../init.d/nikki test-root/etc/rc.d/S99nikki
ln -sfn ../init.d/nikki test-root/etc/rc.d/K10nikki
[ -x test-root/usr/bin/hexdump ]; [ -s test-root/usr/libexec/mihomo ]; [ -s test-root/etc/config/network ]
src=$(ls immortalwrt*initramfs.itb); dumpimage -T flat_dt -p 1 -o board-readonly.dtb "$src" >/dev/null
python3 - <<'PY'
import subprocess
f='board-readonly.dtb'
def run(*a):return subprocess.check_output(a,text=True).strip()
def visit(node):
    for child in run('fdtget','-l',f,node).splitlines():
        path=node.rstrip('/')+'/'+child
        if child.startswith('partition@'):
            subprocess.run(['fdtput',f,path,'read-only'],check=True)
            assert 'read-only' in run('fdtget','-p',f,path).splitlines()
        visit(path)
visit('/'); assert 'skyworth,sk-d840n' in run('fdtget',f,'/','compatible')
PY
python3 public_defaults.py dtb board-readonly.dtb
# Extra VM drivers allow the identical kernel to exercise real packet paths under qemu-system-aarch64.
sc="$k/scripts/config"; for sym in VIRTIO_MENU VIRTIO_MMIO VIRTIO_NET NET_NS VETH NAMESPACES NET_SCH_INGRESS BLK_DEV_INITRD INITRAMFS_COMPRESSION_GZIP RD_GZIP INITRAMFS_FORCE; do "$sc" --file "$o/.config" -e "$sym"; done
"$sc" --file "$o/.config" --set-str INITRAMFS_SOURCE "$p/test-root $p/soc/target/linux/generic/image/initramfs-base-files.txt" --set-str CMDLINE 'console=ttyAMA0,115200n8 rdinit=/init root=/dev/ram0 clk_ignore_unused pd_ignore_unused'
make -C "$k" O="$o" olddefconfig
for sym in TUN DUMMY NFT_SOCKET NFT_TPROXY NF_TPROXY_IPV4 NF_TPROXY_IPV6 IP_MULTIPLE_TABLES IPV6_MULTIPLE_TABLES ZTE_ZX279133_ETH ZTE_ZX279133_SWITCH;do grep -qx "CONFIG_$sym=y" "$o/.config";done
make -C "$k" O="$o" -j3 Image
mkdir -p delivery
python3 - <<'PY'
import subprocess,gzip,struct,hashlib,pathlib
p=pathlib.Path.cwd();ref=next(p.glob('immortalwrt*initramfs.itb')); k=(p/'kernel-out/arch/arm64/boot/Image').read_bytes(); assert k[56:60]==b'ARM\x64';assert '/dev/ram0' in (p/'kernel-out/.config').read_text()
(p/'kernel-fit.gz').write_bytes(gzip.compress(k,compresslevel=6,mtime=0))
def get(path,key,kind='s'):return subprocess.check_output(['fdtget','-t',kind,str(ref),path,key],text=True).strip()
kid='/images/kernel-1';load=get(kid,'load','x');entry=get(kid,'entry','x');print('REF LOAD / ENTRY',load,entry)
its='''/dts-v1/;
/ { description = "SK-D840N iStoreOS RAM / Nikki"; #address-cells = <1>;
images { kernel-1 { description="Linux arm64 with iStoreOS initramfs"; data=/incbin/("kernel-fit.gz"); type="kernel"; arch="arm64"; os="linux"; compression="gzip"; load=<0xLOAD>; entry=<0xENTRY>; hash-1 { algo="crc32"; }; hash-2 { algo="sha1"; }; };
fdt-1 { description="Skyworth SK-D840N read-only NAND partitions"; data=/incbin/("board-readonly.dtb"); type="flat_dt"; arch="arm64"; compression="none"; hash-1 { algo="crc32"; }; hash-2 { algo="sha1"; }; }; };
configurations { default="config-1"; config-1 { description="SK-D840N RAM test"; kernel="kernel-1"; fdt="fdt-1"; }; }; };
'''.replace('0xLOAD','0x'+load).replace('0xENTRY','0x'+entry)
(p/'d840n.its').write_text(its);name='delivery/SK-D840N-iStoreOS-TPROXY-RAM.itb';subprocess.run(['mkimage','-f','d840n.its',name],check=True)
for i,(node,src) in enumerate((('kernel-1','kernel-fit.gz'),('fdt-1','board-readonly.dtb'))):
 target=p/('check-'+node);subprocess.run(['dumpimage','-T','flat_dt','-p',str(i),'-o',str(target),name],check=True,stdout=subprocess.DEVNULL);assert target.read_bytes()==(p/src).read_bytes();assert subprocess.check_output(['fdtget','-t','s',name,'/images/'+node+'/hash-1','algo'],text=True).strip()=='crc32';assert subprocess.check_output(['fdtget','-t','s',name,'/images/'+node+'/hash-2','algo'],text=True).strip()=='sha1';target.unlink()
print('FINAL FIT BYTES', (p/name).stat().st_size)
PY
sha256sum delivery/*.itb > delivery/sha256-full.txt
