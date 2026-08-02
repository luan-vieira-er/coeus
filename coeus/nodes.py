"""Fase 9 — nós: cada etapa do pipeline como um nó com entradas/saídas tipadas.

Um `NodeSpec` declara params (configuração estática), portas de entrada e de saída
(tipadas: `docs`, `links`, `graph`, `text`) e a função `run` que executa a etapa.
O registro `NODES` é a fonte única para a validação de fluxos, o runner e a paleta
da UI (`GET /api/nodes`).
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .config import DATA_DIR
from .library import SAMPLES_DIR


@dataclass(frozen=True)
class Port:
    name: str
    type: str  # docs | links | graph | text
    label: str


@dataclass(frozen=True)
class Param:
    name: str
    type: str  # bool | int | float | pdf_list | choice | md_file | textarea
    label: str
    default: Any = None
    options: tuple[str, ...] = ()  # só para type="choice"


@dataclass
class RunContext:
    """Ambiente de execução de um fluxo (injetável nos testes)."""

    data_dir: Path = DATA_DIR
    samples_dir: Path = SAMPLES_DIR
    client: Any = None  # None -> cada etapa cria o próprio cliente Gemini
    log: Callable[[str], None] = lambda message: None


@dataclass(frozen=True)
class NodeSpec:
    type: str
    label: str
    description: str
    run: Callable[[dict[str, Any], dict[str, Any], RunContext], dict[str, Any]]
    params: tuple[Param, ...] = ()
    inputs: tuple[Port, ...] = ()
    outputs: tuple[Port, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Versão serializável para a UI (sem a função run)."""
        return {
            "type": self.type,
            "label": self.label,
            "description": self.description,
            "params": [vars(p) for p in self.params],
            "inputs": [vars(p) for p in self.inputs],
            "outputs": [vars(p) for p in self.outputs],
        }


def _run_extract(params: dict, inputs: dict, ctx: RunContext) -> dict[str, Any]:
    from .library import sample_files
    from .pipeline import process_document, slugify

    names = params.get("pdfs") or []
    if names:
        docs_to_process = [ctx.samples_dir / name for name in names]
        missing = [p.name for p in docs_to_process if not p.exists()]
        if missing:
            raise FileNotFoundError(f"documento(s) não encontrado(s) em samples/: {missing}")
    else:
        docs_to_process = sample_files(ctx.samples_dir)
    if not docs_to_process:
        raise FileNotFoundError("nenhum documento para processar em samples/")

    reprocess = bool(params.get("reprocess", False))
    docs: list[dict[str, Any]] = []
    for doc_path in docs_to_process:
        slug = slugify(doc_path.stem)
        premises_file = ctx.data_dir / slug / "premises.json"
        if premises_file.exists() and not reprocess:
            ctx.log(f"{slug}: já processado — pulado (reprocess=false)")
            docs.append({"doc": slug, "premises_path": str(premises_file)})
            continue
        if reprocess and (ctx.data_dir / slug).exists():
            shutil.rmtree(ctx.data_dir / slug)
        result = process_document(doc_path, slug=slug, client=ctx.client, data_dir=ctx.data_dir)
        ctx.log(f"{slug}: {result['premises']} premissa(s)")
        docs.append({"doc": slug, "premises_path": str(premises_file)})
    return {"docs": docs}


def _run_graph(params: dict, inputs: dict, ctx: RunContext) -> dict[str, Any]:
    from .graph import write_graph

    graph = write_graph(ctx.data_dir)
    return {
        "graph": {
            "path": str(ctx.data_dir / "graph.json"),
            "nodes": len(graph["nodes"]),
            "links": len(graph["links"]),
        }
    }


def _run_link(params: dict, inputs: dict, ctx: RunContext) -> dict[str, Any]:
    from .graph import write_graph
    from .linker import TOP_K, build_cross_links

    links = build_cross_links(
        client=ctx.client,
        data_dir=ctx.data_dir,
        threshold=params.get("threshold"),
        top_k=int(params.get("top_k") or TOP_K),
    )
    write_graph(ctx.data_dir)  # pontes novas entram no grafo consolidado
    return {"links": {"path": str(ctx.data_dir / "links.json"), "count": len(links)}}


def _run_article(params: dict, inputs: dict, ctx: RunContext) -> dict[str, Any]:
    from .writer import MAX_BRIDGES, write_article

    result = write_article(
        client=ctx.client,
        data_dir=ctx.data_dir,
        max_bridges=int(params.get("bridges") or MAX_BRIDGES),
    )
    return {"text": result["text"]}


def _run_text_source(params: dict, inputs: dict, ctx: RunContext) -> dict[str, Any]:
    if (params.get("source") or "file") == "text":
        text = (params.get("text") or "").strip()
        if not text:
            raise ValueError(
                "nó Texto está no modo 'texto' mas sem conteúdo — escreva o texto "
                "nos parâmetros do nó"
            )
        return {"text": text}
    name = params.get("file") or "article.md"
    if "/" in name or "\\" in name or ".." in name:
        raise ValueError(f"nome de arquivo inválido: {name}")
    path = ctx.data_dir / name
    if not path.exists():
        raise FileNotFoundError(f"data/{name} não existe")
    return {"text": path.read_text(encoding="utf-8")}


def _run_review(params: dict, inputs: dict, ctx: RunContext) -> dict[str, Any]:
    from .reviewer import review_article

    result = review_article(
        client=ctx.client, data_dir=ctx.data_dir, article=inputs["text"]
    )
    return {"text": result["text"]}


def _run_fix(params: dict, inputs: dict, ctx: RunContext) -> dict[str, Any]:
    from .fixer import fix_article

    result = fix_article(
        client=ctx.client,
        data_dir=ctx.data_dir,
        article=inputs["article"],
        review=inputs["review"],
    )
    return {"text": result["text"]}


NODES: dict[str, NodeSpec] = {
    spec.type: spec
    for spec in (
        NodeSpec(
            type="extract",
            label="Extração",
            description="Processa documentos (PDF, .txt, .md) de samples/ e extrai "
            "premissas (pula os já processados, a menos que reprocess esteja ligado).",
            params=(
                Param(
                    "pdfs", "pdf_list", "Documentos (vazio = todos de samples/)", default=[]
                ),
                Param("reprocess", "bool", "Reprocessar já processados", default=False),
            ),
            outputs=(Port("docs", "docs", "documentos"),),
            run=_run_extract,
        ),
        NodeSpec(
            type="graph",
            label="Grafo",
            description="Consolida as premissas dos documentos em data/graph.json.",
            inputs=(Port("docs", "docs", "documentos"),),
            outputs=(Port("graph", "graph", "grafo"),),
            run=_run_graph,
        ),
        NodeSpec(
            type="link",
            label="Pontes semânticas",
            description="Cria pontes entre documentos por similaridade de embeddings "
            "(data/links.json) e atualiza o grafo.",
            params=(
                Param("threshold", "float", "Similaridade mínima (vazio = adaptativo)"),
                Param("top_k", "int", "Máx. de pontes por premissa", default=3),
            ),
            inputs=(Port("docs", "docs", "documentos"),),
            outputs=(Port("links", "links", "pontes"),),
            run=_run_link,
        ),
        NodeSpec(
            type="article",
            label="Artigo",
            description="Gera um artigo relacionando as obras a partir das pontes "
            "mais fortes (data/article.md).",
            params=(Param("bridges", "int", "Nº de pontes enviadas ao modelo", default=40),),
            inputs=(Port("links", "links", "pontes"),),
            outputs=(Port("text", "text", "artigo"),),
            run=_run_article,
        ),
        NodeSpec(
            type="text_source",
            label="Texto",
            description="Fonte de texto: lê um arquivo .md de data/ (ex.: o artigo "
            "salvo) ou usa um texto escrito direto no nó.",
            params=(
                Param("source", "choice", "Origem", default="file",
                      options=("file", "text")),
                Param("file", "md_file", "Arquivo de data/", default="article.md"),
                Param("text", "textarea", "Texto", default=""),
            ),
            outputs=(Port("text", "text", "texto"),),
            run=_run_text_source,
        ),
        NodeSpec(
            type="review",
            label="Parecer",
            description="Parecer crítico do texto recebido (data/review.md).",
            inputs=(Port("text", "text", "texto"),),
            outputs=(Port("text", "text", "parecer"),),
            run=_run_review,
        ),
        NodeSpec(
            type="fix",
            label="Correção",
            description="Reescreve o artigo incorporando o parecer (data/article.md).",
            inputs=(
                Port("article", "text", "artigo"),
                Port("review", "text", "parecer"),
            ),
            outputs=(Port("text", "text", "artigo corrigido"),),
            run=_run_fix,
        ),
    )
}
