"""Application Tortue."""
import os
import shlex
import sys

# -> FIX WSL (pas de boutons réduire/agrandir) : sous WSLg, GTK utilise Wayland et dessine lui-même sa barre de
#    titre, avec seulement la croix (gtk-decoration-layout par défaut = "menu:close"). En X11, la barre est
#    dessinée par WSLg avec tous ses boutons. On force donc X11 seulement sous WSL, avec repli sur Wayland
#    si X11 est absent ; sur un vrai Linux, ou si l'utilisateur a déjà défini GDK_BACKEND, on ne touche à rien.
#    Doit être fait AVANT l'import de Gtk. Ajoute les 4 lignes de code suivantes :
def _is_wsl():
    return bool(os.environ.get("WSL_DISTRO_NAME")) or os.path.exists("/proc/sys/fs/binfmt_misc/WSLInterop")


if "GDK_BACKEND" not in os.environ and _is_wsl():
    os.environ["GDK_BACKEND"] = "x11,wayland"

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import config  # noqa: E402
from .history import History  # noqa: E402
from .keys import Keymap  # noqa: E402
from .theme import Profile  # noqa: E402
from .window import TortueWindow  # noqa: E402

CSS = b"""
.tortue-input-area {
    background-color: @theme_bg_color;
    border-top: 1px solid @borders;
    padding: 6px 8px;
}
.tortue-input {
    background-color: @theme_base_color;
    border: 1px solid @borders;
    border-radius: 6px;
    padding: 5px 10px;
}
.tortue-input-view, .tortue-input-view text, .tortue-password {
    background-color: transparent;
    background-image: none;
    border: none;
    box-shadow: none;
    padding: 0;
}
.tortue-floating, .tortue-floating scrolledwindow, .tortue-floating .tortue-password {
    background-color: transparent;
    background-image: none;
    border: none;
    box-shadow: none;
    padding: 0;
    margin: 0;
    min-height: 0;
}
/* Floating: no scroll indicators (Adwaita dashed undershoot line) or focus outline */
.tortue-floating undershoot, .tortue-floating overshoot {
    background: none;
    border: none;
    box-shadow: none;
}
.tortue-floating textview, .tortue-floating textview text, .tortue-floating scrolledwindow {
    outline: none;
}
.tortue-prompt {
    color: @theme_selected_bg_color;
    font-weight: bold;
}
.tortue-search {
    background-color: @theme_bg_color;
    border-top: 1px solid @borders;
    padding: 3px 6px;
}
.tortue-tab-close { padding: 0; min-width: 16px; min-height: 16px; }
.tortue-completion list row { padding: 2px 8px; }
"""


class TortueApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.tortue",
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE
                         # enregistrement ou autre configuration : instance séparée (sinon la fenêtre s'ouvre dans
                         # le processus déjà lancé, avec son code et sa configuration)
                         | (Gio.ApplicationFlags.NON_UNIQUE if os.environ.get("TORTUE_LOG")
                            or os.environ.get("TORTUE_CONFIG") else 0))
        self.add_main_option("working-directory", ord("w"), GLib.OptionFlags.NONE, GLib.OptionArg.STRING,
                             "Dossier de départ", "DOSSIER")
        # Tout ce qui suit -e, -x ou -- est la commande à lancer (main() réécrit -e et -x en --)
        self.add_main_option(GLib.OPTION_REMAINING, 0, GLib.OptionFlags.NONE, GLib.OptionArg.STRING_ARRAY,
                             "Commande à lancer à la place du shell (-e COMMANDE [ARGS…])", "COMMANDE")

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.cfg = config.load()
        self.history = History(int(self.cfg["input"]["history_size"]))
        self.keymap = Keymap(self.cfg["keybindings"])
        self.profile = Profile(self.cfg)
        icon = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "tortue.svg")
        if os.path.exists(icon):
            Gtk.Window.set_default_icon_from_file(icon)
        css = Gtk.CssProvider()
        css.load_from_data(CSS + self.profile.css())
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_command_line(self, cmdline):
        opts = cmdline.get_options_dict().end().unpack()
        cwd = opts.get("working-directory") or cmdline.get_cwd() or os.path.expanduser("~")
        win = TortueWindow(self, self.cfg, self.history, self.keymap, self.profile, cwd,
                           _command(opts.get(GLib.OPTION_REMAINING)))
        mode = self.cfg["general"].get("start_mode", "normal")
        if mode == "fullscreen":
            win.fullscreen()
        elif mode == "maximized":
            win.maximize()
        win.show_all()
        win.current_tab().search_revealer.set_reveal_child(False)
        win.current_tab().focus()
        win.present()
        return 0


SHELL_CHARS = set("|&;<>()$`*?[]{}~!#")


def _command(args):
    """Commande de -e : « -e htop -d 5 » ou « -e 'htop -d 5' » (une seule chaîne, façon xterm)."""
    if not args:
        return None
    if len(args) == 1 and any(c.isspace() for c in args[0]):
        if any(c in SHELL_CHARS for c in args[0]):
            return ["/bin/sh", "-c", args[0]]   # pipes, redirections, variables…
        try:
            return shlex.split(args[0])
        except ValueError:
            return ["/bin/sh", "-c", args[0]]
    return list(args)


def _split_command_args(argv):
    """-e et -x (conventions x-terminal-emulator / gnome-terminal) deviennent -- : GOption laisse
    alors intacts les arguments de la commande, même ceux qui commencent par un tiret."""
    for i, a in enumerate(argv[1:], 1):
        if a in ("-e", "--execute", "-x", "--"):
            return argv[:i] + ["--"] + argv[i + 1:]
        if a.startswith("--execute="):
            return argv[:i] + ["--", a.split("=", 1)[1]] + argv[i + 1:]
    return argv


def _set_process_name(name):
    """Nom du processus (btop, top, ps) : « tortue » au lieu de « python3 -m tortue »."""
    try:
        import setproctitle
        setproctitle.setproctitle(name)  # ligne de commande + nom court
        return
    except ImportError:
        pass
    try:
        import ctypes
        ctypes.CDLL(None).prctl(15, name.encode(), 0, 0, 0)  # PR_SET_NAME : nom court seulement
    except Exception:
        pass


def main():
    _set_process_name("tortue")
    GLib.set_prgname("tortue")
    GLib.set_application_name("Tortue")
    return TortueApp().run(_split_command_args(sys.argv))
