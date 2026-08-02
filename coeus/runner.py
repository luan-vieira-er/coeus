"""Fase 9 — executa um fluxo nó a nó, entregando saídas às entradas conectadas.

O estado da execução (`pending | running | done | error | skipped` por nó) é
persistido em data/runs/<run_id>.json a cada transição — a UI acompanha por polling.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from .config import DATA_DIR
from .flows import Flow, FlowValidationError, topological_order, validate_flow
from .nodes import NODES, NodeSpec, RunContext

RUNS_DIR = DATA_DIR / "runs"


def _summarize(spec: NodeSpec, outputs: dict[str, Any]) -> str:
    """Resumo curto (humano) das saídas de um nó, para o estado da execução."""
    parts: list[str] = []
    for port in spec.outputs:
        value = outputs.get(port.name)
        if port.type == "docs":
            parts.append(f"{len(value)} documento(s)")
        elif port.type == "links":
            parts.append(f"{value['count']} ponte(s)")
        elif port.type == "graph":
            parts.append(f"{value['nodes']} nós, {value['links']} arestas")
        elif port.type == "text":
            parts.append(f"{len(value)} caracteres")
    return " · ".join(parts)


class FlowRun:
    """Estado vivo de uma execução; persistido a cada transição."""

    def __init__(self, flow: Flow, runs_dir: Path = RUNS_DIR):
        self.flow = flow
        self.runs_dir = runs_dir
        self.run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.state: dict[str, Any] = {
            "run_id": self.run_id,
            "flow_slug": flow.slug,
            "flow_name": flow.name,
            "status": "running",
            "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "finished": None,
            "nodes": {
                node.id: {"status": "pending", "summary": None, "error": None}
                for node in flow.nodes
            },
        }

    def persist(self) -> None:
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        (self.runs_dir / f"{self.run_id}.json").write_text(
            json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8"
        )


def run_flow(
    flow: Flow,
    ctx: RunContext | None = None,
    registry: dict[str, NodeSpec] | None = None,
    runs_dir: Path = RUNS_DIR,
    on_update: Callable[[dict[str, Any]], None] | None = None,
    run: FlowRun | None = None,
) -> dict[str, Any]:
    """Executa o fluxo inteiro e devolve o estado final.

    Falha num nó marca os restantes como `skipped` e a execução como `error`.
    """
    registry = registry if registry is not None else NODES
    errors = validate_flow(flow, registry)
    if errors:
        raise FlowValidationError(errors)

    ctx = ctx or RunContext()
    run = run or FlowRun(flow, runs_dir)
    nodes_by_id = {node.id: node for node in flow.nodes}
    outputs: dict[str, dict[str, Any]] = {}

    def emit() -> None:
        run.persist()
        if on_update:
            on_update(run.state)

    emit()
    order = topological_order(flow)
    failed = False
    for node_id in order:
        node_state = run.state["nodes"][node_id]
        if failed:
            node_state["status"] = "skipped"
            continue
        node = nodes_by_id[node_id]
        spec = registry[node.type]
        node_state["status"] = "running"
        emit()
        inputs = {
            edge.target_port: outputs[edge.source][edge.source_port]
            for edge in flow.edges
            if edge.target == node_id
        }
        try:
            outputs[node_id] = spec.run(node.params, inputs, ctx)
            node_state["status"] = "done"
            node_state["summary"] = _summarize(spec, outputs[node_id])
        except Exception as exc:  # noqa: BLE001 — erro de nó vira estado, não crash
            node_state["status"] = "error"
            node_state["error"] = f"{type(exc).__name__}: {exc}"
            failed = True
        emit()

    run.state["status"] = "error" if failed else "done"
    run.state["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    emit()
    return run.state
