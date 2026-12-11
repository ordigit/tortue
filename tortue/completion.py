"""Autocomplétion : candidats via la vraie complétion bash (bash-completion), en asynchrone."""
import os
import re

from gi.repository import Gio, GLib

HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "completion_helper.bash")
SPECIAL = re.compile(r"""([\s'"\\()&;<>|$!*?\[\]{}#`])""")


def current_word(line):
    """Mot en cours de saisie (après le dernier espace non échappé)."""
    i = len(line)
    while i > 0:
        c = line[i - 1]
        if c.isspace() and not (i >= 2 and line[i - 2] == "\\"):
            break
        i -= 1
    return line[i:]


def escape(s):
    return SPECIAL.sub(r"\\\1", s)


def unescape(s):
    return re.sub(r"\\(.)", r"\1", s)


def common_prefix(items):
    if not items:
        return ""
    return os.path.commonprefix(items)


def bash_candidates(line, cwd, callback):
    """Appelle callback(liste) dans la boucle GTK. Timeout 3 s."""
    env = dict(os.environ)
    env["TORTUE_LINE"] = line
    launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
    for k, v in env.items():
        launcher.setenv(k, v, True)
    if cwd and os.path.isdir(cwd):
        launcher.set_cwd(cwd)
    try:
        proc = launcher.spawnv(["bash", "--norc", "--noprofile", HELPER])
    except GLib.Error:
        callback([])
        return
    timer = GLib.timeout_add(3000, lambda: (proc.force_exit(), False)[1])

    def done(p, res):
        GLib.source_remove(timer)
        try:
            _ok, out, _err = p.communicate_utf8_finish(res)
        except GLib.Error:
            out = ""
        seen, items = set(), []
        for c in (out or "").splitlines():
            c = c.rstrip()
            if c and c not in seen:
                seen.add(c)
                items.append(c)
        items.sort(key=lambda s: (s.lower(), s))
        callback(items[:500])

    proc.communicate_utf8_async(None, None, done)


def finalize(candidate, cwd, is_first_word):
    """Texte à insérer pour un candidat : échappement + suffixe ('/' pour un dossier, sinon espace)."""
    path = os.path.join(cwd or "", os.path.expanduser(candidate))
    if candidate.endswith("/"):
        return escape(candidate[:-1]) + "/"
    if os.path.isdir(path):
        return escape(candidate) + "/"
    if candidate.endswith("="):
        return escape(candidate)
    if os.path.exists(path) or not is_first_word:
        return escape(candidate) + " "
    return candidate + " "


def display_name(candidate):
    """Comme bash : n'afficher que le dernier composant d'un chemin."""
    if "/" in candidate.rstrip("/"):
        return candidate.rstrip("/").rsplit("/", 1)[1] + ("/" if candidate.endswith("/") else "")
    return candidate


def file_suggestion(word, cwd):
    """Suggestion inline pour un chemin : premier fichier correspondant (synchrone, local)."""
    raw = unescape(word)
    expanded = os.path.expanduser(raw)
    d, base = os.path.split(expanded)
    full_dir = os.path.join(cwd or "", d) if d else (cwd or ".")
    try:
        names = sorted(n for n in os.listdir(full_dir) if n.startswith(base) and (base.startswith(".") or not n.startswith(".")))
    except OSError:
        return None
    for n in names:
        if n == base:
            continue
        rest = n[len(base):]
        if os.path.isdir(os.path.join(full_dir, n)):
            rest += "/"
        return escape(rest)
    return None
