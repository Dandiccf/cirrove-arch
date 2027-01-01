#!/usr/bin/env bash
# Host driver and offline container entry points. Only public data crosses the boundary.
set -euo pipefail
export LC_ALL=C
umask 022
names=(cirrove cirrove-desktop cirrove-dolphin)
fail() { echo "$*" >&2; exit 1; }
regular() { [[ -f $1 && ! -L $1 && -s $1 ]] || fail "missing regular file: $1"; }

check_package() {
    local file=$1 name=$2 version=$3 legacy=$4 parent=
    case $name in
        cirrove-desktop) parent=cirrove ;;
        cirrove-dolphin) parent=cirrove-desktop ;;
    esac
    # Inspect the staged bytes. repo-add reads the first .PKGINFO and treats
    # its field names as shell variables. Reject duplicate or ambiguous input.
    [[ $(od -An -tx1 -N4 -- "$file") == ' 28 b5 2f fd' ]] || fail "expected a zstd package"
    bsdtar -tf "$file" | awk '/^(\.\/)?\.PKGINFO$/ {n++} END {exit n!=1}' ||
        fail "expected one .PKGINFO"
    bsdtar -xOqf "$file" .PKGINFO | awk -F ' = ' -v name="$name" -v version="$version" \
        -v parent="$parent" -v legacy="$legacy" '
        function reject(message) { print message > "/dev/stderr"; exit 1 }
        /^#/ || /^$/ {next}
        $1 !~ /^(pkgname|pkgbase|pkgver|pkgdesc|url|builddate|packager|size|arch|license|group|backup|xdata)$/ &&
            $1 !~ /^(depend|optdepend|makedepend|checkdepend|conflict|provides|replaces)$/ {bad=1}
        $1 ~ /^(pkgname|pkgbase|pkgver|arch|depend)$/ && (NF!=2 || $2 ~ /[[:space:]]|^$/) {bad=1}
        $1=="pkgbase" {bases++; base=$2}
        $1=="pkgname" {names++; package=$2}
        $1=="pkgver" {versions++; actual=$2}
        $1=="arch" {arches++; arch=$2}
        $1=="depend" && parent!="" {
            if ($2 ~ ("^" parent "([<>=]|$)")) {
                count++
                if ($2==parent "=" version || (legacy=="true" && $2==parent)) matched++
            }
        }
        END {
            if (bad) reject("malformed .PKGINFO")
            if (bases!=1 || base!="cirrove") reject("expected pkgbase cirrove")
            if (names!=1 || package!=name) reject("expected " name " in core, desktop, dolphin order")
            if (arches!=1 || arch!="x86_64") reject("expected x86_64 architecture")
            if (versions!=1 || actual!=version) reject("expected matching versions")
            if (parent!="" && (count!=1 || matched!=1))
                reject(name " must require exactly " parent "=" version)
        }'
}

prepare() {
    local tag version _commit _run _attempt legacy core desktop dolphin file i current=
    while read -r tag version _commit _run _attempt legacy core desktop dolphin; do
        if [[ -z $current ]]; then
            current=$version
        else
            [[ $(vercmp "$current" "$version") == 1 ]] || fail "invalid version order"
        fi
        hashes=("$core" "$desktop" "$dolphin")
        for i in "${!names[@]}"; do
            file=${names[i]}-$version-x86_64.pkg.tar.zst
            regular "/input/$file"
            install -m 0644 "/input/$file" "/output/$file"
            printf '%s  %s\n' "${hashes[i]}" "/output/$file" | sha256sum --check
            check_package "/output/$file" "${names[i]}" "$version" "$legacy"
        done
        echo "$tag: checked package metadata (legacy dependencies: $legacy)"
    done <<< "$1"
}

database() {
    local version=$1 name file
    local -a current=()
    for name in "${names[@]}"; do
        file=/input/$name-$version-x86_64.pkg.tar.zst
        regular "$file"
        regular "$file.sig"
        current+=("$file")
    done
    cd /output
    repo-add --quiet --include-sigs cirrove.db.tar.gz "${current[@]}"
}

case ${1:-} in
    --inside-prepare) prepare "$2"; exit ;;
    --inside-database) database "$2"; exit ;;
    prepare|database) ;;
    *) fail "usage: $0 prepare|database WORK SITE" ;;
esac
work=$(realpath -e "$2")
site=$(realpath -e "$3")
manifest=$(python3 -B scripts/manifest.py)
runtime=${CONTAINER_RUNTIME:-docker}
image=${ARCH_IMAGE:?set ARCH_IMAGE to the pinned Arch image}
flags=(--rm --network none --cap-drop ALL --security-opt=no-new-privileges
       --user "$(id -u):$(id -g)" -v "$PWD/scripts/stage-arch-repo.sh:/stage.sh:ro")
if [[ $runtime == podman ]]; then flags+=(--userns=keep-id); fi
arch() {
    "$runtime" run "${flags[@]}" -v "$1:/input:ro" -v "$2:/output:rw" \
        "$image" bash /stage.sh "$3" "$4"
}

if [[ $1 == prepare ]]; then
    mkdir -m 0755 "$site/x86_64"
    arch "$work/packages" "$site/x86_64" --inside-prepare "$manifest"
    install -m 0644 cirrove-arch-keyring.{asc,gpg} "$site/"
    install -m 0644 /dev/null "$site/.nojekyll"
else
    read -r _ version _ <<< "$manifest"
    scratch=$(mktemp -d "$work/db.XXXXXXXX")
    arch "$site/x86_64" "$scratch" --inside-database "$version"
    for alias in cirrove.db cirrove.files; do
        regular "$scratch/$alias.tar.gz"
        for dest in "$alias" "$alias.tar.gz"; do
            install -m 0644 "$scratch/$alias.tar.gz" "$site/x86_64/$dest"
        done
    done
    echo "Indexed only $version with embedded signatures"
fi
