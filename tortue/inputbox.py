"""Boîte de saisie : style IDE en pied d'onglet, ou « flottante » posée sur le curseur du terminal."""
import os
import unicodedata

import gi

gi.require_version("GtkSource", "4")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, GtkSource, Pango, PangoCairo  # noqa: E402

from . import completion as comp  # noqa: E402
from . import highlight  # noqa: E402
from .history import HistoryCursor  # noqa: E402
from .ptyproc import DIRECT, LINE, PASSWORD, REPL, SHELL  # noqa: E402

PROMPTS = {SHELL: "❯", REPL: "›", LINE: "↳", PASSWORD: ""}
TOOLTIPS = {
    SHELL: "Shell",
    REPL: "Programme interactif : Entrée envoie la ligne, Tab / ↑ passent la main au programme",
    LINE: "Programme en cours : Entrée envoie la ligne sur son entrée standard",
}


class InputBox(Gtk.Box):
    def __init__(self, tab, cfg, history, keymap, profile):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.tab = tab
        self.cfg = cfg["input"]
        self.history = history
        self.hcursor = HistoryCursor(history)
        self.keymap = keymap
        self.mode = SHELL
        self.ghost = None
        self.comp_state = None
        self._comp_seq = 0
        # Flottante : pas de cadre ni de prompt, le texte suit le prompt du shell dans la zone du terminal
        self.floating = self.cfg.get("position") == "floating"
        self.row_height = 0
        self.letter_spacing = 0
        self.float_grid = None  # (largeur en px, colonnes, colonne du prompt, lignes de l'écran)
        self.get_style_context().add_class("tortue-floating" if self.floating else "tortue-input-area")

        frame = Gtk.Box(spacing=8)
        if not self.floating:
            frame.get_style_context().add_class("tortue-input")
        self.pack_start(frame, True, True, 0)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120,
                               vhomogeneous=not self.floating)
        frame.pack_start(self.stack, True, True, 0)

        # --- page texte -------------------------------------------------
        text_page = Gtk.Box(spacing=8)
        self.prompt = Gtk.Label(label=PROMPTS[SHELL], valign=Gtk.Align.START)
        self.prompt.get_style_context().add_class("tortue-prompt")
        text_page.pack_start(self.prompt, False, False, 0)
        if self.floating:
            self.prompt.set_no_show_all(True)  # le prompt est celui du shell, affiché par le terminal

        self.buffer = GtkSource.Buffer()
        self.buffer.set_highlight_syntax(False)
        self.buffer.set_highlight_matching_brackets(False)
        self.buffer.set_style_scheme(None)
        self.buffer.set_max_undo_levels(200)
        self.cell_tag = self.buffer.create_tag("tortue-cells")  # espacement pour coller à la grille du terminal
        # Flottante : seule la 1re ligne est décalée après le prompt ; les suivantes repartent de la colonne 0.
        # Une ligne vide en fin de texte ne porte aucune étiquette : avec plusieurs lignes, le décalage passe
        # donc par une étiquette sur la 1re ligne (qui contient au moins le saut de ligne) et la vue reste à 0.
        self.first_tag = self.buffer.create_tag("tortue-first-line")
        self.hl_tags = {}
        self._hl_pending = False
        if self.cfg.get("syntax_highlight", True):
            self._create_highlight_tags(profile)
            highlight.load_shell_info(cfg["general"]["shell"] or os.environ.get("SHELL") or "/bin/bash")
        self.float_indent = 0
        self.view = GtkSource.View(buffer=self.buffer)
        # Flottante : retour à la ligne au caractère près, comme le terminal
        self.view.set_wrap_mode(Gtk.WrapMode.CHAR if self.floating else Gtk.WrapMode.WORD_CHAR)
        self.view.set_accepts_tab(False)
        self.view.get_style_context().add_class("tortue-input-view")
        font = Pango.FontDescription.from_string(profile.input_font)
        self.view.override_font(font)

        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                         vscrollbar_policy=Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_propagate_natural_height(True)
        self.scroll.add(self.view)
        text_page.pack_start(self.scroll, True, True, 0)
        self.stack.add_named(text_page, "text")

        # --- page mot de passe ------------------------------------------
        pw_page = Gtk.Box(spacing=8)
        lock = Gtk.Image.new_from_icon_name("dialog-password-symbolic", Gtk.IconSize.MENU)
        lock.get_style_context().add_class("tortue-prompt")
        pw_page.pack_start(lock, False, False, 0)
        if self.floating:
            lock.set_no_show_all(True)
        # invisible_char par la méthode : le PyGObject récent (Fedora) refuse une chaîne dans le constructeur
        self.pw = Gtk.Entry(visibility=False, has_frame=False,
                            placeholder_text="Entrée pour valider (jamais conservé)" if self.floating
                            else "Mot de passe — Entrée pour valider (jamais conservé)")
        self.pw.set_invisible_char("●")
        self.pw.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        self.pw.get_style_context().add_class("tortue-password")
        self.pw.override_font(font)
        pw_page.pack_start(self.pw, True, True, 0)
        self.stack.add_named(pw_page, "password")

        # --- popup de complétion ------------------------------------------
        self.popover = Gtk.Popover(relative_to=self.view, modal=False, position=Gtk.PositionType.TOP)
        self.popover.get_style_context().add_class("tortue-completion")
        psw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        psw.set_propagate_natural_height(True)
        psw.set_propagate_natural_width(True)
        psw.set_max_content_height(320)
        psw.set_min_content_width(220)
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE, can_focus=False)
        self.listbox.connect("row-activated", lambda lb, row: self._accept_candidate(row.candidate))
        psw.add(self.listbox)
        self.popover.add(psw)
        psw.show_all()
        self.popover_scroll = psw

        # --- signaux --------------------------------------------------------
        self.view.connect("key-press-event", self._on_key)
        self.view.connect("button-press-event", lambda *a: self._set_ghost(None))
        self.view.connect("focus-out-event", self._on_focus_out)
        self.view.connect("realize", lambda *a: self._update_max_height())
        self.view.connect_after("draw", self._draw_ghost)
        self.buffer.connect("changed", self._on_changed)
        self.buffer.connect("mark-set", self._on_mark_set)
        self.pw.connect("activate", self._on_password)
        self.pw.connect("key-press-event", self._on_pw_key)
        if self.floating:
            self.view.connect("scroll-event", self._on_float_scroll)
            self.scroll.get_vadjustment().connect("value-changed", self._on_float_adj)
            self.scroll.get_vadjustment().connect("changed", self._on_float_adj)

    # ------------------------------------------------------------------ API
    def focus_target(self):
        return self.pw if self.mode == PASSWORD else self.view

    def set_mode(self, mode):
        if mode == self.mode or mode == DIRECT:
            self.mode = mode
            return
        had_focus = self.view.has_focus() or self.pw.has_focus()
        old = self.mode
        self.mode = mode
        self._hide_popup()
        self._set_ghost(None)
        if mode == PASSWORD:
            self.pw.set_text("")
            self.stack.set_visible_child_name("password")
        else:
            if old == PASSWORD:
                self.pw.set_text("")
            self.stack.set_visible_child_name("text")
            self.prompt.set_text(PROMPTS[mode])
            self.prompt.set_tooltip_text(TOOLTIPS.get(mode))
            self._queue_highlight()
        if had_focus:
            self.focus_target().grab_focus()

    def set_float_metrics(self, font, char_width, row_height):
        """Flottante : même police, même largeur de cellule et même hauteur de ligne que le terminal."""
        self.view.override_font(font)
        self.pw.override_font(font)
        self.row_height = row_height
        layout = self.view.create_pango_layout("M" * 100)
        adv = layout.get_size()[0] / 100  # avance d'un caractère, en unités Pango
        self.letter_spacing = max(0, round(char_width * Pango.SCALE - adv))
        self.cell_tag.set_property("letter-spacing", self.letter_spacing)
        lh = self.view.create_pango_layout("Ag").get_pixel_size()[1]
        gap = max(0, row_height - lh)
        self.view.set_pixels_above_lines(gap // 2)
        self.view.set_pixels_below_lines(gap - gap // 2)
        self.view.set_pixels_inside_wrap(gap)
        self._update_max_height()

    def set_float_grid(self, width, cols, col, rows):
        """Flottante : grille du terminal (largeur, colonnes, colonne du prompt, lignes de l'écran)."""
        self.float_grid = (width, cols, col, rows)

    def _float_text_lines(self):
        """Nombre de lignes d'écran occupées par le texte, calculé sur la grille du terminal (sans attendre
        la mise en page de GtkTextView, qui arrive une image trop tard et fait défiler le début du texte)."""
        _w, cols, col, _rows = self.float_grid
        total = 0
        for i, line in enumerate(self.get_text().split("\n")):
            cells = (col if i == 0 else 0) + sum(_cell_width(c) for c in line)
            total += max(1, -(-cells // cols))
        return total

    def fit_float_height(self):
        """Flottante : hauteur = nombre de lignes du texte, comme un terminal : tout le texte reste visible.
        On ne défile que si le texte dépasse l'écran. Renvoie le nombre de lignes du terminal occupées."""
        rh = self.row_height or 1
        if not self.float_grid:
            return 1
        width, _cols, _col, rows = self.float_grid
        if self.mode == PASSWORD:
            h = rh
        else:
            nat = self.view.get_preferred_height_for_width(width)[1]
            lines = self._float_text_lines()
            h = rh * lines
            # la mise en page réelle peut couper une ligne plus tôt (arrondis) : une ligne de plus au maximum,
            # pour ne pas se fier à une hauteur périmée (ex. juste après l'envoi)
            if h < nat <= h + rh:
                h += rh
            h = min(h, rh * max(1, rows))
        if self.scroll.get_min_content_height() != h:
            # dans cet ordre, pour ne jamais avoir min > max (avertissement GTK)
            if h > self.scroll.get_min_content_height():
                self.scroll.set_max_content_height(h)
                self.scroll.set_min_content_height(h)
            else:
                self.scroll.set_min_content_height(h)
                self.scroll.set_max_content_height(h)
        return -(-h // rh)

    def set_float_indent(self, px):
        """Flottante : la première ligne commence à la colonne du curseur (juste après le prompt)."""
        if self.float_indent != px:
            self.float_indent = px
            self.first_tag.set_property("indent", px)
            self._apply_float_indent()
        if self.pw.get_margin_start() != px:
            self.pw.set_margin_start(px)

    def _apply_float_indent(self):
        buf = self.buffer
        multi = buf.get_line_count() > 1
        indent = 0 if multi else self.float_indent
        if self.view.get_indent() != indent:
            self.view.set_indent(indent)
        buf.remove_tag(self.first_tag, buf.get_start_iter(), buf.get_end_iter())
        if multi:
            buf.apply_tag(self.first_tag, buf.get_start_iter(), buf.get_iter_at_line(1))

    def get_text(self):
        return self.buffer.get_text(self.buffer.get_start_iter(), self.buffer.get_end_iter(), False)

    def set_text(self, text):
        self.buffer.set_text(text)
        self.buffer.place_cursor(self.buffer.get_end_iter())

    def insert(self, text):
        self.buffer.delete_selection(True, True)
        self.buffer.insert_at_cursor(text)
        self.view.grab_focus()

    def has_selection(self):
        return self.buffer.get_has_selection()

    def copy_selection(self):
        self.buffer.copy_clipboard(Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD))

    # ------------------------------------------------------------ clavier
    def _on_key(self, view, ev):
        k = ev.keyval
        state = ev.state & Gtk.accelerator_get_default_mod_mask()
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        plain = not state

        # Navigation dans la popup de complétion
        if self.popover.get_visible():
            if k in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Page_Up, Gdk.KEY_Page_Down) and plain:
                self._move_selection({Gdk.KEY_Up: -1, Gdk.KEY_Down: 1,
                                      Gdk.KEY_Page_Up: -8, Gdk.KEY_Page_Down: 8}[k])
                return True
            if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab) and plain:
                row = self.listbox.get_selected_row()
                if row:
                    self._accept_candidate(row.candidate)
                return True
            if k == Gdk.KEY_Escape:
                self._hide_popup()
                return True

        # Suggestion inline : → / Fin / Tab acceptent
        if self.ghost and plain and k in (Gdk.KEY_Right, Gdk.KEY_End, Gdk.KEY_KP_Right, Gdk.KEY_Tab) \
                and self._cursor_at_end():
            g = self.ghost
            self._set_ghost(None)
            self.buffer.insert(self.buffer.get_end_iter(), g)
            return True
        if k not in (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R, Gdk.KEY_Control_L, Gdk.KEY_Control_R):
            self._set_ghost(None)

        for action in self.keymap.actions(ev):
            if action == "copy":
                if self.tab.last_selection == "terminal" and self.tab.vte.get_has_selection():
                    self.tab.copy_terminal()
                    return True
                if self.has_selection():
                    self.copy_selection()
                    return True
                if self.tab.vte.get_has_selection():
                    self.tab.copy_terminal()
                return True
            if action == "eof":
                if not self.get_text():
                    self.tab.send_raw("\x04")
                    return True
                continue
            if action in ("interrupt", "suspend", "clear", "search"):
                self.tab.do_action(action)
                return True

        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if shift or ctrl:
                self.buffer.delete_selection(True, True)
                self.buffer.insert_at_cursor("\n")
                self._scroll_to_cursor()
                return True
            if plain:
                self._submit()
                return True

        if k in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab) and not ctrl:
            if self.mode == SHELL:
                self._complete()
            elif self.mode == REPL:
                text = self.get_text()
                if self.cfg["program_completion"] and plain and k == Gdk.KEY_Tab and text.strip() \
                        and "\n" not in text and self._cursor_at_end():
                    self._handoff(text + "\t")  # complétion du programme (bash distant en ssh, python…)
                else:
                    self.buffer.insert_at_cursor("    ")  # début de ligne : indentation
            return True

        # ↑ dans une boîte vide en ssh / python : historique du programme
        if plain and k in (Gdk.KEY_Up, Gdk.KEY_KP_Up) and self.mode == REPL and not self.get_text() \
                and self.cfg["program_completion"]:
            self._handoff(self.tab.key_up_sequence())
            return True

        if plain and k in (Gdk.KEY_Up, Gdk.KEY_KP_Up) and self.mode == SHELL and self._cursor_line() == 0:
            t = self.hcursor.prev(self.get_text())
            if t is not None:
                self._replace_all(t)
            return True
        if plain and k in (Gdk.KEY_Down, Gdk.KEY_KP_Down) and self.mode == SHELL \
                and self._cursor_line() == self.buffer.get_line_count() - 1:
            t = self.hcursor.next()
            if t is not None:
                self._replace_all(t)
            return True
        if k == Gdk.KEY_Escape and plain:
            return True
        return False

    def _on_pw_key(self, entry, ev):
        for action in self.keymap.actions(ev):
            if action in ("interrupt", "eof", "suspend"):
                entry.set_text("")
                self.tab.do_action(action)
                return True
        if ev.keyval == Gdk.KEY_Escape:
            entry.set_text("")
            return True
        return False

    def _on_password(self, entry):
        text = entry.get_text()
        entry.set_text("")
        self.tab.send_raw(text + "\r")

    def _handoff(self, text):
        """Passe la ligne au programme : la boîte se vide et s'efface jusqu'à Entrée."""
        self._hide_popup()
        self._set_ghost(None)
        self.buffer.begin_not_undoable_action()
        self.buffer.set_text("")
        self.buffer.end_not_undoable_action()
        self.tab.start_handoff(text)

    def _submit(self):
        text = self.get_text()
        mode = self.mode
        self._hide_popup()
        self.tab.submit(text, mode)
        if mode == SHELL:
            self.history.add(text)
            highlight.COMMANDS.add(highlight.definitions(text))
        self.hcursor.reset()
        self.buffer.begin_not_undoable_action()
        self.buffer.set_text("")
        self.buffer.end_not_undoable_action()

    # ------------------------------------------------------------ helpers
    def _cursor_iter(self):
        return self.buffer.get_iter_at_mark(self.buffer.get_insert())

    def _cursor_line(self):
        return self._cursor_iter().get_line()

    def _cursor_at_end(self):
        return self._cursor_iter().is_end() and not self.has_selection()

    def _replace_all(self, text):
        self._internal = True
        self.set_text(text)
        self._internal = False
        self._scroll_to_cursor()

    def _scroll_to_cursor(self):
        GLib.idle_add(lambda: self.view.scroll_mark_onscreen(self.buffer.get_insert()) and False)

    def _line_before_cursor(self):
        it = self._cursor_iter()
        start = it.copy()
        start.set_line_offset(0)
        return self.buffer.get_text(start, it, False)

    def _update_max_height(self):
        if self.floating:
            return  # hauteur gérée par fit_float_height
        layout = self.view.create_pango_layout("Ag")
        lh = layout.get_pixel_size()[1]
        self.scroll.set_max_content_height(lh * int(self.cfg["max_lines"]) + 4)
        self.scroll.set_min_content_height(lh)

    def _on_float_scroll(self, view, ev):
        """Molette sur la saisie flottante : fait défiler le terminal tant que la saisie n'a rien à faire défiler."""
        adj = self.scroll.get_vadjustment()
        if adj.get_upper() - adj.get_page_size() > 0.5:
            return False
        return self.tab.vte.event(ev)

    def _on_float_adj(self, adj):
        """Flottante : tant que tout le texte tient à l'écran, il reste calé en haut (pas de défilement)."""
        if self.float_grid and self.mode != PASSWORD and adj.get_value() > 0 \
                and self._float_text_lines() <= self.float_grid[3]:
            adj.set_value(0)

    def _on_focus_out(self, *a):
        self._set_ghost(None)
        self._hide_popup()
        return False

    def _on_mark_set(self, buf, it, mark):
        if mark.get_name() == "insert" and buf.get_has_selection():
            self.tab.last_selection = "input"

    def _on_changed(self, buf):
        if self.floating:
            if self.letter_spacing:
                buf.apply_tag(self.cell_tag, buf.get_start_iter(), buf.get_end_iter())
            self._apply_float_indent()
            self.fit_float_height()  # tout de suite, avant le prochain dessin
            self.tab.float_typing()
        self._queue_highlight()
        if getattr(self, "_internal", False):
            return
        self.hcursor.reset()
        if self.popover.get_visible():
            GLib.idle_add(self._refilter)
        if self.cfg["autocomplete"] == "inline":
            GLib.idle_add(self._update_ghost)

    # --------------------------------------------- coloration syntaxique
    def _create_highlight_tags(self, profile):
        pal = profile.palette
        styles = {  # couleurs de la palette du terminal : suivent le thème
            "command": dict(foreground=pal[2]),
            "missing": dict(foreground=pal[1]),
            "keyword": dict(foreground=pal[12], weight=Pango.Weight.BOLD),
            "option": dict(foreground=pal[6]),
            "string": dict(foreground=pal[3]),
            "comment": dict(foreground=pal[8], style=Pango.Style.ITALIC),
            "operator": dict(foreground=pal[5]),
            "variable": dict(foreground=pal[13]),
        }
        for kind in highlight.KINDS:  # ordre de création = priorité (une variable dans une chaîne)
            self.hl_tags[kind] = self.buffer.create_tag(f"tortue-hl-{kind}", **styles[kind])

    def _queue_highlight(self):
        if self.hl_tags and not self._hl_pending:
            self._hl_pending = True
            GLib.idle_add(self._highlight)

    def _highlight(self):
        self._hl_pending = False
        start, end = self.buffer.get_bounds()
        for tag in self.hl_tags.values():
            self.buffer.remove_tag(tag, start, end)
        if self.mode != SHELL:
            return False  # python, ssh… : la ligne n'est pas du bash local
        text = self.buffer.get_text(start, end, True)
        for a, b, kind in highlight.tokens(text, highlight.COMMANDS, self.tab.cwd()):
            self.buffer.apply_tag(self.hl_tags[kind], self.buffer.get_iter_at_offset(a),
                                  self.buffer.get_iter_at_offset(b))
        return False

    # --------------------------------------------------- complétion popup
    def _complete(self):
        line = self._line_before_cursor()
        word = comp.current_word(line)
        first = not line[: len(line) - len(word)].strip()
        cwd = self.tab.cwd()
        self._comp_seq += 1
        seq = self._comp_seq

        def got(items):
            if seq != self._comp_seq or self.mode != SHELL:
                return
            if self._line_before_cursor() != line:
                return  # le texte a changé pendant le calcul
            self._show_candidates(items, word, first, cwd)

        comp.bash_candidates(line, cwd, got)

    def _show_candidates(self, items, word, first, cwd):
        if not items:
            self.view.error_bell()
            return
        value, quote = comp.parse_word(word)
        self.comp_state = {"items": items, "first": first, "cwd": cwd, "quote": quote}
        if len(items) == 1:
            self._accept_candidate(items[0])
            return
        prefix = comp.common_prefix(items)
        if len(prefix) > len(value):
            self._replace_word(comp.requote(prefix, quote))
        self._populate(items)

    def _populate(self, items):
        for child in self.listbox.get_children():
            self.listbox.remove(child)
        for c in items:
            row = Gtk.ListBoxRow(can_focus=False)
            row.candidate = c
            lbl = Gtk.Label(label=comp.display_name(c), xalign=0)
            lbl.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            lbl.set_max_width_chars(60)
            row.add(lbl)
            self.listbox.add(row)
        self.listbox.show_all()
        self.listbox.select_row(self.listbox.get_row_at_index(0))
        rect = Gdk.Rectangle()
        loc = self.view.get_iter_location(self._cursor_iter())
        x, y = self.view.buffer_to_window_coords(Gtk.TextWindowType.WIDGET, loc.x, loc.y)
        rect.x, rect.y, rect.width, rect.height = x, y, 1, loc.height
        self.popover.set_pointing_to(rect)
        self.popover.popup()
        self.popover_scroll.get_vadjustment().set_value(0)

    def _refilter(self):
        if not self.comp_state or not self.popover.get_visible():
            return False
        word = comp.parse_word(comp.current_word(self._line_before_cursor()))[0]
        items = [c for c in self.comp_state["items"] if c.startswith(word)]
        if not items or (len(items) == 1 and items[0] == word):
            self._hide_popup()
        else:
            self._populate(items)
        return False

    def _move_selection(self, delta):
        row = self.listbox.get_selected_row()
        n = len(self.listbox.get_children())
        i = (row.get_index() if row else -1) + delta
        i = max(0, min(n - 1, i)) if abs(delta) > 1 else i % n
        new = self.listbox.get_row_at_index(i)
        self.listbox.select_row(new)
        adj = self.popover_scroll.get_vadjustment()
        alloc = new.get_allocation()
        if alloc.y < adj.get_value():
            adj.set_value(alloc.y)
        elif alloc.y + alloc.height > adj.get_value() + adj.get_page_size():
            adj.set_value(alloc.y + alloc.height - adj.get_page_size())

    def _accept_candidate(self, cand):
        st = self.comp_state or {"first": False, "cwd": self.tab.cwd()}
        quote = comp.parse_word(comp.current_word(self._line_before_cursor()))[1]
        self._replace_word(comp.finalize(cand, st["cwd"], st["first"], quote))
        self._hide_popup()
        self.view.grab_focus()

    def _replace_word(self, text):
        word = comp.current_word(self._line_before_cursor())
        end = self._cursor_iter()
        start = end.copy()
        start.backward_chars(len(word))
        self._internal = True
        self.buffer.begin_user_action()
        self.buffer.delete(start, end)
        self.buffer.insert_at_cursor(text)
        self.buffer.end_user_action()
        self._internal = False

    def _hide_popup(self):
        if self.popover.get_visible():
            self.popover.popdown()

    # --------------------------------------------------- suggestion inline
    def _set_ghost(self, g):
        if g != self.ghost:
            self.ghost = g
            self.view.queue_draw()
        return False

    def _update_ghost(self):
        if self.mode != SHELL or not self.view.has_focus() or not self._cursor_at_end():
            return self._set_ghost(None)
        text = self.get_text()
        if not text.strip():
            return self._set_ghost(None)
        sug = self.history.suggest(text)
        if sug:
            return self._set_ghost(sug[len(text):].split("\n")[0] or None)
        word = comp.current_word(text)
        first = not text[: len(text) - len(word)].strip()
        if word and (not first or "/" in word):
            return self._set_ghost(comp.file_suggestion(word, self.tab.cwd()))
        return self._set_ghost(None)

    def _draw_ghost(self, view, cr):
        if not self.ghost:
            return False
        end = self.buffer.get_end_iter()
        loc = view.get_iter_location(end)
        x, y = view.buffer_to_window_coords(Gtk.TextWindowType.WIDGET, loc.x, loc.y)
        layout = view.create_pango_layout(self.ghost)
        if self.letter_spacing:
            attrs = Pango.AttrList()
            attrs.insert(Pango.attr_letter_spacing_new(self.letter_spacing))
            layout.set_attributes(attrs)
        color = view.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        cr.set_source_rgba(color.red, color.green, color.blue, 0.4)
        cr.move_to(x, y)
        PangoCairo.show_layout(cr, layout)
        return False


def _cell_width(c):
    """Largeur d'un caractère en cellules du terminal."""
    if unicodedata.combining(c):
        return 0
    return 2 if unicodedata.east_asian_width(c) in ("W", "F") else 1
