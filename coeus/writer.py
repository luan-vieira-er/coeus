"""Fase 7 — síntese: artigo relacionando as obras a partir das pontes semânticas.

Insumos: data/links.json (pontes entre documentos) + premissas e resumos (context.txt)
de cada documento. Saída: data/article.md.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import DATA_DIR, MODEL
from .extractor import _generate_with_retry

MAX_BRIDGES = 40  # pontes mais fortes enviadas ao modelo
MAX_CONTEXT_CHARS = 2000  # resumo de cada obra é truncado nisso
ARTICLE_MAX_TOKENS = 8000

SYSTEM_PROMPT = """\
Você é o Coeus, um ensaísta filosófico. Você recebe: (1) resumos de obras analisadas e \
(2) as conexões semânticas mais fortes encontradas entre premissas dessas obras.

Escreva um artigo em português (600 a 1000 palavras) que relacione as obras A PARTIR \
das conexões fornecidas. Regras:
- Comece com um título (linha `# ...`) e uma introdução que proponha uma tese própria, \
sintetizando o que as conexões revelam quando lidas em conjunto.
- Organize o corpo em 2 a 4 seções (`## ...`), cada uma tematizando um grupo de conexões \
afins; não liste as conexões mecanicamente — argumente através delas.
- Ao usar uma premissa específica, cite o ID entre colchetes, ex.: [kant-p2-1].
- Encerre com uma conclusão que aponte UMA hipótese ou teoria nova que mereceria \
investigação, derivada do cruzamento das obras.
- Rigor: não atribua às obras teses que os insumos não sustentam.
"""


def _load_inputs(data_dir: Path, max_bridges: int) -> tuple[list[dict], dict[str, dict], dict[str, str]]:
    links_file = data_dir / "links.json"
    if not links_file.exists():
        raise FileNotFoundError(
            "data/links.json não existe — rode antes: python -m coeus link"
        )
    bridges = json.loads(links_file.read_text(encoding="utf-8"))["links"]
    bridges = sorted(bridges, key=lambda l: -l["weight"])[:max_bridges]

    premises: dict[str, dict] = {}
    contexts: dict[str, str] = {}
    for premises_file in sorted(data_dir.glob("*/premises.json")):
        data = json.loads(premises_file.read_text(encoding="utf-8"))
        for p in data["premises"]:
            premises[p["id"]] = {**p, "doc": data["doc"]}
        context_file = premises_file.parent / "context.txt"
        if context_file.exists():
            contexts[data["doc"]] = context_file.read_text(encoding="utf-8")
    return bridges, premises, contexts


def build_prompt(bridges: list[dict], premises: dict[str, dict], contexts: dict[str, str]) -> str:
    parts = ["## Obras analisadas\n"]
    for doc, context in contexts.items():
        parts.append(f"### {doc}\n{context[:MAX_CONTEXT_CHARS]}\n")

    parts.append("\n## Conexões semânticas mais fortes entre as obras\n")
    for link in bridges:
        source = premises.get(link["source"])
        target = premises.get(link["target"])
        if not source or not target:
            continue
        parts.append(
            f"- (similaridade {link['weight']})\n"
            f"  [{link['source']}] ({source['doc']}): {source['text']}\n"
            f"  [{link['target']}] ({target['doc']}): {target['text']}\n"
        )
    parts.append("\nEscreva o artigo.")
    return "\n".join(parts)


def write_article(
    client: Any = None,
    data_dir: Path = DATA_DIR,
    max_bridges: int = MAX_BRIDGES,
    model: str = MODEL,
) -> dict[str, Any]:
    """Gera o artigo e salva em data/article.md. Devolve {path, usage}."""
    if client is None:
        from google import genai

        from .config import load_env

        load_env()
        client = genai.Client()

    from google.genai import types

    bridges, premises, contexts = _load_inputs(data_dir, max_bridges)
    prompt = build_prompt(bridges, premises, contexts)
    response = _generate_with_retry(
        client,
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            max_output_tokens=ARTICLE_MAX_TOKENS,
        ),
    )
    article = (response.text or "").strip()
    if not article:
        raise RuntimeError("o modelo devolveu um artigo vazio")

    out = data_dir / "article.md"
    out.write_text(article + "\n", encoding="utf-8")
    usage = response.usage_metadata
    return {
        "path": out,
        "text": article,
        "bridges_used": len(bridges),
        "input_tokens": getattr(usage, "prompt_token_count", None),
        "output_tokens": getattr(usage, "candidates_token_count", None),
    }
