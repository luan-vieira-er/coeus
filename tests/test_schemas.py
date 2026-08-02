"""Fase 2 — validação dos modelos Pydantic."""

import pytest
from pydantic import ValidationError

from coeus.schemas import PageExtraction, Premise


def test_valid_premise():
    p = Premise(id="doc-p1-1", text="Tudo flui.", kind="axiom", page=1)
    assert p.concepts == [] and p.related_to == []


def test_invalid_kind_is_rejected():
    with pytest.raises(ValidationError):
        Premise(id="doc-p1-1", text="x", kind="opiniao", page=1)


def test_page_extraction_roundtrip():
    extraction = PageExtraction(
        premises=[
            Premise(
                id="doc-p2-1",
                text="O ser é e o não-ser não é.",
                kind="claim",
                page=2,
                related_to=["doc-p1-1"],
            )
        ],
        updated_context="Documento sobre ontologia eleática.",
    )
    restored = PageExtraction.model_validate_json(extraction.model_dump_json())
    assert restored == extraction


def test_missing_context_is_rejected():
    with pytest.raises(ValidationError):
        PageExtraction(premises=[])
