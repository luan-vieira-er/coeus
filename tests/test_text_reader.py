"""Etapa 6 — leitura de .txt/.md: fatiamento em blocos de ~3k caracteres."""

from __future__ import annotations

from coeus.text_reader import CHUNK_SIZE, read_text

PARAGRAPH = (
    "A justiça é a primeira virtude das instituições sociais, assim como a verdade "
    "o é dos sistemas de pensamento. "
)


def test_short_text_is_a_single_page(tmp_path):
    path = tmp_path / "nota.txt"
    path.write_text("Um parágrafo curto qualquer.", encoding="utf-8")

    pages = read_text(path)

    assert len(pages) == 1
    assert pages[0].number == 1
    assert pages[0].kind == "text"
    assert pages[0].text == "Um parágrafo curto qualquer."


def test_long_text_is_split_into_multiple_pages_near_chunk_size(tmp_path):
    paragraphs = [f"{PARAGRAPH}Parágrafo número {i}." for i in range(80)]
    content = "\n\n".join(paragraphs)
    path = tmp_path / "ensaio.md"
    path.write_text(content, encoding="utf-8")

    pages = read_text(path)

    assert len(pages) > 1
    assert [p.number for p in pages] == list(range(1, len(pages) + 1))
    assert all(p.kind == "text" for p in pages)
    # nenhum bloco deve estourar MUITO o tamanho alvo (só parágrafos isolados podem)
    assert all(len(p.text) <= CHUNK_SIZE + len(PARAGRAPH) for p in pages)
    # nada de conteúdo perdido: cada parágrafo aparece em algum bloco
    joined = "\n\n".join(p.text for p in pages)
    for paragraph in paragraphs:
        assert paragraph in joined


def test_paragraph_larger_than_chunk_size_is_split_at_whitespace(tmp_path):
    huge_paragraph = "palavra " * 1000  # bem maior que CHUNK_SIZE
    path = tmp_path / "grande.txt"
    path.write_text(huge_paragraph, encoding="utf-8")

    pages = read_text(path)

    assert len(pages) > 1
    for page in pages:
        assert len(page.text) <= CHUNK_SIZE
        assert not page.text.startswith(" ") and not page.text.endswith(" ")


def test_empty_file_yields_one_empty_page(tmp_path):
    path = tmp_path / "vazio.txt"
    path.write_text("", encoding="utf-8")

    pages = read_text(path)

    assert len(pages) == 1
    assert pages[0].text == ""
