#!/usr/bin/env bash
set -euo pipefail

: "${PRIMARY_FPR:?missing primary fingerprint}"

mkdir -p /check/db/local /check/db/sync /check/cache
mkdir -m 0700 /check/gnupg

pacman-key --gpgdir /check/gnupg --init

pacman-key --gpgdir /check/gnupg \
  --add /site/cirrove-arch-keyring.gpg

pacman-key --gpgdir /check/gnupg \
  --lsign-key "$PRIMARY_FPR"

cat >/check/pacman.conf <<'EOF'
[options]
Architecture = x86_64
DBPath = /check/db
CacheDir = /check/cache
GPGDir = /check/gnupg
SigLevel = Required TrustedOnly

[cirrove]
SigLevel = Required TrustedOnly
Server = file:///site/$arch
EOF

pacman --config /check/pacman.conf -Sy --noconfirm

pacman --config /check/pacman.conf \
  -S --downloadonly --nodeps --nodeps --noconfirm \
  cirrove/cirrove \
  cirrove/cirrove-desktop \
  cirrove/cirrove-dolphin

for name in cirrove cirrove-desktop cirrove-dolphin; do
  version=$(
    pacman --config /check/pacman.conf -Sp \
      --nodeps --nodeps --print-format '%v' \
      "cirrove/$name"
  )

  filename="$name-$version-x86_64.pkg.tar.zst"

  test -s "/check/cache/$filename"
  cmp "/check/cache/$filename" "/site/x86_64/$filename"

  pacman-key --gpgdir /check/gnupg \
    --verify "/site/x86_64/$filename.sig" \
    "/check/cache/$filename"
done

pacman --config /check/pacman.conf -Fy --noconfirm
echo "pacman: synchronized both databases and verified 3 downloads"
