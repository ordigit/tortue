"""Un onglet : zone VTE (affichage) + barre de recherche + boîte de saisie."""
import os
import re
import unicodedata

import gi

gi.require_version("Vte", "2.91")
from gi.repository import Gdk, GLib, Gtk, Vte  # noqa: E402

from .inputbox import InputBox  # noqa: E402
from .ptyproc import DIRECT, PASSWORD, REPL, SHELL, PtyProcess  # noqa: E402

PCRE2_MULTILINE = 0x00000400
URL_RE = (r"(?:(?:https?|ftp|file)://|www\.)[^\s<>\"'`]*[^\s<>\"'`.,;:!?)\]}]")
VTE_VERSION = Vte.get_major_version() * 10000 + Vte.get_minor_version() * 100 + Vte.get_micro_version()


class TerminalTab(Gtk.Box):
    def __init__(self, window, cfg, history, keymap, profile, cwd=None, command=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window = window
        self.cfg = cfg
        self.keymap = keymap
        self.profile = profile
        self.line_programs = set(cfg["input"]["line_mode_programs"])
        self.password_programs = set(cfg["input"]["password_programs"])
        self.mode = SHELL
        self.fg_pid = None
        self.custom_title = None
        self.title = "Terminal"
        self.last_selection = None
        self._mode_pending = False
        self._size = (0, 0)
        self._nudge_resize = False
        self.floating = cfg["input"].get("position") == "floating"
        self._float_pending = False
        self._bg = None
        # Saisie passée au programme (ssh, python…) après Tab ou ↑ : on tape directement dans sa ligne
        # (complétion et historique du serveur) jusqu'à Entrée ou Ctrl+C, puis la boîte revient.
        self.handoff = False

        # --- zone d'affichage ------------------------------------------
        self.vte = Vte.Terminal()
        self.vte.get_style_context().add_class("tortue-vte")
        # VTE pose son propre CSS (padding 1px) sur le widget : on passe au-dessus
        pad = Gtk.CssProvider()
        pad.load_from_data(f"vte-terminal {{ padding: {profile.padding}px; }}".encode())
        self.vte.get_style_context().add_provider(pad, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.vte.set_scroll_on_output(False)
        self.vte.set_scroll_on_keystroke(True)
        self.vte.set_mouse_autohide(True)
        self.vte.set_allow_hyperlink(True)
        self.vte.set_word_char_exceptions("-#%&+,./=?@\\_~·:")
        self.vte.set_size(80, 24)
        url = Vte.Regex.new_for_match(URL_RE, -1, PCRE2_MULTILINE)
        self.url_tag = self.vte.match_add_regex(url, 0)
        self.vte.match_set_cursor_name(self.url_tag, "pointer")
        self.apply_profile()  # police dès maintenant (taille de fenêtre), couleurs du thème au realize
        self.vte.connect("realize", lambda *a: self.apply_profile())

        # Surlignage des résultats de recherche, dessiné par-dessus le rendu de VTE (dans son propre « draw ») :
        # un calque DrawingArea en Gtk.Overlay a sa propre fenêtre GDK et avalerait les clics (plus de sélection).
        self.search_matches = []   # chaque résultat : liste de segments (ligne, colonne, largeur en cellules)
        self.search_index = -1
        self._search_regex = None
        self._search_pending = False
        self.search_colors = (_color(cfg["appearance"]["search_match_color"], (1.0, 0.85, 0.0, 0.35)),
                              _color(cfg["appearance"]["search_current_color"], (1.0, 0.45, 0.0, 0.70)))
        self.vte.connect_after("draw", self._draw_search)
        self.vte.connect("contents-changed", lambda *a: self._schedule_search())

        term_box = Gtk.Box()
        term_box.pack_start(self.vte, True, True, 0)
        sb = Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL, adjustment=self.vte.get_vadjustment())
        term_box.pack_start(sb, False, False, 0)
        if self.floating:
            # La saisie est posée par-dessus le terminal, à la place exacte du texte (get-child-position) :
            # les clics hors de la saisie vont à VTE (sélection, liens). Pas de calque « pass-through » plein
            # écran : GDK 3 y teste mal les clics et la saisie ne les reçoit plus dès qu'elle descend.
            self.float_overlay = Gtk.Overlay()
            self.float_overlay.add(term_box)
            self.float_overlay.connect("get-child-position", self._float_child_position)
            self.float_pos = (0, 0)
            self.pack_start(self.float_overlay, True, True, 0)
        else:
            self.pack_start(term_box, True, True, 0)

        # --- recherche --------------------------------------------------
        self.search_revealer = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_UP)
        sbox = Gtk.Box(spacing=4)
        sbox.get_style_context().add_class("tortue-search")
        self.search_entry = Gtk.SearchEntry(placeholder_text="Rechercher dans le terminal…", width_chars=30)
        self.search_entry.connect("search-changed", self._on_search_changed)
        self.search_entry.connect("key-press-event", self._on_search_key)
        sbox.pack_start(self.search_entry, False, False, 0)
        self.search_count = Gtk.Label()
        self.search_count.get_style_context().add_class("dim-label")
        sbox.pack_start(self.search_count, False, False, 4)
        for icon, tip, fn in (("go-up-symbolic", "Précédent (Entrée)", lambda: self._search_step(-1)),
                              ("go-down-symbolic", "Suivant (Maj+Entrée)", lambda: self._search_step(1))):
            b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.MENU)
            b.set_tooltip_text(tip)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.connect("clicked", lambda _b, f=fn: f())
            sbox.pack_start(b, False, False, 0)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.connect("clicked", lambda *a: self.hide_search())
        sbox.pack_end(close, False, False, 0)
        self.search_revealer.add(sbox)
        self.pack_start(self.search_revealer, False, False, 0)

        # --- boîte de saisie ---------------------------------------------
        self.input = InputBox(self, cfg, history, keymap, profile)
        if self.floating:
            self.input_revealer = None
            self.float_overlay.add_overlay(self.input)
            for sig in ("cursor-moved", "contents-changed", "size-allocate", "char-size-changed"):
                self.vte.connect(sig, lambda *a: self._schedule_float())
            self.vte.get_vadjustment().connect("value-changed", lambda *a: self._schedule_float())
            self.input.connect("size-allocate", lambda *a: self._schedule_float())
            self.vte.connect("char-size-changed", lambda *a: self._float_metrics())
            self.vte.connect("realize", lambda *a: self._float_metrics())
        else:
            self.input_revealer = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_UP,
                                               transition_duration=120, reveal_child=True)
            self.input_revealer.add(self.input)
            self.pack_start(self.input_revealer, False, False, 0)

        # --- signaux VTE ------------------------------------------------
        self.vte.connect("commit", lambda t, text, size: self.proc.write(text))
        self.vte.connect("key-press-event", self._on_vte_key)
        self.vte.connect("button-press-event", self._on_vte_button)
        self.vte.connect("button-release-event", self._on_vte_release)
        self.vte.connect("selection-changed", self._on_vte_selection)
        self.vte.connect("window-title-changed", lambda *a: self.update_title())
        self.vte.connect("size-allocate", lambda *a: GLib.idle_add(self._sync_size))
        self.vte.connect("char-size-changed", lambda *a: GLib.idle_add(self._sync_size))

        # --- processus --------------------------------------------------
        shell = cfg["general"]["shell"] or os.environ.get("SHELL") or "/bin/bash"
        env = {k: v for k, v in os.environ.items()
               if k not in ("COLUMNS", "LINES", "CLAUDECODE", "TERM_SESSION_ID") and not k.startswith("CLAUDE_CODE")}
        env.update(TERM="xterm-256color", COLORTERM="truecolor", TERM_PROGRAM="Tortue",
                   VTE_VERSION=str(VTE_VERSION))
        cwd = cwd if cwd and os.path.isdir(cwd) else os.path.expanduser("~")
        self.proc = PtyProcess(command or [shell], cwd, env, self._on_output, self._on_exit, self._on_spawned)
        self._timer = GLib.timeout_add(150, self._tick)

    # ---------------------------------------------------------------- style
    def apply_profile(self):
        fg, bg = self.profile.apply(self.vte, self.window.font_scale)
        self._bg = bg
        self._float_cursor()
        return fg, bg

    # ------------------------------------------------------- saisie flottante
    def _float_cursor(self):
        """Flottante : le curseur de VTE est masqué (couleur du fond) tant que c'est la saisie qui écrit."""
        if not self.floating or self._bg is None:
            return
        if self.typing_direct():
            self.vte.set_color_cursor(_rgba_or_none(self.profile.cursor))
            self.vte.set_color_cursor_foreground(_rgba_or_none(self.profile.cursor_fg))
        else:
            self.vte.set_color_cursor(self._bg)
            self.vte.set_color_cursor_foreground(self._bg)

    def _float_metrics(self):
        font = self.vte.get_font()
        if font is None:
            return
        font = font.copy()
        scale = self.vte.get_font_scale()
        if font.get_size_is_absolute():
            font.set_absolute_size(font.get_size() * scale)
        else:
            font.set_size(int(font.get_size() * scale))
        self.input.set_float_metrics(font, self.vte.get_char_width(), self.vte.get_char_height())
        self._schedule_float()

    def _schedule_float(self):
        if self.floating and not self._float_pending:
            self._float_pending = True
            GLib.idle_add(self._place_float)

    def _place_float(self):
        """Pose la saisie sur la ligne du curseur, à partir de la colonne du curseur (fin du prompt)."""
        self._float_pending = False
        if self.typing_direct() or not self.vte.get_realized():
            return False
        cw, ch = self.vte.get_char_width(), self.vte.get_char_height()
        rows, cols = self.vte.get_row_count(), self.vte.get_column_count()
        if not (cw and ch and rows and cols):
            return False
        col, row = self.vte.get_cursor_position()
        adj = self.vte.get_vadjustment()
        top = int(round(adj.get_value()))
        pad = self.vte.get_style_context().get_padding(self.vte.get_state_flags())
        width = cols * cw
        if self.input.get_size_request()[0] != width:
            self.input.set_size_request(width, -1)
        self.input.set_float_indent(min(col, cols - 1) * cw)
        self.input.set_float_grid(width, cols, min(col, cols - 1), rows)
        lines = self.input.fit_float_height()
        # Hors de l'écran quand on remonte dans l'historique : la saisie garde le focus mais ne se voit plus
        x, y = pad.left, pad.top + (row - top) * ch
        if self.float_pos != (x, y):
            self.float_pos = (x, y)
            self.float_overlay.queue_resize()
        self._float_make_room(row, top, rows, lines)
        return False

    def _float_make_room(self, row, top, rows, lines):
        """Saisie sur plusieurs lignes en bas de l'écran : on fait défiler le terminal comme le ferait le shell.
        VTE reçoit des sauts de ligne puis remonte d'autant : le curseur revient sur la ligne du prompt."""
        adj = self.vte.get_vadjustment()
        if self.proc.alt_screen or top < adj.get_upper() - adj.get_page_size() - 0.5:
            return  # pas en bas du terminal : on ne touche à rien
        screen_row = row - top
        if not 0 <= screen_row < rows:
            return
        needed = min(rows, lines)
        available = rows - screen_row
        if needed > available:
            n = needed - 1
            self.vte.feed(b"\n" * n + f"\x1b[{n}A".encode())

    def _float_child_position(self, overlay, child, rect):
        """Rectangle de la saisie flottante : sur la ligne du curseur, hauteur = celle de son texte."""
        if child is not self.input:
            return False
        rect.x, rect.y = self.float_pos
        rect.width = max(1, self.input.get_size_request()[0])
        rect.height = max(1, self.input.get_preferred_height_for_width(rect.width)[0])
        return True

    def scroll_page(self, direction, ev):
        """Fait défiler l'historique d'une page. Faux si la touche doit aller au programme ou à la saisie."""
        if self.proc.alt_screen:
            return False  # vim, less… : pas d'historique, la touche leur revient
        plain = not ev.state & Gtk.accelerator_get_default_mod_mask()
        if plain and (self.typing_direct() or self.input.popover.get_visible()):
            return False  # PgPréc / PgSuiv seuls : au programme en mode direct, à la liste de complétion
        adj = self.vte.get_vadjustment()
        top = adj.get_value() + direction * adj.get_page_size()
        adj.set_value(max(adj.get_lower(), min(top, adj.get_upper() - adj.get_page_size())))
        return True

    def float_typing(self):
        """Frappe dans la saisie flottante : retour en bas du terminal, comme scroll-on-keystroke."""
        adj = self.vte.get_vadjustment()
        bottom = adj.get_upper() - adj.get_page_size()
        if adj.get_value() < bottom:
            adj.set_value(bottom)
        self._schedule_float()

    # ------------------------------------------------------------ processus
    def _on_spawned(self, pid):
        self.fg_pid = pid
        self._sync_size()

    def _on_output(self, data):
        self.vte.feed(data)
        if not self._mode_pending:
            self._mode_pending = True
            GLib.idle_add(self._check_mode)

    def _on_exit(self):
        GLib.source_remove(self._timer)
        self._timer = None
        self.window.remove_tab(self, force=True)

    def _tick(self):
        self._check_mode()
        self.update_title()
        return True

    def _sync_size(self):
        size = (self.vte.get_row_count(), self.vte.get_column_count())
        if size != self._size and all(size):
            nudge = self._nudge_resize and self.mode == DIRECT and size[0] > 1
            self._nudge_resize = False
            self._size = size
            if nudge:
                # La barre vient de se cacher : le programme a déjà dessiné pour l'ancienne taille. Après un
                # « fg », il croit souvent avoir encore la grande taille (le SIGWINCH reçu pendant l'arrêt allait au
                # shell) : la nouvelle taille est celle qu'il connaît déjà, Node n'émet pas « resize » et l'écran
                # reste écrasé. Une ligne de moins puis la vraie taille l'obligent à redessiner. Délai entre les
                # deux : deux SIGWINCH rapprochés sont fusionnés et seul le dernier serait lu.
                self.proc.set_size(size[0] - 1, size[1])
                GLib.timeout_add(80, self._resend_size)
            else:
                self.proc.set_size(*size)
        return False

    def _resend_size(self):
        if not self.proc.closed and all(self._size):
            self.proc.set_size(*self._size)
        return False

    # ------------------------------------------------------------- modes
    def _check_mode(self):
        self._mode_pending = False
        if self.proc.closed or self.proc.pid is None:
            return False
        mode, self.fg_pid = self.proc.mode(self.line_programs, self.password_programs)
        if mode != self.mode:
            self._apply_mode(mode)
        return False

    def _apply_mode(self, mode):
        old = self.mode
        self.mode = mode
        self.handoff = False
        current = self.window.current_tab() is self
        self.input.set_mode(mode)
        self._float_cursor()
        # Barre fixe : la cacher agrandit le terminal (voir _sync_size)
        self._nudge_resize = mode == DIRECT and not self.floating and self.input_revealer.get_reveal_child()
        if mode == DIRECT:
            self._show_input(False)
            if current:
                self.vte.grab_focus()
        else:
            self._show_input(True)
            if current and (old == DIRECT or mode == PASSWORD or self.vte.has_focus() is False):
                self.input.focus_target().grab_focus()

    def _show_input(self, show):
        if self.floating:
            self.input.set_visible(show)
            if show:
                self._schedule_float()
        else:
            self.input_revealer.set_reveal_child(show)

    def typing_direct(self):
        """Le clavier va directement au programme : mode direct, ou ligne passée au programme (handoff)."""
        return self.mode == DIRECT or self.handoff

    def start_handoff(self, text):
        """Passe la ligne au programme (ssh, python…) : son texte suivi de la touche qui a déclenché (Tab, ↑)."""
        if self.mode != REPL:
            return
        self.handoff = True
        self._show_input(False)
        self._float_cursor()
        self.vte.grab_focus()
        self.send_raw(text)

    def key_up_sequence(self):
        """Séquence de la flèche ↑ telle que le programme l'attend (mode curseur normal ou applicatif)."""
        return "\x1bOA" if self.proc.app_cursor else "\x1b[A"

    def end_handoff(self):
        if not self.handoff:
            return False
        self.handoff = False
        self._float_cursor()
        if self.mode != DIRECT:
            self._show_input(True)
            if self.window.current_tab() is self:
                self.input.focus_target().grab_focus()
        return False

    def focus(self):
        if self.typing_direct():
            self.vte.grab_focus()
        else:
            self.input.focus_target().grab_focus()

    # ------------------------------------------------------------- envoi
    def submit(self, text, mode):
        """Texte validé dans la boîte de saisie."""
        # Au shell, readline et ble.sh reconnaissent toujours le bracketed paste (même désactivé dans inputrc) :
        # une commande multi-ligne est collée d'un bloc. On termine par C-j (\n) et non \r : c'est
        # « accept-line » pour readline et aussi pour ble.sh, même dans son mode MULTILINE.
        special = "\n" in text or "\t" in text
        if mode == SHELL:
            body = "\x1b[200~" + text + "\x1b[201~" if special or self.proc.bracketed_paste else text
            data = body + "\n"
        elif self.proc.bracketed_paste and special:
            data = "\x1b[200~" + text + "\x1b[201~\r"
        else:
            data = text.replace("\n", "\r") + "\r"
        self.send_raw(data)

    def send_raw(self, data):
        self.proc.write(data)
        adj = self.vte.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())

    def do_action(self, action):
        if action == "interrupt":
            self.send_raw("\x03")
        elif action == "eof":
            self.send_raw("\x04")
        elif action == "suspend":
            self.send_raw("\x1a")
        elif action == "clear":
            self.send_raw("\x0c")
        elif action == "search":
            self.show_search()

    # ------------------------------------------------------------ titre / cwd
    def cwd(self):
        return self.proc.cwd(self.fg_pid) or self.proc.cwd()

    def update_title(self):
        t = self.custom_title or self.vte.get_window_title()
        if not t:
            pgrp, comm = self.proc.foreground()
            if pgrp and pgrp != self.proc.pid and comm:
                t = comm
            else:
                d = self.proc.cwd() or ""
                home = os.path.expanduser("~")
                t = "~" + d[len(home):] if d == home or d.startswith(home + "/") else (d or "Terminal")
        if t != self.title:
            self.title = t
            self.window.on_tab_title(self)

    def has_running_child(self):
        return self.proc.has_running_child()

    def close(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = None
        self.proc.terminate()

    # ------------------------------------------------------------ clavier VTE
    def _on_vte_key(self, vte, ev):
        actions = self.keymap.actions(ev)
        if self.handoff:
            state = ev.state & Gtk.accelerator_get_default_mod_mask()
            ctrl = state & Gdk.ModifierType.CONTROL_MASK
            if "copy" in actions and vte.get_has_selection():
                self.copy_terminal()
                return True
            if "direct_paste" in actions or (ctrl and ev.keyval in (Gdk.KEY_v, Gdk.KEY_V)):
                vte.paste_clipboard()
                return True
            if ctrl and ev.keyval in (Gdk.KEY_c, Gdk.KEY_C):
                self.send_raw("\x03")  # envoyé par nous : la ligne du programme est forcément annulée
                self.end_handoff()
                return True
            if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                GLib.idle_add(self.end_handoff)  # après que VTE a envoyé la touche
            return False  # tout va au programme, comme dans un terminal classique
        if self.mode == DIRECT:
            if "direct_copy" in actions and vte.get_has_selection():
                self.copy_terminal()
                return True
            if "direct_paste" in actions:
                vte.paste_clipboard()
                return True
            # VTE envoie « \r » pour Maj+Entrée comme pour Entrée : le programme ne peut pas les distinguer.
            # Échap + \r (Alt+Entrée) = retour à la ligne dans Claude Code et la plupart des éditeurs de ligne.
            if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and ev.state & Gdk.ModifierType.SHIFT_MASK:
                self.send_raw("\x1b\r")
                return True
            return False  # tout le reste va au programme
        if "copy" in actions and vte.get_has_selection():
            self.copy_terminal()
            return True
        for a in actions:
            if a in ("interrupt", "suspend", "search"):
                self.do_action(a)
                return True
        # Toute frappe est redirigée vers la boîte de saisie
        target = self.input.focus_target()
        target.grab_focus()
        return target.event(ev)

    def copy_terminal(self):
        self.vte.copy_clipboard_format(Vte.Format.TEXT)

    def _on_vte_selection(self, vte):
        if vte.get_has_selection():
            self.last_selection = "terminal"

    def _on_vte_release(self, vte, ev):
        # Copie à la sélection (comme Claude) : au relâchement du bouton gauche,
        # la sélection faite à la souris (glisser, double ou triple clic) va dans le presse-papiers.
        if ev.button == 1 and self.cfg["general"]["copy_on_select"]:
            GLib.idle_add(self._copy_if_selected)
        return False

    def _copy_if_selected(self):
        if self.vte.get_has_selection():
            self.copy_terminal()
        return False

    # ------------------------------------------------------------ souris VTE
    def _link_at(self, ev):
        link = self.vte.hyperlink_check_event(ev) if hasattr(self.vte, "hyperlink_check_event") else None
        if link:
            return link
        match, tag = self.vte.match_check_event(ev)
        if match and tag == self.url_tag:
            return match if re.match(r"^[a-z]+://", match) else "http://" + match
        return None

    def _on_vte_button(self, vte, ev):
        if ev.type != Gdk.EventType.BUTTON_PRESS:
            return False
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        if ev.button == 1 and ctrl:
            link = self._link_at(ev)
            if link:
                Gtk.show_uri_on_window(self.window, link, ev.time)
                return True
        if ev.button == 2 and not self.typing_direct():
            text = Gtk.Clipboard.get(Gdk.SELECTION_PRIMARY).wait_for_text()
            if text:
                self.input.insert(text)
            return True
        if ev.button == 3 and (self.mode != DIRECT or not self.proc.alt_screen
                               or ev.state & Gdk.ModifierType.SHIFT_MASK):
            self._context_menu(ev)
            return True
        return False

    def _context_menu(self, ev):
        menu = Gtk.Menu()
        link = self._link_at(ev)

        def item(label, cb, sensitive=True):
            mi = Gtk.MenuItem.new_with_mnemonic(label)
            mi.set_sensitive(sensitive)
            mi.connect("activate", lambda *a: cb())
            menu.append(mi)

        if link:
            item("_Ouvrir le lien", lambda: Gtk.show_uri_on_window(self.window, link, Gdk.CURRENT_TIME))
            item("Copier l'_adresse du lien",
                 lambda: Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(link, -1))
            menu.append(Gtk.SeparatorMenuItem())
        item("_Copier", self.copy_terminal, self.vte.get_has_selection())
        item("C_oller", self.paste)
        menu.append(Gtk.SeparatorMenuItem())
        item("_Tout sélectionner", self.vte.select_all)
        item("_Rechercher…", self.show_search)
        menu.append(Gtk.SeparatorMenuItem())
        item("_Nouvel onglet", lambda: self.window.new_tab())
        item("_Renommer l'onglet…", lambda: self.window.rename_tab(self))
        item("_Fermer l'onglet", lambda: self.window.remove_tab(self))
        menu.show_all()
        menu.attach_to_widget(self.vte, None)
        menu.popup_at_pointer(ev)

    def paste(self):
        if self.typing_direct():
            self.vte.paste_clipboard()
            return
        text = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()
        if text:
            if self.mode == PASSWORD:
                self.input.pw.grab_focus()
                self.input.pw.insert_text(text, self.input.pw.get_position())
            else:
                self.input.insert(text)

    # ------------------------------------------------------------ recherche
    def show_search(self):
        self.search_revealer.set_reveal_child(True)
        self.search_entry.grab_focus()
        self.search_entry.select_region(0, -1)

    def hide_search(self):
        self.search_revealer.set_reveal_child(False)
        self._search_regex = None
        self.search_matches = []
        self.search_index = -1
        self.vte.queue_draw()
        self.focus()

    def _on_search_changed(self, entry):
        text = entry.get_text()
        # Casse ignorée sauf si le motif contient une majuscule
        self._search_regex = re.compile(re.escape(text), 0 if any(c.isupper() for c in text) else re.I) if text else None
        self.search_index = -1
        self._run_search()
        if self.search_matches:
            self.search_index = len(self.search_matches) - 1  # le plus récent, comme le reste du terminal
            self._reveal_current()
        self._update_search_ui()

    def _on_search_key(self, entry, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.hide_search()
            return True
        if ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._search_step(1 if ev.state & Gdk.ModifierType.SHIFT_MASK else -1)
            return True
        return False

    def _search_step(self, delta):
        if not self.search_matches:
            return
        self.search_index = (self.search_index + delta) % len(self.search_matches)
        self._reveal_current()
        self._update_search_ui()

    def _schedule_search(self):
        """Le contenu a changé : on recalcule les résultats, au plus une fois par passage de la boucle."""
        if self._search_regex is not None and not self._search_pending:
            self._search_pending = True
            GLib.timeout_add(100, self._refresh_search)

    def _refresh_search(self):
        self._search_pending = False
        if self._search_regex is None:
            return False
        cur = self.search_matches[self.search_index][0] if 0 <= self.search_index < len(self.search_matches) else None
        self._run_search()
        if self.search_matches:
            # On garde le même résultat courant s'il existe encore, sinon le plus proche
            starts = [m[0][:2] for m in self.search_matches]
            if cur is None:
                self.search_index = len(starts) - 1
            else:
                key = cur[:2]
                self.search_index = min(range(len(starts)),
                                        key=lambda k: (abs(starts[k][0] - key[0]), abs(starts[k][1] - key[1])))
        else:
            self.search_index = -1
        self._update_search_ui()
        return False

    def _run_search(self):
        """Cherche dans tout le tampon (historique compris) et note la position en cellules de chaque résultat."""
        self.search_matches = []
        if self._search_regex is None:
            return
        adj = self.vte.get_vadjustment()
        cols = self.vte.get_column_count()
        first, last = int(adj.get_lower()), int(adj.get_upper())
        line, cells = [], []   # ligne logique (lignes repliées réunies) et, par caractère, (ligne, colonne, largeur)

        def flush():
            if line:
                text = "".join(line)
                for m in self._search_regex.finditer(text):
                    if m.end() > m.start():
                        self.search_matches.append(_segments(cells[m.start():m.end()]))
            line.clear()
            cells.clear()

        for row in range(first, last):
            text = self.vte.get_text_range_format(Vte.Format.TEXT, row, 0, row, cols)[0] or ""
            col = 0
            for ch in text.rstrip("\n"):
                w = _cell_width(ch)
                line.append(ch)
                cells.append((row, col, w))
                col += w
            if col < cols:  # ligne non pleine : pas de repli vers la suivante
                flush()
        flush()

    def _reveal_current(self):
        row = self.search_matches[self.search_index][0][0]
        adj = self.vte.get_vadjustment()
        top, page = adj.get_value(), adj.get_page_size()
        if not top <= row < top + page:
            adj.set_value(max(adj.get_lower(), min(row - page // 2, adj.get_upper() - page)))
        self.vte.queue_draw()

    def _update_search_ui(self):
        n = len(self.search_matches)
        if self._search_regex is None:
            self.search_count.set_text("")
        else:
            self.search_count.set_text(f"{self.search_index + 1}/{n}" if n else "Aucun résultat")
        self.vte.queue_draw()

    def _draw_search(self, widget, cr):
        if not self.search_matches:
            return False
        adj = self.vte.get_vadjustment()
        top, page = adj.get_value(), adj.get_page_size()
        cw, ch = self.vte.get_char_width(), self.vte.get_char_height()
        pad = self.vte.get_style_context().get_padding(self.vte.get_state_flags())
        for i, match in enumerate(self.search_matches):
            if match[-1][0] < top or match[0][0] >= top + page:
                continue
            cr.set_source_rgba(*self.search_colors[i == self.search_index])
            for row, col, width in match:
                cr.rectangle(pad.left + col * cw, pad.top + (row - top) * ch, width * cw, ch)
            cr.fill()
        return False


def _color(spec, default):
    """Couleur CSS de la config en (r, g, b, a) ; valeur par défaut si illisible."""
    rgba = Gdk.RGBA()
    if isinstance(spec, str) and rgba.parse(spec):
        return (rgba.red, rgba.green, rgba.blue, rgba.alpha)
    print(f"tortue: couleur invalide {spec!r}, valeur par défaut utilisée")
    return default


def _rgba_or_none(spec):
    rgba = Gdk.RGBA()
    return rgba if spec and rgba.parse(spec) else None


def _cell_width(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def _segments(cells):
    """Regroupe les cellules d'un résultat en un segment par ligne d'écran."""
    segs = []
    for row, col, w in cells:
        if segs and segs[-1][0] == row:
            segs[-1][2] = col + w - segs[-1][1]
        else:
            segs.append([row, col, w])
    return segs
