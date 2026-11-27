from pathlib import Path
import os,io,re,tarfile,gzip,hashlib,requests,shutil
P=Path(__file__).resolve().parent;R=P/'test-root'; info=R/'usr/lib/opkg/info'
def install(data):
    pkg=tarfile.open(fileobj=io.BytesIO(data)); ctrl=tarfile.open(fileobj=io.BytesIO(pkg.extractfile('./control.tar.gz').read())); payload=tarfile.open(fileobj=io.BytesIO(pkg.extractfile('./data.tar.gz').read())); txt=ctrl.extractfile('./control').read().decode().strip(); name=re.search(r'^Package: (.+)$',txt,re.M)[1]; arch=re.search(r'^Architecture: (.+)$',txt,re.M)[1]; assert arch in ('all','aarch64_generic')
    payload.extractall(R,filter='data'); files=['/'+m.name.removeprefix('./') for m in payload.getmembers() if not m.isdir()]; (info/(name+'.list')).write_text('\n'.join(files)+'\n')
    for m in ctrl.getmembers():
        if not m.isfile(): continue
        dest=info/(name+'.'+Path(m.name).name);dest.write_bytes(ctrl.extractfile(m).read());dest.chmod(m.mode)
    with (R/'usr/lib/opkg/status').open('a') as h:h.write(txt+'\nStatus: install ok installed\n\n')
    print(name,arch)
repo='https://downloads.openwrt.org/releases/24.10.8/packages/aarch64_generic/packages/'
b=requests.get(repo+'Packages.gz',timeout=45);b.raise_for_status();blocks=gzip.decompress(b.content).decode().split('\n\n'); rec=next(x for x in blocks if x.startswith('Package: yq\n')); fields=dict(l.split(': ',1) for l in rec.splitlines() if ': ' in l and not l.startswith(' ')); u=repo+fields['Filename']; b=requests.get(u,timeout=60);b.raise_for_status();assert hashlib.sha256(b.content).hexdigest()==fields['SHA256sum'];install(b.content)
s=tarfile.open(P/'nikki-feed.tar.gz');
for prefix in ('./mihomo-meta_','./nikki_','./luci-app-nikki_','./luci-i18n-nikki-zh-cn_'):
    member=next(n for n in s.getnames() if n.startswith(prefix)); install(s.extractfile(member).read())
a=R/'usr/bin/mihomo';a.unlink(missing_ok=True);a.symlink_to('/usr/libexec/mihomo');assert (R/'usr/libexec/mihomo').stat().st_size>10**7
