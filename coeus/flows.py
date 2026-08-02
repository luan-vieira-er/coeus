"""Fase 9 — fluxos: DAG de nós validado por Pydantic + catálogo em disco.

Catálogo: fluxos embutidos versionados em `flows/*.json`; fluxos do usuário salvos
pela UI em `data/flows/*.json` (sobrepõem embutidos de mesmo slug).
"""

from __future__ import annotations

import json
import re
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

from .config import DATA_DIR, PROJECT_ROOT
from .nodes import NODES, NodeSpec

BUILTIN_FLOWS_DIR = PROJECT_ROOT / "flows"
USER_FLOWS_DIR = DATA_DIR / "flows"

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class FlowNode(BaseModel):
    id: str
    type: str
    params: dict[str, Any] = Field(default_factory=dict)
    x: float = 0
    y: float = 0


class FlowEdge(BaseModel):
    source: str
    source_port: str
    target: str
    target_port: str


class Flow(BaseModel):
    slug: str
    name: str
    description: str = ""
    nodes: list[FlowNode]
    edges: list[FlowEdge] = Field(default_factory=list)

    @field_validator("slug")
    @classmethod
    def _slug_format(cls, value: str) -> str:
        if not _SLUG_RE.match(value):
            raise ValueError("slug deve ser kebab-case ([a-z0-9-])")
        return value


class FlowValidationError(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


def validate_flow(flow: Flow, registry: dict[str, NodeSpec] | None = None) -> list[str]:
    """Devolve a lista de problemas do fluxo (vazia = válido)."""
    registry = registry if registry is not None else NODES
    errors: list[str] = []
    by_id: dict[str, FlowNode] = {}

    for node in flow.nodes:
        if node.id in by_id:
            errors.append(f"id de nó duplicado: {node.id}")
        by_id[node.id] = node
        spec = registry.get(node.type)
        if spec is None:
            errors.append(f"{node.id}: tipo de nó desconhecido: {node.type}")
            continue
        known = {p.name for p in spec.params}
        for key in node.params:
            if key not in known:
                errors.append(f"{node.id}: param desconhecido para {node.type}: {key}")

    used_inputs: set[tuple[str, str]] = set()
    for edge in flow.edges:
        source = by_id.get(edge.source)
        target = by_id.get(edge.target)
        if source is None or target is None:
            errors.append(
                f"aresta {edge.source}->{edge.target}: nó inexistente"
            )
            continue
        source_spec = registry.get(source.type)
        target_spec = registry.get(target.type)
        if source_spec is None or target_spec is None:
            continue  # tipo desconhecido já reportado acima
        out_port = next(
            (p for p in source_spec.outputs if p.name == edge.source_port), None
        )
        in_port = next(
            (p for p in target_spec.inputs if p.name == edge.target_port), None
        )
        if out_port is None:
            errors.append(f"{edge.source}: porta de saída inexistente: {edge.source_port}")
        if in_port is None:
            errors.append(f"{edge.target}: porta de entrada inexistente: {edge.target_port}")
        if out_port and in_port and out_port.type != in_port.type:
            errors.append(
                f"aresta {edge.source}.{edge.source_port} -> "
                f"{edge.target}.{edge.target_port}: tipos incompatíveis "
                f"({out_port.type} != {in_port.type})"
            )
        key = (edge.target, edge.target_port)
        if key in used_inputs:
            errors.append(
                f"{edge.target}.{edge.target_port}: mais de uma aresta na mesma entrada"
            )
        used_inputs.add(key)

    # entradas obrigatórias (todas são) precisam estar conectadas
    for node in flow.nodes:
        spec = registry.get(node.type)
        if spec is None:
            continue
        for port in spec.inputs:
            if (node.id, port.name) not in used_inputs:
                errors.append(f"{node.id}: entrada obrigatória sem conexão: {port.name}")

    if not errors:
        try:
            topological_order(flow)
        except CycleError:
            errors.append("o fluxo tem um ciclo (precisa ser um DAG)")
    return errors


def topological_order(flow: Flow) -> list[str]:
    """IDs dos nós em ordem de execução (CycleError se houver ciclo)."""
    graph: dict[str, set[str]] = {node.id: set() for node in flow.nodes}
    for edge in flow.edges:
        graph[edge.target].add(edge.source)
    return list(TopologicalSorter(graph).static_order())


# ---------------------------------------------------------------------------
# Catálogo


def _load_dir(directory: Path, builtin: bool) -> dict[str, dict[str, Any]]:
    flows: dict[str, dict[str, Any]] = {}
    if not directory.exists():
        return flows
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        flow = Flow.model_validate(data)
        flows[flow.slug] = {"flow": flow, "builtin": builtin}
    return flows


def _catalog(
    builtin_dir: Path = BUILTIN_FLOWS_DIR, user_dir: Path = USER_FLOWS_DIR
) -> dict[str, dict[str, Any]]:
    flows = _load_dir(builtin_dir, builtin=True)
    flows.update(_load_dir(user_dir, builtin=False))  # usuário sobrepõe embutido
    return flows


def list_flows(
    builtin_dir: Path = BUILTIN_FLOWS_DIR, user_dir: Path = USER_FLOWS_DIR
) -> list[dict[str, Any]]:
    """Resumo do catálogo para a UI: [{slug, name, description, builtin}]."""
    return [
        {
            "slug": entry["flow"].slug,
            "name": entry["flow"].name,
            "description": entry["flow"].description,
            "builtin": entry["builtin"],
        }
        for entry in _catalog(builtin_dir, user_dir).values()
    ]


def load_flow(
    slug: str, builtin_dir: Path = BUILTIN_FLOWS_DIR, user_dir: Path = USER_FLOWS_DIR
) -> Flow:
    entry = _catalog(builtin_dir, user_dir).get(slug)
    if entry is None:
        raise FileNotFoundError(f"fluxo não encontrado no catálogo: {slug}")
    return entry["flow"]


def save_flow(flow: Flow, user_dir: Path = USER_FLOWS_DIR) -> Path:
    """Valida e salva um fluxo do usuário em data/flows/<slug>.json."""
    errors = validate_flow(flow)
    if errors:
        raise FlowValidationError(errors)
    user_dir.mkdir(parents=True, exist_ok=True)
    path = user_dir / f"{flow.slug}.json"
    path.write_text(
        json.dumps(flow.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path
