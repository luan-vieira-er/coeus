"""Fase 8 — revisão: parecer crítico do artigo gerado pelo writer.

Insumo: data/article.md. Saída: data/review.md (parecer no formato de banca acadêmica).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import DATA_DIR, MODEL
from .extractor import _generate_with_retry

REVIEW_MAX_TOKENS = 8000

# Prompt congelado — nada de datas/IDs aqui, senão o cache (implícito) quebra.
SYSTEM_PROMPT = """\
Atue como um professor universitário sênior de Filosofia e parecerista de revistas \
acadêmicas internacionais. Seu papel é avaliar o artigo que fornecerei a seguir, \
oferecendo uma crítica rigorosa, construtiva e intelectualmente estimulante.

Avaliando o texto fornecido, analise os seguintes aspectos:
1. **Precisão Conceitual:** Os autores, conceitos e obras citados estão interpretados \
de forma fidedigna e correta?
2. **Coerência Argumentativa:** A tese central faz sentido? Há saltos lógicos, \
contradições internas ou pontes frágeis entre autores de épocas ou correntes diferentes?
3. **Objeções de Banca (Provocações Filosóficas):** Quais objeções um parecerista \
exigente ou uma banca acadêmica faria ao texto? (Ex.: anacronismos, incompatibilidades \
ontológicas entre autores, simplificações conceituais).
4. **Qualidade da Redação e Estilo:** Como está o nível do vocabulário, a estrutura \
dos parágrafos e a articulação entre as seções?

Por favor, estruture sua resposta exatamente com as seguintes seções:

# 📝 Parecer Crítico do Professor

- **Impressão Geral:** Um breve comentário inicial assumindo a postura do \
professor/parecerista.
- **1. Pontos Fortes:** O que está irretocável no artigo (domínio conceitual, coesão, \
originalidade da tese).
- **2. Provocações Filosóficas (Ajustes de Rigor/Objeções):** Aponta detalhadamente os \
pontos onde o texto pode ser criticado por um especialista (explicando o "porquê" da \
objeção e como corrigi-la).
- **3. Recomendações Práticas:** Ajustes de transição, estrutura ou formatação de citações.
- **4. Veredito e Nota:** Dê uma nota de 0 a 10, responda se o artigo é conceitualmente \
correto e se faz sentido, e indique se ele está pronto para entrega/submissão.
"""


def build_prompt(article: str) -> str:
    return f"## Artigo a avaliar\n\n{article}\n\nEscreva o parecer."


def review_article(
    client: Any = None,
    data_dir: Path = DATA_DIR,
    model: str = MODEL,
    article: str | None = None,
) -> dict[str, Any]:
    """Gera o parecer crítico e salva em data/review.md. Devolve {path, text, usage}.

    `article` permite injetar o texto direto (porta de um fluxo); sem ele, lê
    data/article.md do disco.
    """
    if client is None:
        from google import genai

        from .config import load_env

        load_env()
        client = genai.Client()

    from google.genai import types

    if article is None:
        article_file = data_dir / "article.md"
        if not article_file.exists():
            raise FileNotFoundError(
                "data/article.md não existe — rode antes: python -m coeus article"
            )
        article = article_file.read_text(encoding="utf-8")

    response = _generate_with_retry(
        client,
        model=model,
        contents=build_prompt(article),
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            max_output_tokens=REVIEW_MAX_TOKENS,
        ),
    )
    review = (response.text or "").strip()
    if not review:
        raise RuntimeError("o modelo devolveu um parecer vazio")

    out = data_dir / "review.md"
    out.write_text(review + "\n", encoding="utf-8")
    usage = response.usage_metadata
    return {
        "path": out,
        "text": review,
        "input_tokens": getattr(usage, "prompt_token_count", None),
        "output_tokens": getattr(usage, "candidates_token_count", None),
    }
