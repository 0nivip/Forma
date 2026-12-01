"""A small Markdown reader and writer: the parts of CommonMark people really use, plus tables.

Raw HTML in Markdown is shown as text, never passed through. Line based and linear: no
nested regular expressions that a crafted text could slow down.
"""

import html
import re
from html.parser import HTMLParser

_HEADING = re.compile(r"(#{1,6})[ \t]+(.*)")
_BULLET = re.compile(r"([ \t]*)[-*+][ \t]+(.*)")
_NUMBER = re.compile(r"([ \t]*)\d{1,9}[.)][ \t]+(.*)")
_RULE = re.compile(
    r"[ \t]{0,3}(?:-[ \t]*){3,}|[ \t]{0,3}(?:\*[ \t]*){3,}|[ \t]{0,3}(?:_[ \t]*){3,}"
)
_INLINE = re.compile(
    r"`([^`\n]+)`"
    r"|!\[([^\[\]\n]{0,1000})\]\([^()\s]{0,2000}\)"
    r"|\[([^\[\]\n]{1,1000})\]\(([^()\s]{1,2000})\)"
    r"|\*\*(?=\S)([^*\n]{1,5000})\*\*"
    r"|__(?=\S)([^_\n]{1,5000})__"
    r"|\*(?=\S)([^*\n]{1,5000})\*"
    r"|(?<!\w)_(?=\S)([^_\n]{1,5000})_(?!\w)"
)


def _inline(text: str) -> str:
    out, position = [], 0
    for match in _INLINE.finditer(text):
        out.append(html.escape(text[position : match.start()], quote=False))
        code, image, label, href, *emphasis = match.groups()
        if code is not None:
            out.append(f"<code>{html.escape(code, quote=False)}</code>")
        elif image is not None:
            out.append(html.escape(image, quote=False))
        elif label is not None:
            out.append(f'<a href="{html.escape(href)}">{html.escape(label, quote=False)}</a>')
        else:
            tag = "strong" if emphasis[0] or emphasis[1] else "em"
            inner = html.escape(next(part for part in emphasis if part), quote=False)
            out.append(f"<{tag}>{inner}</{tag}>")
        position = match.end()
    out.append(html.escape(text[position:], quote=False))
    return "".join(out)


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().removeprefix("|").removesuffix("|").split("|")]


def markdown_to_html(text: str) -> str:
    lines = text.split("\n")
    out: list[str] = []
    paragraph: list[str] = []
    i = 0

    def flush() -> None:
        if paragraph:
            out.append(f"<p>{_inline(' '.join(paragraph))}</p>")
            paragraph.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            flush()
            fence, code = stripped[:3], []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence):
                code.append(html.escape(lines[i], quote=False))
                i += 1
            out.append("<pre><code>" + "\n".join(code) + "</code></pre>")
        elif not stripped:
            flush()
        elif match := _HEADING.fullmatch(stripped):
            flush()
            level = len(match[1])
            out.append(f"<h{level}>{_inline(match[2].rstrip('#').strip())}</h{level}>")
        elif len(stripped) < 200 and _RULE.fullmatch(line.rstrip()):
            flush()
            out.append("<hr>")
        elif stripped.startswith(">"):
            flush()
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(_inline(lines[i].strip()[1:].strip()))
                i += 1
            out.append(f"<blockquote><p>{'<br>'.join(quote)}</p></blockquote>")
            continue
        elif (
            "|" in line
            and i + 1 < len(lines)
            and "|" in lines[i + 1]
            and "-" in lines[i + 1]
            and not lines[i + 1].strip(" \t:|-")
        ):
            flush()
            rows = [("th", _cells(line))]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(("td", _cells(lines[i])))
                i += 1
            out.append("<table>")
            for tag, cells in rows:
                row = "".join(f"<{tag}>{_inline(cell)}</{tag}>" for cell in cells)
                out.append(f"<tr>{row}</tr>")
            out.append("</table>")
            continue
        elif _BULLET.fullmatch(line) or _NUMBER.fullmatch(line):
            flush()
            i = _list(lines, i, out)
            continue
        else:
            paragraph.append(stripped)
        i += 1
    flush()
    return "\n".join(out)


def _list(lines: list[str], i: int, out: list[str]) -> int:
    """Consecutive list items; deeper indentation opens a nested list."""
    stack: list[tuple[int, str]] = []  # (indentation, tag) of every open list
    while i < len(lines):
        bullet, number = _BULLET.fullmatch(lines[i]), _NUMBER.fullmatch(lines[i])
        match = bullet or number
        if match is None:
            if not lines[i].strip() or not lines[i].startswith((" ", "\t")):
                break
            out.append("<br>" + _inline(lines[i].strip()))  # continued item
            i += 1
            continue
        tag, indent = ("ul" if bullet else "ol"), len(match[1].expandtabs(4))
        while stack and indent < stack[-1][0] and len(stack) > 1:
            out.append(f"</li></{stack.pop()[1]}>")
        if not stack or (indent > stack[-1][0] + 1 and len(stack) < 20):
            stack.append((indent, tag))
            out.append(f"<{tag}>")
        elif stack[-1][1] != tag:
            out.append(f"</li></{stack.pop()[1]}><{tag}>")
            stack.append((indent, tag))
        else:
            out.append("</li>")
        out.append(f"<li>{_inline(match[2])}")
        i += 1
    while stack:
        out.append(f"</li></{stack.pop()[1]}>")
    return i


def html_to_markdown(fragment: str) -> str:
    """Markdown for already sanitized HTML (see documents.sanitize_html)."""
    writer = _MarkdownWriter()
    writer.feed(fragment)
    writer.close()
    return writer.result()


_SPECIAL = re.compile(r"([\\`*_\[\]<>|])")
_MARKS = {"strong": "**", "b": "**", "em": "*", "i": "*"}


class _MarkdownWriter(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._blocks: list[str] = []
        self._text: list[str] = []
        self._prefix = ""
        self._lists: list[list] = []  # [tag, number]
        self._quote = 0
        self._pre = 0
        self._links: list[str | None] = []
        self._rows: list[list[str]] = []
        self._cell: list[str] | None = None
        self._tables = 0

    def _flush(self) -> None:
        raw = "".join(self._text)
        self._text = []
        text = raw.strip("\n") if self._pre else re.sub(r"[ \t\n]+", " ", raw).strip()
        text = text.replace("\x00", "  \n")
        if self._pre and text:
            text = f"```\n{text}\n```"
        prefix, self._prefix = self._prefix, ""
        if not text.strip():
            return
        if self._quote:
            text = "\n".join("> " + line for line in text.split("\n"))
        tight = bool(self._lists) and bool(self._blocks) and prefix.endswith(" ")
        self._blocks.append(("\n" if tight else "\n\n") + prefix + text)

    def handle_starttag(self, tag, attrs):
        if self._cell is not None:
            if tag == "br":
                self._cell.append(" ")
            return
        if tag in ("p", "blockquote", "table", "ul", "ol", "li", "pre", "hr") or tag[:1] == "h":
            self._flush()
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._prefix = "#" * int(tag[1]) + " "
        elif tag in ("ul", "ol"):
            self._lists.append([tag, 0])
        elif tag == "li" and self._lists:
            current = self._lists[-1]
            current[1] += 1
            mark = f"{current[1]}. " if current[0] == "ol" else "- "
            self._prefix = "    " * (min(len(self._lists), 20) - 1) + mark
        elif tag == "blockquote":
            self._quote += 1
        elif tag == "pre":
            self._pre += 1
        elif tag == "hr":
            self._blocks.append("\n\n---")
        elif tag == "br":
            self._text.append("\n" if self._pre else "\x00")
        elif tag == "table":
            self._tables += 1
        elif tag == "tr" and self._tables:
            self._rows.append([])
        elif tag in ("td", "th") and self._rows:
            self._cell = []
        elif tag == "a":
            href = dict(attrs).get("href")
            usable = href if href and not re.search(r"[\s()<>]", href) else None
            self._links.append(usable)
            self._text.append("[" if usable else "")
        elif tag in _MARKS and not self._pre:
            self._text.append(_MARKS[tag])

    def handle_endtag(self, tag):
        if self._cell is not None:
            if tag in ("td", "th"):
                cell = re.sub(r"\s+", " ", "".join(self._cell)).strip()
                self._rows[-1].append(cell)
                self._cell = None
            return
        if tag in ("p", "li", "blockquote", "pre") or tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._flush()
        if tag in ("ul", "ol") and self._lists:
            self._flush()
            self._lists.pop()
        elif tag == "blockquote":
            self._quote = max(0, self._quote - 1)
        elif tag == "pre":
            self._pre = max(0, self._pre - 1)
        elif tag == "table" and self._tables:
            self._tables -= 1
            if not self._tables:
                self._write_table()
        elif tag == "a" and self._links:
            href = self._links.pop()
            self._text.append(f"]({href})" if href else "")
        elif tag in _MARKS and not self._pre:
            self._text.append(_MARKS[tag])

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(_SPECIAL.sub(r"\\\1", data))
        elif self._pre:
            self._text.append(data)
        else:
            self._text.append(_SPECIAL.sub(r"\\\1", data))

    def _write_table(self) -> None:
        rows, self._rows = [row for row in self._rows if row], []
        if not rows:
            return
        width = max(map(len, rows))
        lines = ["| " + " | ".join(row + [""] * (width - len(row))) + " |" for row in rows]
        lines.insert(1, "|" + " --- |" * width)
        self._blocks.append("\n\n" + "\n".join(lines))

    def result(self) -> str:
        self._flush()
        return "".join(self._blocks).strip("\n") + "\n"
