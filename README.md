# 🐢 Tortue

**A Linux terminal with an IDE-style input box.**

Tortue looks and feels like gnome-terminal, but you type your commands in a real text editor at the bottom of the
window. Select with the mouse, copy and paste with Ctrl+C / Ctrl+V, edit multi-line commands with Shift+Enter,
undo with Ctrl+Z. Then press Enter to run.

The box gets out of the way when it should. Full-screen programs (vim, less, htop, nano) and interactive tools
receive your keystrokes directly, and password prompts get a masked field that is never saved or copied.

Built with Python 3, GTK 3 and VTE 2.91 (the engine behind gnome-terminal).

*Version française : [README.fr.md](README.fr.md)*

## Who is Tortue for?

Tortue is for people who want to keep the usual editor and IDE shortcuts (copy, paste, select all, undo) in a
terminal that still does everything a terminal is expected to do.

In a classic terminal, Ctrl+C stops the running program instead of copying, Ctrl+V does not paste and the mouse
cannot place the cursor in a command. Tortue keeps the habits you already have from your editor, without giving
up tabs, the shell, full-screen programs, ssh or sudo.

## Installation

### Debian, Ubuntu, Linux Mint
Download `tortue_X.Y.Z_all.deb` from the [Releases](https://github.com/ordigit/tortue/releases) page, then:
```bash
sudo apt install ./tortue_X.Y.Z_all.deb
```
The package also adds the Tortue APT repository: later versions arrive with your regular system updates
(`sudo apt update && sudo apt upgrade`).

### Arch Linux, Manjaro, EndeavourOS (AUR)
```bash
yay -S tortue          # or any other AUR helper; updates come with yay -Syu
```

### Fedora (COPR)
```bash
sudo dnf copr enable ordigit/tortue
sudo dnf install tortue    # updates come with sudo dnf upgrade
```

### From source (any distribution)
Install the dependencies, then run the installer. It adds a `tortue` command in `~/.local/bin` and an entry in
the applications menu.

| Distribution | Dependencies |
|---|---|
| Debian / Ubuntu | `sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91 gir1.2-gtksource-4 bash-completion` |
| Arch | `sudo pacman -S python-gobject gtk3 vte3 gtksourceview4 bash-completion` |
| Fedora | `sudo dnf install python3-gobject gtk3 vte291 gtksourceview4 bash-completion` |

```bash
git clone https://github.com/ordigit/tortue.git
cd tortue
./install.sh           # or ./bin/tortue to try it without installing
```
Python 3.11 or newer is required. Python 3.10 works too with the `tomli` module (`python3-tomli`).

## How it works

Tortue reads the terminal output itself instead of plugging the shell straight into VTE. It therefore always
knows the terminal state (echo, canonical mode), which program is in the foreground and whether the alternate
screen is active. From that it picks one of five modes:

| Mode | When | Input box |
|---|---|---|
| `shell` | the shell is waiting at its prompt | completion + history |
| `password` | echo is off (sudo, ssh, passwd…) | masked field 🔑, never kept nor copyable |
| `direct` | full-screen program (vim, less, htop) or raw-mode tool not listed in `line_mode_programs` | hidden, keys go straight to the program |
| `repl` | raw-mode program listed in `line_mode_programs` (python3, ssh…) | Enter sends the line; Tab and ↑ are handed to the program |
| `line` | program reading whole lines (cat, ping, Python `input()`) | Enter sends the line |

**Completion.** In `popup` mode, Tab opens an IDE-style menu fed by the real bash completion (bash-completion, so
git, apt, systemctl… complete their arguments). In `inline` mode, a grey suggestion appears as you type, like fish
(history first, then files): accept it with → / End / Tab.

**Highlighting.** The command is coloured as you type, like fish or ble.sh: the command in green, or red when it is
not found, then options, strings, variables, operators and comments in the theme's colours. Aliases and functions
from your `.bashrc` are recognised. To turn it off: `syntax_highlight = false`.

**ssh, python and other interactive programs** (`repl` mode). The box cannot see the files or history of a remote
server, so it hands over to the program: Tab sends the line followed by Tab (the remote bash completes it), and ↑
in an empty box shows the program's own previous command. Enter runs it, Ctrl+C cancels, and the box comes back.

**ble.sh.** Tortue ends commands with `C-j` and sends multi-line input as a bracketed paste. This works with
readline as well as with ble.sh (even with `enable-bracketed-paste off` in `.inputrc`).

## Configuration

Settings live in `~/.config/tortue/config.toml`, created with every option commented out on first launch.
Uncomment what you want to change; anything missing keeps its default value. Changes apply the next time
Tortue starts (close every Tortue window first).
If the file has a syntax error, Tortue prints it and starts with the defaults.

The sections below explain the main settings. Every option is listed in the
[Configuration reference](#configuration-reference).

Try another configuration without touching yours: `TORTUE_CONFIG=/path/to/test.toml tortue`.

## Input bar: fixed or floating

Set with `position` in the `[input]` section. Both modes have exactly the same features (mouse selection,
Ctrl+C / Ctrl+V, Shift+Enter, undo, history, completion); only the placement changes.

**`fixed`** (default): an IDE-style input bar docked at the bottom of every tab, below the terminal output.
- The output scrolls above it, the bar never moves.
- It grows with multi-line commands up to `max_lines` visible lines, then scrolls inside.
- The prompt stays in the terminal above; the bar is where you type.

**`floating`**: no bar and no border. You type right after the shell prompt, on the cursor line, as in
gnome-terminal or kitty.
- The text follows the terminal grid: same font, same cell width, wraps at the edge of the window.
- The first line starts after the prompt; the following lines start at column 0, like a real terminal.
- Every line stays visible (`max_lines` does not apply; the limit is the height of the window). When a
  multi-line command reaches the bottom of the screen, the terminal scrolls to make room.
- Password prompts also appear after the prompt (« [sudo] password: »), as a masked field.

In both modes the input disappears in `direct` mode (vim, less, htop…) and comes back when the program exits.

```toml
[input]
position = "floating"   # or "fixed"
min_lines = 1           # fixed bar only: height when empty
max_lines = 10          # fixed bar only
```

## Themes

Set with `theme` in the `[appearance]` section. Tortue does not have its own theme format: it reuses
the one you already have.

| `theme` | What Tortue reads |
|---|---|
| `"kitty"` (default) | `~/.config/kitty/kitty.conf`, following its `include` lines: the 16 colors, foreground, background, cursor color and shape, selection colors, `font_family`, `font_size` and `window_padding_width`. Change your kitty theme (`kitty +kitten themes`) and Tortue picks it up at its next launch. Without kitty, the kitty default colors are used. |
| `"gnome-terminal"` | the default gnome-terminal profile: palette, font (unless it uses the system font), scrollback, and the GTK theme colors when the profile has "Use colors from system theme" on |
| `"/path/to/file.conf"` | any kitty theme file (the name must end in `.conf`; `~` is allowed). Hundreds are available in [kitty-themes](https://github.com/kovidgoyal/kitty-themes) |

The input bar and the search bar follow the terminal colors automatically.

`font`, `padding` and `input_font` override what the theme gives; leave them empty (`""`, `-1`) to keep the
theme's values. Fonts use the Pango format: `"Family Size"`, e.g. `"Fira Code 12"`.

```toml
[appearance]
theme = "~/kitty-themes/themes/Dracula.conf"
font = "Fira Code 12"   # keep the Dracula colors, change only the font
```

## Keyboard shortcuts

| Key | Action |
|---|---|
| Enter | Run |
| Shift+Enter | New line |
| Ctrl+C / Ctrl+X / Ctrl+V / Ctrl+A | Copy / cut / paste / select all (in the box or the terminal output) |
| Ctrl+Z / Ctrl+Shift+Z | Undo / redo |
| ↑ / ↓ | History (`~/.local/share/tortue/history`) |
| Tab | Completion |
| Ctrl+Shift+C | Interrupt the running program (SIGINT) |
| Ctrl+D (empty box) | End of input (EOF): quits python, ends `cat`, logs out of ssh; at the shell prompt it closes the tab, like `exit` |
| Ctrl+Shift+F | Search the output |
| Ctrl+Shift+T / Ctrl+Shift+W | New tab / close tab |
| Shift+PgUp / Shift+PgDn (PgUp / PgDn outside `direct` mode) | Scroll the output up / down one page |
| Ctrl+PgUp / Ctrl+PgDn, Ctrl+Shift+Tab / Ctrl+Tab | Previous / next tab |
| Ctrl+± / Ctrl+0 | Zoom |
| F11 | Full screen |

In `direct` mode (vim, less…), Ctrl+C goes to the program: copy and paste with Ctrl+Shift+C / Ctrl+Shift+V,
as in gnome-terminal. Commands that start with a space are not saved to the history.

Every shortcut can be changed in the `[keybindings]` section (see [`[keybindings]`](#keybindings)).

## Configuration reference

### `[general]`
| Option | Default | Meaning |
|---|---|---|
| `shell` | `""` | Shell to run; empty means `$SHELL` |
| `confirm_close` | `true` | Ask before closing a tab where a program is running |
| `start_mode` | `"maximized"` | `"maximized"`, `"fullscreen"` or `"normal"` |
| `copy_on_select` | `true` | Copy text to the clipboard as soon as it is selected with the mouse |

### `[appearance]`
| Option | Default | Meaning |
|---|---|---|
| `theme` | `"kitty"` | `"kitty"`, `"gnome-terminal"` or the path to a kitty theme file (see [Themes](#themes)) |
| `font` | `""` | Terminal font, e.g. `"JetBrains Mono 12"`; empty = from the theme |
| `padding` | `-1` | Inner margin in pixels; `-1` = from the theme |
| `input_font` | `""` | Font of the input box; empty = terminal font |
| `scrollback_lines` | `10000` | Lines kept in history when `unlimited_scrollback` is off |
| `unlimited_scrollback` | `true` | Keep the whole output |
| `search_match_color` | `"rgba(255, 217, 0, 0.35)"` | Highlight of every search result (any CSS color) |
| `search_current_color` | `"rgba(255, 115, 0, 0.70)"` | Highlight of the current result |

### `[input]`
| Option | Default | Meaning |
|---|---|---|
| `autocomplete` | `"popup"` | `"popup"` (menu) or `"inline"` (grey suggestion) |
| `syntax_highlight` | `true` | Colours as you type; a command that is not found turns red |
| `position` | `"fixed"` | `"fixed"` or `"floating"` (see [Input bar](#input-bar-fixed-or-floating)) |
| `min_lines` | `1` | Height of the fixed box, in lines, when the command is short |
| `max_lines` | `10` | Visible lines in the fixed box before it scrolls |
| `history_size` | `5000` | Commands kept in the history |
| `program_completion` | `true` | In ssh, python…: Tab and ↑ are handed to the program. `false`: Tab indents and ↑ stays in the box |
| `line_mode_programs` | shells, python, ssh, psql… | Raw-mode programs that keep the input box (`repl` mode); any other raw program gets `direct` mode |
| `password_programs` | sudo, su, ssh, doas… | Programs that read a password one character at a time |

### `[keybindings]`
Every shortcut can be changed, in GTK accelerator format: `<Control>`, `<Shift>`, `<Alt>`, `<Super>` followed by
a key name (`t`, `F11`, `Page_Down`, `plus`…). An empty string disables the shortcut.

Actions: `copy`, `interrupt`, `eof`, `suspend`, `clear`, `search`, `new_tab`, `close_tab`, `next_tab`, `prev_tab`,
`zoom_in`, `zoom_out`, `zoom_reset`, `direct_copy`, `direct_paste`, `fullscreen`.

### Examples

A classic terminal feel: type after the prompt, with fish-style suggestions.
```toml
[input]
position = "floating"
autocomplete = "inline"
```

Your own theme and font, and no confirmation when closing tabs.
```toml
[general]
confirm_close = false
start_mode = "normal"

[appearance]
theme = "~/.config/kitty/themes/Cobalt2.conf"
font = "JetBrains Mono 13"
input_font = "JetBrains Mono 12"
padding = 8
```

Keep the input box for more tools, and remap tabs to Alt.
```toml
[input]
line_mode_programs = ["bash", "zsh", "python3", "ipython", "ssh", "psql", "node", "redis-cli"]

[keybindings]
new_tab = "<Alt>t"
close_tab = "<Alt>w"
next_tab = "<Alt>Right"
prev_tab = "<Alt>Left"
```

## Known limitation
In floating mode, when a long line wraps in the middle of a word, Pango draws a "-" at the end of the line. It is
only on screen (never copied or sent) and cannot be turned off in GTK 3.

## License
Copyright © 2026 ordigit.

Tortue is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License
as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later
version. See [LICENSE](LICENSE).
