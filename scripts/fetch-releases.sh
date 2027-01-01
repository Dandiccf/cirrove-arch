#!/usr/bin/env bash
# Run from the repository root with gh authenticated for public attestation reads.
set -euo pipefail
umask 077
work=${1:?usage: fetch-releases.sh WORK}
repo=Dandiccf/cirrove
manifest=$(python3 -B scripts/manifest.py)
mkdir -m 0700 "$work/packages"
names=(cirrove cirrove-desktop cirrove-dolphin)

while read -r tag version commit run attempt _legacy core desktop dolphin; do
    [[ $(gh api "repos/$repo/commits/$tag" --jq .sha) == "$commit" ]]
    gh api "repos/$repo/releases/tags/$tag" |
        jq -e --arg tag "$tag" '.tag_name == $tag and .draft == false and
            .prerelease == false and .published_at != null' >/dev/null
    gh api "repos/$repo/actions/runs/$run" |
        jq -e --arg sha "$commit" --argjson attempt "$attempt" --argjson run "$run" '
            .id == $run and .run_attempt == $attempt and .head_sha == $sha and
            .head_branch == "main" and .event == "push" and .status == "completed" and
            .conclusion == "success" and .path == ".github/workflows/ci.yml"' >/dev/null
    hashes=("$core" "$desktop" "$dolphin")
    for i in "${!names[@]}"; do
        file=${names[i]}-$version-x86_64.pkg.tar.zst
        path=$work/packages/$file
        gh release download "$tag" --repo "$repo" --pattern "$file" --dir "$work/packages"
        [[ -f $path && ! -L $path ]]
        printf '%s  %s\n' "${hashes[i]}" "$path" | sha256sum --check
        gh attestation verify "$path" --repo "$repo" \
            --signer-workflow "$repo/.github/workflows/ci.yml" \
            --source-ref refs/heads/main --source-digest "$commit" \
            --deny-self-hosted-runners --format json > "$work/$file.verified.json"
        jq -e --arg uri "https://github.com/$repo/actions/runs/$run/attempts/$attempt" \
            'any(.[]; .verificationResult.signature.certificate.runInvocationURI == $uri)' \
            "$work/$file.verified.json" >/dev/null
    done
    echo "$tag: verified 3 release digests and attestations from run $run attempt $attempt"
done <<< "$manifest"
[[ $(find "$work/packages" -mindepth 1 -printf x) == xxxxxx ]]
