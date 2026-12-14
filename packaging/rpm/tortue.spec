Name:           tortue
Version:        0.1.3
Release:        1%{?dist}
Summary:        GTK terminal with an IDE-style input box
License:        GPL-3.0-or-later
URL:            https://github.com/ordigit/tortue
Source0:        %{url}/archive/refs/tags/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  make
BuildRequires:  desktop-file-utils
Requires:       python3 >= 3.10
Requires:       (python3 >= 3.11 or python3-tomli)
Requires:       python3-gobject
Requires:       gtk3
Requires:       vte291
Requires:       gtksourceview4
Requires:       bash
Recommends:     bash-completion

%description
Tortue is a GTK 3 terminal built on VTE (the gnome-terminal engine) with an
IDE-style input box: mouse selection, copy and paste, multi-line editing,
history and bash completion. The box steps aside on its own for full-screen
programs (vim, less, htop) and password prompts.

%prep
%autosetup

%build
# Python pur : rien à compiler

%install
make install DESTDIR=%{buildroot} PREFIX=%{_prefix}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/%{name}.desktop

%files
%license LICENSE
%doc README.md
%{_bindir}/%{name}
%{_prefix}/lib/%{name}/
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg

%changelog
* Mon Dec 14 2026 ordigit <ordigit@proton.me> - 0.1.3-1
- Syntax highlighting in the input box as you type, like fish or ble.sh: commands in green (red when not found),
  options, strings, variables, operators and comments in the theme's colours. Aliases and functions from `.bashrc`
  are recognised. Turn it off with `syntax_highlight = false` in `[input]`.
- Fix: Tab completion now works inside quotes (`cd "~/Doc`, `cat 'My Files/no`) and after escaped spaces
  (`cd My\ Fi`), and keeps the quote style you typed

* Sun Dec 13 2026 ordigit <ordigit@proton.me> - 0.1.2-1
- Fix: after Ctrl+Z then fg, full-screen programs (Claude Code…) redraw at the right size instead of overlapping the bottom lines
- Shift+PgUp / Shift+PgDn (and PgUp / PgDn outside full-screen programs) scroll the output one page

* Sat Dec 12 2026 ordigit <ordigit@proton.me> - 0.1.1-1
- First public release.

- GTK 3 / VTE terminal with an IDE-style input box: mouse selection, copy and paste, multi-line editing, history and bash completion
- The box steps aside for full-screen programs (vim, less, htop) and password prompts
- Window size is remembered, including on Wayland
- Packages: .deb with signed APT repository (Debian, Ubuntu, Mint), COPR (Fedora)

* Sat Dec 12 2026 ordigit <ordigit@proton.me> - 0.1.0-1
- First package
