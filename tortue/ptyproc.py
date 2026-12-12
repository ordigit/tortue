"""Processus enfant dans un PTY dont Tortue lit lui-même la sortie.

On ne branche PAS le PTY sur le widget VTE : on lit le maître, on repère les séquences
d'écran alternatif (vim, htop, less…) et de bracketed paste, puis on transmet à VTE via feed().
Les entrées (clavier en mode direct, réponses de VTE) arrivent par le signal « commit ».
"""
import errno
import os
import re
import signal
import struct
import termios
import time

from gi.repository import GLib, Vte

ALT_RE = re.compile(rb"\x1b\[\?(?:1049|1047|47)([hl])|\x1bc")
BRACKET_RE = re.compile(rb"\x1b\[\?2004([hl])")
CURSOR_KEYS_RE = re.compile(rb"\x1b\[\?1([hl])")  # DECCKM : flèches en mode « applicatif » (\eOA)

# Modes de la boîte de saisie
SHELL = "shell"        # shell à l'invite : complétion + historique
REPL = "repl"          # programme raw de la liste line_mode_programs (python, ssh…) : boîte, sans complétion
LINE = "line"          # programme en mode canonique (cat, ping, input()…) : lignes envoyées telles quelles
PASSWORD = "password"  # écho désactivé : champ masqué
DIRECT = "direct"      # plein écran / TUI : boîte masquée, clavier direct
SHELLS = {"bash", "zsh", "fish", "sh", "dash", "ksh", "tcsh"}


class PtyProcess:
    def __init__(self, argv, cwd, env, on_output, on_exit, on_spawned):
        self.on_output = on_output
        self.on_exit = on_exit
        self.pid = None
        self.alt_screen = False
        self.bracketed_paste = False
        self.app_cursor = False
        self._tail = b""
        self._outbuf = b""
        self._out_watch = None
        self._in_watch = None
        self.closed = False
        # TORTUE_LOG=dossier : enregistrement de tout ce qui passe (débogage de l'affichage, rejouable dans VTE)
        self._log = None
        if os.environ.get("TORTUE_LOG"):
            d = os.environ["TORTUE_LOG"]
            os.makedirs(d, exist_ok=True)
            self._log = open(os.path.join(d, "tortue-%d-%d.log" % (os.getpid(), time.time() * 1000)), "ab")
        # Lancé avec -e : le processus principal n'est pas forcément un shell
        self.is_shell = os.path.basename(argv[0]) in SHELLS and "-c" not in argv[1:]
        self.pty = Vte.Pty.new_sync(Vte.PtyFlags.DEFAULT, None)
        self.fd = self.pty.get_fd()
        os.set_blocking(self.fd, False)
        envv = [f"{k}={v}" for k, v in env.items()]

        def spawned(pty, res):
            try:
                _ok, self.pid = pty.spawn_finish(res)
            except GLib.Error as e:
                self.on_output(f"\r\ntortue: impossible de lancer {argv[0]} : {e.message}\r\n".encode())
                return
            self._in_watch = GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, self.fd,
                                                   GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR,
                                                   self._on_readable)
            GLib.child_watch_add(GLib.PRIORITY_DEFAULT, self.pid, lambda *a: None)
            on_spawned(self.pid)

        self.pty.spawn_async(cwd, argv, envv, GLib.SpawnFlags.SEARCH_PATH, None, None, -1, None, spawned)

    # --- sortie ---------------------------------------------------------
    def _on_readable(self, fd, cond):
        try:
            data = os.read(fd, 65536)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:
            self._finish()
            return False
        # Le pty de VTE est en mode paquet (TIOCPKT) : chaque lecture commence par un octet d'état (0 = données,
        # sinon paquet de contrôle sans données). VTE le retire quand il lit lui-même ; transmis tel quel, ce \x00
        # tombait au milieu d'un caractère UTF-8 coupé entre deux lectures (« ─ » -> « ��� », ligne décalée).
        if data[0] != 0:
            return True
        data = data[1:]
        if not data:
            return True
        scan = self._tail + data
        for m in ALT_RE.finditer(scan):
            self.alt_screen = m.group(1) == b"h"
        for m in BRACKET_RE.finditer(scan):
            self.bracketed_paste = m.group(1) == b"h"
        for m in CURSOR_KEYS_RE.finditer(scan):
            self.app_cursor = m.group(1) == b"h"
        self._tail = scan[-16:]
        self.log(b"O", data)
        self.on_output(data)
        return True

    def _finish(self):
        if self.closed:
            return
        self.closed = True
        if self._out_watch:
            GLib.source_remove(self._out_watch)
            self._out_watch = None
        self.on_exit()

    # --- entrée ---------------------------------------------------------
    def write(self, data):
        if self.closed:
            return
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.log(b"I", data)
        self._outbuf += data
        self._flush()

    def _flush(self, *a):
        while self._outbuf:
            try:
                n = os.write(self.fd, self._outbuf[:4096])
                self._outbuf = self._outbuf[n:]
            except BlockingIOError:
                if not self._out_watch:
                    self._out_watch = GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, self.fd,
                                                            GLib.IOCondition.OUT, self._on_writable)
                return
            except OSError as e:
                if e.errno != errno.EINTR:
                    self._outbuf = b""
                    return

    def _on_writable(self, fd, cond):
        self._out_watch = None
        self._flush()
        return False

    # --- état -----------------------------------------------------------
    def log(self, kind, data):
        """Enregistrement : type (O sortie du programme, I entrée, S taille), heure, longueur, octets."""
        if self._log:
            self._log.write(kind + struct.pack(">dI", time.time(), len(data)) + data)
            self._log.flush()

    def set_size(self, rows, cols):
        self.log(b"S", struct.pack(">HH", rows, cols))
        try:
            self.pty.set_size(rows, cols)
        except GLib.Error:
            pass

    def foreground(self):
        """(pgid au premier plan, nom du programme)."""
        try:
            pgrp = os.tcgetpgrp(self.fd)
        except OSError:
            return None, ""
        try:
            with open(f"/proc/{pgrp}/comm") as f:
                comm = f.read().strip()
        except OSError:
            comm = ""
        return pgrp, comm

    def mode(self, line_mode_programs, password_programs=()):
        """(mode, pid au premier plan) : comment la boîte de saisie doit se comporter."""
        pgrp, comm = self.foreground()
        if self.alt_screen:
            return DIRECT, pgrp
        try:
            lflag = termios.tcgetattr(self.fd)[3]
        except termios.error:
            return SHELL, self.pid
        icanon = lflag & termios.ICANON
        echo = lflag & termios.ECHO
        isig = lflag & termios.ISIG
        if not echo and icanon:
            return PASSWORD, pgrp  # sudo, ssh, su, read -s, gpg…
        if not echo and isig and comm in password_programs:
            return PASSWORD, pgrp  # sudo avec pwfeedback (lit caractère par caractère mais garde Ctrl+C)
        if pgrp == self.pid and self.is_shell:
            return SHELL, pgrp
        if not icanon:
            if comm in SHELLS and comm in line_mode_programs:
                return SHELL, pgrp
            return (REPL if comm in line_mode_programs else DIRECT), pgrp
        return LINE, pgrp

    def cwd(self, pid=None):
        try:
            return os.readlink(f"/proc/{pid or self.pid}/cwd")
        except (OSError, TypeError):
            return None

    def has_running_child(self):
        pgrp, _ = self.foreground()
        return pgrp is not None and self.pid is not None and pgrp != self.pid

    def terminate(self):
        if not self.pid or self.closed:
            return
        pgrp, _ = self.foreground()
        for g in {pgrp, self.pid}:
            if g:
                try:
                    os.killpg(g, signal.SIGHUP)
                except OSError:
                    pass
