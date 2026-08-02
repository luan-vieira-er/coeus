"""Conexões semânticas ENTRE documentos: embeddings + similaridade de cosseno.

Cada premissa vira um vetor (com cache em data/<doc>/embeddings.json). Premissas de
documentos diferentes com similaridade acima do limiar viram arestas "semantic" em
data/links.json, que o graph.py mescla ao grafo global.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

from .config import DATA_DIR
from .extractor import RETRY_DELAYS_S

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIM = 768  # truncado; abaixo de 3072 a API não normaliza — normalizamos aqui
BATCH_SIZE = 64
# Textos do mesmo domínio/idioma têm cosseno de base ~0.75-0.83, que desloca conforme
# os documentos entram. Por isso o corte padrão é ADAPTATIVO: piso de ruído + só as
# pontes proporcionalmente mais fortes sobrevivem.
SIM_FLOOR = 0.78  # piso absoluto: abaixo disso é semelhança de domínio, não ponte
BRIDGE_RATIO = 0.15  # nº máximo de pontes ≈ 15% do nº de premissas
MIN_BRIDGES = 20  # com poucos documentos, não corta abaixo disso
TOP_K = 3  # máximo de pontes por premissa (evita bola de pelos no grafo)


def _normalize(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


def _embed_batch(client: Any, texts: list[str]) -> list[list[float]]:
    from google.genai import errors, types

    config = types.EmbedContentConfig(
        task_type="SEMANTIC_SIMILARITY", output_dimensionality=EMBEDDING_DIM
    )

    def call() -> Any:
        return client.models.embed_content(
            model=EMBEDDING_MODEL, contents=texts, config=config
        )

    for delay in RETRY_DELAYS_S:
        try:
            response = call()
            break
        except errors.ClientError as exc:
            if exc.code != 429:
                raise
            time.sleep(delay)
    else:
        response = call()
    return [_normalize(e.values) for e in response.embeddings]


def embed_document(client: Any, doc_dir: Path) -> dict[str, list[float]]:
    """Vetores das premissas de um documento, com cache incremental em disco."""
    premises = json.loads((doc_dir / "premises.json").read_text(encoding="utf-8"))[
        "premises"
    ]
    cache_file = doc_dir / "embeddings.json"
    cache: dict[str, list[float]] = (
        json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}
    )

    missing = [p for p in premises if p["id"] not in cache]
    for i in range(0, len(missing), BATCH_SIZE):
        chunk = missing[i : i + BATCH_SIZE]
        vectors = _embed_batch(client, [p["text"] for p in chunk])
        for premise, vector in zip(chunk, vectors):
            cache[premise["id"]] = vector

    ids = {p["id"] for p in premises}
    cache = {pid: vec for pid, vec in cache.items() if pid in ids}
    if missing or not cache_file.exists():
        cache_file.write_text(json.dumps(cache), encoding="utf-8")
    return cache


def build_cross_links(
    client: Any = None,
    data_dir: Path = DATA_DIR,
    threshold: float | None = None,
    top_k: int = TOP_K,
) -> list[dict[str, Any]]:
    """Gera as pontes semânticas entre documentos e salva em data/links.json.

    `threshold=None` (padrão) usa o corte adaptativo: piso SIM_FLOOR + no máximo
    BRIDGE_RATIO × nº de premissas pontes, as mais fortes. Um `threshold` explícito
    vira corte absoluto, sem teto.
    """
    if client is None:
        from google import genai

        from .config import load_env

        load_env()
        client = genai.Client()

    by_doc: dict[str, dict[str, list[float]]] = {}
    for premises_file in sorted(data_dir.glob("*/premises.json")):
        doc_dir = premises_file.parent
        by_doc[doc_dir.name] = embed_document(client, doc_dir)

    items = [
        (doc, pid, vec) for doc, vectors in by_doc.items() for pid, vec in vectors.items()
    ]
    floor = SIM_FLOOR if threshold is None else threshold
    best: dict[tuple[str, str], float] = {}
    for doc, pid, vec in items:
        candidates = [
            (sum(a * b for a, b in zip(vec, other_vec)), other_pid)
            for other_doc, other_pid, other_vec in items
            if other_doc != doc
        ]
        for similarity, other_pid in sorted(candidates, reverse=True)[:top_k]:
            if similarity < floor:
                break
            key: tuple[str, str] = tuple(sorted((pid, other_pid)))  # type: ignore[assignment]
            best[key] = max(best.get(key, 0.0), similarity)

    ranked = sorted(best.items(), key=lambda kv: (-kv[1], kv[0]))
    if threshold is None:
        ranked = ranked[: max(MIN_BRIDGES, round(BRIDGE_RATIO * len(items)))]
    links = [
        {"source": source, "target": target, "kind": "semantic", "weight": round(w, 4)}
        for (source, target), w in ranked
    ]
    (data_dir / "links.json").write_text(
        json.dumps({"links": links}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return links
