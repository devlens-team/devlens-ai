"""GitHub'in verdigi unified diff'ten yeni dosyanin satirlarini cikarir."""
import re
from dataclasses import dataclass

_HUNK_HEADER = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class DiffLine:
    number: int  # yeni dosyadaki satir numarasi
    text: str
    added: bool  # False ise degismemis baglam satiri


def new_file_lines(patch: str) -> list[DiffLine]:
    """Diff'te gorunen ve yeni dosyada bulunan satirlar (eklenen + baglam)."""
    lines: list[DiffLine] = []
    old_left = new_left = number = 0

    # splitlines() kullanilmaz: kod icindeki form feed vb. karakterler satir numaralarini kaydirir.
    for raw in patch.split("\n"):
        if old_left <= 0 and new_left <= 0:
            header = _HUNK_HEADER.match(raw)
            if header:
                old_left = int(header.group(1) or 1)
                number = int(header.group(2))
                new_left = int(header.group(3) or 1)
            continue

        marker, text = raw[:1], raw[1:].removesuffix("\r")
        if marker == "\\":  # "\ No newline at end of file"
            continue
        if marker == "-":
            old_left -= 1
            continue
        if marker != "+":
            old_left -= 1
        lines.append(DiffLine(number=number, text=text, added=marker == "+"))
        number += 1
        new_left -= 1

    return lines
