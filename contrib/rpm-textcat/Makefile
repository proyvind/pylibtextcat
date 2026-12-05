PYTHON ?= python3
RPMCONFIGDIR ?= $(shell rpm --eval '%{_rpmconfigdir}')
PROFILEDIR = build/textcat-profiles

.PHONY: all check install
all: $(PROFILEDIR)/fpdb.conf

$(PROFILEDIR)/fpdb.conf: train.py $(wildcard corpus/*.txt) corpus
	$(PYTHON) train.py corpus $(PROFILEDIR)

check: all
	$(PYTHON) -m unittest discover -s tests -v

install: all
	install -Dm755 rpm_textcat.py "$(DESTDIR)$(RPMCONFIGDIR)/rpm-textcat"
	install -Dm644 rpm_textcat_resources.py "$(DESTDIR)$(RPMCONFIGDIR)/rpm_textcat_resources.py"
	install -Dm644 textcat_resources.attr "$(DESTDIR)$(RPMCONFIGDIR)/fileattrs/textcat_resources.attr"
	install -Dm644 textcat_perl.attr "$(DESTDIR)$(RPMCONFIGDIR)/fileattrs/textcat_perl.attr"
	install -d "$(DESTDIR)$(RPMCONFIGDIR)/textcat-profiles"
	install -m644 $(PROFILEDIR)/*.lm $(PROFILEDIR)/fpdb.conf "$(DESTDIR)$(RPMCONFIGDIR)/textcat-profiles/"

.PHONY: check-rpm
check-rpm:
	$(PYTHON) tests/check_rpm.py

.PHONY: check-consumers check-corpus
check-consumers: all
	$(PYTHON) tests/check_consumers.py

check-corpus: all
	$(PYTHON) tests/check_corpus.py "$(CORPUS)"
	$(PYTHON) tests/check_corpus_rpm.py "$(CORPUS)"
