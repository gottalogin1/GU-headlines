"""The stylesheets as they are sent: without comments and spare spaces.

style.css and pages.css stay easy to read and edit; browsers get the same
rules in fewer bytes (about a fifth fewer).
"""

from __future__ import annotations

import re

# A comment, or text in quotes (kept exactly as written, such as content: " ·").
_COMMENT_OR_TEXT = re.compile(r"/\*.*?\*/|(\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')", re.S)
# Spaces before or after { } ; , > are never needed. A space before ":" can
# matter (".a :hover" is not ".a:hover"); a space after it never does.
_AROUND = re.compile(r"\s*([{};,>])\s*")
_AFTER_COLON = re.compile(r":\s+")


def _squeeze(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    text = _AROUND.sub(r"\1", text)
    return _AFTER_COLON.sub(":", text).replace(";}", "}")


def minify(css: str) -> str:
    """The same rules as `css`, without its comments and spare spaces."""
    parts: list[str] = []
    chunk: list[str] = []
    pos = 0
    for match in _COMMENT_OR_TEXT.finditer(css):
        chunk.append(css[pos : match.start()])
        if match.group(1):  # text in quotes: kept as it is
            parts.append(_squeeze("".join(chunk)))
            parts.append(match.group(1))
            chunk = []
        else:  # a comment: gone, leaving a space where it was
            chunk.append(" ")
        pos = match.end()
    chunk.append(css[pos:])
    parts.append(_squeeze("".join(chunk)))
    return "".join(parts).strip()
