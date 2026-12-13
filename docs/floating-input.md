# Saisie flottante : fonctionnement et limites

Notes techniques sur le mode `position = "floating"` (code dans `tortue/tab.py`).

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
