"""Biblioteca — status por documento e PDFs pendentes."""

from __future__ import annotations

import json

from coeus.library import sample_files, scan_library

from conftest import make_text_pdf


def _write_doc(data_dir, doc, *, total_pages, pages, finalized, source=None):
    root = data_dir / doc
    (root / "pages").mkdir(parents=True)
    (root / "meta.json").write_text(
        json.dumps(
            {
                "doc": doc,
                "source": source or f"{doc}.pdf",
                "total_pages": total_pages,
                "text_pages": total_pages,
                "image_pages": 0,
            }
        ),
        encoding="utf-8",
    )
    all_premises = []
    for n in range(1, pages + 1):
        premises = [
            {
                "id": f"{doc}-p{n}-1",
                "text": f"Premissa {n}.",
                "kind": "claim",
                "page": n,
                "concepts": [],
                "related_to": [f"{doc}-p{n - 1}-1"] if n > 1 else [],
            }
        ]
        all_premises.extend(premises)
        (root / "pages" / f"p{n:04d}.json").write_text(
            json.dumps({"page": n, "kind": "text", "premises": premises,
                        "updated_context": f"ctx {n}"}),
            encoding="utf-8",
        )
    if finalized:
        (root / "premises.json").write_text(
            json.dumps({"doc": doc, "premises": all_premises}), encoding="utf-8"
        )


def test_scan_reports_status_and_counts(tmp_path):
    data = tmp_path / "data"
    samples = tmp_path / "samples"
    samples.mkdir()
    _write_doc(data, "completo", total_pages=3, pages=3, finalized=True)
    _write_doc(data, "parcial", total_pages=5, pages=2, finalized=False)
    make_text_pdf(samples / "Novo Livro.pdf", ["conteúdo qualquer para o pdf de teste " * 3])
    make_text_pdf(samples / "completo.pdf", ["já processado " * 10])  # já tem slug em data/

    result = scan_library(data, samples)
    docs = {d["doc"]: d for d in result["docs"]}

    assert docs["completo"]["status"] == "done"
    assert docs["completo"]["pages_done"] == 3
    assert docs["completo"]["premises"] == 3
    assert docs["completo"]["links"] == 2

    assert docs["parcial"]["status"] == "partial"
    assert docs["parcial"]["pages_done"] == 2
    assert docs["parcial"]["total_pages"] == 5
    assert docs["parcial"]["premises"] == 2  # agregadas de pages/ mesmo sem premises.json

    assert result["unprocessed"] == ["Novo Livro.pdf"]


def test_scan_empty_library(tmp_path):
    result = scan_library(tmp_path / "data", tmp_path / "samples")
    assert result == {"docs": [], "unprocessed": []}


def test_scan_lists_txt_and_md_samples_as_unprocessed(tmp_path):
    data = tmp_path / "data"
    samples = tmp_path / "samples"
    samples.mkdir()
    (samples / "anotacoes.txt").write_text("conteúdo qualquer", encoding="utf-8")
    (samples / "ensaio.md").write_text("# título\n\nconteúdo", encoding="utf-8")

    result = scan_library(data, samples)

    assert result == {
        "docs": [],
        "unprocessed": ["anotacoes.txt", "ensaio.md"],
    }


def test_sample_files_includes_pdf_txt_and_md(tmp_path):
    samples = tmp_path / "samples"
    samples.mkdir()
    (samples / "b.txt").write_text("x", encoding="utf-8")
    (samples / "a.md").write_text("x", encoding="utf-8")
    make_text_pdf(samples / "c.pdf", ["conteúdo qualquer para o pdf de teste " * 3])

    assert [p.name for p in sample_files(samples)] == ["a.md", "b.txt", "c.pdf"]


def test_sample_files_missing_dir_returns_empty(tmp_path):
    assert sample_files(tmp_path / "não-existe") == []
