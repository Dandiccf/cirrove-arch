# Cirrove for Arch Linux and Omarchy

This repository publishes signed x86_64 pacman packages from [Cirrove releases](https://github.com/Dandiccf/cirrove/releases).
The channel is under validation. Wait for the first successful [live check](https://github.com/Dandiccf/cirrove-arch/actions/workflows/monitor-arch.yml) and confirm the fingerprint independently before installing.
CachyOS and EndeavourOS are Arch-based and untested here. See [Cirrove compatibility](https://github.com/Dandiccf/cirrove/blob/main/docs/compatibility.md).

Use one installation method at a time. If you have a developer installation, follow the
[upstream switch-to-package procedure](https://github.com/Dandiccf/cirrove/blob/main/docs/distribution.md)
first. A home installation can shadow the packaged daemon and duplicate desktop integrations.
For local builds and AUR adoption, see [the AUR recipes](aur/).

## Verify and trust the key

The primary fingerprint is **`349641EC7A4E5CB5BAC6DFD4683B4518363F0F47`**.
The active signing subkey is `2BECE70530E4BE2C885429AFCE9E4E517595688B`.
Confirm the primary through an independent Cirrove channel. Stop if it differs or you cannot confirm it.
Local signing grants system-wide trust in pacman's keyring. See [pacman-key](https://man.archlinux.org/man/pacman-key.8.en).

Run this block in Bash with curl, GnuPG and an initialized pacman keyring.
It checks for exactly one primary before adding the key. Repeat the block when a
[signing subkey rotates](SECURITY.md#annual-rotation).

```bash
(
  set -euo pipefail
  expected=349641EC7A4E5CB5BAC6DFD4683B4518363F0F47
  tmp=$(mktemp -d)
  trap 'rm -f -- "$tmp/cirrove.gpg" "$tmp/pubring.kbx" "$tmp/trustdb.gpg"; rmdir "$tmp"' EXIT
  status=$(curl --fail --silent --show-error --proto '=https' --max-filesize 1048576 \
    --output "$tmp/cirrove.gpg" --write-out '%{http_code}' \
    https://dandiccf.github.io/cirrove-arch/cirrove-arch-keyring.gpg)
  test "$status" = 200
  actual=$(
    gpg --homedir "$tmp" --no-options --batch --no-autostart \
      --with-colons --show-keys "$tmp/cirrove.gpg" |
    awk -F: '
      $1 == "pub" { count++; primary=1; if ($2 ~ /[ider]/) bad=1; next }
      $1 == "sub" { primary=0 }
      $1 == "fpr" && primary { print $10; primary=0 }
      END { if (count != 1 || bad) exit 1 }
    '
  )
  test "$actual" = "$expected" || { echo "Cirrove key mismatch" >&2; exit 1; }
  printf 'Verified Cirrove key %s\n' "$actual"
  sudo pacman-key --add "$tmp/cirrove.gpg"
  sudo pacman-key --lsign-key "$expected"
)
```

## Install

Open `/etc/pacman.conf` with `sudoedit /etc/pacman.conf`. Append this block once,
after the distribution repositories. Keep the literal `$arch`. The
[signature policy](https://man.archlinux.org/man/pacman.conf.5.en) requires trusted
signatures on packages and databases.

```ini
[cirrove]
SigLevel = Required TrustedOnly
Server = https://dandiccf.github.io/cirrove-arch/$arch
```

Choose one full system upgrade and installation command.

```bash
# Service and CLI only
sudo pacman -Syu cirrove

# Desktop and tray
sudo pacman -Syu cirrove cirrove-desktop

# Desktop with KDE Dolphin integration
sudo pacman -Syu cirrove cirrove-desktop cirrove-dolphin
```

Start the user service for a fresh installation and inspect the package source and versions.

```bash
systemctl --user enable --now cirroved.service
cirrove status
pacman -Si cirrove/cirrove
pacman -Q cirrove
```

On Omarchy with the desktop package, optionally enable the panel.

```bash
/usr/lib/cirrove/cirrove-omarchy-panel enable
```

## Update

Use `sudo pacman -Syu` for normal upgrades. Avoid partial upgrades. Before an
upgrade or restart, close applications using mounted drives and let pending work finish.
After upgrading Cirrove, reload and restart the user service.

```bash
systemctl --user daemon-reload
systemctl --user restart cirroved.service
cirrove status
```

If a signature fails, stop and check the [security policy](SECURITY.md) and maintainer
announcements. Keep signature requirements enabled.

## Remove

Close applications using mounted drives and wait for pending work to finish.
If you enabled the Omarchy panel, first run `/usr/lib/cirrove/cirrove-omarchy-panel disable`.
Then run `systemctl --user disable --now cirroved.service`.

Remove the packages you installed using the matching command.

```bash
sudo pacman -R cirrove
# Or, for the desktop
sudo pacman -R cirrove-desktop cirrove
# Or, with Dolphin
sudo pacman -R cirrove-dolphin cirrove-desktop cirrove
```

Remove the entire `[cirrove]` block with `sudoedit /etc/pacman.conf`.
Remove local trust in the repository key.

```bash
sudo pacman-key --delete 349641EC7A4E5CB5BAC6DFD4683B4518363F0F47
```

These steps leave account data and credentials in place. Never delete files through a
mounted cloud drive to clean up local state.

## Publishing and verification

Maintainers configure Pages to use GitHub Actions and protect both environments as
described in [SECURITY.md](SECURITY.md). Review [releases.json](releases.json) for each
new release. Move the current entry into the single previous slot. Record the new
tag, package release, commit, successful main-branch CI run and attempt, and three
independently reviewed SHA-256 digests. Only v0.9.2 and v0.9.3 may explicitly opt into
unversioned internal dependencies. Future packages must pin the exact parent version
including pkgrel.

The [publication workflow](.github/workflows/publish-arch.yml) verifies upstream
attestations, signs both releases on Ubuntu, indexes only the current release and
tests pacman offline before uploading. The previous files remain at their original
URLs for cached databases. The offline download test skips dependency resolution.
Installation, upgrade and rollback still need separate clean-machine validation.

Run the following checks from the repository root with Python 3.11+, GnuPG and curl.
`SITE` must point to a complete staged Pages tree whose signatures match [signing.json](signing.json).
The negative tests use a private copy.

```bash
python3 -B scripts/verify-arch.py --keys-only
python3 -B scripts/verify-arch.py --directory "$SITE"
python3 -B tests/negative.py "$SITE"
python3 -B scripts/verify-arch.py --url https://dandiccf.github.io/cirrove-arch/
```
