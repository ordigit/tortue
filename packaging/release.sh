#!/usr/bin/env bash
# Publie une nouvelle version de Tortue : monte la version partout, vérifie, construit le .deb en local,
# commit, crée le tag et pousse. L'Action GitHub (packaging/github/release.yml) fait le reste à partir du tag :
# Release GitHub + dépôt APT, AUR, COPR.
#
#   packaging/release.sh [VERSION|patch|minor|major] [options]
#
#   VERSION            ex. 1.0.1 (défaut : patch, soit 0.1.0 → 0.1.1)
#   -m, --message TXT  notes de version (défaut : sujets des commits depuis la dernière version)
#   -a, --all          inclut dans le commit de version les modifications non commitées de Tortue
#   -n, --dry-run      affiche ce qui serait fait, sans rien modifier
#       --no-push      commit et tag en local seulement (git push plus tard)
#   -y, --yes          ne demande pas de confirmation avant de pousser
set -euo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$ROOT"

die() { echo "release: $*" >&2; exit 1; }
usage() { sed -n '2,15s/^# \{0,1\}//p' "$0"; exit "${1:-0}"; }

TARGET=patch MESSAGE="" ALL=0 DRY=0 PUSH=1 YES=0
while (($#)); do
    case $1 in
        -m|--message) MESSAGE=${2:?}; shift ;;
        -a|--all) ALL=1 ;;
        -n|--dry-run) DRY=1 ;;
        --no-push) PUSH=0 ;;
        -y|--yes) YES=1 ;;
        -h|--help) usage ;;
        -*) echo "Option inconnue : $1" >&2; usage 1 ;;
        *) TARGET=$1 ;;
    esac
    shift
done

INIT=tortue/__init__.py PKGBUILD=packaging/arch/PKGBUILD SPEC=packaging/rpm/tortue.spec
. packaging/project.env
CUR="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$INIT")"
[[ $CUR =~ ^([0-9]+)\.([0-9]+)\.([0-9]+)$ ]] || die "version actuelle illisible : $CUR"
MA=${BASH_REMATCH[1]} MI=${BASH_REMATCH[2]} PA=${BASH_REMATCH[3]}
case $TARGET in
    patch) NEW="$MA.$MI.$((PA + 1))" ;;
    minor) NEW="$MA.$((MI + 1)).0" ;;
    major) NEW="$((MA + 1)).0.0" ;;
    *) NEW=$TARGET ;;
esac
[[ $NEW =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "version invalide : $NEW (attendu : X.Y.Z)"
[[ $(printf '%s\n%s\n' "$CUR" "$NEW" | sort -V | tail -1) == "$NEW" && $NEW != "$CUR" ]] \
    || die "$NEW doit être plus grand que la version actuelle ($CUR) : apt, pacman et dnf ignoreraient la mise à jour"

# Dans un dépôt partagé, tags préfixés pour ne pas se mêler au reste ; dans le dépôt tortue : vX.Y.Z
TOP="$(git rev-parse --show-toplevel)"
if [[ $TOP == "$ROOT" ]]; then PREFIX_TAG=v; else PREFIX_TAG=tortue-v; fi
TAG="$PREFIX_TAG$NEW"
git rev-parse -q --verify "refs/tags/$TAG" >/dev/null && die "le tag $TAG existe déjà"

DIRTY="$(git status --porcelain -- .)"
if [[ -n $DIRTY && $ALL == 0 ]]; then
    echo "$DIRTY" >&2
    die "modifications non commitées dans Tortue : commitez-les d'abord, ou ajoutez -a pour les inclure"
fi

if [[ -z $MESSAGE ]]; then
    LAST="$(git describe --tags --abbrev=0 --match "${PREFIX_TAG}[0-9]*" 2>/dev/null || true)"
    MESSAGE="$(git log --format='- %s' ${LAST:+"$LAST"..HEAD} -- . | head -30)"
    [[ -n $MESSAGE ]] || MESSAGE="- Maintenance"
fi
[[ $MESSAGE == -* ]] || MESSAGE="- $MESSAGE"

echo "Tortue $CUR → $NEW   (tag $TAG$( ((PUSH)) || echo ', sans push'))"
echo "$MESSAGE"
if ((DRY)); then
    echo "(dry-run : rien n'a été modifié)"
    exit 0
fi

# 1. Version partout (copie de sauvegarde pour annuler en cas d'échec)
BAK="$(mktemp -d)"; trap 'rm -rf "$BAK"' EXIT
cp --parents "$INIT" "$PKGBUILD" "$SPEC" CHANGELOG.md "$BAK/"
TODAY="$(date +%F)"
sed -i "s/^__version__ = \".*\"/__version__ = \"$NEW\"/" "$INIT"
sed -i -e "s/^pkgver=.*/pkgver=$NEW/" -e "s/^pkgrel=.*/pkgrel=1/" "$PKGBUILD"
sed -i -e "s/^\(Version: *\).*/\1$NEW/" -e "s/^\(Release: *\)[0-9]*/\11/" "$SPEC"
RPMLOG="* $(LC_ALL=C date '+%a %b %d %Y') $MAINTAINER - $NEW-1"$'\n'"${MESSAGE//%/%%}"$'\n'   # % = macro rpm
E="$RPMLOG" awk '{print} /^%changelog$/{print ENVIRON["E"]}' "$SPEC" > "$SPEC.tmp" && mv "$SPEC.tmp" "$SPEC"
{ sed -n '1,2p' CHANGELOG.md; printf '## %s (%s)\n%s\n\n' "$NEW" "$TODAY" "$MESSAGE"; sed -n '3,$p' CHANGELOG.md; } > CHANGELOG.tmp
mv CHANGELOG.tmp CHANGELOG.md

# 2. Vérifications : syntaxe Python (3.10 minimum) et construction du .deb
undo() { cp -r "$BAK"/. .; die "$1 : version annulée, rien n'est publié"; }
python3 -c "import ast,glob; [ast.parse(open(f).read(), f, feature_version=(3,10)) for f in glob.glob('tortue/*.py')]" \
    || undo "erreur de syntaxe Python"
./packaging/build-deb.sh || undo "échec de construction du .deb"

# 3. Commit, tag, push
git add -- .
git commit -q -m "Tortue $NEW"$'\n\n'"$MESSAGE" -- .   # seulement Tortue, pas le reste de l'index
git tag -a "$TAG" -m "Tortue $NEW"$'\n\n'"$MESSAGE"
echo "Commit et tag $TAG créés."
if ((PUSH)); then
    if ((!YES)); then
        read -rp "Pousser le commit et le tag $TAG vers origin ? [o/N] " r
        [[ $r == [oOyY]* ]] || { echo "Non poussé. Plus tard : git push origin HEAD $TAG"; exit 0; }
    fi
    git push -q origin HEAD "$TAG"
    echo "Poussé. L'Action GitHub publie la version à partir du tag."
fi
