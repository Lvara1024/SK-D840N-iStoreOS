"""Remove image-wide identities before packing the public SK-D840N profile."""
import argparse
from pathlib import Path
import re
import subprocess


def sanitize_root(root):
    key = root / "etc/dropbear/dropbear_failsafe_host_key"
    quick = root / "lib/preinit/99_11_failsafe_dropbear_quick"
    fallback = root / "lib/preinit/99_10_failsafe_dropbear"
    if not (root / "usr/bin/dropbearkey").exists() or "_ensurekey" not in fallback.read_text():
        raise ValueError("Missing per-boot failsafe key generation")
    key.unlink(missing_ok=True)
    quick.unlink(missing_ok=True)
    shadow = root / "etc/shadow"
    rows = shadow.read_text().splitlines()
    if sum(row.startswith("root:") for row in rows) != 1:
        raise ValueError("Unexpected shadow database")
    shadow.write_text("\n".join(re.sub(r"^root:[^:]*:", "root:!:", row) for row in rows) + "\n")
    nikki = root / "etc/config/nikki"
    text = re.sub(r"(?ms)^config subscription[^\n]*\n.*?(?=^config |\Z)", "", nikki.read_text())
    text = re.sub(r"(?m)^(\s*option 'profile' )'[^']*'$", r"\1''", text)
    if "option 'enabled' '0'" not in text or "option 'api_listen' '127.0.0.1:9090'" not in text:
        raise ValueError("Unexpected Nikki defaults")
    nikki.write_text(text)
    for name in ("etc/dropbear", "root/.ssh", "etc/nikki/profiles", "etc/nikki/subscriptions", "overlay"):
        folder = root / name
        if folder.exists() and any(folder.iterdir()):
            raise ValueError("Review nonempty identity/configuration directory: " + name)


def sanitize_dtb(dtb):
    def walk(node):
        props = subprocess.check_output(["fdtget", "-p", dtb, node], text=True).splitlines()
        for key in ("mac-address", "local-mac-address", "serial-number"):
            if key in props:
                subprocess.run(["fdtput", "-d", dtb, node, key], check=True)
        for child in subprocess.check_output(["fdtget", "-l", dtb, node], text=True).splitlines():
            walk(node.rstrip("/") + "/" + child)
    walk("/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["root", "dtb"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    (sanitize_root if args.kind == "root" else sanitize_dtb)(args.path)
