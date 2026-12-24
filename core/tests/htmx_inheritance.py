"""Find pop-up triggers that inherit htmx attributes from a parent (htmx 2 rules)."""

from html.parser import HTMLParser

VOID = {"input", "br", "img", "meta", "link", "hr", "source", "wbr", "area", "col", "embed"}


class _Scanner(HTMLParser):
    def __init__(self, attrs):
        super().__init__()
        self.watch = attrs
        self.stack = []
        self.faults = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "data-app-modal" in a:
            for name in self.watch:
                self._check(tag, a, name)
        if tag not in VOID:
            self.stack.append((tag, a))

    def handle_startendtag(self, tag, attrs):
        a = dict(attrs)
        if "data-app-modal" in a:
            for name in self.watch:
                self._check(tag, a, name)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def _check(self, tag, a, name):
        if name in a:
            return
        for _, anc in reversed(self.stack):
            disinherit = (anc.get("hx-disinherit") or "").split()
            if "*" in disinherit or name in disinherit:
                return
            if name in anc:
                label = a.get("aria-label", "")
                self.faults.append(f'<{tag} aria-label="{label}"> inherits {name}="{anc[name]}"')
                return


def modal_triggers_inheriting(html, attrs=("hx-select", "hx-select-oob")):
    """Return one message per data-app-modal element that inherits one of attrs."""
    scanner = _Scanner(attrs)
    scanner.feed(html)
    return scanner.faults
