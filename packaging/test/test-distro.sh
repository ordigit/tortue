#!/usr/bin/env bash
# Teste le paquet de Tortue sur la distribution où il tourne : Debian/Ubuntu (.deb), Fedora (.rpm) ou Arch (PKGBUILD).
# À lancer dans une distribution WSL, un conteneur podman (voir test-podman.sh) ou distrobox.
#
#   packaging/test/test-distro.sh [options]
#
#   --tarball FICHIER  archive des sources (tortue-X.Y.Z.tar.gz) ; défaut : créée depuis ce dépôt git
#   --build-only       construit le paquet sans l'installer
#   --no-gui           n'essaie pas d'ouvrir la fenêtre
#   --keep             laisse Tortue installé à la fin (défaut : désinstallé pour tester la suppression)
#
# Étapes : dépendances de construction → paquet → installation (dépendances résolues par apt/dnf/pacman)
# → fichiers installés → import des modules Python avec GTK/VTE/GtkSourceView → fenêtre ouverte 5 s
# (écran réel, WSLg, ou Xvfb s'il n'y a pas d'écran) → désinstallation.
set -euo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
TARBALL="" BUILD_ONLY=0 GUI=1 KEEP=0
while (($#)); do
    case $1 in
        --tarball) TARBALL="$(readlink -f "${2:?}")"; shift ;;
        --build-only) BUILD_ONLY=1 ;;
        --no-gui) GUI=0 ;;
        --keep) KEEP=1 ;;
        -h|--help) sed -n '2,16s/^# \{0,1\}//p' "$0"; exit 0 ;;
        *) echo "Option inconnue : $1" >&2; exit 2 ;;
    esac
    shift
done

step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
ok()   { printf '\033[1;32m  ✓ %s\033[0m\n' "$*"; }
fail() { printf '\033[1;31m  ✗ %s\033[0m\n' "$*" >&2; exit 1; }
SUDO=""; ((EUID == 0)) || SUDO=sudo

. /etc/os-release
case " $ID ${ID_LIKE:-} " in
    *" arch "*) FAMILY=arch ;;
    *" fedora "*) FAMILY=fedora ;;
    *" debian "*|*" ubuntu "*) FAMILY=debian ;;
    *) fail "distribution non prise en charge : ${PRETTY_NAME:-$ID}" ;;
esac
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/tortue/__init__.py")"
WORK="$(mktemp -d /tmp/tortue-test.XXXXXX)"
chmod 755 "$WORK"
echo "Tortue $VERSION sur ${PRETTY_NAME:-$ID} ($FAMILY) — dossier de travail $WORK"

pkg_install() {   # installe des paquets de la distribution
    case $FAMILY in
        debian) $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -q "$@" >/dev/null ;;
        fedora) $SUDO dnf install -y -q "$@" >/dev/null ;;
        arch)   $SUDO pacman -S --needed --noconfirm -q "$@" >/dev/null ;;
    esac
}

step "Préparation des outils"
case $FAMILY in
    debian)
        need=(); for t in make tar gzip git dpkg-deb; do command -v $t >/dev/null || need+=("$t"); done
        if ((${#need[@]})); then $SUDO apt-get update -q >/dev/null; pkg_install make tar gzip git; fi ;;
    fedora) pkg_install rpm-build tar gzip git ;;
    arch)
        # WSL : trousseau pacman pas encore initialisé sur une installation neuve
        [[ -f /etc/pacman.d/gnupg/trustdb.gpg ]] || { $SUDO pacman-key --init >/dev/null; $SUDO pacman-key --populate archlinux >/dev/null; }
        $SUDO pacman -Syu --noconfirm -q >/dev/null
        pkg_install base-devel tar gzip git ;;
esac
ok "outils installés"

step "Archive des sources"
if [[ -z $TARBALL ]]; then
    # Fichiers suivis + nouveaux fichiers non ignorés : teste aussi les modifications pas encore commitées
    TARBALL="$WORK/tortue-$VERSION.tar.gz"
    (cd "$ROOT" && git ls-files -co --exclude-standard | while read -r f; do if [[ -e $f ]]; then echo "$f"; fi; done) \
        | tar -C "$ROOT" -czf "$TARBALL" --transform "s,^,tortue-$VERSION/," -T -
fi
[[ -f $TARBALL ]] || fail "archive introuvable : $TARBALL"
LIST="$(tar -tzf "$TARBALL")"
grep -qx "tortue-$VERSION/tortue/app.py" <<<"$LIST" || fail "l'archive ne contient pas tortue-$VERSION/tortue/app.py"
ok "$(grep -vc '/$' <<<"$LIST") fichiers dans $(basename "$TARBALL")"
tar -xzf "$TARBALL" -C "$WORK"
SRC="$WORK/tortue-$VERSION"

step "Construction du paquet"
case $FAMILY in
    debian)
        "$SRC/packaging/build-deb.sh" >/dev/null
        PKG="$(ls "$SRC"/dist/tortue_*_all.deb)" ;;
    fedora)
        mkdir -p "$WORK/rpm/SOURCES"
        cp "$TARBALL" "$WORK/rpm/SOURCES/tortue-$VERSION.tar.gz"
        # builddep : intégré à dnf5 (Fedora ≥ 41), plugin dnf-plugins-core avant
        $SUDO dnf builddep -y -q "$SRC/packaging/rpm/tortue.spec" &>/dev/null \
            || { pkg_install dnf-plugins-core; $SUDO dnf builddep -y -q "$SRC/packaging/rpm/tortue.spec" >/dev/null; }
        rpmbuild -bb --quiet --define "_topdir $WORK/rpm" "$SRC/packaging/rpm/tortue.spec" >/dev/null
        PKG="$(ls "$WORK"/rpm/RPMS/noarch/tortue-*.rpm)" ;;
    arch)
        mkdir -p "$WORK/arch"
        cp "$SRC/packaging/arch/PKGBUILD" "$WORK/arch/"
        cp "$TARBALL" "$WORK/arch/tortue-$VERSION.tar.gz"   # nom attendu par source=() : pas de téléchargement
        # Dépendances lues dans le PKGBUILD, installées avant makepkg (qui ne tourne pas en root)
        mapfile -t DEPS < <(cd "$WORK/arch" && bash -c '. ./PKGBUILD; printf "%s\n" "${depends[@]}" "${makedepends[@]}"')
        pkg_install "${DEPS[@]}"
        if ((EUID == 0)); then
            id builder &>/dev/null || useradd -m builder
            chown -R builder "$WORK/arch"
            su builder -c "cd '$WORK/arch' && makepkg -f --noconfirm >/dev/null"
        else
            (cd "$WORK/arch" && makepkg -f --noconfirm >/dev/null)
        fi
        PKG="$(ls "$WORK"/arch/tortue-*-any.pkg.tar.*)" ;;
esac
ok "$(basename "$PKG")"
if ((BUILD_ONLY)); then
    echo; echo "Paquet construit (--build-only) : $PKG"
    exit 0
fi

step "Installation (dépendances résolues par le gestionnaire de paquets)"
case $FAMILY in
    debian) $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -q "$PKG" >/dev/null ;;
    # fedora) $SUDO dnf install -y -q "$PKG" >/dev/null ;;
    # -> FIX Fedora : un test qui échoue avant la désinstallation laisse l'ancien Tortue installé ; « dnf install »
    #    d'un rpm de même version/release ne fait alors rien et on teste l'ANCIEN code. On retire d'abord, puis
    #    on installe : remplacé par les 2 lignes suivantes.
    fedora) rpm -q tortue &>/dev/null && $SUDO dnf remove -y -q tortue >/dev/null
            $SUDO dnf install -y -q "$PKG" >/dev/null ;;
    # arch)   $SUDO pacman -U --noconfirm -q "$PKG" >/dev/null ;;
    # -> FIX Arch (erreur : invalid option '-q') : -q n'existe pas pour -U (seulement -S/-Q) ; la sortie est déjà
    #    envoyée vers /dev/null. Remplacé par la ligne suivante (-q retiré) :
    arch)   $SUDO pacman -U --noconfirm "$PKG" >/dev/null ;;
esac
ok "installé"

step "Fichiers installés"
for f in /usr/bin/tortue /usr/lib/tortue/bin/tortue /usr/lib/tortue/tortue/app.py \
         /usr/lib/tortue/tortue/completion_helper.bash /usr/share/applications/tortue.desktop \
         /usr/share/icons/hicolor/scalable/apps/tortue.svg; do
    [[ -e $f ]] || fail "manquant : $f"
done

#[[ $(command -v tortue) == /usr/bin/tortue ]] || fail "la commande tortue n'est pas /usr/bin/tortue" -> FIX Fedora ligne erreur donc remplace apr les 4 lignes suivantes
hash -r
found=$(command -v tortue || true)
[[ -n $found && $(readlink -f "$found") == "$(readlink -f /usr/bin/tortue)" ]] \
    || fail "la commande tortue est « ${found:-introuvable} » au lieu de /usr/bin/tortue (PATH=$PATH)"
ok "lanceur, code, menu et icône en place"

step "Modules Python et bibliothèques (GTK 3, VTE 2.91, GtkSourceView 4)"
PYTHONPATH=/usr/lib/tortue python3 - <<'EOF' || fail "import impossible (voir ci-dessus)"
import sys, gi
for ns, v in (("Gtk", "3.0"), ("Vte", "2.91"), ("GtkSource", "4")):
    gi.require_version(ns, v)
from gi.repository import Vte
import tortue, tortue.config, tortue.app, tortue.window, tortue.tab, tortue.inputbox, tortue.completion
print(f"  Python {sys.version.split()[0]}, VTE {Vte.get_major_version()}.{Vte.get_minor_version()}.{Vte.get_micro_version()}, "
      f"TOML : {tortue.config.tomllib.__name__}, Tortue {tortue.__version__}")
EOF
ok "tous les modules se chargent"

if ((GUI)); then
    step "Ouverture de la fenêtre (5 s)"
    XVFB_PID=""
    case $FAMILY in   # au moins une police monospace (les conteneurs n'en ont aucune)
        debian) pkg_install fonts-dejavu-core ;;
        fedora) pkg_install dejavu-sans-mono-fonts ;;
        arch)   pkg_install ttf-dejavu ;;
    esac
    if [[ -z ${DISPLAY:-} && -z ${WAYLAND_DISPLAY:-} ]]; then
        case $FAMILY in
            debian) pkg_install xvfb ;;
            fedora) pkg_install xorg-x11-server-Xvfb ;;
            arch)   pkg_install xorg-server-xvfb ;;
        esac
        Xvfb :99 -screen 0 1280x800x24 &>/dev/null & XVFB_PID=$!
        export DISPLAY=:99
        sleep 1
        echo "  pas d'écran : Xvfb (écran virtuel)"
    fi
    # Bus D-Bus coupé : sinon, si un Tortue tourne déjà (distrobox partage la session), la fenêtre
    # s'ouvrirait dans ce Tortue-là et le test ne vérifierait rien.
    LOG="$WORK/gui.log"
    set +e
    (cd /tmp && DBUS_SESSION_BUS_ADDRESS=unix:path=/nonexistent timeout 5 tortue) &>"$LOG"
    rc=$?
    set -e
    [[ -n $XVFB_PID ]] && kill "$XVFB_PID" 2>/dev/null
    if ((rc == 124)); then
        ok "Tortue est resté ouvert 5 s sans planter"
    else
        tail -20 "$LOG" >&2
        fail "Tortue s'est arrêté (code $rc) : journal complet dans $LOG"
    fi
    # grep -qi "traceback" "$LOG" && { tail -20 "$LOG" >&2; fail "exception Python pendant l'exécution (voir $LOG)"; }
    # -> FIX Arch (python-cairo manquant) : les erreurs levées dans un callback GTK (dessin) s'impriment sans
    #    « Traceback », juste « TypeError: ... » ; le test passait donc à tort. Remplacé par la ligne suivante,
    #    qui détecte aussi toute ligne « XxxError: » / « XxxException: » (2 lignes avec le tail) :
    grep -Eqi "traceback|^[A-Za-z_.]+(Error|Exception):" "$LOG" \
        && { tail -20 "$LOG" >&2; fail "exception Python pendant l'exécution (voir $LOG)"; }
fi

if ((!KEEP)); then
    step "Désinstallation"
    case $FAMILY in
        debian) $SUDO env DEBIAN_FRONTEND=noninteractive apt-get remove -y -q tortue >/dev/null ;;
        fedora) $SUDO dnf remove -y -q tortue >/dev/null ;;
        # arch)   $SUDO pacman -R --noconfirm -q tortue >/dev/null ;;
        # -> FIX Arch : même erreur que pour -U, -q est invalide avec -R. Remplacé par la ligne suivante (-q retiré) :
        arch)   $SUDO pacman -R --noconfirm tortue >/dev/null ;;
    esac
    [[ ! -e /usr/bin/tortue && ! -e /usr/lib/tortue ]] || fail "des fichiers restent après la désinstallation"
    ok "plus aucun fichier de Tortue"
fi

printf '\n\033[1;32mSUCCÈS : Tortue %s sur %s\033[0m\n' "$VERSION" "${PRETTY_NAME:-$ID}"
rm -rf "$WORK"
