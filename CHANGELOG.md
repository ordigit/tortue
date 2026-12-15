# Changelog

## Unreleased
- New `min_lines` setting in `[input]`: height of the fixed input box when the command is short (default 1).
  Set `min_lines = 2` for a taller box.

## 0.1.3 (2026-12-14)
- Syntax highlighting in the input box as you type, like fish or ble.sh: commands in green (red when not found),
  options, strings, variables, operators and comments in the theme's colours. Aliases and functions from `.bashrc`
  are recognised. Turn it off with `syntax_highlight = false` in `[input]`.
- Fix: Tab completion now works inside quotes (`cd "~/Doc`, `cat 'My Files/no`) and after escaped spaces
  (`cd My\ Fi`), and keeps the quote style you typed

## 0.1.2 (2026-12-13)
- Fix: after Ctrl+Z then fg, full-screen programs (Claude Code…) redraw at the right size instead of overlapping the bottom lines
- Shift+PgUp / Shift+PgDn (and PgUp / PgDn outside full-screen programs) scroll the output one page

## 0.1.1 (2026-12-12)
- First public release.

- GTK 3 / VTE terminal with an IDE-style input box: mouse selection, copy and paste, multi-line editing, history and bash completion
- The box steps aside for full-screen programs (vim, less, htop) and password prompts
- Window size is remembered, including on Wayland
- Packages: .deb with signed APT repository (Debian, Ubuntu, Mint), COPR (Fedora)

## 0.1.0 (2026-12-12)
- First packaged version
