"""Assemble the SK-D840N maintenance, rehearsal and NAND images in a Linux build tree."""
from pathlib import Path
import gzip
import os
import shutil
import stat
import subprocess
import sys

import d840n_package_boot as boot
from d840n_backup_padbad import LAYOUT
from d840n_prepare_install import cache_tools
from public_defaults import sanitize_dtb

PARTITIONS = "/soc/spi@10d0f000/flash@0/partitions"
MIB = 1024 * 1024
DEVICES = [("console", 0o600, 5, 1), ("tty", 0o666, 5, 0), ("tty0", 0o660, 4, 0),
           ("tty1", 0o660, 4, 1), ("null", 0o666, 1, 3), ("zero", 0o666, 1, 5),
           ("random", 0o666, 1, 8), ("urandom", 0o666, 1, 9)]


def maintenance_dtb(board_fit, dt):
    boot.run("dumpimage", "-T", "flat_dt", "-p", 1, "-o", dt, board_fit, stdout=subprocess.DEVNULL)
    boot.require("skyworth,sk-d840n" in boot.output("fdtget", dt, "/", "compatible").split(), "Wrong board")
    old = {}
    for part in boot.children(dt, PARTITIONS):
        path = PARTITIONS + "/" + part
        old[boot.output("fdtget", dt, path, "label")] = boot.numbers(dt, path, "reg")
        boot.require(not boot.children(dt, path) and not {"phandle", "linux,phandle"} & set(boot.children(dt, path, "-p")),
                     "Referenced partition in upstream DT")
    expected = {"boot": (0, 2), "kernel": (2, 8), "dtb": (10, 1), "parameter tags": (11, 4), "root": (15, 241)}
    boot.require(old == {k: [a*MIB, s*MIB] for k, (a, s) in expected.items()}, "Unknown upstream layout")
    for alias in boot.children(dt, "/aliases", "-p"):
        if alias.startswith("mtd") and alias[3:].isdigit():
            boot.require(boot.output("fdtget", dt, "/aliases", alias).startswith(PARTITIONS + "/"), "Unexpected alias")
            boot.run("fdtput", "-d", dt, "/aliases", alias)
    for child in boot.children(dt, PARTITIONS):
        boot.run("fdtput", "-r", dt, PARTITIONS + "/" + child)
    end = 256 * MIB
    for name, mib in reversed(LAYOUT):
        size = mib * MIB
        end -= size
        path = PARTITIONS + "/partition@" + format(end, "x")
        boot.run("fdtput", "-c", dt, path)
        boot.run("fdtput", "-t", "s", dt, path, "label", name)
        boot.run("fdtput", "-t", "x", dt, path, "reg", format(end, "x"), format(size, "x"))
        boot.run("fdtput", dt, path, "read-only")
    boot.require(end == 0, "Incomplete OEM table")
    paths = [PARTITIONS + "/" + c for c in boot.children(dt, PARTITIONS)]
    boot.require([boot.output("fdtget", dt, p, "label") for p in paths] == [n for n, _ in LAYOUT], "Wrong MTD order")
    boot.require(all("read-only" in boot.children(dt, p, "-p") for p in paths), "Writable maintenance partition")
    sanitize_dtb(dt)


def storage_dtb(maintenance, dt):
    shutil.copyfile(maintenance, dt)
    def handles(node):
        values = set()
        for key in ("phandle", "linux,phandle"):
            if key in boot.children(dt, node, "-p"):
                values.update(boot.numbers(dt, node, key))
        for child in boot.children(dt, node):
            values.update(handles(node.rstrip("/") + "/" + child))
        return values
    h = max(handles("/") | {0}) + 1
    for child in boot.children(dt, PARTITIONS):
        if int(child.split("@")[1], 16) > 92*MIB:
            boot.run("fdtput", "-r", dt, PARTITIONS + "/" + child)
    for addr, name, handle in [(2*MIB, "ubiconcat0", h), (92*MIB, "ubiconcat1", h+1)]:
        node = PARTITIONS + "/partition@" + format(addr, "x")
        boot.run("fdtput", "-t", "s", dt, node, "label", name)
        boot.run("fdtput", "-t", "x", dt, node, "phandle", format(handle, "x"))
    boot.run("fdtput", "-t", "x", dt, PARTITIONS + "/partition@5c00000", "reg", "5c00000", "a400000")
    concat = "/ubi-concat"
    parts = concat + "/partitions"
    target = parts + "/partition@0"
    for node in (concat, parts, target):
        boot.run("fdtput", "-c", dt, node)
    boot.run("fdtput", "-t", "s", dt, concat, "compatible", "mtd-concat")
    boot.run("fdtput", "-t", "x", dt, concat, "devices", format(h, "x"), format(h+1, "x"))
    boot.run("fdtput", "-t", "s", dt, parts, "compatible", "fixed-partitions")
    for key in ("#address-cells", "#size-cells"):
        boot.run("fdtput", "-t", "x", dt, parts, key, "1")
    boot.run("fdtput", "-t", "s", dt, target, "label", "ubi-probe-ro")
    boot.run("fdtput", "-t", "x", dt, target, "reg", "0", "c400000")
    boot.run("fdtput", dt, target, "read-only")


def register_kernel_features(root, build):
    release = (build / "include/config/kernel.release").read_text().strip()
    config = set((build / ".config").read_text().splitlines())
    boot.require(release == "7.3.4-d840n-public3" and {"CONFIG_TUN=y", "CONFIG_WIREGUARD=y"} <= config,
                 "Cannot register features absent from the release kernel")
    package = "d840n-kernel-features"
    manifest = Path("usr/share/d840n/kernel-features")
    (root / manifest.parent).mkdir(parents=True, exist_ok=True)
    (root / manifest).write_text(f"{release}\nCONFIG_TUN=y\nCONFIG_WIREGUARD=y\n")

    database = root / "usr/lib/opkg"
    control = (f"Package: {package}\nVersion: {release}-1\nArchitecture: aarch64_cortex-a53\n"
               "Provides: kmod-tun, kmod-wireguard\nEssential: yes\n"
               "Description: TUN/TAP and WireGuard built into the SK-D840N kernel\n")
    (database / "info" / (package + ".control")).write_text(control)
    (database / "info" / (package + ".list")).write_text(f"/{manifest}\n")
    with (database / "status").open("a") as f:
        f.write(control + "Status: install ok installed\n\n")


def filesystems(root, work, delivery):
    (root/"dev/pts").mkdir(exist_ok=True)
    for name, mode, major, minor in DEVICES:
        path = root/"dev"/name
        os.mknod(path, stat.S_IFCHR | mode, os.makedev(major, minor))
        path.chmod(mode)
    ramdisk = work/"userspace.cpio.gz"
    # Keep the same device metadata for both packers in this fakeroot session.
    with ramdisk.open("xb") as stream:
        boot.run("bash", "-euo", "pipefail", "-c",
                 "LC_ALL=C find . -print0 | LC_ALL=C sort -z | cpio --null --quiet -o -H newc --owner=0:0 | gzip -n -6",
                 cwd=root, stdout=stream)
    sq = delivery/"d840n-root.squashfs"
    boot.run("mksquashfs", root, sq, "-noappend", "-all-root", "-no-xattrs", "-comp", "xz",
             "-b", "131072", "-processors", "4", "-no-progress")
    (work/"volumes.ini").write_text(f"""[root]
mode=ubi
image={sq}
vol_id=0
vol_type=static
vol_name=rootfs

[data]
mode=ubi
vol_id=1
vol_type=dynamic
vol_name=rootfs_data
vol_size=8MiB
vol_flags=autoresize
""")
    ubi = delivery/"d840n-rootfs.ubi"
    boot.run("ubinize", "-o", ubi, "-p", boot.PEB, "-m", boot.PAGE, "-s", boot.PAGE, "-O", boot.PAGE, work/"volumes.ini")
    root_image = boot.read_rootfs(ubi, boot.hashfile(sq), sq.stat().st_size)
    return ramdisk, root_image


def main(base):
    os.environ["PATH"] += os.pathsep + "/usr/sbin"
    work = base/"pack"
    delivery = base/"delivery"
    work.mkdir()
    delivery.mkdir()
    kernel = work/"Image.gz"
    image = (base/"kernel-out/arch/arm64/boot/Image").read_bytes()
    boot.require(image[56:60] == b"ARM\x64" and 0x84000000 + max(int.from_bytes(image[16:24], "little"), len(image)) < 0x89000000,
                 "Wrong Image architecture or memory span")
    kernel.write_bytes(gzip.compress(image, compresslevel=9, mtime=0))
    maintenance, probe, prod = (work/n for n in ("maintenance.dtb", "storage.dtb", "nand.dtb"))
    maintenance_dtb(base/"board.itb", maintenance)
    storage_dtb(maintenance, probe)
    boot.prepare_dts(probe, prod)
    userspace = base / "test-root"
    register_kernel_features(userspace, base / "kernel-out")
    feeds = userspace / "etc/opkg/distfeeds.conf"
    feeds.write_text(feeds.read_text().replace("https://mirrors.cernet.edu.cn/openwrt/",
                                               "https://downloads.openwrt.org/"))
    rd, root = filesystems(userspace, work, delivery)
    (work/"early-init.c").write_text(boot.INIT_SOURCE)
    boot.make_fit(work, rd, maintenance, kernel, delivery/"d840n-maintenance-ro.itb")
    boot.make_fit(work, rd, probe, kernel, delivery/"d840n-storage-ro.itb")
    boot.make_fit(work, boot.make_ramdisk(work, "ram", root), probe, kernel, delivery/"d840n-rehearsal.itb")
    boot.make_fit(work, boot.make_ramdisk(work, "nand", root), prod, kernel, delivery/"d840n-nand-inner.itb")
    cache_tools(delivery/"tools")
    paths = sorted(p for p in delivery.rglob("*") if p.is_file())
    (delivery/"SHA256SUMS").write_text("".join(f"{boot.hashfile(p)}  {p.relative_to(delivery)}\n" for p in paths))
    boot.run("sha256sum", "-c", "SHA256SUMS", cwd=delivery)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
