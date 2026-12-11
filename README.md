# 🐢 Tortue

Terminal au style gnome-terminal avec une **boîte de saisie style IDE** en pied de page.
Python 3 + GTK 3 + VTE 2.91 (le moteur de gnome-terminal).

## Lancer / installer
```bash
./bin/tortue          # lancer depuis le dossier
./install.sh          # menu Applications + commande « tortue » (~/.local/bin)
```

## Boîte de saisie
| Touche | Action |
|---|---|
| Entrée | Exécuter |
| Shift+Entrée | Nouvelle ligne (jusqu'à `max_lines` lignes visibles) |
| Ctrl+C / Ctrl+X / Ctrl+V / Ctrl+A | Copier / couper / coller / tout sélectionner |
| Suppr (sélection) | Effacer la sélection |
| Ctrl+Z / Ctrl+Shift+Z | Annuler / rétablir (GtkSourceView) |
| ↑ / ↓ | Historique (propre à Tortue : `~/.local/share/tortue/history`) |
| Tab | Autocomplétion |
| Ctrl+Shift+C | Interrompre (SIGINT) |
| Ctrl+D (boîte vide) | EOF |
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
| `repl` | programme raw listé dans `line_mode_programs` (python3, ssh…) | Entrée envoie la ligne |
| `line` | programme en mode canonique (cat, ping, `input()`) | Entrée envoie la ligne |

**Autocomplétion** : l'option `input.autocomplete` prend l'une de deux valeurs.
- `popup` : menu IDE alimenté par la vraie complétion bash (bash-completion, donc git, apt, etc.).
- `inline` : suggestion grisée à la fish (historique puis fichiers). On l'accepte avec → / Fin / Tab ; Tab sans suggestion ouvre le popup.

En mode direct, Ctrl+Shift+C / Ctrl+Shift+V copient et collent comme dans gnome-terminal.

**Position de la boîte** : l'option `input.position` prend l'une de deux valeurs.
- `fixed` (défaut) : boîte style IDE fixée en bas de l'onglet.
- `floating` : pas de boîte ni de bordure. On écrit directement après le prompt du shell, sur la ligne du curseur, comme dans
  gnome-terminal ou kitty. La saisie garde les mêmes fonctions (sélection, Ctrl+C/V, Shift+Entrée, historique, complétion).
  Le texte suit la grille du terminal (police, largeur de cellule, retour à la ligne au bord). Si une saisie
  de plusieurs lignes arrive en bas de l'écran, le terminal défile pour lui faire de la place. Dans le mode `password`, le champ masqué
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
