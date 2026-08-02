"""Fase 3 — pipeline com contexto acumulado, retomada e caching (API mockada)."""

from __future__ import annotations

import json

import pytest

from coeus import pipeline
from coeus.pipeline import _collapse_history, process_document, read_document, slugify

from conftest import FakeClient, make_text_pdf

PAGES = [
    "Página um. A liberdade individual é o fundamento da ordem política legítima. " * 5,
    "Página dois. O contrato social deriva seu poder do consentimento dos governados. " * 5,
    "Página três. Logo, um governo sem consentimento carece de legitimidade. " * 5,
]


@pytest.fixture
def pdf(tmp_path):
    return make_text_pdf(tmp_path / "Contrato Social.pdf", PAGES)


def test_slugify():
    assert slugify("Contrato Social") == "contrato-social"
    assert slugify("Ética à Nicômaco!") == "etica-a-nicomaco"


def test_full_document_produces_files_and_chained_premises(pdf, tmp_path, fake_client):
    result = process_document(pdf, client=fake_client, data_dir=tmp_path / "data")
    assert result == {"doc": "contrato-social", "premises": 3}

    root = tmp_path / "data" / "contrato-social"
    assert sorted(p.name for p in (root / "pages").glob("*.json")) == [
        "p0001.json",
        "p0002.json",
        "p0003.json",
    ]

    premises = json.loads((root / "premises.json").read_text(encoding="utf-8"))["premises"]
    assert [p["id"] for p in premises] == [
        "contrato-social-p1-1",
        "contrato-social-p2-1",
        "contrato-social-p3-1",
    ]
    # conexões entre páginas preservadas
    assert premises[2]["related_to"] == ["contrato-social-p2-1"]
    assert (root / "context.txt").read_text(encoding="utf-8").endswith("página 3.")
    assert len((root / "usage.jsonl").read_text(encoding="utf-8").splitlines()) == 3

    meta = json.loads((root / "meta.json").read_text(encoding="utf-8"))
    assert meta["total_pages"] == 3
    assert meta["source"] == "Contrato Social.pdf"
    assert meta["text_pages"] == 3 and meta["image_pages"] == 0


def test_history_grows_and_nothing_is_lost(pdf, tmp_path, fake_client):
    process_document(pdf, client=fake_client, data_dir=tmp_path / "data")
    calls = fake_client.calls
    # página 1: só o turno novo; página 2: +2 de histórico; página 3: +4
    assert [len(c["contents"]) for c in calls] == [1, 3, 5]
    # a requisição da página 3 carrega a extração da página 1 na íntegra
    page3_history = json.dumps(calls[2]["contents"][:-1], ensure_ascii=False)
    assert "contrato-social-p1-1" in page3_history
    assert "Contexto acumulado até a página 2." in page3_history


def test_request_config_is_stable_for_implicit_caching(pdf, tmp_path, fake_client):
    from coeus.extractor import SYSTEM_PROMPT
    from coeus.schemas import PageExtraction

    process_document(pdf, client=fake_client, data_dir=tmp_path / "data")
    for call in fake_client.calls:
        # prefixo estável (system idêntico em toda chamada) = pré-requisito do cache implícito
        config = call["config"]
        assert config.system_instruction == SYSTEM_PROMPT
        assert config.response_schema is PageExtraction
        assert config.response_mime_type == "application/json"


def test_resume_after_crash_skips_processed_pages(pdf, tmp_path):
    data_dir = tmp_path / "data"
    failing = FakeClient(fail_on_call=3)  # processa páginas 1 e 2, quebra na 3
    with pytest.raises(RuntimeError, match="falha simulada"):
        process_document(pdf, client=failing, data_dir=data_dir)
    assert len(failing.calls) == 3

    ok = FakeClient()
    result = process_document(pdf, client=ok, data_dir=data_dir)
    assert result["premises"] == 3
    assert len(ok.calls) == 1  # só a página 3 foi reprocessada
    # o histórico reconstruído do disco contém as extrações anteriores
    history = json.dumps(ok.calls[0]["contents"][:-1], ensure_ascii=False)
    assert "contrato-social-p1-1" in history and "contrato-social-p2-1" in history


def test_collapse_history_replaces_old_turns_with_summary(monkeypatch):
    monkeypatch.setattr(pipeline, "MAX_HISTORY_CHARS", 100)
    monkeypatch.setattr(pipeline, "KEEP_RECENT_PAGES", 1)
    history = []
    for n in range(1, 6):
        history.append({"role": "user", "parts": [{"text": f"página {n} " * 20}]})
        history.append({"role": "model", "parts": [{"text": f"extração {n}"}]})

    collapsed = _collapse_history(history, "resumo das páginas antigas")
    assert len(collapsed) == 4  # resumo (2 turnos) + última página (2 turnos)
    assert "resumo das páginas antigas" in collapsed[0]["parts"][0]["text"]
    assert collapsed[-1]["parts"][0]["text"] == "extração 5"


def test_collapse_is_noop_below_threshold():
    history = [{"role": "user", "parts": [{"text": "curto"}]}]
    assert _collapse_history(history, "ctx") is history


def test_read_document_rejects_unsupported_suffix(tmp_path):
    path = tmp_path / "arquivo.docx"
    path.write_text("conteúdo", encoding="utf-8")
    with pytest.raises(ValueError, match=r"\.docx"):
        read_document(path)


def test_full_pipeline_with_txt_document(tmp_path, fake_client):
    # cada parágrafo sozinho fica abaixo de CHUNK_SIZE, mas qualquer dupla combinada
    # excede — garante exatamente 3 blocos/"páginas", um por parágrafo.
    paragraphs = [
        "Página um. A liberdade individual é o fundamento da ordem política legítima. " * 21,
        "Página dois. O contrato social deriva seu poder do consentimento dos governados. " * 21,
        "Página três. Logo, um governo sem consentimento carece de legitimidade. " * 21,
    ]
    txt = tmp_path / "Notas Soltas.txt"
    txt.write_text("\n\n".join(paragraphs), encoding="utf-8")

    result = process_document(txt, client=fake_client, data_dir=tmp_path / "data")

    assert result == {"doc": "notas-soltas", "premises": 3}

    root = tmp_path / "data" / "notas-soltas"
    assert sorted(p.name for p in (root / "pages").glob("*.json")) == [
        "p0001.json",
        "p0002.json",
        "p0003.json",
    ]

    meta = json.loads((root / "meta.json").read_text(encoding="utf-8"))
    assert meta["source"] == "Notas Soltas.txt"
    assert meta["total_pages"] == 3
    assert meta["text_pages"] == 3 and meta["image_pages"] == 0

    premises = json.loads((root / "premises.json").read_text(encoding="utf-8"))["premises"]
    assert [p["id"] for p in premises] == [
        "notas-soltas-p1-1",
        "notas-soltas-p2-1",
        "notas-soltas-p3-1",
    ]
