"""Configuration de Tortue : ~/.config/tortue/config.toml (fusionné avec les défauts)."""
import copy
import os

try:
    import tomllib  # Python ≥ 3.11 : bibliothèque standard
except ModuleNotFoundError:  # Python 3.10 (Ubuntu 22.04, Mint 21) : même module, paquet python3-tomli
    import tomli as tomllib

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "tortue")
CONFIG_PATH = os.environ.get("TORTUE_CONFIG") or os.path.join(CONFIG_DIR, "config.toml")  # TORTUE_CONFIG : autre fichier (essais)
DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "tortue")

DEFAULTS = {
    "general": {
        # Vide = $SHELL
        "shell": "",
        # Demander confirmation avant de fermer un onglet où un programme tourne
        "confirm_close": True,
        # Au démarrage : "fullscreen", "maximized" ou "normal" (F11 bascule le plein écran)
        "start_mode": "maximized",
        # Copier automatiquement dans le presse-papiers le texte sélectionné à la souris
        "copy_on_select": True,
    },
    "appearance": {
        # "kitty"          : thème et police de ~/.config/kitty/kitty.conf (suit les include)
        # "gnome-terminal" : profil par défaut de gnome-terminal
        # "/chemin/theme.conf" : n'importe quel thème kitty
        "theme": "kitty",
        # Surcharges (vides / -1 = valeur du thème)
        "font": "",
        "padding": -1,
        "input_font": "",
        "scrollback_lines": 10000,
        "unlimited_scrollback": True,
        # Surlignage de la recherche (Ctrl+Maj+F) : tous les résultats, puis le résultat courant.
        # Toute couleur CSS : "rgba(r, g, b, opacité)", "#rrggbb", "orange"…
        "search_match_color": "rgba(255, 217, 0, 0.35)",
        "search_current_color": "rgba(255, 115, 0, 0.70)",
    },
    "input": {
        # "popup"  : Tab ouvre un menu style IDE alimenté par la complétion bash
        # "inline" : suggestion grisée pendant la frappe (historique + fichiers),
        #            acceptée avec → ou Tab (Tab sans suggestion => popup)
        "autocomplete": "popup",
        # Coloration de la commande pendant la frappe (style fish / ble.sh) ; commande introuvable en rouge
        "syntax_highlight": True,
        # "fixed"    : boîte style IDE fixée en bas de l'onglet
        # "floating" : saisie directement après le prompt, comme dans un terminal classique
        "position": "fixed",
        # Hauteur de la boîte fixe : min_lines au repos, grandit jusqu'à max_lines puis défile
        "min_lines": 1,
        "max_lines": 10,
        "history_size": 5000,
        # ssh, python… (mode repl) : Tab et ↑ passent la main au programme (complétion et historique du serveur)
        "program_completion": True,
        # Programmes en mode « raw » (sans écran alternatif) qui gardent la boîte de saisie.
        # Tout autre programme raw (ex. claude) passe en mode direct : boîte masquée.
        "line_mode_programs": [
            "bash", "zsh", "fish", "sh", "dash", "ksh",
            "python", "python3", "ipython", "irb", "psql", "mysql", "sqlite3", "ssh",
        ],
        # Programmes qui lisent un mot de passe caractère par caractère (ex. sudo avec pwfeedback).
        # Jamais de programme à readline (gpg, psql, mysql…) : readline coupe aussi l'écho
        # pour ses questions ordinaires, qui seraient alors masquées à tort.
        # Leurs vrais mots de passe gardent le mode canonique et sont détectés sans cette liste.
        "password_programs": ["sudo", "su", "passwd", "ssh", "sshpass", "doas", "pkexec", "pinentry"],
    },
    # Format d'accélérateur GTK : <Control>, <Shift>, <Alt>, <Super>
    "keybindings": {
        "copy": "<Control>c",
        "interrupt": "<Control><Shift>c",
        "eof": "<Control>d",
        "suspend": "<Control><Shift>z",
        "clear": "<Control>l",
        "search": "<Control><Shift>f",
        "new_tab": "<Control><Shift>t",
        "close_tab": "<Control><Shift>w",
        "next_tab": "<Control>Page_Down",
        "prev_tab": "<Control>Page_Up",
        # Défilement d'une page dans l'historique ; PgPréc / PgSuiv seuls marchent aussi hors mode direct
        "scroll_up": "<Shift>Page_Up",
        "scroll_down": "<Shift>Page_Down",
        "zoom_in": "<Control>plus",
        "zoom_out": "<Control>minus",
        "zoom_reset": "<Control>0",
        # En mode direct (vim, claude…) Ctrl+C va au programme : copier/coller comme gnome-terminal
        "direct_copy": "<Control><Shift>c",
        "direct_paste": "<Control><Shift>v",
        "fullscreen": "F11",
    },
}

DEFAULT_FILE = """# Configuration de Tortue — décommentez et modifiez au besoin.
# Les valeurs absentes prennent leur valeur par défaut.

[general]
# shell = "/bin/bash"
# confirm_close = true
# copy_on_select = true       # sélection à la souris => copiée dans le presse-papiers
# start_mode = "maximized"    # "maximized" (100 % de l'écran, barre de titre gardée), "fullscreen" ou "normal"

[appearance]
# theme = "kitty"            # "kitty", "gnome-terminal" ou "/chemin/vers/theme-kitty.conf"
# font = "Monospace 16"
# padding = 5
# input_font = "Monospace 13"
# scrollback_lines = 10000
# unlimited_scrollback = true
# search_match_color = "rgba(255, 217, 0, 0.35)"     # tous les résultats de recherche
# search_current_color = "rgba(255, 115, 0, 0.70)"   # le résultat courant

[input]
# "popup" (menu IDE via bash-completion) ou "inline" (suggestion grisée style fish)
# autocomplete = "popup"
# syntax_highlight = true   # couleurs pendant la frappe ; commande introuvable en rouge
# "fixed" (boîte fixée en bas) ou "floating" (on écrit à la suite du prompt, comme gnome-terminal / kitty)
# position = "fixed"
# min_lines = 1    # hauteur de la boîte fixe au repos (boîte fixe seulement)
# max_lines = 10   # boîte fixe seulement ; en flottant, tout le texte reste affiché
# history_size = 5000
# ssh, python… : Tab et ↑ passent la main au programme (complétion et historique du serveur).
# false : Tab indente de 4 espaces et ↑ reste dans la boîte.
# program_completion = true
# line_mode_programs = ["bash", "zsh", "fish", "sh", "python3", "ssh"]
# password_programs = ["sudo", "su", "passwd", "ssh"]

[keybindings]
# copy = "<Control>c"
# interrupt = "<Control><Shift>c"
# eof = "<Control>d"
# suspend = "<Control><Shift>z"
# clear = "<Control>l"
# search = "<Control><Shift>f"
# new_tab = "<Control><Shift>t"
# close_tab = "<Control><Shift>w"
# next_tab = "<Control>Page_Down"
# prev_tab = "<Control>Page_Up"
# scroll_up = "<Shift>Page_Up"
# scroll_down = "<Shift>Page_Down"
# zoom_in = "<Control>plus"
# zoom_out = "<Control>minus"
# zoom_reset = "<Control>0"
# direct_copy = "<Control><Shift>c"
# direct_paste = "<Control><Shift>v"
# fullscreen = "F11"
"""


def _merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load():
    cfg = copy.deepcopy(DEFAULTS)
    if not os.path.exists(CONFIG_PATH):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(CONFIG_PATH, "w") as f:
                f.write(DEFAULT_FILE)
        except OSError:
            pass
        return cfg
    try:
        with open(CONFIG_PATH, "rb") as f:
            _merge(cfg, tomllib.load(f))
    except (OSError, tomllib.TOMLDecodeError) as e:
        print(f"tortue: config invalide ({e}), valeurs par défaut utilisées")
    return cfg
