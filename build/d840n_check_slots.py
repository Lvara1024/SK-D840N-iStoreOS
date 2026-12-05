"""Read-only inspection of a SK-D840N backup produced by d840n_backup_padbad.py."""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

LAYOUT = [
    ("boot", 2), ("kernel0", 32), ("kernel1", 32), ("others", 6),
    ("parameter tags", 4), ("usercfg", 8), ("middleware", 4), ("wlan", 4),
    ("phoneapp0", 2), ("phoneapp1", 2), ("osgi0", 30), ("osgi1", 30),
    ("plugin_data", 96), ("awifi", 4),
]
MAGIC = bytes.fromhex("d00dfeed")

def fit_info(raw, base):
    _, total, so, st, _, version, _, _, names_size, struct_size = struct.unpack_from(">10I", raw, base)
    if not (version >= 17 and 40 <= total <= len(raw) - base and
            so + struct_size <= total and st + names_size <= total):
        raise ValueError("FDT bounds or version")
    pos = base + so
    end = pos + struct_size
    names = raw[base + st:base + st + names_size]
    stack = []
    configs = {}
    images = set()
    while pos + 4 <= end:
        tag = struct.unpack_from(">I", raw, pos)[0]
        pos += 4
        if tag == 1:
            z = raw.index(0, pos, end)
            stack.append(raw[pos:z].decode("ascii"))
            pos = base + ((z + 1 - base + 3) & ~3)
            if len(stack) == 3:
                if stack[1] == "configurations":
                    configs[stack[2]] = {}
                if stack[1] == "images":
                    images.add(stack[2])
        elif tag == 2:
            if not stack:
                raise ValueError("FDT node nesting")
            stack.pop()
        elif tag == 3:
            length, nameoff = struct.unpack_from(">II", raw, pos)
            pos += 8
            if pos + length > end or nameoff >= names_size:
                raise ValueError("FDT property bounds")
            name = names[nameoff:names.index(0, nameoff)].decode("ascii")
            if len(stack) == 3 and stack[1] == "configurations" and name in ("kernel", "ramdisk", "fdt"):
                configs[stack[2]][name] = raw[pos:pos+length].split(b"\0")[0].decode("ascii")
            pos += (length + 3) & ~3
        elif tag == 9 and not stack:
            if not any(c.get("kernel") in images for c in configs.values()):
                raise ValueError("not a kernel FIT")
            return total, configs
        elif tag != 4:
            raise ValueError("unknown FDT token")
    raise ValueError("truncated FDT")

def inspect_slot(name, path):
    raw = path.read_bytes()
    offset = raw.find(MAGIC)
    while offset >= 0:
        try:
            size, configs = fit_info(raw, offset)
        except (ValueError, struct.error):
            offset = raw.find(MAGIC, offset + len(MAGIC))
            continue
        selected = configs.get("conf@133")
        detail = ("conf@133 " + ", ".join(k + "=" + v for k, v in selected.items())
                  if selected is not None else "configs=" + ", ".join(configs))
        print(f"{name}: FIT offset=0x{offset:x} fdt_totalsize=0x{size:x} {detail}")
        return
    state = "all FF" if raw.count(255) == len(raw) else "no recognized kernel FIT"
    print(f"{name}: {state}")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path,
                        help="Specific backup directory or manifest.json (default: most recent completed backup)")
    args = parser.parse_args()
    target = args.folder
    if target is None:
        parent = Path.home() / "Documents" / "D840N-backups"
        target = max(parent.glob("D840N-OEM-*/manifest.json"),
                     key=lambda p: p.stat().st_mtime_ns, default=None)
        if target is None:
            raise ValueError(f"No completed manifest in {parent}. Supply the backup directory.")
    manifest = target / "manifest.json" if target.is_dir() else target
    root = manifest.resolve().parent
    records = json.loads(manifest.read_text(encoding="utf-8"))["partitions"]
    if len(records) != len(LAYOUT):
        raise ValueError("Expected 14 partition records")
    offset = 0
    slots = {}
    bad = []
    for record, (name, mib) in zip(records, LAYOUT):
        size = mib << 20
        path = (root / record["file"]).resolve()
        if (path.parent != root or record["name"] != name or record["size"] != size or
                record["offset"] != offset or path.stat().st_size != size):
            raise ValueError("Layout or file length mismatch: " + name)
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for data in iter(lambda: stream.read(1 << 20), b""):
                digest.update(data)
        if digest.hexdigest() != record["sha256"]:
            raise ValueError("SHA-256 mismatch: " + name)
        if record.get("bad_blocks", 0):
            bad.append(f"{name}={record['bad_blocks']}")
        if name in ("kernel0", "kernel1"):
            slots[name] = path
        offset += size
    print(f"BACKUP OK: 14 partitions, {offset} bytes, all sizes and SHA-256 verified")
    print("Recorded bad blocks:", ", ".join(bad) or "none")
    for name, path in slots.items():
        inspect_slot(name, path)

if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, TypeError, struct.error) as e:
        sys.exit("Inspection failed: " + str(e))
