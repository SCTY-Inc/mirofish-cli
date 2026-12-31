"""Read source documents, and check that quotes really came from them."""

from __future__ import annotations

import re
from pathlib import Path

SUPPORTED = {".pdf", ".md", ".markdown", ".txt"}
MAX_CHARS = 200_000


def read(path: str) -> str:
    file = Path(path)
    if not file.is_file():
        raise FileNotFoundError(f"no such file: {path}")
    if file.suffix.lower() not in SUPPORTED:
        raise ValueError(f"{file.name}: only {', '.join(sorted(SUPPORTED))} are supported")
    if file.suffix.lower() == ".pdf":
        import pymupdf

        with pymupdf.open(file) as doc:
            text = "\n\n".join(page.get_text() for page in doc)
    else:
        data = file.read_bytes()
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            from charset_normalizer import from_bytes

            best = from_bytes(data).best()
            text = str(best) if best else data.decode("utf-8", errors="replace")
    if not text.strip():
        raise ValueError(f"{file.name}: no readable text (a scanned PDF needs OCR first)")
    return text


def read_all(paths: list[str]) -> dict[str, str]:
    """Name -> text. Refuses oversized input rather than silently cutting it."""
    docs: dict[str, str] = {}
    for path in paths:
        name = Path(path).name
        if name in docs:
            raise ValueError(f"two files are named {name}; rename one so sources stay clear")
        docs[name] = read(path)
    total = sum(map(len, docs.values()))
    if total > MAX_CHARS:
        raise ValueError(f"files total {total:,} characters; the limit is {MAX_CHARS:,}. Trim them first.")
    return docs


def _flat(text: str) -> str:
    text = text.translate(str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "\u00ad": None}))
    return re.sub(r"[\s*_`#>]+", " ", text).strip().lower()


def quoted_in(quote: str, text: str) -> bool:
    needle = _flat(quote).strip("\"'. ")
    return len(needle) >= 12 and needle in _flat(text)
