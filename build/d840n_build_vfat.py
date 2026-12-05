"""Package the VFAT and NLS modules built with the public storage kernel."""
import hashlib
import shutil
import subprocess
import tarfile
from pathlib import Path

RELEASE = "7.3.4-d840n-public1"
LOADER = r'''#!/bin/sh
set -eu
cd "$(dirname "$0")"
release=$(uname -r)
[ "$release" = "7.3.4-d840n-public1" ] || { echo "Unexpected kernel: $release"; exit 1; }
sha256sum -c SHA256SUMS >/dev/null
# OpenWrt insmod initializes a release-specific search directory even for an explicit .ko path.
prefix=$(pwd)/.kmod-root
mkdir -p "$prefix/modules/$release"
export LD_LIBRARY_PATH="$prefix${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
while read -r name file; do
    [ -d "/sys/module/$name" ] || insmod "./$file" || { dmesg | tail -n 15; exit 1; }
done < modules.list
grep -qw vfat /proc/filesystems || { echo "VFAT did not register"; exit 1; }
echo "VFAT ready"
'''

def run(*args, **kw):
    return subprocess.run([str(x) for x in args], check=True, **kw)

def out(*args):
    return subprocess.check_output([str(x) for x in args], text=True).strip()

def package(build, cfg, stage, archive):
    release = RELEASE
    if (build/"include/config/kernel.release").read_text().strip() != release:
        raise ValueError("Wrong kernel build directory")
    values = dict(line.split("=", 1) for line in cfg.read_text().splitlines() if line.startswith("CONFIG_") and "=" in line)
    def normalize(name):
        return name.replace("-", "_")
    modules = {normalize(p.stem):p for p in build.rglob("*.ko")}
    builtins = {normalize(Path(s).stem) for s in (build/"modules.builtin").read_text().splitlines()}
    order = {}
    def collect(name):
        name = normalize(name)
        if name in builtins or name in order:
            return
        path = modules.get(name)
        if path is None:
            raise ValueError("Missing module: " + name)
        if out("modinfo", "-F", "vermagic", path).split()[0] != release:
            raise ValueError("vermagic mismatch: " + name)
        for dep in out("modinfo", "-F", "depends", path).split(","):
            if dep.strip():
                collect(dep.strip())
        order[name] = path
    collect("vfat")
    # NLS tables are requested dynamically by name and may not appear in modinfo depends.
    for name in ("cp437", "iso8859-1", "utf8", "cp" + values.get("CONFIG_FAT_DEFAULT_CODEPAGE", "437"),
                 values.get("CONFIG_FAT_DEFAULT_IOCHARSET", '"iso8859-1"').strip('"')):
        mod = normalize("nls_" + name)
        if mod in modules or mod in builtins:
            collect(mod)
    for name, path in order.items():
        shutil.copy2(path, stage/path.name)
    (stage/"modules.list").write_text("".join(f"{name} {p.name}\n" for name,p in order.items()))
    (stage/"load.sh").write_text(LOADER)
    (stage/"load.sh").chmod(0o755)
    run("sh", "-n", stage/"load.sh")
    items = [stage/"load.sh", stage/"modules.list"] + [stage/p.name for p in order.values()]
    (stage/"SHA256SUMS").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in items))
    run("sha256sum", "-c", "SHA256SUMS", cwd=stage)
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(stage, arcname=stage.name)
    print("Contents:", ", ".join(p.name for p in order.values()))
