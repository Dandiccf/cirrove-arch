#!/usr/bin/env python3
"""Build a static landing page from the same reviewed inputs as the repository."""
import argparse
from pathlib import Path

from manifest import releases, signing, version

parser = argparse.ArgumentParser()
parser.add_argument("site", type=Path)
site = parser.parse_args().site
primary, signer, _ = signing()
repo = "https://github.com/Dandiccf/cirrove-arch"
source = "https://github.com/Dandiccf/cirrove"
server = "https://dandiccf.github.io/cirrove-arch/$arch"
rows = []
for label, entry in zip(("Current", "Retained"), releases()):
    release = f"{source}/releases/tag/{entry['tag']}"
    run = f"{source}/actions/runs/{entry['run_id']}/attempts/{entry['run_attempt']}"
    rows.append(f'<li>{label} <a href="{release}">{version(entry)}</a> · '
                f'<a href="{run}">CI run {entry["run_id"]}</a></li>')

page = f"""<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cirrove for Arch Linux</title>
<style>
body{{font:1.05rem/1.6 system-ui;max-width:45rem;margin:5vh auto;padding:0 1rem;color:#162636}}
a{{color:#125899}} pre{{padding:1rem;background:#eef5fa;overflow:auto}}
code{{overflow-wrap:anywhere}} h2{{margin:1.8rem 0 .4rem}}
</style>
<main>
<h1>Cirrove for Arch Linux</h1>
<p>Signed x86_64 packages for Arch Linux and Omarchy. Pacman indexes the current
release. The previous files remain available for clients with cached metadata.</p>
<ul>{''.join(rows)}</ul>
<h2>Verify the signing key</h2>
<p>Primary<br><code>{primary}</code><br>Active signer<br><code>{signer}</code></p>
<p><a href="cirrove-arch-keyring.gpg">Binary keyring</a> ·
<a href="cirrove-arch-keyring.asc">Armored keyring</a> ·
<a href="{repo}/blob/main/SECURITY.md">Security and rotation</a></p>
<h2>Install</h2>
<p>Confirm the primary fingerprint independently and follow the
<a href="{repo}#verify-and-trust-the-key">key verification and local signing steps</a>.
Then append this block once to /etc/pacman.conf after the distribution repositories.</p>
<pre>[cirrove]
SigLevel = Required TrustedOnly
Server = {server}</pre>
<pre>sudo pacman -Syu cirrove cirrove-desktop
systemctl --user enable --now cirroved.service
cirrove status</pre>
<p>Add <code>cirrove-dolphin</code> for KDE Dolphin.
Use <code>sudo pacman -Syu</code> for upgrades.</p>
<h2>Remove</h2>
<p>Close applications using mounted drives and disable the optional Omarchy panel.
Include cirrove-dolphin in the removal command if installed.</p>
<pre>systemctl --user disable --now cirroved.service
sudo pacman -R cirrove-desktop cirrove</pre>
<p>Remove the repository block, then run <code>sudo pacman-key --delete {primary}</code>.</p>
<p><a href="{repo}">Full instructions</a> · <a href="{source}">Cirrove source</a></p>
</main></html>
"""
index = site / "index.html"
index.write_text(page, encoding="utf-8")
index.chmod(0o644)
