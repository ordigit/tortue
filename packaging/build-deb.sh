#!/usr/bin/env bash
# Construit dist/tortue_<version>_all.deb. Ne publie rien.
# Paramètres : packaging/project.env (surchargeables par l'environnement).
# Avec packaging/apt/tortue.gpg (clé publique du dépôt), le paquet installe aussi la source APT :
# les mises à jour arrivent ensuite par apt upgrade.
set -euo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
_env_apt="${APT_REPO:-}" _env_maint="${MAINTAINER:-}"
. "$ROOT/packaging/project.env"
APT_REPO="${_env_apt:-$APT_REPO}" MAINTAINER="${_env_maint:-$MAINTAINER}"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/tortue/__init__.py")"
[[ -n $VERSION ]] || { echo "Version introuvable dans tortue/__init__.py" >&2; exit 1; }
KEY="$ROOT/packaging/apt/tortue.gpg"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
PKG="$STAGE/tortue"
umask 022

make -s -C "$ROOT" install DESTDIR="$PKG" PREFIX=/usr
install -Dm 644 "$ROOT/README.md" "$PKG/usr/share/doc/tortue/README.md"
cat > "$PKG/usr/share/doc/tortue/copyright" <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: tortue
Source: $HOMEPAGE

Files: *
Copyright: $(date +%Y) ordigit
License: GPL-3.0-or-later
 On Debian systems, the full text of the GNU General Public License
 version 3 can be found in /usr/share/common-licenses/GPL-3.
EOF

# Source APT (seulement quand la clé du dépôt existe) : fichier de conf, conservé si l'utilisateur le modifie
if [[ -f $KEY ]]; then
    install -Dm 644 "$KEY" "$PKG/usr/share/keyrings/tortue-archive-keyring.gpg"
    install -d "$PKG/etc/apt/sources.list.d"
    sed "s|@APT_REPO@|$APT_REPO|" "$ROOT/packaging/apt/tortue.sources.in" > "$PKG/etc/apt/sources.list.d/tortue.sources"
    echo "/etc/apt/sources.list.d/tortue.sources" > "$STAGE/conffiles"
else
    echo "Note : pas de source APT dans ce paquet (packaging/apt/tortue.gpg absent)."
fi

install -d "$PKG/DEBIAN"
SIZE="$(du -sk "$PKG" | cut -f1)"
sed -e "s|@VERSION@|$VERSION|" -e "s|@MAINTAINER@|$MAINTAINER|" -e "s|@HOMEPAGE@|$HOMEPAGE|" -e "s|@SIZE@|$SIZE|" \
    "$ROOT/packaging/deb/control.in" > "$PKG/DEBIAN/control"
[[ -f $STAGE/conffiles ]] && install -m 644 "$STAGE/conffiles" "$PKG/DEBIAN/conffiles"

mkdir -p "$ROOT/dist"
OUT="$ROOT/dist/tortue_${VERSION}_all.deb"
dpkg-deb --root-owner-group -Zxz --build "$PKG" "$OUT" >/dev/null
echo "Construit : $OUT"
