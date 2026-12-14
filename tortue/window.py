"""Fenêtre principale : onglets façon gnome-terminal (barre d'onglets visible dès 2 onglets)."""
import json
import os

from gi.repository import Gdk, GLib, Gtk, Pango

from .config import DATA_DIR
from .tab import TerminalTab

# Dernière taille « normale » (ni agrandie, ni plein écran, ni en mosaïque), reprise au démarrage
SIZE_PATH = os.path.join(DATA_DIR, "window.json")
NOT_NORMAL = Gdk.WindowState.MAXIMIZED | Gdk.WindowState.FULLSCREEN | Gdk.WindowState.TILED

ZOOMS = [0.5, 0.67, 0.75, 0.8, 0.9, 1.0, 1.1, 1.2, 1.33, 1.5, 1.7, 2.0, 2.4, 2.88, 3.4, 4.0]


class TortueWindow(Gtk.ApplicationWindow):
    def __init__(self, app, cfg, history, keymap, profile, cwd=None, command=None):
        super().__init__(application=app, title="Tortue")
        self.cfg = cfg
        self.history = history
        self.keymap = keymap
        self.profile = profile
        self.font_scale = 1.0
        self.is_fullscreen = False
        self.win_state = None  # inconnu tant que le gestionnaire de fenêtres ne l'a pas donné
        self.normal_size = None
        self.connect("window-state-event", self._on_state)
        self.connect("size-allocate", self._on_size)
        self.connect("destroy", lambda *a: self._save_size())
        self.set_icon_name("tortue")

        self.notebook = Gtk.Notebook(scrollable=True, show_border=False)
        self.notebook.set_show_tabs(False)
        self.notebook.connect("switch-page", self._on_switch)
        self.notebook.connect("page-removed", lambda *a: self._update_tabs_visibility())
        add = Gtk.Button.new_from_icon_name("list-add-symbolic", Gtk.IconSize.MENU)
        add.set_relief(Gtk.ReliefStyle.NONE)
        add.set_tooltip_text("Nouvel onglet (Ctrl+Maj+T)")
        add.connect("clicked", lambda *a: self.new_tab())
        add.show()
        self.notebook.set_action_widget(add, Gtk.PackType.END)
        self.add(self.notebook)

        self.connect("key-press-event", self._on_key)
        self.connect("delete-event", self._on_delete)

        first = self.new_tab(cwd, command)
        # Taille par défaut : la dernière taille normale, sinon 80x24 comme gnome-terminal
        saved = _load_size()
        cw, ch = first.vte.get_char_width(), first.vte.get_char_height()
        self.restore_size = saved or ((cw * 80 + 30, ch * 24 + 70) if cw and ch else (980, 640))
        self.set_default_size(*self.restore_size)

    # ------------------------------------------------------------- onglets
    def current_tab(self):
        n = self.notebook.get_current_page()
        return self.notebook.get_nth_page(n) if n >= 0 else None

    def new_tab(self, cwd=None, command=None):
        cur = self.current_tab()
        if cwd is None and cur:
            cwd = cur.cwd()
        tab = TerminalTab(self, self.cfg, self.history, self.keymap, self.profile, cwd, command)
        label = self._make_label(tab)
        idx = self.notebook.insert_page(tab, label, self.notebook.get_current_page() + 1)
        self.notebook.set_tab_reorderable(tab, True)
        self.notebook.child_set_property(tab, "tab-expand", True)
        tab.show_all()
        tab.search_revealer.set_reveal_child(False)
        self.notebook.set_current_page(idx)
        self._update_tabs_visibility()
        tab.focus()
        return tab

    def _make_label(self, tab):
        box = Gtk.Box(spacing=4)
        ev = Gtk.EventBox(visible_window=False)
        lbl = Gtk.Label(label=tab.title, ellipsize=Pango.EllipsizeMode.END, width_chars=6, max_width_chars=30)
        ev.add(lbl)
        box.pack_start(ev, True, True, 0)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_focus_on_click(False)
        close.get_style_context().add_class("tortue-tab-close")
        close.connect("clicked", lambda *a: self.remove_tab(tab))
        box.pack_end(close, False, False, 0)
        tab.tab_label = lbl
        tab.tab_label_box = box

        def on_press(w, e):
            if e.type == Gdk.EventType._2BUTTON_PRESS and e.button == 1:
                self.rename_tab(tab)
                return True
            if e.button == 2:
                self.remove_tab(tab)
                return True
            return False

        ev.connect("button-press-event", on_press)
        box.show_all()
        return box

    def _update_tabs_visibility(self):
        self.notebook.set_show_tabs(self.notebook.get_n_pages() > 1)

    def on_tab_title(self, tab):
        if hasattr(tab, "tab_label"):
            tab.tab_label.set_text(tab.title)
            tab.tab_label_box.set_tooltip_text(tab.title)
        if tab is self.current_tab():
            self.set_title(tab.title)

    def _on_switch(self, nb, page, num):
        self.set_title(page.title)
        page.focus()

    def remove_tab(self, tab, force=False):
        if self.notebook.page_num(tab) < 0:
            return
        if not force and self.cfg["general"]["confirm_close"] and tab.has_running_child():
            if not self._confirm("Fermer cet onglet ?", "Un programme est encore en cours d'exécution dans cet onglet. "
                                 "Le fermer arrêtera ce programme."):
                return
        tab.close()
        self.notebook.remove_page(self.notebook.page_num(tab))
        tab.destroy()
        if self.notebook.get_n_pages() == 0:
            self.destroy()
        else:
            self.current_tab().focus()

    def rename_tab(self, tab):
        pop = Gtk.Popover(relative_to=tab.tab_label_box if self.notebook.get_show_tabs() else tab.vte)
        box = Gtk.Box(spacing=6, margin=8)
        entry = Gtk.Entry(text=tab.custom_title or tab.title, width_chars=24)
        entry.set_placeholder_text("Vide = titre automatique")
        box.pack_start(Gtk.Label(label="Titre :"), False, False, 0)
        box.pack_start(entry, True, True, 0)
        pop.add(box)

        def done(*a):
            tab.custom_title = entry.get_text().strip() or None
            tab.update_title()
            pop.popdown()
            tab.focus()

        entry.connect("activate", done)
        box.show_all()
        pop.popup()
        entry.grab_focus()

    def _confirm(self, title, text):
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.NONE, text=title)
        d.format_secondary_text(text)
        d.add_button("Annuler", Gtk.ResponseType.CANCEL)
        btn = d.add_button("Fermer", Gtk.ResponseType.OK)
        btn.get_style_context().add_class("destructive-action")
        r = d.run()
        d.destroy()
        return r == Gtk.ResponseType.OK

    def _on_delete(self, *a):
        tabs = [self.notebook.get_nth_page(i) for i in range(self.notebook.get_n_pages())]
        if self.cfg["general"]["confirm_close"] and any(t.has_running_child() for t in tabs):
            if not self._confirm("Fermer cette fenêtre ?", "Des programmes sont encore en cours d'exécution. "
                                 "Fermer la fenêtre les arrêtera."):
                return True
        for t in tabs:
            t.close()
        return False

    # ------------------------------------------------------------- clavier
    def _on_key(self, win, ev):
        for action in self.keymap.actions(ev):
            if action == "new_tab":
                self.new_tab()
            elif action == "close_tab":
                tab = self.current_tab()
                if tab:
                    self.remove_tab(tab)
            elif action in ("next_tab", "prev_tab"):
                n = self.notebook.get_n_pages()
                if n < 2:
                    continue
                d = 1 if action == "next_tab" else -1
                self.notebook.set_current_page((self.notebook.get_current_page() + d) % n)
            elif action in ("scroll_up", "scroll_down"):
                if not self.current_tab().scroll_page(-1 if action == "scroll_up" else 1, ev):
                    continue
            elif action == "search":
                self.current_tab().show_search()
            elif action == "fullscreen":
                self.unfullscreen() if self.is_fullscreen else self.fullscreen()
            elif action in ("zoom_in", "zoom_out", "zoom_reset"):
                self._zoom(action)
            else:
                continue
            return True
        return False

    def _on_state(self, win, ev):
        # Wayland : une fenêtre ouverte agrandie revient à sa taille minimale quand on la réduit (le compositeur
        # ne connaît aucune taille normale) ; la première fois, on lui redonne donc la taille de départ.
        if (self.normal_size is None and ev.changed_mask & NOT_NORMAL
                and not ev.new_window_state & NOT_NORMAL):
            GLib.idle_add(lambda: self.resize(*self.restore_size) and False)
        self.win_state = ev.new_window_state
        self.is_fullscreen = bool(ev.new_window_state & Gdk.WindowState.FULLSCREEN)
        return False

    def _on_size(self, *a):
        if self.win_state is not None and not (self.win_state & NOT_NORMAL) and not self.is_maximized():
            self.normal_size = tuple(self.get_size())

    def _save_size(self):
        if not self.normal_size:
            return
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(SIZE_PATH, "w", encoding="utf-8") as f:
                json.dump({"width": self.normal_size[0], "height": self.normal_size[1]}, f)
        except OSError:
            pass

    def _zoom(self, action):
        if action == "zoom_reset":
            self.font_scale = 1.0
        else:
            i = min(range(len(ZOOMS)), key=lambda j: abs(ZOOMS[j] - self.font_scale))
            i = max(0, min(len(ZOOMS) - 1, i + (1 if action == "zoom_in" else -1)))
            self.font_scale = ZOOMS[i]
        for i in range(self.notebook.get_n_pages()):
            self.notebook.get_nth_page(i).vte.set_font_scale(self.font_scale)


def _load_size():
    try:
        with open(SIZE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        w, h = int(d["width"]), int(d["height"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return (w, h) if w >= 200 and h >= 120 else None
