#!/usr/bin/env python3
"""Build the RAM installer for the approved SK-D840N image set. Run in WSL."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

import d840n_package_boot as pack
from d840n_backup_padbad import LAYOUT
from d840n_check_slots import fit_info

FEED = "https://downloads.openwrt.org/releases/24.10.8/targets/mediatek/filogic/packages/"
SH = r'''#!/bin/sh
set -eu
cd /tmp/d840n-flash
fail() { echo "STOP: $*" >&2; exit 1; }
hash_file() { _sum=$(sha256sum "$1") || return 1; printf '%s\n' "${_sum%% *}"; }
attr() { cat "/sys/class/mtd/mtd$1/$2"; }
lookup() {
    _found=
    for _p in /sys/class/mtd/mtd[0-9]*; do
        [ -f "$_p/name" ] || continue
        [ "$(cat "$_p/name")" = "$1" ] || continue
        [ -z "$_found" ] || fail "duplicate MTD label $1"
        _found=${_p##*mtd}
    done
    [ -n "$_found" ] || fail "missing MTD label $1"
    printf '%s\n' "$_found"
}
part() {
    _n=$(lookup "$1")
    [ "$(attr "$_n" size)" = "$(($3 * 1048576))" ] &&
    [ "$(attr "$_n" offset)" = "$(($2 * 1048576))" ] &&
    [ "$(attr "$_n" erasesize)" = 131072 ] &&
    [ "$(attr "$_n" writesize)" = 2048 ] || fail "unexpected geometry: $1"
    _flags=$(attr "$_n" flags)
    [ "$((_flags & 1024))" -eq "$4" ] || fail "unexpected write protection: $1"
}
geometry() {
    dt=/sys/firmware/devicetree/base
    [ "$(tr -d '\000' < "$dt/d840n-install-profile")" = d840n-oem-196-v1 ] || fail "wrong running DT"
    [ "$(grep -c '^mtd' /proc/mtd)" -eq 10 ] || fail "unexpected MTD count"
    part boot 0 2 0
    part ubiconcat0 2 32 1024
    part kernel1 34 32 1024
    part others 66 6 0
    part 'parameter tags' 72 4 0
    part usercfg 76 8 0
    part middleware 84 4 0
    part wlan 88 4 0
    tags=$(lookup 'parameter tags')
    tag_ecc=$(attr "$tags" ecc_failures)
    [ "$(attr "$tags" bad_blocks)" = 0 ] &&
    [ "$(hash_file "/dev/mtd${tags}ro")" = @TAGS@ ] &&
    [ "$(attr "$tags" ecc_failures)" = "$tag_ecc" ] || fail "device identity partition does not match this backup"
    part ubiconcat1 92 164 1024
    part istore-install 0 196 1024
    parts="$dt/soc/spi@10d0f000/flash@0/partitions"
    actual=$(sha256sum < "$dt/ubi-concat/devices")
    expect=$(cat "$parts/partition@200000/phandle" "$parts/partition@5c00000/phandle" | sha256sum)
    [ "$actual" = "$expect" ] || fail "concat order does not match the approved layout"
    k=$(lookup kernel1); u=$(lookup istore-install); first=$(lookup ubiconcat0)
    [ -c "/dev/mtd$k" ] && [ -c "/dev/mtd${k}ro" ] &&
    [ -c "/dev/mtd$u" ] && [ -c "/dev/ubi_ctrl" ] || fail "missing device"
    [ "$(attr "$first" bad_blocks)" = 0 ] || fail "kernel0 now has bad blocks"
    [ "$(attr "$k" bad_blocks)" = 0 ] || fail "kernel1 now has bad blocks"
}
unattached() {
    for v in /sys/class/ubi/ubi*/mtd_num; do [ ! -f "$v" ] || fail "a UBI device is attached; do not format"; done
}
stock_kernel0() {
    ecc=$(attr "$first" ecc_failures)
    [ "$(hash_file "/dev/mtd${first}ro")" = @STOCK0@ ] &&
    [ "$(attr "$first" ecc_failures)" = "$ecc" ] || fail "kernel0 differs from its OEM backup; refusing erase"
}
kernel_matches() {
    _before=$(attr "$k" ecc_failures) || return 2
    _got=$(dd if="/dev/mtd${k}ro" bs=2048 count=@NPAGES@ | sha256sum) || return 2
    [ "$(attr "$k" ecc_failures)" = "$_before" ] || fail "kernel1 ECC error"
    [ "${_got%% *}" = @PADHASH@ ]
}
stock_kernel1() {
    ecc=$(attr "$k" ecc_failures)
    [ "$(hash_file "/dev/mtd${k}ro")" = @STOCK1@ ] &&
    [ "$(attr "$k" ecc_failures)" = "$ecc" ] || fail "kernel1 matches neither backup nor candidate"
}
check() {
    sha256sum -c SHA256SUMS || fail "payload or tool checksum"
    [ "$(hash_file kernel1.bin)" = @SLOT@ ] &&
    [ "$(hash_file rootfs.ubi)" = @UBI@ ] || fail "unexpected payload"
    for x in flash_erase nandwrite ubiformat ubiattach ubidetach; do
        "./bin/$x" --version >/dev/null || fail "cannot execute $x"
    done
    geometry
    [ "$(wc -c < kernel1.bin)" -eq @SLOTSIZE@ ] &&
    [ "$(wc -c < rootfs.ubi)" -eq @UBISIZE@ ] || fail "wrong payload lengths"
}
verify_ubi() {
    if [ -f /sys/class/ubi/ubi0/mtd_num ]; then
        [ "$(cat /sys/class/ubi/ubi0/mtd_num)" = "$u" ] || fail "ubi0 belongs to another MTD"
    else
        ./bin/ubiattach /dev/ubi_ctrl -d 0 -m "$u" -O 2048 || fail "UBI attach failed"
    fi
    for f in /dev/ubi0_0 /dev/ubi0_1; do
        t=0
        while [ ! -c "$f" ] && [ "$t" -lt 10 ]; do sleep 1; t=$((t+1)); done
        [ -c "$f" ] || fail "missing $f"
    done
    [ "$(cat /sys/class/ubi/ubi0_0/name)" = rootfs ] &&
    [ "$(cat /sys/class/ubi/ubi0_0/type)" = static ] &&
    [ "$(cat /sys/class/ubi/ubi0_0/data_bytes)" = @ROOTSIZE@ ] &&
    [ "$(cat /sys/class/ubi/ubi0_1/name)" = rootfs_data ] &&
    [ "$(cat /sys/class/ubi/ubi0_1/type)" = dynamic ] || fail "UBI volume table mismatch"
    [ "$(hash_file /dev/ubi0_0)" = @ROOT@ ] || fail "rootfs readback SHA256 mismatch"
    [ "$(cat /sys/class/ubi/ubi0_0/corrupted)" = 0 ] || fail "static volume marked corrupt"
    # First mount initializes the empty dynamic volume. Test the real overlay medium.
    mkdir -p /tmp/d840n-overlay-check
    mount -t ubifs ubi0:rootfs_data /tmp/d840n-overlay-check || fail "UBIFS mount failed"
    mkdir -p /tmp/d840n-overlay-check/upper /tmp/d840n-overlay-check/work
    sync
    umount /tmp/d840n-overlay-check || fail "UBIFS unmount failed"
    ./bin/ubidetach /dev/ubi_ctrl -d 0 || fail "UBI detach failed"
    echo 'NAND VERIFIED: kernel1 + rootfs hash + writable UBIFS'
}
lock=/tmp/d840n-flash.lock
mkdir "$lock" || fail "another installer is active"
trap 'rmdir "$lock"' 0
check
case "${1:-check}" in
    check)
        unattached; stock_kernel0
        if ! kernel_matches; then stock_kernel1; fi
        echo 'CHECK OK (no flash writes)'
        ;;
    kernel)
        unattached; stock_kernel0
        if ! kernel_matches; then
            stock_kernel1
            ./bin/flash_erase "/dev/mtd$k" 0 0 || fail "kernel erase failed"
            ./bin/nandwrite -p "/dev/mtd$k" kernel1.bin || fail "kernel write failed"
            sync
        fi
        kernel_matches || fail "kernel1 readback mismatch"
        echo 'KERNEL1 VERIFIED'
        ;;
    ubi)
        unattached
        kernel_matches || fail "kernel1 is not verified"
        stock_kernel0
        ./bin/ubiformat "/dev/mtd$u" -s 2048 -O 2048 -y -f rootfs.ubi || fail "UBI write failed"
        sync
        verify_ubi
        ;;
    verify)
        kernel_matches || fail "kernel1 readback mismatch"
        verify_ubi
        ;;
    *) fail "use check, kernel, ubi, or verify";;
esac
'''

def check(condition, why):
    if not condition:
        raise ValueError(why)

PACKAGES = {
    "nand-utils": "9bd1bfb0b3880a003bc25b5db52f7bae274eec62cd6a6b86565a6569c099d476",
    "ubi-utils": "5a5d56745056422a4c358392816ee86f04e61593eee80b1f890f56dbd6a6e577",
}

def cache_tools(directory):
    directory.mkdir(exist_ok=True)
    for pkg, digest in PACKAGES.items():
        path = directory / (pkg + "_2.2.1-r1_aarch64_cortex-a53.ipk")
        with urllib.request.urlopen(FEED + path.name, timeout=90) as response:
            data = response.read()
        check(hashlib.sha256(data).hexdigest() == digest, "Unexpected package: " + pkg)
        path.write_bytes(data)

def member(blob, basename):
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:*") as archive:
        items = [m for m in archive if m.isfile() and Path(m.name).name == basename]
        check(len(items) == 1, "Missing or ambiguous package member " + basename)
        return archive.extractfile(items[0]).read()

def tools(directory, cache):
    directory.mkdir()
    required = {"flash_erase", "nandwrite", "ubiformat", "ubiattach", "ubidetach"}
    for pkg in ("nand-utils", "ubi-utils"):
        name = pkg + "_2.2.1-r1_aarch64_cortex-a53.ipk"
        blob = (cache / name).read_bytes()
        check(hashlib.sha256(blob).hexdigest() == PACKAGES[pkg], "Package hash: " + pkg)
        with tarfile.open(fileobj=io.BytesIO(member(blob, "data.tar.gz")), mode="r:*") as ar:
            for m in ar:
                fname = Path(m.name).name
                if fname in required and m.isfile():
                    binary = ar.extractfile(m).read()
                    check(binary[:6] == b"\x7fELF\x02\x01" and binary[18:20] == b"\xb7\0",
                          "Tool architecture mismatch: " + fname)
                    tool = directory / fname
                    tool.write_bytes(binary)
                    tool.chmod(0o755)
                    required.remove(fname)
    check(not required, "Missing tools: " + ", ".join(sorted(required)))

def backup_hashes(folder):
    folder = folder.resolve()
    records = json.loads((folder / "manifest.json").read_text())["partitions"]
    check(len(records) == len(LAYOUT), "Incomplete OEM backup")
    offset = 0
    result = {}
    for r, (name, mib) in zip(records, LAYOUT):
        f = (folder / r["file"]).resolve()
        size = mib << 20
        check(f.parent == folder and r["name"] == name and r["offset"] == offset
              and r["size"] == size and f.stat().st_size == size, "Backup geometry: " + name)
        digest = pack.hashfile(f)
        check(digest == r["sha256"], "OEM backup hash: " + name)
        if name in ("kernel0", "kernel1", "parameter tags"):
            check(r["bad_blocks"] == 0, "Bad block in " + name)
            result[name] = digest
            if name == "kernel1":
                result["donor"] = f
        offset += size
    print("OEM backup verified:", folder, flush=True)
    return result

def installer_fit(work, src, inner, output):
    data = {role:work / (role + ".data") for role in ("kernel", "ramdisk", "fdt")}
    for role, path in data.items():
        pack.fit_part(src, role, path)
    dt = work / "install.dtb"
    pack.prepare_dts(data["fdt"], dt)
    prod = work / "production.dtb"
    pack.fit_part(inner, "fdt", prod)
    comparison = work / "inner-kernel"
    pack.fit_part(inner, "kernel", comparison)
    check(comparison.read_bytes() == data["kernel"].read_bytes(), "Inner kernel differs from storage FIT")
    check(prod.read_bytes() == dt.read_bytes(), "Production DT does not match approved layout")
    slot = "/soc/spi@10d0f000/flash@0/partitions/partition@2200000"
    virtual = "/ubi-concat/partitions/partition@0"
    pack.run("fdtput", "-d", dt, slot, "read-only")
    pack.run("fdtput", "-t", "s", dt, virtual, "label", "istore-install")
    pack.run("fdtput", "-t", "s", dt, "/", "d840n-install-profile", "d840n-oem-196-v1")
    check("read-only" not in pack.children(dt, slot, "-p"), "Slot still read-only")
    pack.make_fit(work, data["ramdisk"], dt, data["kernel"], output)

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--backup", type=Path, required=True, help="Your own complete OEM backup")
    cli.add_argument("--images", type=Path, required=True, help="delivery directory from rebuild-storage.sh")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    base = args.images.resolve()
    src = base / "d840n-storage-ro.itb"
    inner = base / "d840n-nand-inner.itb"
    ubi = base / "d840n-rootfs.ubi"
    sq = base / "d840n-root.squashfs"
    out = args.out.resolve()
    check(not out.exists(), "Choose a new --out directory")
    expected = {}
    for line in (base/"SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        check(name not in expected, "Duplicate manifest entry")
        expected[name] = digest
    for path in (src, inner, ubi, sq):
        check(pack.hashfile(path) == expected[path.name], "Build digest mismatch: " + path.name)
    root_hash = expected[sq.name]
    pack.read_rootfs(ubi, root_hash, sq.stat().st_size)
    stock = backup_hashes(args.backup)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".d840n-install-", dir=out.parent) as tmp:
        work = Path(tmp)
        publish = work / "result"
        stage = publish / "d840n-flash"
        stage.mkdir(parents=True)
        fit = publish / "d840n-install-ram.itb"
        installer_fit(work, src, inner.resolve(), fit)
        tools(stage / "bin", base / "tools")
        slot = stage / "kernel1.bin"
        original = stock["donor"].read_bytes()
        fit_size, configs = fit_info(original, 480)
        check(fit_size <= int.from_bytes(original[0x58:0x5c], "little") and
              set(configs.get("conf@133", {})) == {"kernel", "fdt", "ramdisk"},
              "Expected original SK-D840N kernel1 FIT at offset 480")
        pack.wrap(stock["donor"], inner, slot)
        wrapped = slot.read_bytes()
        shutil.copyfile(ubi, stage / "rootfs.ubi")
        tail = b"\xff" * (-len(wrapped) % 2048)
        tokens = {"@STOCK0@":stock["kernel0"], "@STOCK1@":stock["kernel1"],
                  "@NPAGES@":str((len(wrapped) + len(tail)) // 2048),
                  "@PADHASH@":hashlib.sha256(wrapped + tail).hexdigest(), "@ROOT@":root_hash,
                  "@TAGS@":stock["parameter tags"], "@SLOT@":pack.hashfile(slot), "@UBI@":expected[ubi.name],
                  "@SLOTSIZE@":str(len(wrapped)), "@UBISIZE@":str(ubi.stat().st_size),
                  "@ROOTSIZE@":str(sq.stat().st_size)}
        sh = SH
        for key, value in tokens.items():
            check(key in sh, "Missing installer placeholder " + key)
            sh = sh.replace(key, value)
        script = stage / "install.sh"
        script.write_text(sh, encoding="ascii")
        subprocess.run(["sh", "-n", str(script)], check=True)
        paths = sorted(p for p in stage.rglob("*") if p.is_file())
        (stage / "SHA256SUMS").write_text("".join(
            f"{pack.hashfile(p)}  {p.relative_to(stage)}\n" for p in paths))
        subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=stage, check=True)
        print("Installer FIT:", fit.stat().st_size, "bytes  SHA256", pack.hashfile(fit))
        os.rename(publish, out)
    print("INSTALLER READY:", out)

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, tarfile.TarError) as error:
        sys.exit("Preparation stopped: " + str(error))
