"""Заметки: поддержка Markdown и HTML. Результат всегда проходит очистку: опасные теги и атрибуты удаляются."""
import html
import re
from html.parser import HTMLParser

ALLOWED = {"p", "br", "b", "strong", "i", "em", "u", "s", "del", "ul", "ol", "li", "a", "h1", "h2", "h3", "h4", "h5", "h6",
           "blockquote", "code", "pre", "hr", "table", "thead", "tbody", "tr", "th", "td", "span", "div", "img", "sub", "sup"}
VOID = {"br", "hr", "img"}
DROP_CONTENT = {"script", "style", "object", "embed", "template"}
SANDBOX = "allow-scripts allow-same-origin allow-popups allow-presentation allow-forms"   # iframe без права управлять внешней страницей
_DIM = re.compile(r"^\d{1,4}(?:%|px)?$")
ATTRS = {"a": {"href", "title"}, "img": {"src", "alt", "title", "width", "height"}}
_SAFE_URL = re.compile(r"^(?:https?:|mailto:|[^:]*$)", re.I)
_HTML_HINT = re.compile(r"<\s*/?\s*(p|br|b|i|u|em|strong|ul|ol|li|a|h[1-6]|blockquote|table|div|span|img|iframe)\b", re.I)


def _url_ok(u):
    u = u.strip()
    return bool(_SAFE_URL.match(re.sub(r"[\x00-\x20]", "", u))) and not u.lower().startswith(("javascript:", "data:", "vbscript:"))


class _Clean(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.stack, self.skip = [], [], 0

    def _iframe(self, attrs):
        a = {k: (v or "").strip() for k, v in attrs}
        src = a.get("src", "")
        if not re.match(r"^https?://", src, re.I) or not _url_ok(src):       # только http и https, без javascript: и data:
            self.skip += 1
            return
        w = a.get("width") if _DIM.match(a.get("width", "")) else "100%"
        h = a.get("height") if _DIM.match(a.get("height", "")) else "400"
        t = ' title="%s"' % html.escape(a["title"], quote=True) if a.get("title") else ""
        fs = " allowfullscreen" if "allowfullscreen" in a else ""
        self.out.append('<iframe src="%s" width="%s" height="%s"%s loading="lazy" sandbox="%s" referrerpolicy="no-referrer-when-downgrade"%s></iframe>' % (
            html.escape(src, quote=True), w, h, t, SANDBOX, fs))
        self.skip += 1                                                       # вложенное содержимое iframe не выводится
        self.iframe = getattr(self, "iframe", 0) + 1

    def handle_starttag(self, tag, attrs):
        if tag == "iframe" and not self.skip:
            self._iframe(attrs)
            return
        if tag in DROP_CONTENT:
            self.skip += 1
            return
        if self.skip or tag not in ALLOWED:
            return
        keep = ""
        for k, v in attrs:
            if k in ATTRS.get(tag, ()) and v is not None:
                if k in ("href", "src") and not _url_ok(v):
                    continue
                keep += ' %s="%s"' % (k, html.escape(v, quote=True))
        if tag == "a" and "href=" in keep:
            keep += ' target="_blank" rel="noopener"'
        self.out.append("<%s%s>" % (tag, keep))
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag == "iframe":
            self.skip = max(0, self.skip - 1)
            return
        if tag in DROP_CONTENT:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip or tag not in ALLOWED or tag in VOID or tag not in self.stack:
            return
        while self.stack:
            t = self.stack.pop()
            self.out.append("</%s>" % t)
            if t == tag:
                break

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data, quote=False))

    def result(self):
        while self.stack:
            self.out.append("</%s>" % self.stack.pop())
        return "".join(self.out)


def clean_html(src):
    p = _Clean()
    p.feed(src)
    p.close()
    return p.result()


def _inline(s):
    s = html.escape(s, quote=False)
    codes = []
    s = re.sub(r"`([^`]+)`", lambda m: (codes.append(m.group(1)) or "\x00%d\x00" % (len(codes) - 1)), s)
    s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+&quot;([^&]*)&quot;)?\)", lambda m: '<img src="%s" alt="%s">' % (m.group(2), m.group(1)), s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: '<a href="%s">%s</a>' % (m.group(2), m.group(1)), s)
    s = re.sub(r"(?<![\"'=>])\b(https?://[^\s<)]+)", lambda m: '<a href="%s">%s</a>' % (m.group(1), m.group(1)), s)
    s = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: "<strong>%s</strong>" % (m.group(1) or m.group(2)), s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])|(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", lambda m: "<em>%s</em>" % (m.group(1) or m.group(2)), s)
    s = re.sub(r"~~(.+?)~~", r"<del>\1</del>", s)
    return re.sub(r"\x00(\d+)\x00", lambda m: "<code>%s</code>" % codes[int(m.group(1))], s)


def markdown(text):
    """Небольшой Markdown: заголовки, списки, цитаты, код, ссылки, выделение, горизонтальная черта."""
    lines, out, i = text.replace("\r\n", "\n").split("\n"), [], 0
    para = []

    def flush():
        if para:
            out.append("<p>%s</p>" % "<br>".join(_inline(x) for x in para))
            para.clear()

    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("```"):
            flush()
            i += 1
            buf = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(buf), quote=False))
        elif not s:
            flush()
        elif re.match(r"^#{1,6}\s", s):
            flush()
            n = len(s) - len(s.lstrip("#"))
            out.append("<h%d>%s</h%d>" % (n, _inline(s[n:].strip()), n))
        elif re.match(r"^(?:-{3,}|\*{3,}|_{3,})$", s):
            flush()
            out.append("<hr>")
        elif re.match(r"^(?:[-*+]|\d+[.)])\s+", s):
            flush()
            ordered = bool(re.match(r"^\d", s))
            items = []
            while i < len(lines) and re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", lines[i]):
                items.append(_inline(re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", lines[i])))
                i += 1
            i -= 1
            tag = "ol" if ordered else "ul"
            out.append("<%s>%s</%s>" % (tag, "".join("<li>%s</li>" % x for x in items), tag))
        elif s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$", lines[i + 1].strip()):
            flush()
            cut = lambda x: [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", x.strip().strip("|"))]
            head, rows = cut(s), []
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(cut(lines[i]))
                i += 1
            i -= 1
            out.append("<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (
                "".join("<th>%s</th>" % _inline(c) for c in head),
                "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % _inline(c) for c in r) for r in rows)))
        elif s.startswith(">"):
            flush()
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            i -= 1
            out.append("<blockquote>%s</blockquote>" % "<br>".join(_inline(x) for x in buf))
        else:
            para.append(s)
        i += 1
    flush()
    return "".join(out)


def render(text):
    """Текст заметки -> безопасный HTML. HTML распознаётся по тегам, иначе применяется Markdown."""
    text = (text or "").strip()
    if not text:
        return ""
    if _HTML_HINT.search(text):
        body = text if re.search(r"<\s*(p|div|ul|ol|table|h[1-6]|blockquote)\b", text, re.I) else text.replace("\n", "<br>")
        return clean_html(body)
    return clean_html(markdown(text))


def render_md(text):
    """Markdown из конвертера документов -> безопасный HTML (без распознавания HTML в тексте)."""
    text = (text or "").strip()
    return clean_html(markdown(text)) if text else ""
