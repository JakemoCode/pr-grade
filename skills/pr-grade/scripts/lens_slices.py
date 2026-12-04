#!/usr/bin/env python3
"""Cuts a lens file, or the skill's lens section, at its `### L<n>.` headings. It imports nothing from the plugin,
so a script outside it can import this file beside modules of its own that share the plugin's names."""
from __future__ import annotations

import re

LENS_HEADING = re.compile(r'(?m)^###[ \t]+(L\d+)\.')
HEADING = re.compile(r'(#{1,6})[ \t]')
FENCE = re.compile(r' {0,3}(`{3,}|~{3,})(.*)')


def fenced_lines(text: str) -> list[tuple[int, str, bool]]:
    """Each line with its offset, and whether a code fence holds it, its own opening and closing lines included."""
    found, fence, offset = [], '', 0
    for line in text.splitlines(keepends=True):
        mark = FENCE.match(line)
        held = bool(fence)
        if fence:
            # As CommonMark has it: only a run of the opener's character, as long or longer, with nothing after it.
            if mark and mark.group(1)[0] == fence[0] and len(mark.group(1)) >= len(fence) and not mark.group(2).strip():
                fence = ''
        elif mark and not (mark.group(1)[0] == '`' and '`' in mark.group(2)):
            # A backtick in the info string makes the line an inline code span, not a fence.
            fence, held = mark.group(1), True
        found.append((offset, line, held))
        offset += len(line)
    return found


def headings(text: str) -> list[tuple[int, int, str]]:
    """Each Markdown heading outside a code fence, as its offset, its level, and its line: a `# comment` in a
    fenced shell block is not a heading."""
    return [(offset, len(heading.group(1)), line) for offset, line, held in fenced_lines(text)
            if not held and (heading := HEADING.match(line))]


def every_lens_found(text: str, pieces: list[tuple[str | None, str]]) -> bool:
    """Whether the slicer found each lens heading LENS_HEADING reads in `text`. One it missed, such as a heading
    inside a fence, leaves that lens's text in a piece the slicer cannot name."""
    return sorted(lens for lens, _ in pieces if lens) == sorted(LENS_HEADING.findall(text))


def lens_pieces(text: str) -> list[tuple[str | None, str]]:
    """The text cut into its `### L<n>.` sections, each under its lens id, and the pieces between them under None.
    A lens section runs to the next heading of its own level or higher, so a `## Ranking` between two lenses
    belongs to none. Joined back, the pieces are the text."""
    pieces: list[tuple[str | None, str]] = []
    lens, start = None, 0
    for offset, level, line in headings(text):
        opens = LENS_HEADING.match(line)
        if opens or (lens is not None and level <= 3):
            pieces.append((lens, text[start:offset]))
            lens, start = (opens.group(1) if opens else None), offset
    pieces.append((lens, text[start:]))
    return [(lens, piece) for lens, piece in pieces if piece]
