"""Line diff. Faithful port of TextDiffService.java (LCS table, same tie-breaking).

Deliberately not ``difflib``: it produces different alignments, which would change
linesAdded / linesRemoved and the stored diff text. Like the Java version this is O(n*m)
in lines.
"""

import re
from dataclasses import dataclass

# Java's \R: \r\n | [\n \x0B \f \r \u0085 \u2028 \u2029]
_LINE_BREAK = re.compile(r"\r\n|[\n\x0b\x0c\r\u0085\u2028\u2029]")


@dataclass(frozen=True)
class DiffResult:
    text: str
    lines_added: int
    lines_removed: int


def split_lines(text: str | None) -> list[str]:
    if not text:
        return []
    return _LINE_BREAK.split(text)  # keeps trailing empties, like split("\\R", -1)


def diff(old_text: str | None, new_text: str | None) -> DiffResult:
    old, new = split_lines(old_text), split_lines(new_text)
    n, m = len(old), len(new)

    lcs = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            if old[i] == new[j]:
                lcs[i][j] = 1 + lcs[i + 1][j + 1]
            else:
                lcs[i][j] = max(lcs[i + 1][j], lcs[i][j + 1])

    out: list[str] = []
    added = removed = 0
    i = j = 0
    while i < n and j < m:
        if old[i] == new[j]:
            out.append("  " + old[i])
            i += 1
            j += 1
        elif lcs[i + 1][j] >= lcs[i][j + 1]:
            out.append("- " + old[i])
            removed += 1
            i += 1
        else:
            out.append("+ " + new[j])
            added += 1
            j += 1
    while i < n:
        out.append("- " + old[i])
        removed += 1
        i += 1
    while j < m:
        out.append("+ " + new[j])
        added += 1
        j += 1

    # Java joins with System.lineSeparator(); the reference runs in a Linux container.
    return DiffResult("\n".join(out), added, removed)
