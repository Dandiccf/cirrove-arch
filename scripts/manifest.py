"""Validate all manifest inputs before using them in paths or commands."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("cirrove", "cirrove-desktop", "cirrove-dolphin")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def read(name):
    return json.loads((ROOT / name).read_bytes(), object_pairs_hook=unique)


def signing():
    data = read("signing.json")
    primary = data["primary_fingerprint"]
    signer = data["active_signing_fingerprint"]
    days = data["minimum_remaining_days"]
    for key in (primary, signer):
        require(re.fullmatch("[0-9A-F]{40}", key), "invalid fingerprint")
    require(primary != signer and type(days) is int and days >= 30, "invalid signing policy")
    return primary, signer, days


def version(entry):
    return f"{entry['tag'][1:]}-{entry['pkgrel']}"


def packages(entry):
    for name in NAMES:
        yield name, f"{name}-{version(entry)}-x86_64.pkg.tar.zst", entry["sha256"][name]


def releases():
    data = read("releases.json")
    require(data["source_repo"] == "Dandiccf/cirrove", "unexpected upstream")
    require(isinstance(data["previous"], list) and len(data["previous"]) == 1,
            "expected one retained release")
    entries = (data["current"], data["previous"][0])
    versions = []
    for entry in entries:
        tag = entry["tag"]
        require(re.fullmatch(r"v(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", tag, re.ASCII),
                "expected a regular release")
        versions.append(tuple(map(int, tag[1:].split("."))))
        require(re.fullmatch("[0-9a-f]{40}", entry["commit"]), "invalid commit")
        for field in ("pkgrel", "run_id", "run_attempt"):
            require(type(entry[field]) is int and entry[field] > 0, f"invalid {field}")
        legacy = entry.get("allow_unpinned_legacy_depends", False)
        require(type(legacy) is bool and (not legacy or tag in ("v0.9.2", "v0.9.3")),
                "invalid legacy dependency exception")
        require(set(entry["sha256"]) == set(NAMES), "unexpected package set")
        for _, filename, digest in packages(entry):
            require(re.fullmatch("[0-9a-f]{64}", digest), f"invalid digest for {filename}")
    require(versions[0] > versions[1], "current release must be newer")
    return entries


if __name__ == "__main__":
    for item in releases():
        print(item["tag"], version(item), item["commit"], item["run_id"], item["run_attempt"],
              json.dumps(item.get("allow_unpinned_legacy_depends", False)),
              *(digest for _, _, digest in packages(item)), sep="\t")
