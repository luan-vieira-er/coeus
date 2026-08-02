"""Leitura de arquivos de texto (.txt/.md): fatia o conteúdo em blocos de ~3k
caracteres, cada bloco virando uma "página" `kind: text` — mesmo formato usado
pelo leitor de PDF, para o pipeline não precisar distinguir a origem.
"""

from __future__ import annotations

import re
from pathlib import Path

from .pdf_reader import Page

CHUNK_SIZE = 3000  # ~3k caracteres por bloco/"página"


def read_text(path: str | Path) -> list[Page]:
    """Lê o arquivo e devolve blocos de ~CHUNK_SIZE caracteres como páginas `kind: text`."""
    raw = Path(path).read_text(encoding="utf-8").strip()
    blocks = _chunk(raw, CHUNK_SIZE) if raw else [""]
    return [Page(number=i, kind="text", text=block) for i, block in enumerate(blocks, start=1)]


def _chunk(text: str, size: int) -> list[str]:
    """Agrupa parágrafos em blocos de até `size` caracteres. Só quebra um parágrafo
    no meio quando ele sozinho já excede `size`."""
    paragraphs = (p.strip() for p in re.split(r"\n\s*\n", text) if p.strip())
    blocks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > size:
            if current:
                blocks.append(current)
                current = ""
            blocks.extend(_split_long_paragraph(paragraph, size))
            continue
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) > size and current:
            blocks.append(current)
            current = paragraph
        else:
            current = candidate
    if current:
        blocks.append(current)
    return blocks


def _split_long_paragraph(paragraph: str, size: int) -> list[str]:
    """Divide um parágrafo maior que `size`, cortando em espaços quando possível."""
    chunks = []
    remaining = paragraph
    while len(remaining) > size:
        cut = remaining.rfind(" ", 0, size)
        if cut <= 0:
            cut = size
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks
