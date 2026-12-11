"""Apparence : thème kitty, profil gnome-terminal ou couleurs du thème GTK."""
import os
import re

from gi.repository import Gdk, Gio, Pango

TANGO = ["#2E3436", "#CC0000", "#4E9A06", "#C4A000", "#3465A4", "#75507B", "#06989A", "#D3D7CF",
         "#555753", "#EF2929", "#8AE234", "#FCE94F", "#729FCF", "#AD7FA8", "#34E2E2", "#EEEEEC"]

# Valeurs par défaut de kitty (= thème « Default »)
KITTY_DEFAULTS = {
    "foreground": "#dddddd", "background": "#000000",
    "selection_foreground": "#000000", "selection_background": "#fffacd",
    "cursor": "#cccccc", "cursor_text_color": "#111111",
    "font_family": "monospace", "font_size": "11.0", "window_padding_width": "0",
    "cursor_shape": "block",
    "color0": "#000000", "color8": "#767676",
    "color1": "#cc0403", "color9": "#f2201f",
    "color2": "#19cb00", "color10": "#23fd00",
    "color3": "#cecb00", "color11": "#fffd00",
    "color4": "#0d73cc", "color12": "#1a8fff",
    "color5": "#cb1ed1", "color13": "#fd28ff",
    "color6": "#0dcdcd", "color14": "#14ffff",
    "color7": "#dddddd", "color15": "#ffffff",
}
KITTY_CONF = os.path.expanduser("~/.config/kitty/kitty.conf")


def _rgba(s):
    c = Gdk.RGBA()
    return c if s and c.parse(s) else None


def _schema(sid):
    src = Gio.SettingsSchemaSource.get_default()
    return src.lookup(sid, True) if src else None


def system_monospace():
    if _schema("org.gnome.desktop.interface"):
        return Gio.Settings.new("org.gnome.desktop.interface").get_string("monospace-font-name")
    return "Monospace 11"


def read_kitty_conf(path, values=None, depth=0):
    """Lit un fichier de config kitty en suivant les « include » (le dernier réglage gagne)."""
    values = {} if values is None else values
    if depth > 8:
        return values
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return values
    base = os.path.dirname(path)
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        key, val = parts[0], (parts[1].strip() if len(parts) > 1 else "")
        if key in ("include", "globinclude"):
            inc = os.path.expanduser(os.path.expandvars(val))
            if not os.path.isabs(inc):
                inc = os.path.join(base, inc)
            read_kitty_conf(inc, values, depth + 1)
        else:
            values[key] = val
    return values


class Profile:
    def __init__(self, cfg):
        a = cfg["appearance"]
        self.font = system_monospace()
        self.palette = TANGO
        self.use_theme_colors = True
        self.fg = "#D3D7CF"
        self.bg = "#2E3436"
        self.cursor = None
        self.cursor_fg = None
        self.sel_fg = None
        self.sel_bg = None
        self.padding = 0
        self.cursor_shape = "block"
        self.bold_is_bright = True
        self.scrollback = a["scrollback_lines"]
        self.unlimited = a["unlimited_scrollback"]
        theme = a.get("theme", "kitty")
        if theme == "kitty" or theme.endswith(".conf"):
            self._load_kitty(KITTY_CONF if theme == "kitty" else os.path.expanduser(theme))
        elif theme == "gnome-terminal":
            self._load_gnome_terminal()
        if a["font"]:
            self.font = a["font"]
        if a.get("padding", -1) >= 0:
            self.padding = int(a["padding"])
        self.input_font = a["input_font"] or self.font

    def _load_kitty(self, path):
        v = dict(KITTY_DEFAULTS)
        read_kitty_conf(path, v)
        self.use_theme_colors = False
        self.bold_is_bright = False  # kitty n'éclaircit pas le gras
        self.fg, self.bg = v["foreground"], v["background"]
        self.palette = [v[f"color{i}"] for i in range(16)]
        self.cursor = v["cursor"] if v["cursor"] != "none" else None
        self.cursor_fg = v["cursor_text_color"] if v["cursor_text_color"] != "background" else self.bg
        self.sel_fg = v["selection_foreground"] if v["selection_foreground"] != "none" else None
        self.sel_bg = v["selection_background"] if v["selection_background"] != "none" else None
        self.cursor_shape = {"beam": "ibeam", "underline": "underline"}.get(v["cursor_shape"], "block")
        family = v["font_family"]
        family = "Monospace" if family in ("monospace", "auto") else family
        try:
            size = float(v["font_size"])
        except ValueError:
            size = 11.0
        self.font = f"{family} {size:g}"
        m = re.match(r"[\d.]+", v["window_padding_width"])
        self.padding = int(float(m.group())) if m else 0

    def _load_gnome_terminal(self):
        if not (_schema("org.gnome.Terminal.ProfilesList") and _schema("org.gnome.Terminal.Legacy.Profile")):
            return
        uuid = Gio.Settings.new("org.gnome.Terminal.ProfilesList").get_string("default")
        if not uuid:
            return
        s = Gio.Settings.new_with_path("org.gnome.Terminal.Legacy.Profile",
                                       f"/org/gnome/terminal/legacy/profiles:/:{uuid}/")
        if not s.get_boolean("use-system-font"):
            self.font = s.get_string("font")
        pal = s.get_strv("palette")
        if len(pal) in (8, 16, 232, 256):
            self.palette = pal
        self.use_theme_colors = s.get_boolean("use-theme-colors")
        self.fg = s.get_string("foreground-color")
        self.bg = s.get_string("background-color")
        self.cursor_shape = s.get_string("cursor-shape")
        self.bold_is_bright = s.get_boolean("bold-is-bright")
        self.scrollback = s.get_int("scrollback-lines")
        self.unlimited = s.get_boolean("scrollback-unlimited")

    def colors(self, widget):
        """(fg, bg) en Gdk.RGBA ; avec use-theme-colors, couleurs « view » du thème GTK (comme gnome-terminal)."""
        if self.use_theme_colors:
            ctx = widget.get_style_context()
            ok_bg, bg = ctx.lookup_color("theme_base_color")
            ok_fg, fg = ctx.lookup_color("theme_text_color")
            if ok_bg and ok_fg:
                return fg, bg
        return _rgba(self.fg), _rgba(self.bg)

    def apply(self, vte, scale=1.0):
        from gi.repository import Vte
        vte.set_font(Pango.FontDescription.from_string(self.font))
        vte.set_font_scale(scale)
        fg, bg = self.colors(vte)
        vte.set_colors(fg, bg, [_rgba(c) for c in self.palette])
        vte.set_color_cursor(_rgba(self.cursor))
        vte.set_color_cursor_foreground(_rgba(self.cursor_fg))
        vte.set_color_highlight(_rgba(self.sel_bg))
        vte.set_color_highlight_foreground(_rgba(self.sel_fg))
        vte.set_bold_is_bright(self.bold_is_bright)
        vte.set_cursor_shape({"ibeam": Vte.CursorShape.IBEAM,
                              "underline": Vte.CursorShape.UNDERLINE}.get(self.cursor_shape, Vte.CursorShape.BLOCK))
        vte.set_scrollback_lines(-1 if self.unlimited else self.scrollback)
        return fg, bg

    def css(self):
        """CSS propre au thème : boîte de saisie accordée aux couleurs du terminal quand le thème n'utilise pas celles de GTK."""
        css = ""
        if not self.use_theme_colors:
            bg, fg = self.bg, self.fg
            css += f"""
.tortue-input-area, .tortue-search {{ background-color: {bg}; border-top: 1px solid mix({bg}, {fg}, 0.15); }}
.tortue-input {{ background-color: mix({bg}, {fg}, 0.07); border-color: mix({bg}, {fg}, 0.20); }}
.tortue-input-view text, .tortue-password {{ color: {fg}; caret-color: {fg}; }}
"""
        if self.cursor:
            # Saisie flottante : le curseur de texte prend la couleur du curseur du terminal
            css += f".tortue-floating .tortue-input-view text, .tortue-floating .tortue-password {{ caret-color: {self.cursor}; }}\n"
        return css.encode()
