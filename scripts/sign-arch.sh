#!/usr/bin/env bash
# Host only. Pass the operational secret on stdin to GnuPG and nowhere else.
set +x
set -euo pipefail
umask 077
: "${ARCH_SIGNING_SUBKEY_ASC:?missing signing key}"
: "${ARCH_SIGNING_SUBKEY_FPR:?missing signing fingerprint}"
export -n ARCH_SIGNING_SUBKEY_ASC
mode=${1:?expected packages or databases}
dir=$(realpath -e "$2/x86_64")
[[ $mode == packages || $mode == databases ]]
python3 -B scripts/verify-arch.py --keys-only
manifest=$(python3 -B scripts/manifest.py)
primary=$(jq -er .primary_fingerprint signing.json)
signer=$(jq -er .active_signing_fingerprint signing.json)
[[ $ARCH_SIGNING_SUBKEY_FPR == "$signer" ]]
export GNUPGHOME
GNUPGHOME=$(mktemp -d "${RUNNER_TEMP:?}/arch-gnupg.XXXXXXXX")
cleanup() {
    gpgconf --kill gpg-agent || true
    # This home was created here exclusively for this signing step.
    rm -f -- "$GNUPGHOME"/private-keys-v1.d/*.key "$GNUPGHOME"/*.{kbx,kbx~,gpg,conf,txt,db} "$GNUPGHOME"/random_seed
    rmdir -- "$GNUPGHOME/private-keys-v1.d" "$GNUPGHOME"
}
trap cleanup EXIT
printf '%s\n' "$ARCH_SIGNING_SUBKEY_ASC" | gpg --no-options --batch --import
unset ARCH_SIGNING_SUBKEY_ASC

gpg --no-options --batch --with-colons \
  --with-fingerprint --with-subkey-fingerprint \
  --list-secret-keys |
awk -F: -v primary="$primary" -v signer="$signer" '
  $1 == "sec" {
    masters++
    if ($15 != "#") bad=1
    wanted="primary"
    next
  }

  $1 == "ssb" {
    if ($15 == "+") {
      usable++
      if ($12 !~ /s/ || $2 ~ /[red]/) bad=1
      wanted="signer"
    } else {
      if ($15 != "#") bad=1
      wanted=""
    }
    next
  }

  $1 == "fpr" && wanted == "primary" {
    if ($10 != primary) bad=1
    primary_seen++
    wanted=""
    next
  }

  $1 == "fpr" && wanted == "signer" {
    if ($10 != signer) bad=1
    signer_seen++
    wanted=""
    next
  }

  END {
    if (bad || masters != 1 || usable != 1 ||
        primary_seen != 1 || signer_seen != 1) exit 1
  }
'
echo "Signing policy: one sec# primary and one usable signing subkey"

sign() {
    local file=$dir/$1
    [[ -s $file && -f $file && ! -L $file && ! -e $file.sig && ! -L $file.sig ]]
    gpg --no-options --batch --pinentry-mode error --digest-algo SHA512 \
        --local-user "${signer}!" --no-armor --detach-sign --output "$file.sig" "$file"
    chmod 0644 "$file.sig"
    gpgv --keyring "$PWD/cirrove-arch-keyring.gpg" "$file.sig" "$file"
}

if [[ $mode == packages ]]; then
    names=(cirrove cirrove-desktop cirrove-dolphin)
    while read -r _ version _ _ _ _ core desktop dolphin; do
        hashes=("$core" "$desktop" "$dolphin")
        for i in "${!names[@]}"; do
            pkg=${names[i]}-$version-x86_64.pkg.tar.zst
            printf '%s  %s\n' "${hashes[i]}" "$dir/$pkg" | sha256sum --check
            sign "$pkg"
        done
    done <<< "$manifest"
else
    for alias in cirrove.db cirrove.files; do
        cmp "$dir/$alias" "$dir/$alias.tar.gz"
        sign "$alias"
        install -m 0644 "$dir/$alias.sig" "$dir/$alias.tar.gz.sig"
    done
fi
