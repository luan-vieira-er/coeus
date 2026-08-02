"""Fase 9 — fluxos: validação, execução topológica, catálogo e extract skip/reprocess."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from coeus.flows import (
    Flow,
    FlowValidationError,
    list_flows,
    load_flow,
    save_flow,
    topological_order,
    validate_flow,
)
from coeus.nodes import NODES, NodeSpec, Port, RunContext
from coeus.runner import run_flow

# ---------------------------------------------------------------------------
# registro fake p/ testar o runner sem API


def _fake_registry(calls: list[str], fail_on: str | None = None) -> dict[str, NodeSpec]:
    def make_run(node_type: str):
        def run(params, inputs, ctx):
            calls.append(node_type)
            if node_type == fail_on:
                raise RuntimeError("falha simulada")
            return {"out": {"from": node_type, "inputs": inputs}}

        return run

    def spec(node_type: str, n_inputs: int = 1) -> NodeSpec:
        inputs = tuple(Port(f"in{i}", "text", f"in{i}") for i in range(n_inputs))
        return NodeSpec(
            type=node_type,
            label=node_type,
            description="",
            inputs=inputs,
            outputs=(Port("out", "text", "out"),),
            run=make_run(node_type),
        )

    return {
        "src": spec("src", n_inputs=0),
        "mid": spec("mid"),
        "sink": spec("sink", n_inputs=2),
    }


def _linear_flow() -> Flow:
    return Flow(
        slug="teste",
        name="Teste",
        nodes=[
            {"id": "a", "type": "src"},
            {"id": "b", "type": "mid"},
            {"id": "c", "type": "sink"},
        ],
        edges=[
            {"source": "a", "source_port": "out", "target": "b", "target_port": "in0"},
            {"source": "a", "source_port": "out", "target": "c", "target_port": "in0"},
            {"source": "b", "source_port": "out", "target": "c", "target_port": "in1"},
        ],
    )


# ---------------------------------------------------------------------------
# validação


def test_flow_valido_sem_erros():
    assert validate_flow(_linear_flow(), _fake_registry([])) == []


def test_detecta_ciclo():
    flow = Flow(
        slug="ciclo",
        name="Ciclo",
        nodes=[{"id": "a", "type": "mid"}, {"id": "b", "type": "mid"}],
        edges=[
            {"source": "a", "source_port": "out", "target": "b", "target_port": "in0"},
            {"source": "b", "source_port": "out", "target": "a", "target_port": "in0"},
        ],
    )
    errors = validate_flow(flow, _fake_registry([]))
    assert any("ciclo" in e for e in errors)


def test_detecta_aresta_orfa_e_porta_inexistente():
    flow = Flow(
        slug="orfa",
        name="Órfã",
        nodes=[{"id": "a", "type": "src"}],
        edges=[
            {"source": "a", "source_port": "out", "target": "zzz", "target_port": "in0"},
            {"source": "a", "source_port": "nao-existe", "target": "a", "target_port": "x"},
        ],
    )
    errors = validate_flow(flow, _fake_registry([]))
    assert any("nó inexistente" in e for e in errors)
    assert any("porta de saída inexistente" in e for e in errors)


def test_detecta_tipos_incompativeis():
    registry = _fake_registry([])
    registry["docs_src"] = NodeSpec(
        type="docs_src", label="", description="",
        outputs=(Port("out", "docs", "out"),), run=lambda p, i, c: {},
    )
    flow = Flow(
        slug="tipos",
        name="Tipos",
        nodes=[{"id": "a", "type": "docs_src"}, {"id": "b", "type": "mid"}],
        edges=[{"source": "a", "source_port": "out", "target": "b", "target_port": "in0"}],
    )
    errors = validate_flow(flow, registry)
    assert any("tipos incompatíveis" in e for e in errors)


def test_detecta_entrada_obrigatoria_solta_e_param_desconhecido():
    flow = Flow(
        slug="solta",
        name="Solta",
        nodes=[{"id": "b", "type": "mid", "params": {"foo": 1}}],
        edges=[],
    )
    errors = validate_flow(flow, _fake_registry([]))
    assert any("entrada obrigatória sem conexão" in e for e in errors)
    assert any("param desconhecido" in e for e in errors)


def test_registro_real_valida_fluxos_embutidos():
    for entry in list_flows():
        flow = load_flow(entry["slug"])
        assert validate_flow(flow, NODES) == [], f"fluxo embutido inválido: {entry['slug']}"


# ---------------------------------------------------------------------------
# runner


def test_runner_respeita_ordem_e_propaga_saidas(tmp_path: Path):
    calls: list[str] = []
    registry = _fake_registry(calls)
    state = run_flow(
        _linear_flow(), ctx=RunContext(data_dir=tmp_path), registry=registry,
        runs_dir=tmp_path / "runs",
    )
    assert calls == ["src", "mid", "sink"]
    assert state["status"] == "done"
    assert all(n["status"] == "done" for n in state["nodes"].values())
    # estado persistido em disco reflete o final
    run_file = tmp_path / "runs" / f"{state['run_id']}.json"
    assert json.loads(run_file.read_text(encoding="utf-8"))["status"] == "done"


def test_runner_erro_marca_dependentes_como_skipped(tmp_path: Path):
    calls: list[str] = []
    registry = _fake_registry(calls, fail_on="mid")
    state = run_flow(
        _linear_flow(), ctx=RunContext(data_dir=tmp_path), registry=registry,
        runs_dir=tmp_path / "runs",
    )
    assert state["status"] == "error"
    assert state["nodes"]["b"]["status"] == "error"
    assert "falha simulada" in state["nodes"]["b"]["error"]
    assert state["nodes"]["c"]["status"] == "skipped"
    assert "sink" not in calls


def test_runner_rejeita_fluxo_invalido(tmp_path: Path):
    flow = Flow(slug="x", name="X", nodes=[{"id": "b", "type": "mid"}], edges=[])
    with pytest.raises(FlowValidationError):
        run_flow(flow, registry=_fake_registry([]), runs_dir=tmp_path)


def test_ordem_topologica_do_pipeline_completo():
    flow = load_flow("pipeline-completo")
    order = topological_order(flow)
    assert order.index("extract") < order.index("link")
    assert order.index("link") < order.index("article")
    assert order.index("article") < order.index("review")
    assert order.index("review") < order.index("fix")


# ---------------------------------------------------------------------------
# catálogo


def test_catalogo_salvar_e_recarregar_roundtrip(tmp_path: Path):
    flow = load_flow("so-extracao").model_copy(
        update={"slug": "meu-fluxo", "name": "Meu fluxo"}
    )
    save_flow(flow, user_dir=tmp_path)
    loaded = load_flow("meu-fluxo", user_dir=tmp_path)
    assert loaded == flow
    entries = {e["slug"]: e for e in list_flows(user_dir=tmp_path)}
    assert entries["meu-fluxo"]["builtin"] is False


def test_catalogo_usuario_sobrepoe_embutido(tmp_path: Path):
    flow = load_flow("so-extracao").model_copy(update={"name": "Sobrescrito"})
    save_flow(flow, user_dir=tmp_path)
    assert load_flow("so-extracao", user_dir=tmp_path).name == "Sobrescrito"


def test_salvar_fluxo_invalido_levanta(tmp_path: Path):
    flow = Flow(slug="quebrado", name="Q", nodes=[{"id": "r", "type": "review"}], edges=[])
    with pytest.raises(FlowValidationError):
        save_flow(flow, user_dir=tmp_path)
    assert not (tmp_path / "quebrado.json").exists()


# ---------------------------------------------------------------------------
# nó text_source: arquivo x texto direto


def test_text_source_le_arquivo_ou_texto_direto(tmp_path: Path):
    ctx = RunContext(data_dir=tmp_path)
    (tmp_path / "article.md").write_text("conteúdo salvo", encoding="utf-8")
    spec = NODES["text_source"]

    assert spec.run({"source": "file", "file": "article.md"}, {}, ctx) == {
        "text": "conteúdo salvo"
    }
    assert spec.run({"source": "text", "text": "texto digitado"}, {}, ctx) == {
        "text": "texto digitado"
    }
    with pytest.raises(ValueError, match="sem conteúdo"):
        spec.run({"source": "text", "text": "   "}, {}, ctx)
    with pytest.raises(FileNotFoundError):
        spec.run({"source": "file", "file": "nao-existe.md"}, {}, ctx)
    with pytest.raises(ValueError, match="inválido"):
        spec.run({"source": "file", "file": "../fora.md"}, {}, ctx)


# ---------------------------------------------------------------------------
# nó extract: pular x reprocessar


def _fake_process(processed: list[str]):
    def process_document(pdf_path, *, slug=None, client=None, data_dir=None, **kwargs):
        processed.append(slug)
        doc_dir = data_dir / slug
        doc_dir.mkdir(parents=True, exist_ok=True)
        (doc_dir / "premises.json").write_text(
            json.dumps({"doc": slug, "premises": []}), encoding="utf-8"
        )
        return {"doc": slug, "premises": 0}

    return process_document


def test_extract_pula_documento_pronto(tmp_path: Path, monkeypatch):
    from conftest import make_text_pdf

    samples = tmp_path / "samples"
    samples.mkdir()
    make_text_pdf(samples / "obra.pdf", ["conteúdo de teste " * 30])
    data_dir = tmp_path / "data"
    (data_dir / "obra").mkdir(parents=True)
    (data_dir / "obra" / "premises.json").write_text(
        json.dumps({"doc": "obra", "premises": []}), encoding="utf-8"
    )

    processed: list[str] = []
    monkeypatch.setattr("coeus.pipeline.process_document", _fake_process(processed))
    ctx = RunContext(data_dir=data_dir, samples_dir=samples)
    result = NODES["extract"].run({"pdfs": [], "reprocess": False}, {}, ctx)

    assert processed == []  # já estava pronto: pulado
    assert result["docs"] == [
        {"doc": "obra", "premises_path": str(data_dir / "obra" / "premises.json")}
    ]


def test_extract_reprocessa_quando_pedido(tmp_path: Path, monkeypatch):
    from conftest import make_text_pdf

    samples = tmp_path / "samples"
    samples.mkdir()
    make_text_pdf(samples / "obra.pdf", ["conteúdo de teste " * 30])
    data_dir = tmp_path / "data"
    old_page = data_dir / "obra" / "pages" / "p0001.json"
    old_page.parent.mkdir(parents=True)
    old_page.write_text("{}", encoding="utf-8")
    (data_dir / "obra" / "premises.json").write_text(
        json.dumps({"doc": "obra", "premises": []}), encoding="utf-8"
    )

    processed: list[str] = []
    monkeypatch.setattr("coeus.pipeline.process_document", _fake_process(processed))
    ctx = RunContext(data_dir=data_dir, samples_dir=samples)
    NODES["extract"].run({"pdfs": [], "reprocess": True}, {}, ctx)

    assert processed == ["obra"]
    assert not old_page.exists()  # diretório antigo foi apagado antes de refazer


def test_extract_processa_txt_e_md_junto_com_pdf(tmp_path: Path, monkeypatch):
    from conftest import make_text_pdf

    samples = tmp_path / "samples"
    samples.mkdir()
    make_text_pdf(samples / "obra.pdf", ["conteúdo de teste " * 30])
    (samples / "anotacoes.txt").write_text("conteúdo qualquer", encoding="utf-8")
    (samples / "ensaio.md").write_text("# título\n\nconteúdo", encoding="utf-8")
    data_dir = tmp_path / "data"

    processed: list[str] = []
    monkeypatch.setattr("coeus.pipeline.process_document", _fake_process(processed))
    ctx = RunContext(data_dir=data_dir, samples_dir=samples)
    result = NODES["extract"].run({"pdfs": [], "reprocess": False}, {}, ctx)

    assert processed == ["anotacoes", "ensaio", "obra"]
    assert {d["doc"] for d in result["docs"]} == {"anotacoes", "ensaio", "obra"}
