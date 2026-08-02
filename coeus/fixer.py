"""Fase 8 — correção: reescreve o artigo incorporando o parecer crítico.

Insumos: data/article.md (original) + data/review.md (parecer do reviewer).
Saída: data/article.md reescrito (o ciclo review -> fix pode ser repetido).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import DATA_DIR, MODEL
from .extractor import _generate_with_retry

FIX_MAX_TOKENS = 8000

# Prompt congelado — nada de datas/IDs aqui, senão o cache (implícito) quebra.
SYSTEM_PROMPT = """\
Atue como um editor acadêmico sênior e coautor especialista em Filosofia. Sua tarefa é \
**reescrever e aprimorar o artigo original fornecido**, incorporando rigorosamente todas \
as observações, correções e sugestões feitas no **Parecer Crítico**.

### Diretrizes para a Reescrita:
1. **Resolver as Objeções Filosóficas:** Ajuste as fragilidades apontadas no parecer \
(por exemplo: esclarecer divergências ontológicas entre autores, matizar conceitos que \
foram aproximados demais ou justificar a inclusão de autores de correntes diferentes).
2. **Preservar o Tom e a Voz Autoral:** Mantenha a tese central do texto, a elegância \
do vocabulário, a fluidez e o nível de sofisticação acadêmica do original.
3. **Melhorar Transições:** Reforce as pontes lógicas entre os parágrafos e seções \
conforme sugerido na crítica.
4. **Padronizar e Limpar Citações:** Remova marcadores provisórios de citação (como \
marcadores de código) e padronize a formatação no estilo acadêmico (ex.: ABNT/APA com \
autor, ano e página, ou notas de rodapé).
5. **Texto Completo:** Entregue a versão final reescrita do início ao fim (não resuma \
parágrafos nem use reticências como "continue a partir daqui").
"""


def build_prompt(article: str, review: str) -> str:
    return (
        f"## Artigo original\n\n{article}\n\n"
        f"## Parecer Crítico\n\n{review}\n\n"
        "Reescreva o artigo completo incorporando o parecer."
    )


def fix_article(
    client: Any = None,
    data_dir: Path = DATA_DIR,
    model: str = MODEL,
    article: str | None = None,
    review: str | None = None,
) -> dict[str, Any]:
    """Reescreve data/article.md incorporando data/review.md. Devolve {path, text, usage}.

    `article`/`review` permitem injetar os textos direto (portas de um fluxo);
    sem eles, lê os arquivos de data/.
    """
    if client is None:
        from google import genai

        from .config import load_env

        load_env()
        client = genai.Client()

    from google.genai import types

    article_file = data_dir / "article.md"
    if article is None:
        if not article_file.exists():
            raise FileNotFoundError(
                "data/article.md não existe — rode antes: python -m coeus article"
            )
        article = article_file.read_text(encoding="utf-8")
    if review is None:
        review_file = data_dir / "review.md"
        if not review_file.exists():
            raise FileNotFoundError(
                "data/review.md não existe — rode antes: python -m coeus review"
            )
        review = review_file.read_text(encoding="utf-8")

    response = _generate_with_retry(
        client,
        model=model,
        contents=build_prompt(article, review),
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            max_output_tokens=FIX_MAX_TOKENS,
        ),
    )
    fixed = (response.text or "").strip()
    if not fixed:
        raise RuntimeError("o modelo devolveu um artigo vazio")

    article_file.write_text(fixed + "\n", encoding="utf-8")
    usage = response.usage_metadata
    return {
        "path": article_file,
        "input_tokens": getattr(usage, "prompt_token_count", None),
        "output_tokens": getattr(usage, "candidates_token_count", None),
    }
