#!/usr/bin/env bash
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
work=$(pwd)
tree="$work/linux"
out="$work/kernel-out"
board="$work/board"
python3 "$board/tools/prepare-sk-kernel-73.py" --tree "$tree" --version 7.3.4 --report "$work/kernel-source.json"
sh "$board/tools/apply-sk-overlay-73.sh" "$tree"
python3 - "$tree" <<'PY'
import base64, hashlib, json, pathlib, subprocess, sys, urllib.request
tree = pathlib.Path(sys.argv[1])
blob = "d6c3c70ce9ea84b4151b9cff92187407705aaacc"
with urllib.request.urlopen("https://api.github.com/repos/fxfall/ZWRT/git/blobs/" + blob, timeout=90) as r:
    patch = base64.b64decode(json.load(r)["content"])
if hashlib.sha1(b"blob " + str(len(patch)).encode() + b"\0" + patch).hexdigest() != blob:
    raise RuntimeError("Invalid MTD concat patch")
if not (tree/"drivers/mtd/mtd_of_concat.c").exists():
    subprocess.run(["patch","--batch","--forward","--fuzz=0","-p1"], cwd=tree, input=patch, check=True)
PY
python3 "$board/tools/check-sk-mcode.py" --tree "$tree" --blob "$tree/firmware/zte/zx279133/mcode_intel.bin"
mkdir -p "$out"
cp "$src/../reference/storage.config" "$out/.config"
"$tree/scripts/config" --file "$out/.config" --set-str LOCALVERSION "-d840n-public3" \
    --enable TUN --enable WIREGUARD \
    --enable FAT_FS --enable VFAT_FS --enable NLS_CODEPAGE_437 --enable NLS_ISO8859_1 --enable NLS_UTF8
export KBUILD_BUILD_USER=builder KBUILD_BUILD_HOST=linux KBUILD_BUILD_TIMESTAMP='2026-12-05 00:00:00 +0000' KBUILD_BUILD_VERSION=1
makeargs=(-C "$tree" O="$out" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-)
make "${makeargs[@]}" olddefconfig
for sym in MTD_OF_CONCAT MTD_UBI MTD_UBI_BLOCK UBIFS_FS BLK_DEV_LOOP SQUASHFS_XZ OVERLAY_FS ZTE_ZX279133_ETH NFT_TPROXY \
    USB_XHCI_HCD USB_XHCI_PLATFORM USB_STORAGE BLK_DEV_SD FAT_FS VFAT_FS NLS_CODEPAGE_437 NLS_ISO8859_1 NLS_UTF8 TUN WIREGUARD; do
    grep -qx "CONFIG_$sym=y" "$out/.config"
done
make "${makeargs[@]}" -j"${JOBS:-$(nproc)}" Image modules
test "$(cat "$out/include/config/kernel.release")" = "7.3.4-d840n-public3"
