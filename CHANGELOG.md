# Changelog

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
