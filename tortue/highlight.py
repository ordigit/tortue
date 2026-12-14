"""Coloration syntaxique de la ligne de commande (style fish / ble.sh), sans dépendance GTK dans l'analyse.

tokens(texte, commandes) rend des étendues (début, fin, sorte), qui peuvent se chevaucher (une variable dans une
chaîne) : l'ordre de priorité est celui de KINDS. Sortes :
command (commande trouvée), missing (introuvable), keyword, option, string, variable, comment, operator.
"""
import os
import re
import shutil

KINDS = ("command", "missing", "keyword", "option", "string", "comment", "operator", "variable")
KEYWORDS = {"if", "then", "else", "elif", "fi", "case", "esac", "for", "select", "while", "until", "do", "done",
            "in", "function", "time", "coproc", "{", "}", "!", "[[", "]]"}
# Après ces mots, le mot suivant est encore une commande
KEYWORDS_THEN_COMMAND = {"if", "then", "else", "elif", "while", "until", "do", "time", "coproc", "{", "!"}
BUILTINS = set("""
: . [ alias bg bind break builtin caller cd command compgen complete compopt continue declare dirs disown echo
enable eval exec exit export false fc fg getopts hash help history jobs kill let local logout mapfile popd printf
pushd pwd read readarray readonly return set shift shopt source suspend test times trap true type typeset ulimit
umask unalias unset wait
""".split())
# Commandes qui lancent la commande qui les suit (avec les options qui prennent un argument)
PREFIXES = {"sudo": {"-u", "-g", "-C", "-h", "-p", "-U", "-r", "-t", "-D"}, "doas": {"-u", "-C"},
            "nice": {"-n"}, "nohup": set(), "exec": {"-a"}, "command": set(), "builtin": set(), "env": {"-u", "-C"},
            "time": set(), "xargs": {"-I", "-n", "-P", "-d", "-a", "-E", "-L", "-s"}, "watch": {"-n", "-d"},
            "stdbuf": set(), "timeout": {"-s", "-k"}, "strace": {"-e", "-o", "-p"}, "torsocks": set()}

ASSIGN = re.compile(r"[A-Za-z_]\w*(\[[^\]]*\])?\+?=")
REDIRECT = re.compile(r"\d*(>>|>&|>\||<<<|<<-|<<|<>|<&|>|<)|&>>|&>")
OPERATORS = ("&&", "||", ";;&", ";;", ";&", "|&", ";", "&", "|", "(", ")", "\n")
VARIABLE = re.compile(r"\$(\{[^}]*\}?|[A-Za-z_]\w*|[0-9@*#?$!-])")
WORD_END = set(" \t\n;&|<>()")


class Commands:
    """Sait si un nom est une commande. Les alias et fonctions viennent du shell (voir shellinfo)."""

    def __init__(self):
        self.path = os.environ.get("PATH", "")
        self.names = set()  # alias + fonctions
        self.ready = False  # tant que faux, rien n'est signalé introuvable
        self._cache = {}

    def update(self, path=None, names=()):
        if path:
            self.path = path
        self.names |= set(names)
        self.ready = True
        self._cache.clear()

    def add(self, names):
        self.names |= set(names)
        self._cache.clear()

    def known(self, name, cwd=None):
        """True, False, ou None (inconnu : pas encore d'infos du shell)."""
        if name in BUILTINS or name in KEYWORDS or name in self.names:
            return True
        if "/" in name:
            p = os.path.expanduser(name)
            if cwd and not os.path.isabs(p):
                p = os.path.join(cwd, p)
            return os.path.isfile(p) and os.access(p, os.X_OK)
        if not self.ready:
            return None
        if name not in self._cache:
            self._cache[name] = shutil.which(name, path=self.path) is not None
        return self._cache[name]


def _scan_word(text, i):
    """Fin du mot qui commence en i, et étendues de chaînes / variables / substitutions à l'intérieur."""
    n = len(text)
    subs = []  # (sorte, début, fin) ; sorte « sub » = $( … ) à analyser comme une commande
    while i < n and text[i] not in WORD_END:
        c = text[i]
        if c == "\\":
            i += 2
        elif c == "'" or (c == "$" and text.startswith("$'", i)):
            s = i
            i = text.find("'", i + (2 if c == "$" else 1))
            i = n if i < 0 else i + 1
            subs.append(("string", s, i))
        elif c == '"':
            s = i
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\":
                    i += 1
                elif text[i] == "$":
                    if text.startswith("$(", i) and not text.startswith("$((", i):
                        e = _match_paren(text, i + 2)
                        subs.append(("sub", i + 2, e))
                        i = e
                        continue
                    m = VARIABLE.match(text, i)
                    if m:
                        subs.append(("variable", m.start(), m.end()))
                        i = m.end()
                        continue
                i += 1
            i = min(i + 1, n)
            subs.append(("string", s, i))
        elif c == "$":
            if text.startswith("$((", i):
                e = _match_paren(text, i + 3)
                e = e + 2 if text.startswith("))", e) else n
                subs.append(("variable", i, e))
                i = e
            elif text.startswith("$(", i):
                e = _match_paren(text, i + 2)
                subs.append(("sub", i + 2, e))
                i = min(e + 1, n)
            else:
                m = VARIABLE.match(text, i)
                if m:
                    subs.append(("variable", i, m.end()))
                    i = m.end()
                else:
                    i += 1
        elif c == "`":
            e = text.find("`", i + 1)
            e = n if e < 0 else e
            subs.append(("sub", i + 1, e))
            i = min(e + 1, n)
        else:
            i += 1
    return min(i, n), subs


def _match_paren(text, i):
    """Position de la « ) » qui ferme une substitution ouverte juste avant i (ou fin du texte)."""
    depth, n = 1, len(text)
    while i < n:
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "'":
            j = text.find("'", i + 1)
            i = n if j < 0 else j + 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return n


def _unquote(word):
    return re.sub(r"""\\(.)|['"]""", lambda m: m.group(1) or "", word)


def tokens(text, commands, cwd=None, offset=0):
    out = []
    n = len(text)
    i = 0
    expect = True       # le prochain mot est une commande
    redirect = False    # le prochain mot est la cible d'une redirection
    prefix = None       # options de la commande préfixe en cours (sudo…), ou None
    skip_arg = False    # le prochain mot est l'argument d'une option du préfixe
    while i < n:
        c = text[i]
        if c in " \t":
            i += 1
            continue
        if c == "\\" and text.startswith("\\\n", i):
            i += 2
            continue
        if c == "#":
            e = text.find("\n", i)
            e = n if e < 0 else e
            out.append((offset + i, offset + e, "comment"))
            i = e
            continue
        m = REDIRECT.match(text, i)
        if m:
            out.append((offset + i, offset + m.end(), "operator"))
            i = m.end()
            redirect = True
            continue
        op = next((o for o in OPERATORS if text.startswith(o, i)), None)
        if op:
            if op != "\n":
                out.append((offset + i, offset + i + len(op), "operator"))
            i += len(op)
            expect, prefix, skip_arg = op != ")", None, False
            continue
        s = i
        i, subs = _scan_word(text, i)
        word = text[s:i]
        for kind, a, b in subs:
            if kind == "sub":
                out.extend(tokens(text[a:b], commands, cwd, offset + a))
            else:
                out.append((offset + a, offset + b, kind))
        if redirect:
            redirect = False
            continue
        if skip_arg:
            skip_arg = False
            continue
        if expect:
            m = ASSIGN.match(word)
            if m:
                out.append((offset + s, offset + s + len(m.group(0)) - 1, "variable"))
                continue
            if prefix is not None and word.startswith("-"):
                out.append((offset + s, offset + i, "option"))
                skip_arg = word in prefix
                continue
            if word in KEYWORDS:
                out.append((offset + s, offset + i, "keyword"))
                expect = word in KEYWORDS_THEN_COMMAND
                continue
            name = _unquote(word)
            if not subs or all(k == "string" for k, _a, _b in subs):
                state = commands.known(name, cwd)
                if state is not None:
                    out.append((offset + s, offset + i, "command" if state else "missing"))
            if name in PREFIXES:
                prefix = PREFIXES[name]
            else:
                expect, prefix = False, None
            continue
        if word == "]]":
            out.append((offset + s, offset + i, "keyword"))
        elif word.startswith("-") and len(word) > 1:
            out.append((offset + s, offset + i, "option"))
    return out


def definitions(text):
    """Alias et fonctions définis par une ligne envoyée au shell (pour ne pas les marquer introuvables)."""
    names = re.findall(r"(?:^|[;&|\s])alias\s+(?:-p\s+)?([^\s=]+)=", text)
    names += re.findall(r"(?:^|[;&|\s])(?:function\s+)?([A-Za-z_][\w:.-]*)\s*\(\)\s*[{(]", text)
    names += re.findall(r"(?:^|[;&|\s])function\s+([A-Za-z_][\w:.-]*)", text)
    return names


COMMANDS = Commands()
_MARK = "\x1fTORTUE\x1f"
_QUERY = f"printf '{_MARK}%s\\n' \"$PATH\"; compgen -a; compgen -A function"
_loading = False


def load_shell_info(shell):
    """Lit une fois, en arrière-plan, le PATH, les alias et les fonctions du bash interactif de l'utilisateur.

    Sans réponse (autre shell que bash, .bashrc qui lance autre chose…), rien n'est jamais marqué introuvable.
    """
    global _loading
    if _loading or os.path.basename(shell or "") != "bash":
        return
    _loading = True
    from gi.repository import Gio, GLib

    launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE
                                          | Gio.SubprocessFlags.STDERR_SILENCE)
    launcher.setenv("TERM", "dumb", True)
    launcher.setenv("TORTUE_QUERY", "1", True)  # un .bashrc peut s'en servir pour sauter des choses
    launcher.set_cwd(os.path.expanduser("~"))
    try:
        proc = launcher.spawnv([shell, "-ic", _QUERY])
    except GLib.Error:
        return
    timer = {}

    def expire():
        timer.clear()
        proc.force_exit()
        return False

    timer["id"] = GLib.timeout_add(5000, expire)

    def done(p, res):
        if timer:
            GLib.source_remove(timer["id"])
        try:
            _ok, out, _err = p.communicate_utf8_finish(res)
        except GLib.Error:
            return
        if not out or _MARK not in out:
            return
        lines = out.split(_MARK, 1)[1].splitlines()
        COMMANDS.update(lines[0] if lines else None, (x.strip() for x in lines[1:] if x.strip()))

    proc.communicate_utf8_async("", None, done)
