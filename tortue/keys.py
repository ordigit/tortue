"""Raccourcis configurables (format d'accélérateur GTK)."""
from gi.repository import Gdk, Gtk

MODS = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.SUPER_MASK

# Équivalents tolérés (ex. Ctrl+= pour zoomer, pavé numérique)
ALIASES = {
    "zoom_in": ["<Control>equal", "<Control>KP_Add"],
    "zoom_out": ["<Control>KP_Subtract"],
    "zoom_reset": ["<Control>KP_0"],
    # Rotation des onglets façon navigateur (Shift+Tab arrive comme ISO_Left_Tab)
    "next_tab": ["<Control>Tab"],
    "prev_tab": ["<Control><Shift>ISO_Left_Tab", "<Control><Shift>Tab"],
    # Sans Maj : seulement hors mode direct (voir Window._on_key), less et vim gardent leurs touches
    "scroll_up": ["Page_Up", "KP_Page_Up"],
    "scroll_down": ["Page_Down", "KP_Page_Down"],
}


class Keymap:
    def __init__(self, bindings):
        self.table = []  # (action, keyval, mods)
        for action, accel in bindings.items():
            for a in [accel] + ALIASES.get(action, []):
                if not a:
                    continue
                key, mods = Gtk.accelerator_parse(a)
                if key:
                    self.table.append((action, Gdk.keyval_to_lower(key), mods & MODS))

    def actions(self, event):
        """Toutes les actions qui correspondent à l'événement (une touche peut servir à plusieurs modes)."""
        key = Gdk.keyval_to_lower(event.keyval)
        state = event.state & MODS
        found = []
        for action, k, mods in self.table:
            if k != key:
                continue
            if state == mods:
                found.append(action)
            # Pour les touches non-lettres (+, =…), Shift peut être nécessaire selon le clavier
            elif not Gdk.keyval_is_upper(event.keyval) and (state & ~Gdk.ModifierType.SHIFT_MASK) == mods \
                    and Gdk.keyval_to_unicode(key) and not chr(Gdk.keyval_to_unicode(key)).isalpha():
                found.append(action)
        return found
