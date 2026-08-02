"""Retry em rate limit (429) — sem API real."""

from __future__ import annotations

import pytest
from google.genai import errors

from coeus import extractor
from coeus.pdf_reader import Page
from conftest import FakeClient


def _rate_limited(fake: FakeClient, fail_first: int) -> FakeClient:
    """Envolve o fake para responder 429 nas primeiras `fail_first` chamadas."""
    original = fake.models.generate_content
    state = {"count": 0}

    def flaky(**kwargs):
        state["count"] += 1
        if state["count"] <= fail_first:
            raise errors.ClientError(429, {"error": {"message": "quota excedida"}})
        return original(**kwargs)

    fake.models.generate_content = flaky
    return fake


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr(extractor, "RETRY_DELAYS_S", (0, 0, 0))


PAGE = Page(number=1, kind="text", text="A liberdade é o fundamento da ordem legítima.")


def test_retries_on_429_and_succeeds(fake_client):
    client = _rate_limited(fake_client, fail_first=2)
    extraction, _ = extractor.extract_page(
        client, slug="doc", page=PAGE, total_pages=1, history=[]
    )
    assert len(extraction.premises) == 1


def test_gives_up_after_exhausting_retries(fake_client):
    client = _rate_limited(fake_client, fail_first=10)
    with pytest.raises(errors.ClientError):
        extractor.extract_page(client, slug="doc", page=PAGE, total_pages=1, history=[])


def test_non_429_errors_are_not_retried(fake_client):
    calls = {"count": 0}

    def always_404(**kwargs):
        calls["count"] += 1
        raise errors.ClientError(404, {"error": {"message": "modelo não existe"}})

    fake_client.models.generate_content = always_404
    with pytest.raises(errors.ClientError):
        extractor.extract_page(
            fake_client, slug="doc", page=PAGE, total_pages=1, history=[]
        )
    assert calls["count"] == 1
