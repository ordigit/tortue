# 🐢 Tortue

Terminal au style gnome-terminal avec une **boîte de saisie style IDE** en pied de page.
Python 3 + GTK 3 + VTE 2.91 (le moteur de gnome-terminal).

## À qui s'adresse Tortue

Tortue s'adresse aux gens qui veulent garder les raccourcis classiques d'un éditeur ou d'un IDE (copier, coller,
tout sélectionner, annuler) dans un terminal qui conserve toutes les fonctions de base d'un terminal.

Dans un terminal classique, Ctrl+C arrête le programme en cours au lieu de copier, Ctrl+V ne colle pas et la
souris ne peut pas placer le curseur dans la commande. Tortue garde les réflexes de l'éditeur, sans renoncer aux
onglets, au shell, aux programmes plein écran, à ssh ou à sudo.

## Lancer / installer
```bash
./bin/tortue          # lancer depuis le dossier
./install.sh          # menu Applications + commande « tortue » (~/.local/bin)
```

## Boîte de saisie
| Touche | Action |
|---|---|
| Entrée | Exécuter |
| Shift+Entrée | Nouvelle ligne (boîte fixe : jusqu'à `max_lines` lignes visibles ; flottante : tout reste affiché) |
| Ctrl+C / Ctrl+X / Ctrl+V / Ctrl+A | Copier / couper / coller / tout sélectionner |
| Suppr (sélection) | Effacer la sélection |
| Ctrl+Z / Ctrl+Shift+Z | Annuler / rétablir (GtkSourceView) |
| ↑ / ↓ | Historique (propre à Tortue : `~/.local/share/tortue/history`) |
| Tab | Autocomplétion |
| Ctrl+Shift+C | Interrompre (SIGINT) |
| Ctrl+D (boîte vide) | Fin de saisie (EOF) : quitte python, termine `cat`, déconnecte ssh ; à l'invite du shell, ferme l'onglet comme `exit` |
| Ctrl+Shift+F | Rechercher dans la sortie |
| Ctrl+Shift+T / W | Nouvel onglet / fermer |
| Ctrl+PgUp / PgDn, Ctrl+Shift+Tab / Ctrl+Tab | Onglet précédent / suivant (en boucle) |
| Ctrl+± / Ctrl+0 | Zoom |
| F11 | Plein écran |

Ctrl+C copie la sélection la plus récente : celle de la boîte, ou celle de la zone du terminal.
Tous les raccourcis se changent dans `~/.config/tortue/config.toml` (créé au premier lancement).

## Comment sont gérés les 3 problèmes
Tortue lit lui-même la sortie du PTY (il n'est pas branché directement sur VTE). Il connaît donc à tout moment l'état
termios du terminal, le programme au premier plan et l'écran alternatif. Cinq modes en découlent (`ptyproc.py`) :

| Mode | Détection | Boîte |
|---|---|---|
| `shell` | le shell est au premier plan | complétion + historique |
| `password` | écho coupé (+ mode canonique, ou sudo avec `pwfeedback`) | champ masqué 🔑, jamais conservé ni copiable |
| `direct` | écran alternatif (vim, less, htop, nano) **ou** programme raw (claude…) | masquée, clavier envoyé directement au programme |
| `repl` | programme raw listé dans `line_mode_programs` (python3, ssh…) | Entrée envoie la ligne ; Tab / ↑ passent la main au programme (voir plus bas) |
| `line` | programme en mode canonique (cat, ping, `input()`) | Entrée envoie la ligne |

**Autocomplétion** : l'option `input.autocomplete` prend l'une de deux valeurs.
- `popup` : menu IDE alimenté par la vraie complétion bash (bash-completion, donc git, apt, etc.).
- `inline` : suggestion grisée à la fish (historique puis fichiers). On l'accepte avec → / Fin / Tab ; Tab sans suggestion ouvre le popup.

En mode direct, Ctrl+Shift+C / Ctrl+Shift+V copient et collent comme dans gnome-terminal.

**ssh, python… : complétion et historique du programme** (mode `repl`). La boîte ne connaît ni les fichiers ni
l'historique du serveur : elle passe donc la main au programme.
- **Tab** (texte dans la boîte, curseur en fin de ligne) : la ligne est envoyée au programme suivie de Tab, sans
  Entrée. C'est le bash distant (ou python) qui complète, avec ses fichiers et ses commandes ; Tab Tab liste les choix.
- **↑ dans une boîte vide** : la flèche est envoyée au programme, qui affiche sa commande précédente
  (historique du serveur, `~/.bash_history`, même sur un compte qu'on ne contrôle pas).
- Ensuite on tape directement dans la ligne du programme, comme dans un terminal classique (Ctrl+V colle).
  **Entrée** exécute et **Ctrl+C** annule : la boîte revient pour la commande suivante.
- Tab dans une boîte vide ou en début de ligne indente toujours de 4 espaces (blocs python).
- Désactivable : `program_completion = false` dans `[input]` (Tab indente alors toujours, ↑ reste dans la boîte).

**Position de la boîte** : l'option `input.position` prend l'une de deux valeurs.
- `fixed` (défaut) : boîte style IDE fixée en bas de l'onglet.
- `floating` : pas de boîte ni de bordure. On écrit directement après le prompt du shell, sur la ligne du curseur, comme dans
  gnome-terminal ou kitty. La saisie garde les mêmes fonctions (sélection, Ctrl+C/V, Shift+Entrée, historique, complétion).
  Le texte suit la grille du terminal (police, largeur de cellule, retour à la ligne au bord). Si une saisie
  de plusieurs lignes arrive en bas de l'écran, le terminal défile pour lui faire de la place. Comme dans un vrai terminal,
  tout le texte reste affiché (`max_lines` ne s'applique pas, la limite est la hauteur de l'écran) et les lignes
  après la première repartent de la colonne 0. Dans le mode `password`, le champ masqué
  se place lui aussi après l'invite (« [sudo] password: »). Le mode `direct` ne change pas.

## Apparence
`appearance.theme` prend l'une de trois valeurs :
- `kitty` (défaut) : couleurs, police et marge (`window_padding_width`) lues dans `~/.config/kitty/kitty.conf`, en suivant les `include`.
  Changer de thème dans kitty change aussi celui de Tortue au prochain lancement.
- `gnome-terminal` : profil par défaut de gnome-terminal.
- `/chemin/theme.conf` : n'importe quel fichier de thème kitty.

La fenêtre démarre maximisée et garde la barre de titre de Cinnamon (`general.start_mode`). F11 bascule le vrai plein écran.
Le prompt reste celui de starship.

## Notes
- **ble.sh** : Tortue termine les commandes par `C-j` et envoie le multi-ligne en bracketed paste. Ça fonctionne
  avec readline comme avec ble.sh (même si `enable-bracketed-paste off` est dans `.inputrc`).
- Les commandes qui commencent par une espace ne vont pas dans l'historique.

## Saisie flottante : fonctionnement et limites
- **Placement** : la saisie est un enfant de `Gtk.Overlay` posé par-dessus VTE, positionné par `get-child-position` à la
  ligne et à la taille exactes du texte. Pas de calque `pass-through` plein écran : GDK 3 y teste mal les clics, et la
  saisie ne les recevait plus (clic gauche, collage au clic du milieu) dès qu'elle descendait dans l'écran.
- **Hauteur** : calculée sur la grille du terminal à chaque frappe (`_float_text_lines`), sans attendre la mise en page
  de GtkTextView qui arrive une image trop tard et faisait défiler le début du texte au-dessus du prompt.
- **Décalage** : seule la 1re ligne commence après le prompt (étiquette `tortue-first-line`), les suivantes en colonne 0.
- **Indicateurs de défilement** : masqués en CSS (le trait pointillé « undershoot » d'Adwaita).
- **Limite connue : tiret à la coupure.** Quand une longue ligne se coupe au milieu d'un mot, Pango (≥ 1.44) affiche
  un « - » au bout de la ligne. Il n'existe qu'à l'écran : il n'est ni copié ni envoyé. GTK 3 ne permet pas de le
  désactiver (`insert-hyphens` n'existe sur `GtkTextTag` qu'en GTK 4). Les contournements possibles (caractères
  invisibles dans le texte, dessin du texte par Tortue, passage à GTK 4) coûtent plus qu'ils ne rapportent :
  laissé tel quel volontairement.
