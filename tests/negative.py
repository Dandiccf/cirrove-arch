"""Exercise rejection paths using a private copy of a known-good staged site."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from manifest import packages, releases  # noqa: E402

source = Path(sys.argv[1]).resolve()
command = [sys.executable, "-B", ROOT / "scripts/verify-arch.py", "--directory"]
current, previous = releases()
pkg = next(packages(current))[1]
old = next(packages(previous))[1]


def reject(label, expected):
    result = subprocess.run([*command, site], capture_output=True, text=True)
    if result.returncode == 0 or expected not in result.stderr:
        sys.exit(f"Failed rejection test for {label}: {result.stderr}")
    print(f"Rejected {label}")


subprocess.run([*command, source], check=True)
with tempfile.TemporaryDirectory() as temp:
    site = shutil.copytree(source, Path(temp) / "site")
    arch = site / "x86_64"
    for filename in ("cirrove.db.sig", pkg + ".sig", old, old + ".sig"):
        (arch / filename).unlink()
        reject("missing " + filename, "missing files")
        shutil.copyfile(source / "x86_64" / filename, arch / filename)
    for filename in ("cirrove.db.old", "cirrove-debug-1-1-x86_64.pkg.tar.zst"):
        (arch / filename).touch()
        reject(filename, "unexpected or missing files")
        (arch / filename).unlink()
    for filename in (pkg, old):
        with (arch / filename).open("ab") as stream:
            stream.write(b"altered")
        reject("altered " + filename, "wrong SHA-256")
        shutil.copyfile(source / "x86_64" / filename, arch / filename)
    db = arch / "cirrove.db"
    db.unlink()
    db.symlink_to("cirrove.db.tar.gz")
    reject("database symlink", "regular file")
    db.unlink()
    db.hardlink_to(arch / "cirrove.db.tar.gz")
    reject("hard-linked database", "regular file")
    db.unlink()
    shutil.copyfile(arch / "cirrove.db.tar.gz", db)
    for path in (db, arch / "cirrove.db.tar.gz"):
        with path.open("ab") as stream:
            stream.write(b"altered")
    reject("altered database with matching aliases", "gpgv")
