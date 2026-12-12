#!/usr/bin/env bash
# Teste les paquets de Tortue dans des conteneurs podman jetables (sans écran : la fenêtre s'ouvre dans Xvfb).
#
#   packaging/test/test-podman.sh [DISTRIBUTION…]
#
#   arch         Arch Linux (PKGBUILD)
#   fedora       Fedora, dernière version (.rpm)
#   debian       Debian stable (.deb)
#   ubuntu       Ubuntu 24.04 (.deb)
#   ubuntu2204   Ubuntu 22.04 (.deb ; Python 3.10 : teste le secours tomli et un VTE plus ancien)
#   (aucune)     toutes
#
# Le code testé est celui du dossier courant, modifications non commitées comprises (fichiers ignorés exclus).
# Journaux : dist/test/<distribution>.log
set -uo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
declare -A IMAGES=(
    [arch]=docker.io/library/archlinux:latest
    [fedora]=registry.fedoraproject.org/fedora:latest
    [debian]=docker.io/library/debian:stable
    [ubuntu]=docker.io/library/ubuntu:24.04
    [ubuntu2204]=docker.io/library/ubuntu:22.04
)
ORDER=(arch fedora debian ubuntu ubuntu2204)

command -v podman >/dev/null || { echo "podman n'est pas installé : sudo apt install podman" >&2; exit 1; }
(($#)) && TARGETS=("$@") || TARGETS=("${ORDER[@]}")
for d in "${TARGETS[@]}"; do
    [[ -n ${IMAGES[$d]:-} ]] || { echo "Distribution inconnue : $d (choix : ${ORDER[*]})" >&2; exit 2; }
done

VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/tortue/__init__.py")"
OUT="$ROOT/dist/test"
rm -rf "$OUT"; mkdir -p "$OUT/src"
TARBALL="$OUT/tortue-$VERSION.tar.gz"
(cd "$ROOT" && git ls-files -co --exclude-standard | while read -r f; do if [[ -e $f ]]; then echo "$f"; fi; done) \
    | tar -C "$ROOT" -czf "$TARBALL" --transform "s,^,tortue-$VERSION/," -T -
tar -xzf "$TARBALL" -C "$OUT/src"
echo "Sources : $TARBALL"

declare -A RESULT
for d in "${TARGETS[@]}"; do
    printf '\n\033[1m━━━ %s (%s) ━━━\033[0m\n' "$d" "${IMAGES[$d]}"
    # Copie des sources montée en écriture (le .deb s'y construit) ; l'archive, en lecture seule
    podman run --rm --pull=newer \
        -v "$OUT/src/tortue-$VERSION:/src:Z" \
        -v "$TARBALL:/tortue-$VERSION.tar.gz:ro,Z" \
        "${IMAGES[$d]}" \
        /src/packaging/test/test-distro.sh --tarball "/tortue-$VERSION.tar.gz" 2>&1 | tee "$OUT/$d.log"
    if ((PIPESTATUS[0] == 0)); then RESULT[$d]="✓ succès"; else RESULT[$d]="✗ échec (dist/test/$d.log)"; fi
    rm -rf "$OUT/src/tortue-$VERSION/dist"
done

printf '\n\033[1mRésumé — Tortue %s\033[0m\n' "$VERSION"
status=0
for d in "${TARGETS[@]}"; do
    printf '  %-11s %s\n' "$d" "${RESULT[$d]}"
    [[ ${RESULT[$d]} == ✓* ]] || status=1
done
exit $status
