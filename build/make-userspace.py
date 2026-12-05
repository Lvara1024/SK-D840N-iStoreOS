from pathlib import Path
import collections, gzip, hashlib, io, os, re, shutil, subprocess, sys, tarfile, requests
P=Path(__file__).resolve().parent
O=P/'official-root'; R=P/'test-root'; B=P/'board-root'; R.mkdir(exist_ok=True)
def fields(block):
    return dict(line.split(': ',1) for line in block.splitlines() if ': ' in line and not line.startswith(' '))
def blocks(text):
    return {fields(b)['Package']:b for b in text.strip().split('\n\n') if 'Package' in fields(b)}
records=blocks((O/'usr/lib/opkg/status').read_text()); providers={}
for name,block in records.items():
    for alias in fields(block).get('Provides','').split(','):
        alias=alias.strip().split(' ')[0]; providers.setdefault(alias,name)
selected=set(); skip_kernel=set()
def require(name):
    if name=='kernel' or name.startswith('kmod-'):
        skip_kernel.add(name); return
    if name not in records: name=providers.get(name,name)
    if name in selected: return
    if name not in records: raise ValueError('missing installed provider '+name)
    selected.add(name)
    for dep in fields(records[name]).get('Depends','').split(','):
        if dep.strip(): require(dep.strip().split(' ')[0])
for n in ('base-files busybox libc netifd procd dropbear dnsmasq firewall4 ip-full nftables-json odhcpd-ipv6only odhcp6c ca-bundle ca-certificates curl luci luci-app-firewall luci-theme-argon luci-i18n-base-zh-cn luci-i18n-firewall-zh-cn luci-app-store istoreos-files luci-app-quickstart luci-i18n-quickstart-zh-cn logd ubus uci uhttpd uhttpd-mod-ubus urngd opkg').split():
    if n in ('dnsmasq','nftables-json') and n not in records and n not in providers:
        n={'dnsmasq':'dnsmasq-full','nftables-json':'nftables-nojson'}[n]
    require(n)
for extra_package in sys.argv[1:]:
    require(extra_package)
info=O/'usr/lib/opkg/info'; paths=set()
for name in selected:
    for line in (info/(name+'.list')).read_text().splitlines(): paths.add(line.lstrip('/'))
    paths.update(str(f.relative_to(O)) for f in info.glob(name+'.*'))
# Retain the generated alternatives and service links for the selected packages.
allowed_services=set('boot system sysctl sysfixtime urngd log rpcd dnsmasq dropbear firewall network odhcpd uhttpd cron led done umount ucitrack sysntpd urandom_seed istore tasks quickstart'.split())
for f in O.rglob('*'):
    if not f.is_symlink(): continue
    rel=str(f.relative_to(O)); target=os.readlink(f); dest=os.path.normpath(os.path.join(os.path.dirname('/'+rel),target)).lstrip('/')
    if dest in paths and (not rel.startswith('etc/rc.d/') or Path(target).name in allowed_services):paths.add(rel)
paths={x for x in paths if not x.startswith(('lib/modules/','etc/modules.d/','etc/modules-boot.d/','lib/firmware/','etc/rc.d/')) or (x.startswith('etc/rc.d/') and Path(os.readlink(O/x)).name in allowed_services)}
paths.update({'lib64','var'}); keep=[x for x in sorted(paths) if x and (O/x).is_symlink() or x and (O/x).is_file()]
subprocess.run(['rsync','-aR','--files-from=-',str(O)+'/',str(R)+'/'],input='\n'.join(keep)+'\n',text=True,check=True)
for d in ('etc/config','etc/rc.d','dev','proc','sys','tmp','mnt','overlay','root','rom','opt','usr/lib/opkg/lists'):(R/d).mkdir(exist_ok=True,parents=True)
(R/'tmp').chmod(0o1777)
(R/'usr/lib/opkg/status').write_text('\n\n'.join(records[n] for n in sorted(selected))+'\n\n')
print('userspace packages',len(selected),'kernel-package references',sorted(skip_kernel));(P/'base-packages.txt').write_text('\n'.join(sorted(selected))+'\n')
