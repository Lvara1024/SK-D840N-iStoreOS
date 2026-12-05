#!/bin/bash
# Rebuild on an isolated Linux/amd64 machine with apt, Python requests and GNU tools.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
work=${1:?Give a new empty build directory}; mkdir -p "$work"; cd "$work"
[ -z "$(ls -A)" ] || { echo 'Choose an empty build directory.' >&2; exit 1; }
cp "$src"/{build-kernel.sh,finish-image.sh,make-userspace.py,add-nikki.py,board-setup.py,public_defaults.py,vm-test.py,guest-check.sh} .
fetch_tree() { mkdir "$3"; curl -fLsS --retry 2 "https://codeload.github.com/$1/tar.gz/$2" -o "$3.tgz"; tar -xzf "$3.tgz" --strip-components=1 -C "$3"; }
fetch_tree woodnaonly/zx279133-ponwrt-build b13463311c883b873fd3545ee6d270f066ceb585 board
fetch_tree cnjn/ImmortalWrt 31e2ac4ded9c8896c7aefd3dcb9a46ef77440fbd soc
(cd board && python3 tools/prepare-sk-kernel-73.py --tree linux-7.3.4 --version 7.3.4 --openwrt ../soc --report ../provenance.json && sh tools/apply-sk-overlay-73.sh linux-7.3.4)
cp -a board/overlays/. soc/; cp -a board/overlays-73/. soc/
rbase=https://github.com/woodnaonly/zx279133-ponwrt-build/releases/download/skd840n_73_initramfs_104_45854981835
fit=immortalwrt-zte-zx279133-skyworth_sk-d840n-initramfs.itb; cpio=immortalwrt-zte-zx279133-rootfs.cpio.gz
curl -fLsS --retry 2 "$rbase/$fit" -o "$fit"; curl -fLsS --retry 2 "$rbase/$cpio" -o "$cpio"
echo "ace9cd48c6ad5525ebd90fa9e0873a52603d2ae28f6b773b9db4b2b741892755  $fit" | sha256sum -c -
echo "d914b8b13b22aa2c10c29c53391b29630e7d673217ee6c20de6bb83845f2fb7f  $cpio" | sha256sum -c -
mkdir board-root kernel-out; (cd board-root && gzip -dc "../$cpio" | cpio -idmu --quiet)
dumpimage -T flat_dt -p 0 -o ref.gz "$fit"; gzip -dc ref.gz > reference-Image; board/linux-7.3.4/scripts/extract-ikconfig reference-Image > reference.config
sbase=https://fw.koolcenter.com/iStoreOS/armsr; image=istoreos-24.10.8-2026073111-armsr-squashfs-combined-efi.img.gz
curl -fLsS --retry 2 "$sbase/$image" -o istore-arm64.img.gz
echo '361c7b1657422a1217d74fbcd3aeb09c56dcea40503a46d35494a45b5feeeefb  istore-arm64.img.gz' | sha256sum -c -
# The verified distribution image carries a footer following the gzip member.
set +e; gzip -dc istore-arm64.img.gz > istore-arm64.img; code=$?; set -e; [[ "$code" = 0 || "$code" = 2 ]]
unsquashfs -no-progress -offset 134479872 -d official-root istore-arm64.img
nurl=https://github.com/nikkinikki-org/OpenWrt-nikki/releases/download/v1.26.2/nikki_aarch64_generic-openwrt-24.10.tar.gz
curl -fLsS --retry 2 "$nurl" -o nikki-feed.tar.gz
sha256sum -c "$src/nikki-feed.sha256"
python3 make-userspace.py;python3 add-nikki.py;python3 board-setup.py; python3 public_defaults.py root test-root
CONFIG_ONLY=1 bash build-kernel.sh
bash finish-image.sh
