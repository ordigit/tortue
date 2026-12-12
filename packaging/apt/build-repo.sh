#!/usr/bin/env bash
# Construit (sans le publier) un dépôt APT signé dans dist/repo à partir des .deb de dist/.
# Il suffit ensuite de servir dist/repo tel quel (GitHub Pages, n'importe quel hébergement statique).
#
#   GPG_KEY_ID   identifiant de la clé de signature (obligatoire)
#
# Les anciens .deb restent dans pool/ : apt prend toujours la version la plus haute.
set -euo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
REPO="$ROOT/dist/repo"
: "${GPG_KEY_ID:?Définir GPG_KEY_ID (clé GPG de signature du dépôt)}"

mkdir -p "$REPO/pool/main" "$REPO/dists/stable/main/binary-all"
cp -n "$ROOT"/dist/tortue_*_all.deb "$REPO/pool/main/" 2>/dev/null || true

cd "$REPO"
apt-ftparchive packages pool > dists/stable/main/binary-all/Packages
gzip -9kf dists/stable/main/binary-all/Packages
apt-ftparchive \
    -o APT::FTPArchive::Release::Origin=Tortue \
    -o APT::FTPArchive::Release::Label=Tortue \
    -o APT::FTPArchive::Release::Suite=stable \
    -o APT::FTPArchive::Release::Codename=stable \
    -o APT::FTPArchive::Release::Components=main \
    -o APT::FTPArchive::Release::Architectures=all \
    release dists/stable > dists/stable/Release
gpg --batch --yes -u "$GPG_KEY_ID" --clearsign -o dists/stable/InRelease dists/stable/Release
gpg --batch --yes -u "$GPG_KEY_ID" -abs -o dists/stable/Release.gpg dists/stable/Release
gpg --export "$GPG_KEY_ID" > tortue.gpg
echo "Dépôt prêt dans $REPO (non publié)."
