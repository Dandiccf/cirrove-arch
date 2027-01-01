# Cirrove AUR recipes

New AUR account registrations are currently closed according to the project maintainer.
Check [AUR registration](https://aur.archlinux.org/register) for changes.
We welcome a volunteer Arch maintainer with an active AUR account to review, adopt,
publish and maintain these container-tested split packages. Please coordinate through
a repository issue before submitting either package base. These files are local recipes
and do not imply an AUR listing.

| Package base | Input | Packages |
| --- | --- | --- |
| [cirrove](cirrove/) | Upstream source archive | cirrove, cirrove-desktop, cirrove-dolphin |
| [cirrove-bin](cirrove-bin/) | Prebuilt x86_64 release packages | cirrove-bin, cirrove-desktop-bin, cirrove-dolphin-bin |

## Install directly

Install the build tools, clone the repository and inspect the chosen PKGBUILD, sources
and checksums before running it. Run makepkg as your regular user. It asks for elevated
access through pacman when needed.

```bash
sudo pacman -Syu --needed base-devel git
git clone https://github.com/Dandiccf/cirrove-arch.git
cd cirrove-arch/aur
less cirrove-bin/PKGBUILD
(cd cirrove-bin && makepkg -si)
```

For the source build, replace the last two lines with the following.

```bash
less cirrove/PKGBUILD
(cd cirrove && makepkg -si)
```

Each recipe builds all three components. Choose one package family and avoid mixing
it with the signed repository or a developer installation. For service startup and
the optional panel, see the [installation guide](../README.md#install).
Local builds need manual updates. Review changes and rebuild after each release.

Before submission, check for name conflicts, update the maintainer contact, verify
upstream release provenance, regenerate `.SRCINFO` with `makepkg --printsrcinfo > .SRCINFO`
in the recipe directory, and test the package set in a clean Arch build environment.
