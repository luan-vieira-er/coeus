"""Testes live — chamam a API de verdade. Rodar com: pytest -m live

Exigem GEMINI_API_KEY (env ou .env na raiz). Custo estimado: centavos.
"""

from __future__ import annotations

import json

import pytest

from coeus.config import MODEL, load_env
from coeus.extractor import extract_page
from coeus.pdf_reader import read_pdf
from coeus.pipeline import process_document

from conftest import make_text_pdf

pytestmark = pytest.mark.live

PAGE_1 = """\
Capítulo 1. Da liberdade.

A liberdade individual é o fundamento de toda ordem política legítima. Nenhuma
autoridade pode reivindicar obediência sem antes demonstrar que seu poder deriva do
consentimento daqueles sobre os quais é exercido. Chamamos a isso o princípio do
consentimento.

A história das instituições mostra que, onde esse princípio é ignorado, a ordem se
sustenta apenas pela força — e a força, por si só, não gera obrigação moral alguma.
O súdito coagido obedece enquanto a espada está erguida; o cidadão livre obedece
porque reconhece na lei a expressão de sua própria vontade.

Distinguimos, portanto, entre poder de fato e autoridade de direito. O poder de fato
é a mera capacidade de constranger; a autoridade de direito é o título moral para
comandar. Um bando de salteadores tem poder sobre o viajante, mas ninguém diria que
o viajante tem o dever de obedecê-lo. O que falta ao salteador não é força, é
legitimidade — e legitimidade, sustentamos, só nasce do consentimento.
"""

PAGE_2 = """\
Capítulo 2. Do contrato.

O contrato social é o instrumento pelo qual indivíduos livres instituem a autoridade
política. Definimos contrato social como o acordo, tácito ou expresso, pelo qual cada
membro da sociedade aceita limitar sua liberdade natural em troca da proteção da
liberdade civil. Esse acordo só obriga porque é consentido; um pacto imposto não é
pacto, é submissão.

Três condições tornam o contrato válido. Primeira: as partes devem ser capazes de
consentir, o que exclui acordos extorquidos sob ameaça. Segunda: os termos devem ser
públicos, pois ninguém consente com o que não pode conhecer. Terceira: o contrato deve
ser revogável — o consentimento de ontem não escraviza o cidadão de amanhã, e cada
geração conserva o direito de renegociar os termos da vida comum.

Note-se que a liberdade natural não é perdida no contrato, mas transformada: o que o
indivíduo cede em independência bruta, recebe de volta em segurança e em direitos que
todos os demais se obrigam a respeitar.
"""

PAGE_3 = """\
Capítulo 3. Conclusão.

Se toda autoridade legítima deriva do consentimento, como estabelecido no capítulo
primeiro, e se o contrato social é a forma desse consentimento, como definido no
capítulo segundo, então um governo que governa sem contrato — sem o consentimento dos
governados — carece de legitimidade, e a resistência a ele não viola obrigação moral
alguma.

Essa conclusão não é um convite à desordem. Ao contrário: ela funda a única ordem
digna do nome, aquela que os cidadãos sustentam porque a reconhecem como sua. O
governo legítimo não teme a cláusula de revogabilidade do contrato; teme-a apenas o
usurpador, que sabe não ter título além da força.

Resta, para as investigações seguintes, determinar como o consentimento se manifesta
nas instituições concretas: eleições, representação, direito de petição e os limites
da desobediência civil.
"""


@pytest.fixture(scope="module", autouse=True)
def _env():
    load_env()


@pytest.fixture(scope="module")
def client():
    from google import genai

    return genai.Client()


def test_smoke_api_reachable(client):
    resp = client.models.generate_content(model=MODEL, contents="Responda apenas: ok")
    assert "gemini" in (resp.model_version or MODEL)


def test_single_page_extraction(tmp_path, client):
    pdf = make_text_pdf(tmp_path / "solo.pdf", [PAGE_1])
    page = read_pdf(pdf)[0]
    extraction, usage = extract_page(
        client, slug="solo", page=page, total_pages=1, history=[]
    )
    assert len(extraction.premises) >= 1
    for premise in extraction.premises:
        assert premise.page == 1
        assert premise.id.startswith("solo-p1-")
    assert extraction.updated_context.strip()
    assert usage.prompt_token_count > 0


def test_chained_document_context_and_caching(tmp_path, client):
    pdf = make_text_pdf(tmp_path / "tratado.pdf", [PAGE_1, PAGE_2, PAGE_3])
    data_dir = tmp_path / "data"
    result = process_document(pdf, client=client, data_dir=data_dir)
    assert result["premises"] >= 3

    premises = json.loads(
        (data_dir / "tratado" / "premises.json").read_text(encoding="utf-8")
    )["premises"]

    # a conclusão (página 3) deve se conectar a premissas de páginas anteriores
    page3_links = [r for p in premises if p["page"] == 3 for r in p["related_to"]]
    earlier_ids = {p["id"] for p in premises if p["page"] < 3}
    assert any(link in earlier_ids for link in page3_links), (
        "página 3 deveria referenciar premissas das páginas 1-2; "
        f"related_to={page3_links}"
    )

    # caching implícito é best-effort: registra, mas não falha se não houver hit
    usage_lines = [
        json.loads(line)
        for line in (data_dir / "tratado" / "usage.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert all(u["input_tokens"] > 0 for u in usage_lines)
    cache_reads = [u["cached_tokens"] or 0 for u in usage_lines]
    if sum(cache_reads[1:]) == 0:
        import warnings

        warnings.warn(f"nenhum cache hit implícito registrado: {usage_lines}")
