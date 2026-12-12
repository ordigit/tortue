# COPR (méthode « make srpm ») : construit le .src.rpm à partir du code cloné par COPR,
# sans dépendre de l'archive du tag sur GitHub. COPR l'appelle ainsi :
#   make -f <dépôt>/.copr/Makefile srpm outdir=<dossier> spec=<spec>
TOP  := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))..)
SPEC := $(TOP)/packaging/rpm/tortue.spec
VERSION := $(shell sed -n 's/^Version:[[:space:]]*//p' $(SPEC))
outdir ?= $(TOP)/dist
SRCDIR := $(outdir)/sources

srpm:
	command -v rpmbuild >/dev/null || dnf -y install rpm-build tar gzip
	mkdir -p $(SRCDIR)
	tar -C $(TOP) --exclude=./.git --exclude=./dist --exclude='__pycache__' \
	    --transform "s,^\.,tortue-$(VERSION)," -czf $(SRCDIR)/tortue-$(VERSION).tar.gz .
	rpmbuild -bs --define "_sourcedir $(SRCDIR)" --define "_srcrpmdir $(outdir)" $(SPEC)

.PHONY: srpm
