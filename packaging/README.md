# Empaquetage de Tortue

Rien ici ne publie quoi que ce soit tant que le dépôt n'est pas public et que ses secrets n'existent pas.
Tout se construit dans `dist/` (ignoré par git).

| Fichier | Rôle |
|---|---|
| `../Makefile` | `make install DESTDIR=… PREFIX=/usr` : arborescence commune aux trois paquets |
| `project.env` | compte GitHub, mainteneur, URL du dépôt APT (**à compléter**) |
| `release.sh` | publie une version : monte la version partout, vérifie, commit, tag, push |
| `build-deb.sh` | construit `dist/tortue_<version>_all.deb` |
| `deb/control.in` | métadonnées et dépendances Debian/Ubuntu |
| `apt/build-repo.sh` | construit le dépôt APT signé dans `dist/repo` |
| `apt/tortue.sources.in` | source APT installée par le `.deb` (quand `apt/tortue.gpg` existe) |
| `arch/PKGBUILD` | paquet AUR (Arch, Manjaro, EndeavourOS) |
| `rpm/tortue.spec` | paquet RPM pour COPR (Fedora) |
| `test/test-distro.sh` | teste le paquet sur la distribution courante (WSL, distrobox, conteneur) |
| `test/test-podman.sh` | lance ce test dans des conteneurs Arch, Fedora, Debian et Ubuntu |
| `../.github/workflows/release.yml` | Action GitHub déclenchée par un tag `vX.Y.Z` : Release, dépôt APT, AUR |

## Publier une version
```bash
packaging/release.sh                    # patch : 0.1.0 → 0.1.1, notes = commits depuis la dernière version
packaging/release.sh 1.0.0 -m "Première version stable"
packaging/release.sh minor -n           # dry-run : montre ce qui serait fait
packaging/release.sh -a --no-push       # inclut les modifs non commitées, ne pousse pas
```
Le script :
1. refuse une version qui ne monte pas (apt, pacman et dnf ignoreraient la mise à jour) ou un tag existant ;
2. écrit la version dans `tortue/__init__.py`, `arch/PKGBUILD`, `rpm/tortue.spec` (+ son `%changelog`) et `CHANGELOG.md` ;
3. vérifie la syntaxe Python (3.10 minimum) et construit le `.deb` ; en cas d'échec, tout est remis comme avant ;
4. commit, crée le tag annoté `vX.Y.Z`, demande confirmation et pousse.

Sur le tag, l'Action GitHub publie : Release GitHub avec le `.deb`, dépôt APT sur GitHub Pages, PKGBUILD sur l'AUR.
COPR reconstruit le `.rpm` de lui-même grâce à son webhook.

## Côté utilisateurs
| Distribution | Première installation | Mises à jour |
|---|---|---|
| Debian / Ubuntu / Mint | `sudo apt install ./tortue_X.Y.Z_all.deb` (depuis les Releases) | `apt upgrade` (le paquet a ajouté le dépôt) |
| Arch | `yay -S tortue` | `yay -Syu` |
| Fedora | `sudo dnf copr enable ordigit/tortue && sudo dnf install tortue` | `dnf upgrade` |

La config (`~/.config/tortue`) et l'historique (`~/.local/share/tortue`) ne sont jamais touchés par les paquets.

## Tester en local
```bash
packaging/build-deb.sh
sudo apt install ./dist/tortue_*_all.deb   # retirer avant le lien ~/.local/bin/tortue d'install.sh
sudo apt remove tortue
```

## Tester sur d'autres distributions
`test/test-distro.sh` teste le paquet de la distribution où il tourne : construction, installation (dépendances
résolues par apt/dnf/pacman), fichiers en place, chargement de GTK/VTE/GtkSourceView, fenêtre ouverte 5 s,
désinstallation. Le code testé est celui du dossier, modifications non commitées comprises (fichiers ignorés exclus).

**Dans des conteneurs podman** (sur cette machine, sans écran : la fenêtre s'ouvre dans Xvfb) :
```bash
sudo apt install podman                      # une fois
packaging/test/test-podman.sh                # arch, fedora, debian, ubuntu 24.04, ubuntu 22.04
packaging/test/test-podman.sh arch fedora    # seulement celles-là
```
Journaux dans `dist/test/<distribution>.log`. Ubuntu 22.04 vérifie Python 3.10 (secours `tomli`) et un VTE plus ancien.

**Dans WSL (Windows 11)** : la fenêtre s'affiche sous Windows grâce à WSLg.
```powershell
wsl --install FedoraLinux-42     # nom exact : wsl --list --online
wsl --install archlinux
```
Puis, dans la distribution : cloner le dépôt (`gh auth login`, puis `gh repo clone ordigit/tortue`) et lancer
```bash
packaging/test/test-distro.sh             # options : --build-only, --no-gui, --keep (laisser installé)
```
Sur Arch, le script met d'abord tout le système à jour (`pacman -Syu`, obligatoire avant d'installer sur Arch)
et initialise le trousseau de pacman si c'est une installation neuve.

## Mise en service
1. ✅ Rendre le dépôt `ordigit/tortue` public. Vérifier le nom du projet COPR (`ordigit/tortue`).
2. ✅ **APT** : clé dédiée `gpg --quick-gen-key "Tortue APT <ordigit@proton.me>" ed25519 sign never` ; secrets GitHub `GPG_PRIVATE_KEY`
   (`gpg --armor --export-secret-keys`) et `GPG_KEY_ID` ; GitHub Pages → source « GitHub Actions », environnement `github-pages` ouvert aux tags `v*`.
   Copier la clé publique dans `apt/tortue.gpg` (`gpg --export`) pour que le `.deb` installe la source APT.
3. **AUR** : compte sur aur.archlinux.org avec une clé SSH dédiée ; secret `AUR_SSH_PRIVATE_KEY`, variable `AUR_EMAIL`.
   Vérifier que le nom `tortue` est libre sur l'AUR.
4. **COPR** : compte FAS sur copr.fedorainfracloud.org, projet `tortue` (chroots Fedora voulus), paquet de type
   SCM : URL du dépôt git, spec `packaging/rpm/tortue.spec`, méthode `spectool`, « build on tag » ; ajouter
   le webhook GitHub indiqué dans Settings → Integrations du projet COPR.
5. ✅ Action GitHub : active dans `.github/workflows/release.yml` ; l'étape AUR attend la variable `AUR_EMAIL`.
