"""Autocomplétion : candidats via la vraie complétion bash (bash-completion), en asynchrone."""
import os
import re

from gi.repository import Gio, GLib

HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "completion_helper.bash")
SPECIAL = re.compile(r"""([\s'"\\()&;<>|$!*?\[\]{}#`])""")


def current_word(line):
    """Mot en cours de saisie, tel qu'il est tapé : après le dernier espace hors guillemets et non échappé."""
    start, quote, i, n = 0, None, 0, len(line)
    while i < n:
        c = line[i]
        if quote == "'":
            if c == "'":
                quote = None
        elif c == "\\":
            i += 1
        elif quote == '"':
            if c == '"':
                quote = None
        elif c in "'\"":
            quote = c
        elif c.isspace():
            start = i + 1
        i += 1
    return line[start:]


def parse_word(word):
    """(valeur sans guillemets ni échappements, guillemet resté ouvert ou None)."""
    out, quote, i, n = [], None, 0, len(word)
    while i < n:
        c = word[i]
        if quote == "'":
            if c == "'":
                quote = None
            else:
                out.append(c)
        elif c == "\\" and i + 1 < n and (quote is None or word[i + 1] in '"\\$`'):
            i += 1
            out.append(word[i])
        elif quote == '"':
            if c == '"':
                quote = None
            else:
                out.append(c)
        elif c in "'\"":
            quote = c
        else:
            out.append(c)
        i += 1
    return "".join(out), quote


def requote(value, quote, close=False):
    """Réécrit une valeur dans le style du mot tapé : entre ' ou " (fermé si close), sinon avec des \\.

    Le ~ du début reste hors des guillemets, sinon bash ne le remplace pas par le dossier personnel."""
    if quote is None:
        return escape(value)
    tilde = ""
    m = re.match(r"~[\w.-]*(/|$)", value)
    if m:
        tilde, value = m.group(0), value[m.end():]
    if quote == "'":
        body = value.replace("'", "'\\''")
    else:
        body = re.sub(r'([\\"$`])', r"\\\1", value)
    return tilde + quote + body + (quote if close else "")


def escape(s):
    return SPECIAL.sub(r"\\\1", s)


def common_prefix(items):
    if not items:
        return ""
    return os.path.commonprefix(items)


def bash_candidates(line, cwd, callback):
    """Appelle callback(liste) dans la boucle GTK. Timeout 3 s."""
    env = dict(os.environ)
    word = current_word(line)
    value, quote = parse_word(word)
    env["TORTUE_LINE"] = line
    if quote or "\\" in word or "'" in word or '"' in word:
        # Mot entre guillemets ou échappé : bash-completion s'y perd, Tortue complète les chemins lui-même
        env["TORTUE_PATH"] = value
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


def finalize(candidate, cwd, is_first_word, quote=None):
    """Texte à insérer pour un candidat : échappement (ou guillemets, comme tapé) + suffixe ('/' pour un dossier,
    sinon espace). Un guillemet ouvert reste ouvert après un dossier et se ferme après un fichier, comme bash."""
    path = os.path.join(cwd or "", os.path.expanduser(candidate))
    if candidate.endswith("/") or os.path.isdir(path):
        return requote(candidate.rstrip("/") + "/", quote)
    if candidate.endswith("="):
        return requote(candidate, quote)
    if os.path.exists(path) or not is_first_word or quote:
        return requote(candidate, quote, close=True) + " "
    return candidate + " "


def display_name(candidate):
    """Comme bash : n'afficher que le dernier composant d'un chemin."""
    if "/" in candidate.rstrip("/"):
        return candidate.rstrip("/").rsplit("/", 1)[1] + ("/" if candidate.endswith("/") else "")
    return candidate


def file_suggestion(word, cwd):
    """Suggestion inline pour un chemin : premier fichier correspondant (synchrone, local)."""
    raw, quote = parse_word(word)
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
        return requote(rest, quote)[1:] if quote else escape(rest)
    return None
