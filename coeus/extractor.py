"""Chamada ao Gemini: uma página (+ histórico do documento) -> premissas estruturadas."""

from __future__ import annotations

import time
from typing import Any

from .config import MAX_TOKENS, MODEL
from .pdf_reader import Page
from .schemas import PageExtraction

# Prompt congelado — nada de datas/IDs aqui, senão o cache (implícito) quebra.
SYSTEM_PROMPT = """\
Você é o Coeus, um extrator de premissas de documentos.

Você recebe um documento página a página, em ordem. Para cada página, extraia TODAS as \
premissas — afirmações fundamentais que o texto assume, define ou defende — sem perder \
nenhuma informação relevante.

Regras:
- Cada premissa deve ser autocontida: compreensível sem ler a página (resolva pronomes e referências).
- kind: axiom (assumida sem prova), definition (define um conceito), claim (afirmação defendida), \
inference (conclusão derivada de outras premissas).
- id no formato <slug>-p<página>-<seq>, começando em 1 a cada página. Ex.: etica-p12-3.
- related_to: IDs de premissas ANTERIORES (desta ou de páginas já processadas) das quais esta \
premissa depende, que ela reforça ou que ela contradiz. Seja criterioso: conexões reais, não temáticas vagas.
- concepts: 1 a 5 conceitos-chave em minúsculas.
- updated_context: reescreva o resumo denso do documento até aqui (temas, argumentos em construção, \
definições, terminologia), incorporando esta página. Compacte, mas não descarte informação.
- Se a página for uma imagem escaneada, leia-a integralmente antes de extrair.
- Se a página não contiver premissas (capa, sumário, página em branco), devolva premises=[] e \
apenas atualize o contexto.
"""

# Esperas após cada 429 (free tier: quota de tokens de input por MINUTO — passa sozinho).
RETRY_DELAYS_S = (30, 60, 120)


def _generate_with_retry(client: Any, **kwargs: Any) -> Any:
    from google.genai import errors

    for delay in RETRY_DELAYS_S:
        try:
            return client.models.generate_content(**kwargs)
        except errors.ClientError as exc:
            if exc.code != 429:
                raise
            time.sleep(delay)
    return client.models.generate_content(**kwargs)


def build_page_content(slug: str, page: Page, total_pages: int) -> list[dict[str, Any]]:
    """Monta as `parts` do turno de usuário para uma página (formato Gemini)."""
    header = f"Documento: {slug}\nPágina {page.number} de {total_pages}."
    if page.kind == "text":
        return [{"text": f"{header}\n\n{page.text}"}]
    return [
        {"text": f"{header} (página escaneada — leia a imagem)"},
        {"inline_data": {"mime_type": "image/png", "data": page.png or b""}},
    ]


def extract_page(
    client: Any,
    *,
    slug: str,
    page: Page,
    total_pages: int,
    history: list[dict[str, Any]],
    model: str = MODEL,
) -> tuple[PageExtraction, Any]:
    """Extrai as premissas de uma página, dado o histórico do documento.

    `history` são os turnos user/model das páginas anteriores. O prefixo estável
    (system + histórico) é reaproveitado pelo caching implícito do Gemini —
    nenhuma marcação manual é necessária.
    Devolve (extração validada, usage_metadata da resposta).
    """
    from google.genai import types

    content = build_page_content(slug, page, total_pages)
    response = _generate_with_retry(
        client,
        model=model,
        contents=[*history, {"role": "user", "parts": content}],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=PageExtraction,
            max_output_tokens=MAX_TOKENS,
        ),
    )

    finish = response.candidates[0].finish_reason if response.candidates else None
    finish_name = getattr(finish, "name", str(finish))
    if finish_name == "MAX_TOKENS":
        raise RuntimeError(
            f"Página {page.number}: resposta truncada em max_output_tokens={MAX_TOKENS}; "
            "aumente MAX_TOKENS em coeus/config.py"
        )
    extraction = response.parsed
    if extraction is None:
        raise RuntimeError(
            f"Página {page.number}: o modelo não devolveu JSON válido "
            f"(finish_reason={finish_name})"
        )
    return extraction, response.usage_metadata
