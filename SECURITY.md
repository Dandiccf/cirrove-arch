# Repository security

## Report a vulnerability

Use [private vulnerability reporting](https://github.com/Dandiccf/cirrove-arch/security/advisories/new)
when enabled. If unavailable, ask [the maintainer](https://github.com/Dandiccf) for a
private reporting channel in an issue without disclosing sensitive details.
Include the affected version, digest, date, verification failure and a minimal reproduction
in the private report. Omit private keys, tokens, account data, signed URLs and raw provider
responses. Report upstream application issues through [Cirrove security](https://github.com/Dandiccf/cirrove/security).

## Trust and custody

| Ed25519 key | Fingerprint | Scheduled expiry (UTC) |
| --- | --- | --- |
| Certification primary | `349641EC7A4E5CB5BAC6DFD4683B4518363F0F47` | 2029-12-31 |
| Active signing subkey | `2BECE70530E4BE2C885429AFCE9E4E517595688B` | 2028-01-01 |

Use this hierarchy exclusively for Arch. Keep the passphrase-protected primary offline,
with two separately stored encrypted backups and a separate revocation certificate.
Verify recovery before enabling publication. Publish and cross-check the primary fingerprint
through an independent upstream channel.

Protect `main` with required reviews for code, keys, manifests and workflows. Disable
force pushes. Restrict both the `arch-signing` and `github-pages` environments to `main`
and require maintainer approval for signing. Use read-only default token permissions.
Configure Pages with GitHub Actions as the source. Enable private security reports
and workflow failure notifications.

Only the signing environment receives `ARCH_SIGNING_SUBKEY_ASC` and
`ARCH_SIGNING_SUBKEY_FPR`. Export just the active signing subkey with
`gpg --armor --export-secret-subkeys "${SIGNER}!"` in a controlled environment.
A disposable operational copy must work unattended. Its unprotected export grants
signing authority to anyone who can read it. Never store it in Git, logs, artifacts,
container mounts or other workflows. Confirm the export in a fresh GnuPG home.
It must have one primary stub (`sec#`), exactly one available signing subkey and no
other usable secrets. The host runner imports it separately for each signing step.
The deployment job receives only the verified Pages artifact.

The workflow checks reviewed hashes and GitHub attestations against the exact upstream
repository, workflow, branch, revision and hosted run attempt. Review action and Arch
image hashes when updating pins. The Arch tools run without network access.
The verifier checks both fingerprints and key lifetime independently because
[gpgv assumes trust in its keyring](https://www.gnupg.org/documentation/manuals/gnupg/gpgv.html).
The monitor checks the expected release daily and after successful publication.
Check periodically that scheduled runs remain enabled, especially during repository inactivity.
A valid signature alone cannot establish that a database is current.

## Annual rotation

1. At least 90 days before expiry, create a successor signing subkey under the offline
   primary. Check the primary's own expiry and renew its certification in advance.
2. At 60 days, publish both public subkeys in both keyring formats. Keep signing with
   the existing subkey during the transition.
3. At 45 days, announce the refresh and test fresh and upgraded clients. Users must
   repeat the [fingerprint-checked key import](README.md#verify-and-trust-the-key).
   Pacman clients need the successor key before cutover.
4. Before the 30-day cutoff, coordinate the protected secret changes with review of
   `signing.json` and the documented active fingerprint. Reverify and re-sign both
   releases, rebuild both indexes and check the staged repository, pacman and live URLs.
5. Retire the old operational secret after verification. Retain the public key history
   and record the transition. The verifier warns within 90 and 60 days and blocks
   publication below 30 days for either required key.

## Revocation and recovery

1. Stop publication, remove affected secrets and announce the suspension independently.
   Ask users to disable the repository and stop using the affected key until recovery.
2. For a compromised subkey, use the offline primary to revoke it and certify a
   successor. For a compromised primary, apply its stored revocation certificate
   and create an independent replacement hierarchy.
3. Publish the revocation, refreshed keyrings, independently authenticated fingerprints,
   affected dates and recovery instructions. A Pages update cannot remove local pacman trust.
4. Users must import the authenticated revocation or remove the compromised key with
   `sudo pacman-key --delete` followed by the affected primary fingerprint. Verify any
   replacement primary independently before importing and locally signing it.
5. Audit the workflow and release inputs. Download and reverify the original assets,
   re-sign all retained packages, regenerate the databases and test recovery in isolation.
   Resume publication after review, verify live content and publish an advisory with
   affected digests and client remediation steps.
