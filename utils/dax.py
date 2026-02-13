"""DAX syntax highlighting for HTML rendering."""

import re
import html

DAX_KEYWORDS = {
    "VAR", "RETURN", "IF", "SWITCH", "TRUE", "FALSE", "NOT", "AND", "OR",
    "IN", "BLANK", "ISBLANK", "DEFINE", "EVALUATE", "ORDER", "BY",
    "ASC", "DESC", "MEASURE", "COLUMN", "TABLE",
}

# Pattern to match DAX keywords as whole words (case-insensitive)
_KW_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(kw) for kw in DAX_KEYWORDS) + r")\b",
    re.IGNORECASE,
)


def highlight_dax(code: str) -> str:
    """Apply DAX syntax highlighting, returning HTML with CSS class spans.

    Classes used:
        dax-kw  - keywords
        dax-fn  - function calls
        dax-str - string literals
        dax-cm  - comments
        dax-num - numbers
    """
    if not code:
        return ""

    # Escape HTML entities
    text = html.escape(code)

    # Tokenize to protect comments and strings from further highlighting
    tokens = []
    pos = 0

    while pos < len(text):
        # Line comment (// or --)
        if text[pos:pos + 2] in ("//", "--"):
            end = text.find("\n", pos)
            if end == -1:
                end = len(text)
            tokens.append(("comment", text[pos:end]))
            pos = end
            continue

        # Block comment /* ... */
        if text[pos:pos + 2] == "/*":
            end = text.find("*/", pos + 2)
            if end == -1:
                end = len(text)
            else:
                end += 2
            tokens.append(("comment", text[pos:end]))
            pos = end
            continue

        # String literal "..."
        if text[pos] == "&" and text[pos:pos + 6] == "&quot;":
            # HTML-escaped double quote
            end = text.find("&quot;", pos + 6)
            if end == -1:
                end = len(text)
            else:
                end += 6
            tokens.append(("string", text[pos:end]))
            pos = end
            continue

        if text[pos] == '"':
            end = pos + 1
            while end < len(text):
                if text[end] == '"':
                    end += 1
                    break
                end += 1
            tokens.append(("string", text[pos:end]))
            pos = end
            continue

        # Regular text character
        tokens.append(("text", text[pos]))
        pos += 1

    # Reconstruct with highlighting
    result = []
    for token_type, content in tokens:
        if token_type == "comment":
            result.append(f'<span class="dax-cm">{content}</span>')
        elif token_type == "string":
            result.append(f'<span class="dax-str">{content}</span>')
        else:
            result.append(content)

    text = "".join(result)

    # Now highlight numbers (outside of already-highlighted spans)
    text = _highlight_outside_spans(text, r"\b(\d+\.?\d*)\b", "dax-num")

    # Highlight keywords
    text = _highlight_outside_spans(text, _KW_PATTERN, "dax-kw")

    # Highlight function calls: WORD(
    text = _highlight_outside_spans(
        text,
        r"\b([A-Z][A-Z0-9_.]*)\s*\(",
        "dax-fn",
        group=1,
        suffix="(",
    )

    return text


def _highlight_outside_spans(text: str, pattern, css_class: str, group: int = 0, suffix: str = "") -> str:
    """Apply regex highlighting only to text outside existing <span> tags."""
    parts = re.split(r"(<span[^>]*>.*?</span>)", text, flags=re.DOTALL)
    result = []

    if isinstance(pattern, str):
        pattern = re.compile(pattern)

    for part in parts:
        if part.startswith("<span"):
            result.append(part)
        else:
            if group == 0:
                highlighted = pattern.sub(
                    lambda m: f'<span class="{css_class}">{m.group(0)}</span>',
                    part,
                )
            else:
                highlighted = pattern.sub(
                    lambda m: f'<span class="{css_class}">{m.group(group)}</span>{suffix}',
                    part,
                )
            result.append(highlighted)

    return "".join(result)
