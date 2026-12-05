#!/usr/bin/env bash
# Build the public storage profile on Linux, independently of a running router.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
work=${1:?Supply an empty Linux build directory}
mkdir -p "$work"
cd "$work"
[[ -z $(ls -A) ]] || { echo 'Choose an empty build directory' >&2; exit 1; }
board=b13463311c883b873fd3545ee6d270f066ceb585
tag=skd840n_73_initramfs_104_45854981835
assets=https://github.com/woodnaonly/zx279133-ponwrt-build/releases/download/$tag
fetch() {
    curl --fail --location --silent --show-error --retry 3 "$1" -o "$2"
    printf '%s  %s\n' "$3" "$2" | sha256sum -c -
}
cp "$src"/{make-userspace.py,add-nikki.py,board-setup.py} .
git init -q board
git -C board fetch -q --depth 1 https://github.com/woodnaonly/zx279133-ponwrt-build.git "$board"
git -C board checkout -q --detach FETCH_HEAD
[[ $(git -C board rev-parse HEAD) == "$board" ]]
fetch "$assets/immortalwrt-zte-zx279133-skyworth_sk-d840n-initramfs.itb" board.itb ace9cd48c6ad5525ebd90fa9e0873a52603d2ae28f6b773b9db4b2b741892755
fetch "$assets/immortalwrt-zte-zx279133-rootfs.cpio.gz" board.cpio.gz d914b8b13b22aa2c10c29c53391b29630e7d673217ee6c20de6bb83845f2fb7f
fetch https://fw.koolcenter.com/iStoreOS/armsr/istoreos-24.10.8-2026073111-armsr-squashfs-combined-efi.img.gz istore-arm64.img.gz 361c7b1657422a1217d74fbcd3aeb09c56dcea40503a46d35494a45b5feeeefb
curl -fLsS --retry 3 https://github.com/nikkinikki-org/OpenWrt-nikki/releases/download/v1.26.2/nikki_aarch64_generic-openwrt-24.10.tar.gz -o nikki-feed.tar.gz
sha256sum -c "$src/nikki-feed.sha256"
mkdir board-root kernel-out
(cd board-root && gzip -dc ../board.cpio.gz | cpio -idmu --quiet)
# The distribution appends a non-gzip footer to the verified gzip stream.
rc=0; gzip -dc istore-arm64.img.gz > istore-arm64.img || rc=$?
[[ $rc == 0 || $rc == 2 ]]
unsquashfs -no-progress -offset 134479872 -d official-root istore-arm64.img
python3 make-userspace.py libatomic1
python3 add-nikki.py
python3 board-setup.py
python3 "$src/public_defaults.py" root test-root
bash "$src/storage-kernel.sh"
python3 "$src/storage.py" "$PWD"
