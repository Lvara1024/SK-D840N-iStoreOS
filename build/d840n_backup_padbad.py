"""Stream the 14 original SK-D840N partitions to this PC over one SSH session."""
import argparse
import io
import tarfile
import urllib.request
import hashlib
import ipaddress
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LAYOUT = [
    ("boot", 2), ("kernel0", 32), ("kernel1", 32), ("others", 6),
    ("parameter tags", 4), ("usercfg", 8), ("middleware", 4), ("wlan", 4),
    ("phoneapp0", 2), ("phoneapp1", 2), ("osgi0", 30), ("osgi1", 30),
    ("plugin_data", 96), ("awifi", 4),
]
FEED = "https://downloads.openwrt.org/releases/24.10.8/targets/mediatek/filogic/packages/"
IPK = "nand-utils_2.2.1-r1_aarch64_cortex-a53.ipk"

IPK_SHA256 = "9bd1bfb0b3880a003bc25b5db52f7bae274eec62cd6a6b86565a6569c099d476"

def tool_binary(cache):
    """Download once on the PC; the router needs only its SSH connection."""
    pkg = cache / IPK
    checksum = cache / (IPK + ".sha256")
    if not (pkg.is_file() and checksum.is_file()):
        print("Fetching official OpenWrt nand-utils on the PC...", flush=True)
        expected = IPK_SHA256
        with urllib.request.urlopen(FEED + IPK, timeout=45) as resp:
            data = resp.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Downloaded package checksum mismatch")
        cache.mkdir(parents=True, exist_ok=True)
        pkg.write_bytes(data)
        checksum.write_text(expected, encoding="ascii")
    data = pkg.read_bytes()
    if hashlib.sha256(data).hexdigest() != IPK_SHA256:
        raise ValueError("Cached package checksum mismatch; remove " + str(cache) + " and retry")
    def member(blob, basename):
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:*") as tar:
            items = [m for m in tar if m.isfile() and m.name.rsplit("/", 1)[-1] == basename]
            if len(items) != 1:
                raise ValueError("Expected exactly one " + basename + " in the package")
            return tar.extractfile(items[0]).read()
    binary = member(member(data, "data.tar.gz"), "nanddump")
    if binary[:6] != b"\x7fELF\x02\x01" or binary[18:20] != b"\xb7\x00":
        raise ValueError("nanddump is not a little-endian AArch64 ELF")
    return binary

def stage(binary):
    digest = hashlib.sha256(binary).hexdigest()
    # Send short ASCII lines; POSIX printf %b decodes each \0ooo byte.
    chunks = []
    for offset in range(0, len(binary), 128):
        chunk = binary[offset:offset + 128]
        chunks.append("".join(f"\\0{byte:03o}" for byte in chunk))
    encoded = "\n".join(chunks) + "\n"
    return """set -eu
umask 077
dir=$(mktemp -d /tmp/d840n-read.XXXXXX)
trap 'rm -f "$dir/nanddump" "$dir/readlog"; rmdir "$dir"' 0
while IFS= read -r chunk; do
    printf '%b' "$chunk"
done > "$dir/nanddump" <<'D840N_BINARY'
""" + encoded + """D840N_BINARY
printf '%s  %s\\n' '""" + digest + """' "$dir/nanddump" | sha256sum -c - >&2
chmod 700 "$dir/nanddump"
PATH="$dir:$PATH"
export PATH
nanddump --version >&2
nanddump --help 2>&1 | grep -q padbad || { echo 'nanddump lacks padbad support' >&2; exit 1; }
"""

REMOTE = r'''
set -eu
export LC_ALL=C
reader=nanddump
fail() { echo "$*" >&2; exit 1; }
number() {
    result=$(cat "$1") || return 1
    case "$result" in ''|*[!0-9]*) return 1;; esac
    printf '%s' "$result"
}
[ "$(wc -l < /proc/mtd)" -eq 15 ] || fail 'Expected 14 MTD partitions'
part() {
    i=$1; expected=$2; size=$3; offset=$4; mode=$5
    p=/sys/class/mtd/mtd$i
    dev=/dev/mtd$i
    [ -c "$dev" ] || fail "Missing MTD device: $dev"
    [ "$(cat "$p/name")" = "$expected" ] &&
    [ "$(number "$p/size")" = "$size" ] &&
    [ "$(number "$p/offset")" = "$offset" ] &&
    [ "$(number "$p/erasesize")" = 131072 ] || fail "Layout mismatch at mtd$i"
    bad=$(number "$p/bad_blocks") || fail "Missing bad-block counter for mtd$i"
    ecc=$(number "$p/ecc_failures") || fail "Missing ECC counter for mtd$i"
    [ "$mode" = copy ] || return 0
    printf 'PART %s %s %s\n' "$i" "$bad" "$ecc"
    nanddump --bb=padbad --omitoob "$dev" 2>"$dir/readlog" || { cat "$dir/readlog" >&2; fail "Read failed on $dev"; }
    after=$(number "$p/ecc_failures")
    [ "$after" = "$ecc" ] || fail "Uncorrectable ECC errors increased on $dev ($ecc -> $after)"
    [ "$(number "$p/bad_blocks")" = "$bad" ] || fail "Bad-block count changed for $dev"
    printf 'END %s\n' "$i"
    grep -i 'bad block at' "$dir/readlog" || :
    printf 'LOGEND\n'
}
'''
def command():
    lines = []
    offset = 0
    for i, (name, mib) in enumerate(LAYOUT):
        size = mib << 20
        lines.append(f"part {i} '{name}' {size} {offset}")
        offset += size
    return (REMOTE + "\n" + "\n".join(line + " check" for line in lines)
            + "\nprintf 'READY %s\\n' \"$reader\"\n"
            + "\n".join(line + " copy" for line in lines) + "\nprintf 'DONE\\n'\n")

def line(stream):
    data = stream.readline(1024)
    if not data.endswith(b"\n"):
        raise ValueError("Router stopped before the next backup record; see the SSH diagnostics above.")
    return data.decode("ascii").strip()

def backup(host, parent, binary):
    if not shutil.which("ssh"):
        raise ValueError("An OpenSSH client is required")
    parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(parent).free < (257 << 20):
        raise ValueError("At least 257 MiB free disk space is required")
    target = Path(tempfile.mkdtemp(prefix="D840N-OEM-", dir=parent)).resolve()
    print("Backup directory:", target, flush=True)
    # Send the shell program via stdin to avoid Windows command-line quoting
    # and length limits. SSH password prompts use the controlling terminal.
    with subprocess.Popen(["ssh", "-T", f"root@{host}", "sh", "-s"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            proc.stdin.write((stage(binary) + command()).encode("ascii"))
            proc.stdin.close()
            ready = line(proc.stdout)
            if ready != "READY nanddump":
                raise ValueError("Unexpected SSH output: " + ready)
            records = []
            offset = 0
            for i, (name, mib) in enumerate(LAYOUT):
                header = line(proc.stdout).split()
                if len(header) != 4 or header[:2] != ["PART", str(i)]:
                    raise ValueError(f"Unexpected partition header at mtd{i}")
                size = mib << 20
                bad, ecc = map(int, header[2:])
                dest = target / f"{i:02d}-{name.replace(' ', '_')}.bin"
                partial = dest.with_suffix(".partial")
                print(f"Reading {name} ({mib} MiB, {bad} bad blocks)", flush=True)
                digest = hashlib.sha256()
                remaining = size
                with partial.open("xb") as out:
                    while remaining:
                        data = proc.stdout.read(min(remaining, 1 << 17))
                        if not data:
                            raise ValueError(f"Short read on mtd{i}")
                        out.write(data)
                        digest.update(data)
                        remaining -= len(data)
                if line(proc.stdout) != f"END {i}":
                    raise ValueError(f"No successful completion for mtd{i}")
                bad_block_log = []
                while True:
                    entry = line(proc.stdout)
                    if entry == "LOGEND":
                        break
                    if "bad block at" not in entry.lower():
                        raise ValueError("Unexpected log entry on mtd" + str(i))
                    bad_block_log.append(entry)
                with partial.open("rb") as check:
                    disk = hashlib.sha256()
                    for chunk in iter(lambda: check.read(1 << 20), b""):
                        disk.update(chunk)
                if disk.digest() != digest.digest():
                    raise ValueError(f"Disk verification failed for mtd{i}")
                os.rename(partial, dest)
                records.append(dict(mtd=i, name=name, file=dest.name, offset=offset,
                                    size=size, bad_blocks=bad, bad_block_log=bad_block_log, ecc_failures_before=ecc,
                                    sha256=digest.hexdigest()))
                offset += size
            if line(proc.stdout) != "DONE" or proc.wait() != 0:
                raise ValueError("Remote backup did not complete")
        finally:
            if proc.poll() is None:
                proc.kill()
    (target / "manifest.json").write_text(json.dumps(
        dict(reader=ready[6:], oob=False, partitions=records), indent=2), encoding="utf-8")
    print("OK: 14 partitions, 268435456 bytes. Verified files and manifest in", target)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", nargs="?", type=ipaddress.IPv4Address, help="Router IPv4 address")
    parser.add_argument("--prepare-only", action="store_true", help="Cache and verify nanddump while the PC is online")
    parser.add_argument("--output", type=Path, default=Path.cwd(), help="Parent backup directory")
    args = parser.parse_args()
    try:
        if not args.host and not args.prepare_only:
            parser.error("Supply router IPv4 or --prepare-only")
        binary = tool_binary(Path(tempfile.gettempdir()) / "d840n-nand-utils-24.10.8")
        if args.prepare_only:
            print("nanddump is cached and verified. The PC can now connect directly to the router.")
        else:
            backup(args.host, args.output, binary)
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit("Backup incomplete: " + str(error))
