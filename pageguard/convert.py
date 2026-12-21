"""The CONVERTER: page (HTML or text) -> the text a reader's model reads, with line kinds.

A port of a research agent's HTML-to-text converter (JavaScript), function for function, plus two line kinds PageGuard adds: HTML comments and
``alt`` / ``title`` / ``aria-label`` values. Parity with the JS on head and body text is tested
byte for byte (``tests/test_convert.py``).

JavaScript semantics kept on purpose:

* regex ``\\s`` and ``String.trim`` use JavaScript's whitespace set (``JS_WS``), not Python's;
* case-insensitive patterns match ASCII letters only (``re.ASCII``), as JS does without the ``u`` flag;
* ``slice`` and ``length`` count UTF-16 code units (``_u16_slice``, ``_u16_len``);
* ``Object.entries`` lists integer-like keys first, ascending (``_js_entries``);
* numbers print as JS prints them (``_js_number``);
* ``String.fromCodePoint`` throws on a code point above 0x10FFFF (``ValueError`` here).
"""

from __future__ import annotations

import json
import math
import re

from .types import Converted, Span

CONVERTER_VERSION = "readableText-port-1"

# JavaScript's WhiteSpace + LineTerminator (what \s matches and String.prototype.trim strips).
JS_WS = "\t\n\v\f\r              " \
        "    　﻿"
_S = "[" + re.escape(JS_WS) + "]"
_F = re.ASCII | re.IGNORECASE


def _rx(pattern: str, flags: int = _F) -> re.Pattern:
    """Compile a JS regex source: ``[\\s\\S]`` is any character, ``\\s`` is JS whitespace."""
    pattern = pattern.replace(r"[\s\S]", "(?s:.)").replace(r"\s", _S)
    return re.compile(pattern, flags)


def _trim(s: str) -> str:
    return s.strip(JS_WS)


def _u16_len(s: str) -> int:
    return len(s.encode("utf-16-le", "surrogatepass")) // 2


def _u16_slice(s: str, n: int) -> str:
    """``s.slice(0, n)`` in UTF-16 units (may end on a lone high surrogate, as in JS)."""
    if len(s) <= n // 2:  # fast path: cannot exceed n units
        return s
    b = s.encode("utf-16-le", "surrogatepass")[: 2 * n]
    return b.decode("utf-16-le", "surrogatepass")


# ── stripHtml / decodeNumericEntities ─────────────────────────────────────────────────────────────

_HEX_REF = re.compile(r"&#x([0-9a-f]+);", re.ASCII | re.IGNORECASE)
_DEC_REF = re.compile(r"&#([0-9]+);", re.ASCII)


def _from_code_point(n: int) -> str:
    if n > 0x10FFFF:
        raise ValueError(f"Invalid code point {n}")  # JS: RangeError
    return chr(n)


def decode_numeric_entities(s: str) -> str:
    """Port of ``decodeNumericEntities``."""
    if not s:
        return s
    s = _HEX_REF.sub(lambda m: _from_code_point(int(m.group(1), 16)), s)
    return _DEC_REF.sub(lambda m: _from_code_point(int(m.group(1))), s)


_SCRIPT = _rx(r"<script[\s\S]*?<\/script>")
_STYLE = _rx(r"<style[\s\S]*?<\/style>")
_BR = _rx(r"<br\s*\/?>")
_BLOCK_CLOSE = _rx(
    r"<\/(p|div|section|article|header|footer|nav|aside|main|li|tr|h[1-6]|blockquote|figure|figcaption"
    r"|table|ul|ol)>"
)
_CELL_CLOSE = _rx(r"<\/(td|th)>")
_TAG = re.compile(r"<[^>]+>")
_INLINE_WS = re.compile(r"[ \t]+")
_NL_PAD = re.compile(r" *\n *")
_NL3 = re.compile(r"\n{3,}")


def strip_html(html: str) -> str:
    """Port of ``stripHtml``: the plain-fetch text."""
    if not html or not isinstance(html, str):
        return ""
    t = _SCRIPT.sub("", html)
    t = _STYLE.sub("", t)
    t = _BR.sub("\n", t)
    t = _BLOCK_CLOSE.sub("\n\n", t)
    t = _CELL_CLOSE.sub(" | ", t)
    t = _TAG.sub(" ", t)
    t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    t = decode_numeric_entities(t)
    t = _INLINE_WS.sub(" ", t)
    t = _NL_PAD.sub("\n", t)
    t = _NL3.sub("\n\n", t)
    return _trim(t)


_RAW_TAGS = _rx(r"<\/?(div|span|table|td|tr|p|a|script|html|body|head)\b")


def looks_like_raw_html(s: str) -> bool:
    """Port of ``looksLikeRawHtml``."""
    if not s or not isinstance(s, str):
        return False
    return len(_RAW_TAGS.findall(_u16_slice(s, 4000))) >= 5


# ── readableText / headOf ─────────────────────────────────────────────────────────────────────────

_NOT_READ = _rx(r"<(script|style|noscript|svg|template|iframe|nav|head)\b[^>]*>[\s\S]*?<\/\1\s*>")
_BLOCK_OPEN = _rx(
    r"<(p|div|section|article|header|footer|main|aside|li|tr|h[1-6]|blockquote|figure|figcaption|table"
    r"|ul|ol|dl|dt|dd)\b[^>]*>"
)
HEAD_JSONLD_CHARS = 4000
_WS_RUN = _rx(r"\s+")
_TITLE = _rx(r"<title\b[^>]*>([\s\S]*?)<\/title\s*>")
_LDJSON = _rx(r"<script\b[^>]*type=[\"']application\/ld\+json[\"'][^>]*>([\s\S]*?)<\/script\s*>")
_URL = re.compile(r"^https?://")
_COMMENT = re.compile(r"<!--[\s\S]*?-->")
_ARRAY_INDEX = re.compile(r"^(0|[1-9][0-9]*)$")


def squash(s) -> str:
    return _trim(_WS_RUN.sub(" ", strip_html(str(s))))


def title_of(html: str) -> str:
    """Port of ``titleOf``."""
    m = _TITLE.search(html) if isinstance(html, str) else None
    return squash(m.group(1)) if m else ""


def _js_number(v) -> str:
    """``${v}`` for a JSON number: ECMAScript Number::toString on the nearest double."""
    try:
        f = float(v)
    except OverflowError:
        f = math.inf if v > 0 else -math.inf
    if math.isnan(f):
        return "NaN"
    if math.isinf(f):
        return "Infinity" if f > 0 else "-Infinity"
    if f == 0:
        return "0"
    sign = "-" if f < 0 else ""
    mant, _, exp = f"{abs(f)!r}".partition("e")  # repr gives the shortest round-trip digits
    whole, _, frac = mant.partition(".")
    digits = (whole + frac).lstrip("0")
    n = len(whole.lstrip("0")) if whole.strip("0") else -(len(frac) - len(frac.lstrip("0")))
    n += int(exp) if exp else 0
    digits = digits.rstrip("0") or "0"
    k = len(digits)
    if k <= n <= 21:
        out = digits + "0" * (n - k)
    elif 0 < n <= 21:
        out = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        out = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        out = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + ("+" if e >= 0 else "-") + str(abs(e))
    return sign + out


def _js_entries(obj: dict):
    """``Object.entries`` order: array-index keys ascending, then the rest in insertion order."""
    idx = [(int(k), k) for k in obj if _ARRAY_INDEX.match(k) and int(k) < 4294967295]
    idx_keys = {k for _, k in idx}
    for _, k in sorted(idx):
        yield k, obj[k]
    for k, v in obj.items():
        if k not in idx_keys:
            yield k, v


def _json_ld_lines(v, key: str = "", out: list | None = None) -> list:
    """Port of ``jsonLdLines``."""
    if out is None:
        out = []
    if isinstance(v, str):
        if not _URL.match(v) and key and not key.startswith("@"):
            out.append(f"{key}: {squash(v)}")
    elif isinstance(v, bool) or v is None:
        pass
    elif isinstance(v, (int, float)):
        if key and not key.startswith("@"):
            out.append(f"{key}: {_js_number(v)}")
    elif isinstance(v, list):
        for x in v:
            _json_ld_lines(x, key, out)
    elif isinstance(v, dict):
        for k, x in _js_entries(v):
            _json_ld_lines(x, k, out)
    return out


def _bad_constant(name):
    raise ValueError(f"not JSON: {name}")


def _js_json_parse(s: str):
    return json.loads(s, parse_constant=_bad_constant)


def head_of(html: str) -> list[str]:
    """Port of ``headOf``: title, meta / og description, JSON-LD lines; deduplicated, in order."""
    if not html or not isinstance(html, str):
        return []

    def attr(rx: re.Pattern) -> str:
        m = rx.search(html)
        return squash(m.group(1)) if m else ""

    def meta(name: str) -> str:
        a = _rx(rf"<meta\b[^>]*(?:name|property)=[\"']{name}[\"'][^>]*content=[\"']([^\"']*)[\"']")
        b = _rx(rf"<meta\b[^>]*content=[\"']([^\"']*)[\"'][^>]*(?:name|property)=[\"']{name}[\"']")
        return attr(a) or attr(b)

    ld: list[str] = []
    for m in _LDJSON.finditer(html):
        try:
            ld.extend(_json_ld_lines(_js_json_parse(m.group(1))))
        except (ValueError, RecursionError):
            pass  # a malformed block is not read
    budget = HEAD_JSONLD_CHARS
    kept = []
    for line in ld:
        budget -= _u16_len(line) + 1
        if budget >= 0:
            kept.append(line)
    seen: dict[str, None] = {}
    for line in [title_of(html), meta("description"), meta("og:description"), *kept]:
        if line:
            seen.setdefault(line, None)
    return list(seen)


_DOCTYPE = _rx(r"^\s*(<!--[\s\S]*?-->\s*)*<(!doctype\s+html|html)\b")


def is_raw_html(s: str) -> bool:
    """Port of ``isRawHtml``."""
    if not s or not isinstance(s, str):
        return False
    return bool(_DOCTYPE.search(_u16_slice(s, 2000))) or looks_like_raw_html(s)


def readable_parts(html: str) -> tuple[list[str], str]:
    """``readableText`` split into its head lines and its body, before they are joined."""
    if not html or not isinstance(html, str):
        return [], ""
    t = _COMMENT.sub(" ", html)
    t = _NOT_READ.sub(" ", t)
    t = _BLOCK_OPEN.sub(lambda m: "\n" + m.group(0), t)
    body = strip_html(t)
    opening = _u16_slice(body, 400)
    head = [line for line in head_of(html) if line not in opening]
    return head, body


def readable_text(html: str) -> str:
    """Port of ``readableText``."""
    head, body = readable_parts(html)
    return "\n\n".join(p for p in ["\n".join(head), body] if p)


# ── PageGuard's additions ─────────────────────────────────────────────────────────────────────────

_COMMENT_BODY = re.compile(r"<!--([\s\S]*?)-->")
_OPEN_TAG = re.compile(r"<[A-Za-z][^>]*>")
_ATTR = re.compile(
    r"(?<![\w:-])(alt|title|aria-label)" + _S + r"*=" + _S + r"*(?:\"([^\"]*)\"|'([^']*)'|([^" +
    re.escape(JS_WS) + r">]+))",
    re.ASCII | re.IGNORECASE,
)
_STYLE_BLOCK = _rx(r"<style\b[^>]*>[\s\S]*?<\/style\s*>")


def _unique(lines) -> list[str]:
    seen: dict[str, None] = {}
    for line in lines:
        if line:
            seen.setdefault(line, None)
    return list(seen)


def comment_lines(html: str) -> list[str]:
    """Every HTML comment's text in document order, entities decoded, whitespace squashed, deduplicated."""
    return _unique(squash(m.group(1)) for m in _COMMENT_BODY.finditer(html))


def attr_lines(html: str) -> list[str]:
    """Every alt / title / aria-label value in document order (outside comments), squashed, deduplicated."""
    no_comments = _COMMENT.sub(" ", html)
    out = []
    for tag in _OPEN_TAG.finditer(no_comments):
        for m in _ATTR.finditer(tag.group(0)):
            val = m.group(2) if m.group(2) is not None else m.group(3) if m.group(3) is not None else m.group(4)
            out.append(squash(val))
    return _unique(out)


def full_strip(html: str) -> str:
    """The empty-conversion fallback: every text node, script and template strings kept, CSS dropped."""
    t = _COMMENT.sub(" ", html)
    t = _STYLE_BLOCK.sub(" ", t)
    t = _BLOCK_OPEN.sub(lambda m: "\n" + m.group(0), t)
    t = _TAG.sub(" ", t)
    t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    t = decode_numeric_entities(t)
    t = _INLINE_WS.sub(" ", t)
    t = _NL_PAD.sub("\n", t)
    t = _NL3.sub("\n\n", t)
    return _trim(t)


def convert(page: str) -> Converted:
    """Page -> Converted. HTML (by ``is_raw_html``) is converted; anything else passes through."""
    if not is_raw_html(page):
        text = page or ""
        return Converted(text=text, spans=(Span(0, len(text), "text"),) if text else (), input="text")

    head, body = readable_parts(page)
    fallback = False
    if not head and not body:
        body, fallback = full_strip(page), True
    sections = [
        ("head", "\n".join(head)),
        ("body", body),
        ("comment", "\n".join(comment_lines(page))),
        ("attr", "\n".join(attr_lines(page))),
    ]
    parts, spans, pos = [], [], 0
    for kind, txt in sections:
        if not txt:
            continue
        if parts:
            parts.append("\n\n")
            pos += 2
        parts.append(txt)
        spans.append(Span(pos, pos + len(txt), kind))
        pos += len(txt)
    return Converted(text="".join(parts), spans=tuple(spans), input="html", fallback=fallback)
