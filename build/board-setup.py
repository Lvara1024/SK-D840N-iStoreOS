import os,shutil,re,json,stat
from pathlib import Path
P=Path(__file__).resolve().parent;R=P/'test-root';B=P/'board-root'
def put(path,text,mode=0o644):
    f=R/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(text);f.chmod(mode)
def update(path,pattern,repl):
    f=R/path; data,count=re.subn(pattern,repl,f.read_text(),flags=re.M);assert count>0,(path,pattern);f.write_text(data)
shutil.copy2(B/'init',R/'init');shutil.copy2(B/'etc/inittab',R/'etc/inittab')
put('etc/config/network',"""config interface 'loopback'
 option device 'lo'
 option proto 'static'
 option ipaddr '127.0.0.1'
 option netmask '255.0.0.0'
config device 'lan_bridge'
 option name 'br-lan'
 option type 'bridge'
 list ports 'lan2'
 list ports 'lan3'
 list ports 'lan4'
config interface 'lan'
 option device 'br-lan'
 option proto 'static'
 option ipaddr '192.168.9.1'
 option netmask '255.255.255.0'
config interface 'wan'
 option device 'lan1'
 option proto 'dhcp'
""")
# Supply the port mapping even before the DSA devices register.
put('etc/board.d/02_network',"""#!/bin/sh
. /lib/functions/uci-defaults.sh
board_config_update
ucidef_set_interfaces_lan_wan 'lan2 lan3 lan4' 'lan1'
board_config_flush
exit 0
""",0o755)
put('etc/config/fstab',"config global\n option anon_mount '0'\n option auto_mount '0'\n option auto_swap '0'\n")
for n in ('99_docker_nat_fw4','99_fullcone_nat_fw4','kmods-unload-armsr','10-fstab','41_uhttpd_proxy_linkease','41_upnp_force'):(R/'etc/uci-defaults'/n).unlink(missing_ok=True)
update('etc/config/firewall',r'^(config defaults\s*)$',r'\1\n\toption fullcone 0\n\toption flow_offloading 0\n\toption flow_offloading_hw 0')
update('etc/config/nikki',r"option 'tcp_mode' 'redirect'","option 'tcp_mode' 'tproxy'");update('etc/config/nikki',r"option 'udp_mode' 'tun'","option 'udp_mode' 'tproxy'");update('etc/config/nikki',r"option 'tun_enabled' '1'","option 'tun_enabled' '0'");update('etc/config/nikki',r"option 'router_proxy' '1'","option 'router_proxy' '0'");update('etc/config/nikki',r"option 'api_listen' '[^']+'","option 'api_listen' '127.0.0.1:9090'")
# LAN-only management. Operator sets a password from the serial console with passwd.
update('etc/config/dropbear',r'^config dropbear main$',"config dropbear main\n\toption Interface 'lan'")
update('etc/config/uhttpd',r'^\s*list listen_http\s+0\.0\.0\.0:80\s*$',"\n\tlist listen_http '192.168.9.1:80'\n");update('etc/config/uhttpd',r'^\s*list listen_https\s+0\.0\.0\.0:443\s*$',"\n\tlist listen_https '192.168.9.1:443'\n");update('etc/config/uhttpd',r'^\s*list listen_https?\s+\[::\]:[0-9]+\s*$','\n')
# A unique initial password per boot, visible on the attached serial console only.
put('etc/uci-defaults/98-ram-login',"""#!/bin/sh
p=$(head -c 18 /dev/urandom | hexdump -v -e '1/1 "%02x"')
[ ">\u0024{#p}" = '>36' ] || exit 1
if printf '%s\\n%s\\n' "$p" "$p" | passwd root >/dev/null 2>&1; then
 printf '\\nSK-D840N RAM test login: root / %s\\n' "$p" >/dev/console
else
 exit 1
fi
""",0o755)
config=R/'etc/opkg/distfeeds.conf';config.write_text('\n'.join(l for l in config.read_text().splitlines() if 'openwrt_kmods ' not in l and 'openwrt_core ' not in l)+'\n')
for n in ('sysupgrade','firstboot','jffs2reset'):(R/'sbin'/n).unlink(missing_ok=True)
# Prevent accidental writes by boot hooks used by generic disk images.
for n in ('79_move_config','80_mount_root'):(R/'lib/preinit'/n).unlink(missing_ok=True)
print('root configured',R)

# Retain the board driver's own WAN-port classification and hotplug integration.

(R/'etc/init.d/zx279133-wan-ports').parent.mkdir(parents=True,exist_ok=True);shutil.copy2(B/'etc/init.d/zx279133-wan-ports',R/'etc/init.d/zx279133-wan-ports')
(R/'usr/libexec/zx279133-wan-ports').parent.mkdir(parents=True,exist_ok=True);shutil.copy2(B/'usr/libexec/zx279133-wan-ports',R/'usr/libexec/zx279133-wan-ports')
(R/'etc/hotplug.d/iface/50-zx279133-wan-ports').parent.mkdir(parents=True,exist_ok=True);shutil.copy2(B/'etc/hotplug.d/iface/50-zx279133-wan-ports',R/'etc/hotplug.d/iface/50-zx279133-wan-ports')
(R/'etc/rc.d/S21zx279133-wan-ports').unlink(missing_ok=True);(R/'etc/rc.d/S21zx279133-wan-ports').symlink_to('../init.d/zx279133-wan-ports')
