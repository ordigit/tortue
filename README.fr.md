# 🐢 Tortue

**Un terminal Linux avec une boîte de saisie style IDE.**

Tortue a l'allure et le comportement de gnome-terminal, mais on tape ses commandes dans un vrai éditeur de texte en
bas de la fenêtre. On sélectionne à la souris, on copie et colle avec Ctrl+C / Ctrl+V, on écrit des commandes de
plusieurs lignes avec Shift+Entrée, on annule avec Ctrl+Z. Puis Entrée pour exécuter.

La boîte s'efface quand il le faut. Les programmes plein écran (vim, less, htop, nano) et les outils interactifs
reçoivent directement les touches, et les demandes de mot de passe ont un champ masqué qui n'est jamais conservé
ni copié.

Écrit en Python 3, GTK 3 et VTE 2.91 (le moteur de gnome-terminal).

*English version: [README.md](README.md)*

## À qui s'adresse Tortue

Tortue s'adresse aux gens qui veulent garder les raccourcis classiques d'un éditeur ou d'un IDE (copier, coller,
tout sélectionner, annuler) dans un terminal qui conserve toutes les fonctions de base d'un terminal.

Dans un terminal classique, Ctrl+C arrête le programme en cours au lieu de copier, Ctrl+V ne colle pas et la
souris ne peut pas placer le curseur dans la commande. Tortue garde les réflexes de l'éditeur, sans renoncer aux
onglets, au shell, aux programmes plein écran, à ssh ou à sudo.

## Installation

### Debian, Ubuntu, Linux Mint
Télécharger `tortue_X.Y.Z_all.deb` depuis la page [Releases](https://github.com/ordigit/tortue/releases), puis :
```bash
sudo apt install ./tortue_X.Y.Z_all.deb
```
Le paquet ajoute aussi le dépôt APT de Tortue : les versions suivantes arrivent avec les mises à jour habituelles
du système (`sudo apt update && sudo apt upgrade`).

### Arch Linux, Manjaro, EndeavourOS (AUR)
```bash
yay -S tortue          # ou tout autre assistant AUR ; mises à jour avec yay -Syu
```

### Fedora (COPR)
```bash
sudo dnf copr enable ordigit/tortue
sudo dnf install tortue    # mises à jour avec sudo dnf upgrade
```

### Depuis les sources (toute distribution)
Installer les dépendances, puis lancer l'installateur. Il ajoute une commande `tortue` dans `~/.local/bin` et une
entrée dans le menu des applications.

| Distribution | Dépendances |
|---|---|
| Debian / Ubuntu | `sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91 gir1.2-gtksource-4 bash-completion` |
| Arch | `sudo pacman -S python-gobject gtk3 vte3 gtksourceview4 bash-completion` |
| Fedora | `sudo dnf install python3-gobject gtk3 vte291 gtksourceview4 bash-completion` |

```bash
git clone https://github.com/ordigit/tortue.git
cd tortue
./install.sh           # ou ./bin/tortue pour l'essayer sans l'installer
```
Python 3.11 ou plus récent est requis. Python 3.10 fonctionne aussi avec le module `tomli` (`python3-tomli`).

## Fonctionnement

Tortue lit lui-même la sortie du terminal au lieu de brancher le shell directement sur VTE. Il connaît donc à tout
moment l'état du terminal (écho, mode canonique), le programme au premier plan et l'écran alternatif. Il en déduit
l'un de cinq modes :

| Mode | Quand | Boîte de saisie |
|---|---|---|
| `shell` | le shell attend à son invite | complétion + historique |
| `password` | écho coupé (sudo, ssh, passwd…) | champ masqué 🔑, jamais conservé ni copiable |
| `direct` | programme plein écran (vim, less, htop) ou outil en mode raw absent de `line_mode_programs` | masquée, les touches vont directement au programme |
| `repl` | programme en mode raw listé dans `line_mode_programs` (python3, ssh…) | Entrée envoie la ligne ; Tab et ↑ passent la main au programme |
| `line` | programme qui lit des lignes entières (cat, ping, `input()` de Python) | Entrée envoie la ligne |

**Complétion.** En mode `popup`, Tab ouvre un menu style IDE alimenté par la vraie complétion bash
(bash-completion, donc git, apt, systemctl… complètent leurs arguments). En mode `inline`, une suggestion grisée
apparaît pendant la frappe, comme dans fish (historique d'abord, puis fichiers) : on l'accepte avec → / Fin / Tab.

**Coloration.** La commande se colore pendant la frappe, comme avec fish ou ble.sh : commande en vert, ou en rouge
si elle est introuvable, options, chaînes, variables, opérateurs et commentaires avec les couleurs du thème. Les alias
et fonctions de votre `.bashrc` sont reconnus. Pour désactiver : `syntax_highlight = false`.

**ssh, python et autres programmes interactifs** (mode `repl`). La boîte ne connaît ni les fichiers ni
l'historique d'un serveur distant : elle passe donc la main au programme. Tab envoie la ligne suivie de Tab (c'est
le bash distant qui complète), et ↑ dans une boîte vide affiche la commande précédente du programme. Entrée
l'exécute, Ctrl+C annule, et la boîte revient.

**ble.sh.** Tortue termine les commandes par `C-j` et envoie le multi-ligne en bracketed paste. Ça fonctionne avec
readline comme avec ble.sh (même si `enable-bracketed-paste off` est dans `.inputrc`).

## Configuration

Les réglages sont dans `~/.config/tortue/config.toml`, créé au premier lancement avec toutes les options en
commentaire. Décommenter ce qu'on veut changer ; ce qui manque garde sa valeur par défaut. Les changements
s'appliquent au prochain démarrage de Tortue (fermer d'abord toutes les fenêtres Tortue).
Si le fichier contient une erreur de syntaxe, Tortue l'affiche et démarre avec les valeurs par défaut.

Les sections qui suivent expliquent les principaux réglages. Toutes les options sont listées dans la
[Référence de configuration](#référence-de-configuration).

Essayer une autre configuration sans toucher à la sienne : `TORTUE_CONFIG=/chemin/test.toml tortue`.

## Boîte de saisie : fixe ou flottante

Se règle avec `position` dans la section `[input]`. Les deux modes ont exactement les mêmes fonctions (sélection à
la souris, Ctrl+C / Ctrl+V, Shift+Entrée, annulation, historique, complétion) ; seul l'emplacement change.

**`fixed`** (défaut) : une boîte style IDE fixée en bas de chaque onglet, sous la sortie du terminal.
- La sortie défile au-dessus, la boîte ne bouge pas.
- Elle s'agrandit avec les commandes de plusieurs lignes jusqu'à `max_lines` lignes visibles, puis défile à
  l'intérieur.
- L'invite reste dans le terminal au-dessus ; la boîte sert à taper.

**`floating`** : ni boîte ni bordure. On tape juste après l'invite du shell, sur la ligne du curseur, comme dans
gnome-terminal ou kitty.
- Le texte suit la grille du terminal : même police, même largeur de cellule, retour à la ligne au bord de la
  fenêtre.
- La première ligne commence après l'invite ; les suivantes repartent de la colonne 0, comme dans un vrai terminal.
- Tout reste affiché (`max_lines` ne s'applique pas ; la limite est la hauteur de la fenêtre). Quand une commande
  de plusieurs lignes atteint le bas de l'écran, le terminal défile pour lui faire de la place.
- Les demandes de mot de passe apparaissent aussi après l'invite (« [sudo] password: »), en champ masqué.

Dans les deux modes, la saisie disparaît en mode `direct` (vim, less, htop…) et revient quand le programme se
termine.

```toml
[input]
position = "floating"   # ou "fixed"
min_lines = 1           # boîte fixe seulement : hauteur au repos
max_lines = 10          # boîte fixe seulement
```

## Thèmes

Se règle avec `theme` dans la section `[appearance]`. Tortue n'a pas son propre format de thème : il réutilise
celui que vous avez déjà.

| `theme` | Ce que Tortue lit |
|---|---|
| `"kitty"` (défaut) | `~/.config/kitty/kitty.conf`, en suivant ses lignes `include` : les 16 couleurs, l'avant-plan, l'arrière-plan, la couleur et la forme du curseur, les couleurs de sélection, `font_family`, `font_size` et `window_padding_width`. Changez de thème kitty (`kitty +kitten themes`) et Tortue le reprend au lancement suivant. Sans kitty, les couleurs par défaut de kitty sont utilisées. |
| `"gnome-terminal"` | le profil par défaut de gnome-terminal : palette, police (sauf s'il utilise la police système), historique, et les couleurs du thème GTK quand le profil a « Utiliser les couleurs du thème système » activé |
| `"/chemin/fichier.conf"` | n'importe quel fichier de thème kitty (le nom doit finir par `.conf` ; `~` est accepté). Il y en a des centaines dans [kitty-themes](https://github.com/kovidgoyal/kitty-themes) |

La boîte de saisie et la barre de recherche suivent automatiquement les couleurs du terminal.

`font`, `padding` et `input_font` remplacent ce que donne le thème ; les laisser vides (`""`, `-1`) pour garder les
valeurs du thème. Les polices suivent le format Pango : `"Famille Taille"`, par ex. `"Fira Code 12"`.

```toml
[appearance]
theme = "~/kitty-themes/themes/Dracula.conf"
font = "Fira Code 12"   # garder les couleurs Dracula, changer seulement la police
```

## Raccourcis clavier

| Touche | Action |
|---|---|
| Entrée | Exécuter |
| Shift+Entrée | Nouvelle ligne |
| Ctrl+C / Ctrl+X / Ctrl+V / Ctrl+A | Copier / couper / coller / tout sélectionner (dans la boîte ou dans la sortie du terminal) |
| Ctrl+Z / Ctrl+Shift+Z | Annuler / rétablir |
| ↑ / ↓ | Historique (`~/.local/share/tortue/history`) |
| Tab | Complétion |
| Ctrl+Shift+C | Interrompre le programme en cours (SIGINT) |
| Ctrl+D (boîte vide) | Fin de saisie (EOF) : quitte python, termine `cat`, déconnecte ssh ; à l'invite du shell, ferme l'onglet comme `exit` |
| Ctrl+Shift+F | Rechercher dans la sortie |
| Ctrl+Shift+T / Ctrl+Shift+W | Nouvel onglet / fermer l'onglet |
| Shift+PgUp / Shift+PgDn (PgUp / PgDn hors mode `direct`) | Remonter / descendre d'une page dans la sortie |
| Ctrl+PgUp / Ctrl+PgDn, Ctrl+Shift+Tab / Ctrl+Tab | Onglet précédent / suivant |
| Ctrl+± / Ctrl+0 | Zoom |
| F11 | Plein écran |

En mode `direct` (vim, less…), Ctrl+C va au programme : copier et coller avec Ctrl+Shift+C / Ctrl+Shift+V, comme
dans gnome-terminal. Les commandes qui commencent par une espace ne vont pas dans l'historique.

Tous les raccourcis se changent dans la section `[keybindings]` (voir [`[keybindings]`](#keybindings)).

## Référence de configuration

### `[general]`
| Option | Défaut | Rôle |
|---|---|---|
| `shell` | `""` | Shell à lancer ; vide = `$SHELL` |
| `confirm_close` | `true` | Demander avant de fermer un onglet où un programme tourne |
| `start_mode` | `"maximized"` | `"maximized"`, `"fullscreen"` ou `"normal"` |
| `copy_on_select` | `true` | Copier le texte dans le presse-papiers dès qu'il est sélectionné à la souris |

### `[appearance]`
| Option | Défaut | Rôle |
|---|---|---|
| `theme` | `"kitty"` | `"kitty"`, `"gnome-terminal"` ou le chemin d'un fichier de thème kitty (voir [Thèmes](#thèmes)) |
| `font` | `""` | Police du terminal, par ex. `"JetBrains Mono 12"` ; vide = celle du thème |
| `padding` | `-1` | Marge intérieure en pixels ; `-1` = celle du thème |
| `input_font` | `""` | Police de la boîte de saisie ; vide = police du terminal |
| `scrollback_lines` | `10000` | Lignes gardées dans l'historique quand `unlimited_scrollback` est désactivé |
| `unlimited_scrollback` | `true` | Garder toute la sortie |
| `search_match_color` | `"rgba(255, 217, 0, 0.35)"` | Surlignage de chaque résultat de recherche (toute couleur CSS) |
| `search_current_color` | `"rgba(255, 115, 0, 0.70)"` | Surlignage du résultat courant |

### `[input]`
| Option | Défaut | Rôle |
|---|---|---|
| `autocomplete` | `"popup"` | `"popup"` (menu) ou `"inline"` (suggestion grisée) |
| `syntax_highlight` | `true` | Couleurs pendant la frappe ; commande introuvable en rouge |
| `position` | `"fixed"` | `"fixed"` ou `"floating"` (voir [Boîte de saisie](#boîte-de-saisie--fixe-ou-flottante)) |
| `min_lines` | `1` | Hauteur de la boîte fixe, en lignes, quand la commande est courte |
| `max_lines` | `10` | Lignes visibles dans la boîte fixe avant qu'elle défile |
| `history_size` | `5000` | Commandes gardées dans l'historique |
| `program_completion` | `true` | Dans ssh, python… : Tab et ↑ passent la main au programme. `false` : Tab indente et ↑ reste dans la boîte |
| `line_mode_programs` | shells, python, ssh, psql… | Programmes en mode raw qui gardent la boîte de saisie (mode `repl`) ; tout autre programme raw passe en mode `direct` |
| `password_programs` | sudo, su, ssh, doas… | Programmes qui lisent un mot de passe caractère par caractère |

### `[keybindings]`
Chaque raccourci se change, au format d'accélérateur GTK : `<Control>`, `<Shift>`, `<Alt>`, `<Super>` suivis d'un
nom de touche (`t`, `F11`, `Page_Down`, `plus`…). Une chaîne vide désactive le raccourci.

Actions : `copy`, `interrupt`, `eof`, `suspend`, `clear`, `search`, `new_tab`, `close_tab`, `next_tab`, `prev_tab`,
`zoom_in`, `zoom_out`, `zoom_reset`, `direct_copy`, `direct_paste`, `fullscreen`.

### Exemples

Un terminal classique : taper après l'invite, avec des suggestions à la fish.
```toml
[input]
position = "floating"
autocomplete = "inline"
```

Son propre thème et sa police, et pas de confirmation à la fermeture des onglets.
```toml
[general]
confirm_close = false
start_mode = "normal"

[appearance]
theme = "~/.config/kitty/themes/Cobalt2.conf"
font = "JetBrains Mono 13"
input_font = "JetBrains Mono 12"
padding = 8
```

Garder la boîte de saisie pour plus d'outils, et passer les onglets sur Alt.
```toml
[input]
line_mode_programs = ["bash", "zsh", "python3", "ipython", "ssh", "psql", "node", "redis-cli"]

[keybindings]
new_tab = "<Alt>t"
close_tab = "<Alt>w"
next_tab = "<Alt>Right"
prev_tab = "<Alt>Left"
```

## Limite connue
En mode flottant, quand une longue ligne se coupe au milieu d'un mot, Pango affiche un « - » au bout de la ligne.
Il n'existe qu'à l'écran (jamais copié ni envoyé) et GTK 3 ne permet pas de le désactiver.

## Licence
Copyright © 2026 ordigit.

Tortue est un logiciel libre : vous pouvez le redistribuer et/ou le modifier selon les termes de la GNU General
Public License publiée par la Free Software Foundation, version 3 de la licence ou (à votre choix) toute version
ultérieure. Voir [LICENSE](LICENSE).
