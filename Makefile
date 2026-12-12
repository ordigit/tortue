# Installation système de Tortue, partagée par les paquets .deb, Arch (PKGBUILD) et Fedora (.spec).
#   make install DESTDIR=/tmp/racine PREFIX=/usr
# Pour une installation dans le dossier personnel sans paquet, utiliser ./install.sh.
PREFIX  ?= /usr/local
DESTDIR ?=
LIBDIR   = $(DESTDIR)$(PREFIX)/lib/tortue
SHARE    = $(DESTDIR)$(PREFIX)/share

.PHONY: install uninstall
install:
	install -d $(LIBDIR)/bin $(LIBDIR)/tortue $(DESTDIR)$(PREFIX)/bin
	install -m 755 bin/tortue $(LIBDIR)/bin/tortue
	install -m 644 tortue/*.py tortue/*.bash $(LIBDIR)/tortue/
	ln -sfn ../lib/tortue/bin/tortue $(DESTDIR)$(PREFIX)/bin/tortue
	install -Dm 644 data/tortue.desktop $(SHARE)/applications/tortue.desktop
	install -Dm 644 data/tortue.svg $(LIBDIR)/data/tortue.svg
	install -Dm 644 data/tortue.svg $(SHARE)/icons/hicolor/scalable/apps/tortue.svg

uninstall:
	rm -rf $(LIBDIR)
	rm -f $(DESTDIR)$(PREFIX)/bin/tortue $(SHARE)/applications/tortue.desktop \
	      $(SHARE)/icons/hicolor/scalable/apps/tortue.svg
