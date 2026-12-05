"""Offline validation of a public-profile build. Reports paths/categories without printing credentials."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tarfile
import tempfile
import zlib

import d840n_package_boot as boot


def inventory(cpio):
    data = gzip.decompress(cpio)
    pos = 0
    files = {}
    while pos < len(data):
        if data[pos:pos+6] != b"070701":
            boot.require(not any(data[pos:]), "Unsupported trailing initramfs data")
            break
        fields = [int(data[pos+6+i*8:pos+14+i*8], 16) for i in range(13)]
        length, namesize = fields[6], fields[11]
        name = data[pos+110:pos+109+namesize].decode().removeprefix("./")
        pos = (pos + 110 + namesize + 3) & ~3
        boot.require(pos + length <= len(data), "Short cpio entry")
        payload = data[pos:pos+length]
        pos = (pos + length + 3) & ~3
        if name == "TRAILER!!!":
            boot.require(not any(data[pos:]), "Extra cpio archives require manual review")
            break
        if name == ".":
            continue
        boot.require(name and not name.startswith("/") and ".." not in PurePosixPath(name).parts and name not in files,
                     "Unsafe or duplicate archive path")
        files[name] = (fields[1], payload)
    return files


def credentials(name, data):
    path = PurePosixPath(name)
    keyname = re.fullmatch(r"(authorized_keys2?|known_hosts|id_rsa|id_ed25519|id_ecdsa|.*host_key|.*\.p12|.*\.key|.*\.ppk|machine-id|random.seed|urandom.seed|\.ash_history|\.bash_history)", path.name)
    boot.require(not keyname, "Identity/key path: " + name)
    boot.require(not name.startswith(("root/.ssh/", "overlay/", "etc/nikki/profiles/", "etc/nikki/subscriptions/")),
                 "Private configuration path: " + name)
    boot.require(not re.search(rb"-----BEGIN (?:[A-Z0-9 ]* )?PRIVATE KEY-----[\r\n]+[A-Za-z0-9+/=]{20}", data),
                 "Private key content: " + name)
    if name.startswith(("etc/", "root/")):
        boot.require(not re.search(rb"(?i)(?:ss|ssr|vmess|vless|trojan|hysteria2|tuic)://[a-z0-9+/%@_.:-]{8,}|(?:ssh-ed25519|ssh-rsa) [A-Za-z0-9+/]{32,}", data),
                     "Proxy URI or SSH authorization: " + name)


def check_kernel_config(kernel):
    marker = b"IKCFG_ST"
    start = kernel.find(marker + b"\x1f\x8b\x08")
    boot.require(start >= 0, "Missing embedded kernel configuration")
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    config = set(decoder.decompress(kernel[start + len(marker):]).decode().splitlines())
    boot.require(decoder.eof and decoder.unused_data.startswith(b"IKCFG_ED"), "Invalid embedded configuration")

    versions = [v for v in ("public1", "public2", "public3") if f'CONFIG_LOCALVERSION="-d840n-{v}"' in config]
    boot.require(len(versions) == 1, "Unknown SK-D840N kernel profile")
    suffix = versions[0]
    boot.require(f"Linux version 7.3.4-d840n-{suffix} ".encode() in kernel, "Unexpected kernel release")
    for option in ("USB_XHCI_HCD", "USB_XHCI_PLATFORM", "USB_STORAGE", "BLK_DEV_SD"):
        boot.require(f"CONFIG_{option}=y" in config, "Missing built-in " + option)
    mode = "m" if suffix == "public1" else "y"
    for option in ("FAT_FS", "VFAT_FS", "NLS_CODEPAGE_437", "NLS_ISO8859_1", "NLS_UTF8"):
        boot.require(f"CONFIG_{option}={mode}" in config, "Unexpected kernel setting: " + option)
    if suffix == "public3":
        boot.require({"CONFIG_TUN=y", "CONFIG_WIREGUARD=y"} <= config, "Missing built-in VPN support")
    return suffix


def check_plugin_support(tree):
    sections = (tree / "usr/lib/opkg/status").read_text().strip().split("\n\n")
    packages = {}
    for section in sections:
        fields = dict(line.split(": ", 1) for line in section.splitlines() if ": " in line and not line.startswith(" "))
        packages[fields["Package"]] = fields
    provider = packages["d840n-kernel-features"]
    boot.require(provider["Version"] == "7.3.4-d840n-public3-1" and
                 provider["Status"].split()[-1] == "installed" and
                 set(provider["Provides"].split(", ")) == {"kmod-tun", "kmod-wireguard"},
                 "Incorrect built-in capability declarations")
    lib = tree / "lib/libatomic.so.1"
    boot.require(packages["libatomic1"]["Status"].split()[-1] == "installed" and lib.is_symlink() and
                 lib.resolve().is_relative_to(tree) and lib.read_bytes().startswith(b"\x7fELF"),
                 "Missing libatomic runtime")


def audit(base, installer):
    from d840n_build_vfat import RELEASE
    sq = base/"d840n-root.squashfs"
    root = boot.read_rootfs(base/"d840n-rootfs.ubi", boot.hashfile(sq), sq.stat().st_size)
    boot.require(root == sq.read_bytes(), "UBI and standalone SquashFS differ")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        tree = work/"squash"
        boot.run("unsquashfs", "-no-progress", "-d", tree, sq, stdout=subprocess.DEVNULL)
        root_entries = {}
        for p in tree.rglob("*"):
            st = p.lstat()
            name = p.relative_to(tree).as_posix()
            payload = os.readlink(p).encode() if stat.S_ISLNK(st.st_mode) else p.read_bytes() if stat.S_ISREG(st.st_mode) else b""
            if stat.S_ISREG(st.st_mode):
                credentials(name, payload)
            root_entries[name] = (st.st_mode, payload)
        boot.require(b"root:!:" in root_entries["etc/shadow"][1].splitlines()[0], "Unexpected initial root credential")
        nikki = root_entries["etc/config/nikki"][1]
        for value in (b"option 'profile' ''", b"option 'api_listen' '127.0.0.1:9090'", b"option 'enabled' '0'"):
            boot.require(value in nikki, "Review Nikki configuration")
        boot.require(b"config subscription " not in nikki, "Subscription exists")
        variants = [("maintenance-ro","full"), ("storage-ro","full"), ("rehearsal","ram"), ("nand-inner","nand")]
        fits = [(base/("d840n-"+name+".itb"), kind) for name, kind in variants]
        if installer:
            fits.append((installer.resolve(),"full"))
        kernel_digest = None
        for fit, kind in fits:
            for role in ("kernel", "fdt", "ramdisk"):
                boot.fit_part(fit, role, work/role)
            kernel = gzip.decompress((work/"kernel").read_bytes())
            digest = hashlib.sha256(kernel).digest()
            boot.require(kernel[56:60] == b"ARM\x64" and kernel_digest in (None, digest), "Kernels differ")
            if kernel_digest is None:
                profile = check_kernel_config(kernel)
                if profile == "public3":
                    check_plugin_support(tree)
            kernel_digest = digest
            dts = subprocess.check_output(["dtc","-q","-q","-q","-I","dtb","-O","dts",work/"fdt"])
            boot.require(not re.search(rb"(?im)^\s*(?:local-mac-address|mac-address|serial-number|loid|password)\s*=", dts),
                         "Device identity in DTB")
            entries = inventory((work/"ramdisk").read_bytes())
            if kind == "full":
                boot.require(entries == root_entries, "Initramfs differs from SquashFS: " + fit.name)
            else:
                required = {"dev", "dev/console", "init"} | ({"root.squashfs"} if kind == "ram" else set())
                boot.require(set(entries) == required and entries["init"][1].startswith(b"\x7fELF"), "Early initramfs contents")
                if kind == "ram":
                    boot.require(entries["root.squashfs"][1] == root, "Rehearsal rootfs differs")
            print(f"{fit.name}: kernel, DTB and initramfs OK")
        if profile == "public1":
            with tarfile.open(base/"d840n-vfat.tar.gz") as bundle:
                bundle.extractall(work,filter="data")
            stage = work/"d840n-vfat"
            boot.run("sha256sum","-c","SHA256SUMS",cwd=stage)
            for ko in stage.glob("*.ko"):
                vermagic = boot.output("/usr/sbin/modinfo","-F","vermagic",ko)
                boot.require(vermagic.split()[0] == RELEASE, "Wrong module ABI: " + ko.name)
        print("Rootfs and UBI OK;",len(root_entries),"filesystem entries checked")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("delivery", type=Path)
    parser.add_argument("--installer", type=Path)
    args = parser.parse_args()
    audit(args.delivery.resolve(), args.installer)
