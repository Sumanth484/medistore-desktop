"""Minimal ESC/POS byte encoder for 80 mm thermal receipt printers.

Only a small, widely supported command set is used: initialise, select code
page, alignment, bold, double-height, line feed, feed lines and an optional
cut. Unsupported Unicode characters are converted to printable ASCII or "?"
so the printer never receives bytes that it would silently corrupt.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.domain.errors import InvalidInputError

Align = Literal["left", "center", "right"]

CODE_PAGE_COMMANDS: dict[str, bytes] = {
    "cp437": b"\x1b\x74\x00",
    "cp850": b"\x1b\x74\x02",
    "cp858": b"\x1b\x74\x13",
    "cp1252": b"\x1b\x74\x10",
}
CODE_PAGE_ENCODINGS: dict[str, str] = {
    "cp437": "cp437",
    "cp850": "cp850",
    "cp858": "cp858",
    "cp1252": "cp1252",
}
CUT_COMMANDS: dict[str, bytes] = {
    "partial": b"\x1d\x56\x42\x00",
    "full": b"\x1d\x56\x00",
}
_ALIGN_COMMANDS: dict[str, bytes] = {
    "left": b"\x1b\x61\x00",
    "center": b"\x1b\x61\x01",
    "right": b"\x1b\x61\x02",
}

_CHAR_REPLACEMENTS: dict[str, str] = {
    "\u20b9": "INR",
    "\u2013": "-",
    "\u2014": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2022": "*",
    "\u00d7": "x",
    "\u00b7": "-",
    "\u2026": "...",
    "\u00a0": " ",
}


@dataclass(frozen=True)
class PrintLine:
    """One receipt line before ESC/POS formatting."""

    text: str = ""
    align: Align = "left"
    bold: bool = False
    double_height: bool = False


def sanitize_text(text: str, code_page: str = "cp437") -> str:
    """Return text that the selected printer code page can encode.

    The rupee sign becomes ``INR``. Accented letters lose their accent when the
    base letter exists in the code page. Any other unsupported character
    becomes ``?`` so it is visible and never silently dropped.
    """
    encoding = CODE_PAGE_ENCODINGS.get(code_page, code_page)
    result: list[str] = []
    for raw in text:
        if raw in ("\n", "\r"):
            result.append("\n")
            continue
        char = _CHAR_REPLACEMENTS.get(raw, raw)
        try:
            char.encode(encoding)
            result.append(char)
            continue
        except UnicodeEncodeError:
            pass
        decomposed = unicodedata.normalize("NFKD", char)
        stripped = "".join(part for part in decomposed if not unicodedata.combining(part))
        for candidate in stripped:
            try:
                candidate.encode(encoding)
            except UnicodeEncodeError:
                continue
            result.append(candidate)
            break
        else:
            result.append("?")
    return "".join(result)


class EscPosEncoder:
    """Turn PrintLine rows into printer-ready ESC/POS bytes."""

    def __init__(
        self,
        *,
        code_page: str = "cp437",
        cutter_enabled: bool = False,
        cut_mode: str = "partial",
        feed_lines: int = 3,
    ) -> None:
        if code_page not in CODE_PAGE_COMMANDS:
            raise InvalidInputError(
                f"Unsupported printer code page '{code_page}'. "
                f"Use one of: {', '.join(sorted(CODE_PAGE_COMMANDS))}."
            )
        if cut_mode not in CUT_COMMANDS:
            raise InvalidInputError(f"Unsupported cutter mode '{cut_mode}'.")
        self.code_page = code_page
        self.encoding = CODE_PAGE_ENCODINGS[code_page]
        self.cutter_enabled = cutter_enabled
        self.cut_mode = cut_mode
        self.feed_lines = feed_lines

    def encode(self, lines: Sequence[PrintLine]) -> bytes:
        chunks: list[bytes] = [b"\x1b\x40", CODE_PAGE_COMMANDS[self.code_page]]
        for line in lines:
            chunks.append(self._line_bytes(line))
        if self.feed_lines > 0:
            chunks.append(b"\x1b\x64" + bytes([min(self.feed_lines, 255)]))
        if self.cutter_enabled:
            chunks.append(CUT_COMMANDS[self.cut_mode])
        return b"".join(chunks)

    def _line_bytes(self, line: PrintLine) -> bytes:
        chunks: list[bytes] = [_ALIGN_COMMANDS.get(line.align, _ALIGN_COMMANDS["left"])]
        if line.bold:
            chunks.append(b"\x1b\x45\x01")
        if line.double_height:
            chunks.append(b"\x1d\x21\x01")
        text = sanitize_text(line.text, self.code_page)
        if text:
            chunks.append(text.encode(self.encoding))
        chunks.append(b"\n")
        if line.double_height:
            chunks.append(b"\x1d\x21\x00")
        if line.bold:
            chunks.append(b"\x1b\x45\x00")
        return b"".join(chunks)
