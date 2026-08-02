"""Fase 1 — classificação e extração de páginas."""

from __future__ import annotations

from coeus.pdf_reader import MAX_IMAGE_EDGE, _useful_text, read_pdf

from conftest import make_image_pdf, make_text_pdf

LOREM = (
    "A justiça é a primeira virtude das instituições sociais, assim como a verdade "
    "o é dos sistemas de pensamento. Cada pessoa possui uma inviolabilidade fundada "
    "na justiça que nem o bem-estar da sociedade inteira pode ignorar."
)


def _png_size(png: bytes) -> tuple[int, int]:
    assert png[:8] == b"\x89PNG\r\n\x1a\n", "não é um PNG válido"
    return int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")


def test_text_pdf_pages_are_classified_as_text(tmp_path):
    pdf = make_text_pdf(tmp_path / "texto.pdf", [LOREM, LOREM + " Segunda página."])
    pages = read_pdf(pdf)
    assert [p.kind for p in pages] == ["text", "text"]
    assert "justiça" in pages[0].text
    assert "Segunda página" in pages[1].text
    assert pages[0].number == 1 and pages[1].number == 2


def test_scanned_pdf_pages_are_classified_as_image(tmp_path):
    pdf = make_image_pdf(tmp_path / "scan.pdf", n_pages=2)
    pages = read_pdf(pdf)
    assert [p.kind for p in pages] == ["image", "image"]
    for page in pages:
        width, height = _png_size(page.png)
        assert width > 0 and height > 0


def test_mixed_pdf(tmp_path):
    import fitz

    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_textbox(fitz.Rect(50, 50, 545, 790), LOREM, fontsize=11)
    doc.new_page()  # página em branco -> tratada como imagem
    pdf = tmp_path / "misto.pdf"
    doc.save(str(pdf))
    doc.close()

    pages = read_pdf(pdf)
    assert [p.kind for p in pages] == ["text", "image"]


def test_useful_text_accepts_normal_text():
    assert _useful_text(LOREM) == LOREM
    assert _useful_text(f"  {LOREM}\n\n{LOREM}  ") is not None


def test_useful_text_rejects_scarce_or_corrupted_text():
    # pouco conteúdo alfanumérico (capa, página quase em branco)
    assert _useful_text("Página 3\n\n") is None
    # camada de texto corrompida: fonte sem mapeamento Unicode vira controle
    garbage = "\x01\x02\x03\x04 " * 200 + LOREM
    assert _useful_text(garbage) is None


def test_large_page_is_capped_at_max_edge(tmp_path):
    pdf = make_image_pdf(tmp_path / "grande.pdf", width=1600, height=2000)
    pages = read_pdf(pdf)
    width, height = _png_size(pages[0].png)
    assert max(width, height) <= MAX_IMAGE_EDGE
