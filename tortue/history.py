"""Historique des commandes propre à Tortue (~/.local/share/tortue/history), partagé entre onglets."""
import os

from .config import DATA_DIR

HISTORY_PATH = os.path.join(DATA_DIR, "history")
SEP = "\x00\n"  # permet les commandes multi-lignes


class History:
    def __init__(self, max_size=5000):
        self.max_size = max_size
        self.entries = []
        try:
            with open(HISTORY_PATH, encoding="utf-8", errors="replace") as f:
                self.entries = [e for e in f.read().split(SEP) if e]
        except OSError:
            pass

    def add(self, text):
        text = text.rstrip("\n")
        if not text.strip() or text.startswith(" "):  # comme HISTCONTROL=ignorespace
            return
        if text in self.entries:
            self.entries.remove(text)
        self.entries.append(text)
        if len(self.entries) > self.max_size:
            self.entries = self.entries[-self.max_size:]
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            tmp = HISTORY_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(SEP.join(self.entries) + SEP)
            os.chmod(tmp, 0o600)
            os.replace(tmp, HISTORY_PATH)
        except OSError:
            pass

    def suggest(self, prefix):
        """Entrée la plus récente qui commence par prefix (pour la suggestion inline)."""
        if not prefix:
            return None
        for e in reversed(self.entries):
            if e.startswith(prefix) and e != prefix:
                return e
        return None


class HistoryCursor:
    """Navigation ↑/↓ propre à une boîte de saisie."""

    def __init__(self, history):
        self.history = history
        self.index = None  # None = brouillon courant
        self.draft = ""

    def reset(self):
        self.index = None

    def prev(self, current):
        entries = self.history.entries
        if not entries:
            return None
        if self.index is None:
            self.draft = current
            self.index = len(entries)
        if self.index == 0:
            return None
        self.index -= 1
        return entries[self.index]

    def next(self):
        if self.index is None:
            return None
        self.index += 1
        if self.index >= len(self.history.entries):
            self.index = None
            return self.draft
        return self.history.entries[self.index]
