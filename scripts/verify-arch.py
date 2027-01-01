#!/usr/bin/env python3
"""Verify the same public objects before deployment and over direct HTTPS."""
import argparse
import base64
import hashlib
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from manifest import ROOT, NAMES, packages, releases, require, signing, version

KEY = "cirrove-arch-keyring.gpg"
ARMOR = "cirrove-arch-keyring.asc"
DATABASES = ("cirrove.db", "cirrove.files")
MIB = 1024 * 1024


def check_keys(home, minimum):
    primary, signer, days = signing()
    gpg = ["gpg", "--homedir", home, "--no-options", "--batch", "--no-autostart"]
    armor = (ROOT / ARMOR).read_bytes()
    require(armor.startswith(b"-----BEGIN PGP PUBLIC KEY BLOCK-----"), "expected public armor")
    binary = subprocess.check_output(gpg + ["--dearmor"], input=armor)
    require(binary == (ROOT / KEY).read_bytes(), "public key encodings disagree")
    listing = subprocess.check_output(
        gpg + ["--with-colons", "--with-subkey-fingerprint", "--show-keys", ROOT / KEY],
        text=True,
    )
    records = [line.split(":") for line in listing.splitlines()]
    seen = []
    for i, record in enumerate(records):
        kind = record[0]
        require(kind not in ("sec", "ssb"), "secret material in keyring")
        if kind not in ("pub", "sub"):
            continue
        require(records[i + 1][0] == "fpr", "missing key fingerprint")
        fingerprint = records[i + 1][9]
        if kind == "sub" and fingerprint != signer:
            continue  # historical and successor public subkeys
        seen.append((kind, fingerprint))
        require(record[1] not in ("i", "d", "r", "e") and "D" not in record[11],
                f"invalid, disabled, revoked or expired key {fingerprint}")
        capability = "c" if kind == "pub" else "s"
        require(capability in record[11] and record[3] == "22" and record[16] == "ed25519",
                f"wrong key type or capability for {fingerprint}")
        require(int(record[5]) <= time.time(), "key creation time in the future")
        remaining = (int(record[6]) - time.time()) / 86400
        require(remaining >= max(days, minimum), f"insufficient lifetime for {fingerprint}")
        if remaining <= 90:
            threshold = 60 if remaining <= 60 else 90
            print(f"::warning::{fingerprint} within {threshold} days of expiry ({remaining:.1f} days)")
    require(seen == [("pub", primary), ("sub", signer)], "unexpected primary or active signer")
    print(f"Verified public primary {primary} and active signer {signer}")
    return primary, signer


def signature(path, pins):
    primary, signer = pins
    status = subprocess.check_output(
        ["gpgv", "--status-fd", "1", "--keyring", ROOT / KEY,
         path.with_name(path.name + ".sig"), path], text=True, stderr=subprocess.PIPE,
    )
    valid = [line.split() for line in status.splitlines() if line.startswith("[GNUPG:] VALIDSIG ")]
    require(len(valid) == 1 and valid[0][2] == signer and valid[0][-1] == primary,
            f"unexpected signer for {path.name}")


def objects(entries):
    files = {KEY: MIB, ARMOR: MIB, "index.html": MIB}
    for db in DATABASES:
        for suffix in ("", ".tar.gz"):
            files["x86_64/" + db + suffix] = 16 * MIB
            files["x86_64/" + db + suffix + ".sig"] = 65536
    for entry in entries:
        for _, name, _ in packages(entry):
            files["x86_64/" + name] = 256 * MIB
            files["x86_64/" + name + ".sig"] = 65536
    return files


def local_tree(root, files):
    require(root.is_dir() and not root.is_symlink(), "invalid staging root")
    expected = {**files, ".nojekyll": 0}
    arch = root / "x86_64"
    require(arch.is_dir() and not arch.is_symlink(), "invalid architecture directory")
    actual = {str(p.relative_to(root)) for p in [*root.iterdir(), *arch.iterdir()] if p != arch}
    require(actual == expected.keys(), f"unexpected or missing files: {actual ^ expected.keys()}")
    for name, limit in expected.items():
        path = root / name
        require(not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1,
                f"expected unlinked regular file: {name}")
        require(path.stat().st_size <= limit, f"oversized file: {name}")


def download(root, url, files):
    parsed = urlsplit(url)
    require(parsed.scheme == "https" and parsed.hostname and "@" not in parsed.netloc
            and not parsed.query and not parsed.fragment, "expected an HTTPS base URL")
    (root / "x86_64").mkdir()
    for name, limit in files.items():
        path = root / name
        status = subprocess.check_output([
            "curl", "--disable", "--silent", "--show-error", "--fail", "--proto", "=https",
            "--connect-timeout", "10", "--max-time", "120", "--max-filesize", str(limit),
            "--output", path, "--write-out", "%{http_code}", "--url", url.rstrip("/") + "/" + name,
        ], text=True)
        require(status == "200" and path.stat().st_size <= limit, f"invalid HTTP response: {name}")


def descriptor(data):
    fields = {}
    for block in data.decode().rstrip("\n").split("\n\n"):
        key, *values = block.splitlines()
        require(re.fullmatch(r"%[A-Z0-9_]+%", key) and key not in fields and values,
                "invalid or duplicate descriptor field")
        fields[key] = values
    return fields


def database(path, entry):
    dirs = {f"{name}-{version(entry)}" for name in NAMES}
    wanted = {f"{d}/desc" for d in dirs}
    if path.name == "cirrove.files":
        wanted.update(f"{d}/files" for d in dirs)
    seen = set()
    descriptions = {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            name = member.name
            require(name not in seen, "duplicate database member")
            seen.add(name)
            if member.isdir() and name in dirs:
                continue
            require(name in wanted and member.isfile() and 0 < member.size <= 4 * MIB,
                    f"unexpected member in {path.name}")
            data = archive.extractfile(member).read()
            if name.endswith("/desc"):
                descriptions[name] = descriptor(data)
            else:
                require(data.startswith(b"%FILES%\n"), "invalid file list")
    require(wanted <= seen, f"incomplete {path.name}")
    return descriptions


def verify(root, entries, pins):
    for name in (KEY, ARMOR):
        require((root / name).read_bytes() == (ROOT / name).read_bytes(), f"wrong {name}")
    require((root / "index.html").stat().st_size, "empty index")
    arch = root / "x86_64"
    current, previous = entries
    for db in DATABASES:
        for suffix in ("", ".sig"):
            require((arch / (db + suffix)).read_bytes() == (arch / (db + ".tar.gz" + suffix)).read_bytes(),
                    f"archive aliases disagree: {db}{suffix}")
        signature(arch / db, pins)
    desc = database(arch / "cirrove.db", current)
    require(desc == database(arch / "cirrove.files", current), "database descriptors disagree")
    for entry in entries:
        for name, filename, digest in packages(entry):
            package = arch / filename
            with package.open("rb") as stream:
                require(hashlib.file_digest(stream, "sha256").hexdigest() == digest,
                        f"wrong SHA-256 for {filename}")
            signature(package, pins)
            if entry is previous:
                continue
            fields = desc[f"{name}-{version(entry)}/desc"]
            expected = {
                "%NAME%": name, "%VERSION%": version(entry), "%ARCH%": "x86_64",
                "%FILENAME%": filename, "%SHA256SUM%": digest, "%CSIZE%": str(package.stat().st_size),
                "%PGPSIG%": base64.b64encode((arch / (filename + ".sig")).read_bytes()).decode(),
            }
            for field, value in expected.items():
                require(fields.get(field) == [value], f"{field} mismatch for {filename}")
    print(f"Verified both signed databases, 3 indexed packages ({version(current)}) "
          f"and 3 retained packages ({version(previous)})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--directory", type=Path)
    source.add_argument("--url")
    source.add_argument("--keys-only", action="store_true")
    parser.add_argument("--minimum-days", type=int, default=30)
    parser.add_argument("--attempts", type=int, default=1)
    parser.add_argument("--retry-delay", type=int, default=60)
    args = parser.parse_args()
    require(args.attempts >= 1 and args.retry_delay >= 0, "invalid retry settings")
    with tempfile.TemporaryDirectory() as home:
        pins = check_keys(home, args.minimum_days)
    if args.keys_only:
        return
    entries = releases()
    files = objects(entries)
    if args.directory:
        local_tree(args.directory, files)
        verify(args.directory, entries, pins)
        return
    for attempt in range(args.attempts):
        try:
            with tempfile.TemporaryDirectory() as site:
                download(Path(site), args.url, files)
                verify(Path(site), entries, pins)
                return
        except (ValueError, OSError, subprocess.CalledProcessError, tarfile.TarError) as error:
            if attempt + 1 == args.attempts:
                raise
            print(f"Monitor retry after {error}", file=sys.stderr)
            time.sleep(args.retry_delay)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        sys.exit(f"Verification failed: {exc}")
