"""CLI do Coeus: extract | graph | link | article | review | fix | flow | issues | serve."""

from __future__ import annotations

import argparse
import http.server
import json
import threading
import webbrowser
from pathlib import Path
from typing import Any

from .config import DATA_DIR, PROJECT_ROOT

# Execuções de fluxo disparadas pelo servidor (uma por vez).
_RUNS: dict[str, dict[str, Any]] = {}
_RUNS_LOCK = threading.Lock()
_RUN_ACTIVE = threading.Event()


def _start_flow_run(flow) -> str:
    """Roda o fluxo numa thread; snapshots do estado ficam em _RUNS para polling."""
    from .runner import FlowRun, run_flow

    run = FlowRun(flow)

    def on_update(state: dict[str, Any]) -> None:
        with _RUNS_LOCK:
            _RUNS[run.run_id] = json.loads(json.dumps(state, ensure_ascii=False))

    on_update(run.state)

    def target() -> None:
        try:
            run_flow(flow, on_update=on_update, run=run)
        except Exception as exc:  # estado de erro em vez de thread morta silenciosa
            with _RUNS_LOCK:
                _RUNS[run.run_id] = {
                    **run.state,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                }
        finally:
            _RUN_ACTIVE.clear()

    _RUN_ACTIVE.set()
    threading.Thread(target=target, daemon=True).start()
    return run.run_id


class CoeusHandler(http.server.SimpleHTTPRequestHandler):
    """Arquivos estáticos do projeto + API (/api/...) para biblioteca e fluxos."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PROJECT_ROOT), **kwargs)

    def _send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> Any:
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length).decode("utf-8")) if length else None

    def do_GET(self):  # noqa: N802 (nome exigido pela stdlib)
        path = self.path.split("?")[0]

        if path == "/api/library":
            from .graph import write_graph
            from .library import scan_library

            write_graph()  # mantém data/graph.json sempre atual para as telas de grafo
            self._send_json(scan_library())
            return

        if path == "/api/nodes":
            from .library import sample_files
            from .nodes import NODES

            samples = [p.name for p in sample_files()]
            data_files = (
                sorted(p.name for p in DATA_DIR.glob("*.md")) if DATA_DIR.exists() else []
            )
            self._send_json(
                {
                    "nodes": [spec.to_dict() for spec in NODES.values()],
                    "samples": samples,
                    "data_files": data_files,
                }
            )
            return

        if path == "/api/flows":
            from .flows import list_flows

            self._send_json({"flows": list_flows()})
            return

        if path.startswith("/api/flows/"):
            from .flows import load_flow

            try:
                flow = load_flow(path.removeprefix("/api/flows/"))
            except FileNotFoundError as exc:
                self._send_json({"error": str(exc)}, status=404)
                return
            self._send_json(flow.model_dump())
            return

        if path.startswith("/api/runs/"):
            run_id = path.removeprefix("/api/runs/")
            with _RUNS_LOCK:
                state = _RUNS.get(run_id)
            if state is None:
                run_file = DATA_DIR / "runs" / f"{run_id}.json"
                if not run_file.exists():
                    self._send_json({"error": f"execução desconhecida: {run_id}"}, 404)
                    return
                state = json.loads(run_file.read_text(encoding="utf-8"))
            self._send_json(state)
            return

        super().do_GET()

    def do_POST(self):  # noqa: N802 (nome exigido pela stdlib)
        from pydantic import ValidationError

        from .flows import Flow, load_flow, save_flow, validate_flow

        path = self.path.split("?")[0]
        try:
            body = self._read_body()
        except json.JSONDecodeError:
            self._send_json({"error": "corpo não é JSON válido"}, status=400)
            return

        if path == "/api/flows":
            try:
                flow = Flow.model_validate(body)
                saved = save_flow(flow)
            except (ValidationError, ValueError) as exc:
                errors = getattr(exc, "errors", None)
                self._send_json(
                    {"errors": errors if isinstance(errors, list) else [str(exc)]},
                    status=400,
                )
                return
            self._send_json({"ok": True, "path": str(saved), "slug": flow.slug})
            return

        if path == "/api/flows/run":
            body = body or {}
            try:
                if body.get("flow"):
                    flow = Flow.model_validate(body["flow"])
                elif body.get("slug"):
                    flow = load_flow(body["slug"])
                else:
                    self._send_json({"error": "informe 'flow' ou 'slug'"}, status=400)
                    return
            except (ValidationError, FileNotFoundError, ValueError) as exc:
                self._send_json({"errors": [str(exc)]}, status=400)
                return
            errors = validate_flow(flow)
            if errors:
                self._send_json({"errors": errors}, status=400)
                return
            if _RUN_ACTIVE.is_set():
                self._send_json(
                    {"error": "já existe um fluxo rodando — aguarde terminar"}, status=409
                )
                return
            self._send_json({"run_id": _start_flow_run(flow)}, status=202)
            return

        self._send_json({"error": f"rota desconhecida: {path}"}, status=404)

    def end_headers(self):  # sem cache: viz/ e data/ mudam a cada processamento
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format, *args):  # silencia o log de cada request
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="coeus", description="Extrator de premissas de PDFs")
    sub = parser.add_subparsers(dest="command", required=True)

    p_extract = sub.add_parser(
        "extract", help="Processa um documento (PDF, .txt ou .md) e extrai premissas"
    )
    p_extract.add_argument("documento", type=Path, help="PDF, .txt ou .md")
    p_extract.add_argument("--slug", help="Identificador do documento (padrão: nome do arquivo)")

    sub.add_parser("graph", help="Consolida data/*/premises.json em data/graph.json")

    p_link = sub.add_parser(
        "link", help="Cria pontes semânticas entre documentos (embeddings)"
    )
    p_link.add_argument("--threshold", type=float, default=None,
                        help="similaridade mínima absoluta (padrão: corte adaptativo)")
    p_link.add_argument("--top-k", type=int, default=None,
                        help="máximo de pontes por premissa (padrão: 3)")

    p_article = sub.add_parser(
        "article", help="Gera um artigo relacionando as obras (usa as pontes semânticas)"
    )
    p_article.add_argument("--bridges", type=int, default=None,
                           help="nº de pontes mais fortes enviadas ao modelo (padrão: 40)")

    sub.add_parser(
        "review", help="Gera um parecer crítico do artigo (data/article.md -> data/review.md)"
    )

    sub.add_parser(
        "fix", help="Reescreve o artigo incorporando o parecer (review.md -> article.md)"
    )

    p_flow = sub.add_parser(
        "flow", help="Roda um fluxo do catálogo (slug) ou de um arquivo .json"
    )
    p_flow.add_argument(
        "flow", nargs="?", help="slug do catálogo ou caminho para um fluxo .json"
    )
    p_flow.add_argument("--list", action="store_true", help="lista o catálogo e sai")

    p_issues = sub.add_parser(
        "issues", help="Grafo de dependências das issues: quais estão desbloqueadas agora"
    )
    p_issues.add_argument("--repo", help="OWNER/NAME (padrão: repo do diretório atual)")
    p_issues.add_argument("--json", action="store_true", help="saída em JSON")

    p_serve = sub.add_parser("serve", help="Serve a visualização 3D localmente")
    p_serve.add_argument("--port", type=int, default=8347)

    args = parser.parse_args(argv)

    if args.command == "extract":
        from .pipeline import process_document

        def on_page(number: int, total: int, extraction) -> None:
            print(f"  página {number}/{total}: {len(extraction.premises)} premissa(s)")

        result = process_document(args.documento, slug=args.slug, on_page=on_page)
        print(f"OK: {result['premises']} premissas em data/{result['doc']}/premises.json")
        return 0

    if args.command == "link":
        from .graph import write_graph
        from .linker import TOP_K, build_cross_links

        links = build_cross_links(
            threshold=args.threshold,
            top_k=args.top_k if args.top_k is not None else TOP_K,
        )
        write_graph()
        print(f"OK: {len(links)} pontes semânticas -> data/links.json (grafo atualizado)")
        return 0

    if args.command == "graph":
        from .graph import write_graph

        graph = write_graph()
        print(
            f"OK: {len(graph['nodes'])} nós, {len(graph['links'])} arestas "
            f"({graph['dropped_links']} referências órfãs descartadas) -> {DATA_DIR / 'graph.json'}"
        )
        return 0

    if args.command == "article":
        from .writer import MAX_BRIDGES, write_article

        result = write_article(
            max_bridges=args.bridges if args.bridges is not None else MAX_BRIDGES
        )
        print(
            f"OK: artigo em {result['path']} "
            f"({result['bridges_used']} pontes; "
            f"tokens in={result['input_tokens']} out={result['output_tokens']})"
        )
        return 0

    if args.command == "review":
        from .reviewer import review_article

        result = review_article()
        print(
            f"OK: parecer em {result['path']} "
            f"(tokens in={result['input_tokens']} out={result['output_tokens']})"
        )
        return 0

    if args.command == "fix":
        from .fixer import fix_article

        result = fix_article()
        print(
            f"OK: artigo corrigido em {result['path']} "
            f"(tokens in={result['input_tokens']} out={result['output_tokens']})"
        )
        return 0

    if args.command == "flow":
        from .flows import Flow, list_flows, load_flow
        from .nodes import RunContext
        from .runner import run_flow

        if args.list or not args.flow:
            for entry in list_flows():
                origin = "embutido" if entry["builtin"] else "usuário"
                print(f"  {entry['slug']:<20} [{origin}] {entry['description']}")
            return 0

        source = Path(args.flow)
        if source.suffix == ".json":
            flow = Flow.model_validate(
                json.loads(source.read_text(encoding="utf-8"))
            )
        else:
            flow = load_flow(args.flow)

        print(f"Fluxo: {flow.name} ({len(flow.nodes)} nós)")
        seen: dict[str, str] = {}

        def on_update(state: dict) -> None:
            for node_id, node_state in state["nodes"].items():
                if seen.get(node_id) != node_state["status"]:
                    seen[node_id] = node_state["status"]
                    detail = node_state["summary"] or node_state["error"] or ""
                    print(f"  [{node_state['status']:^7}] {node_id}  {detail}".rstrip())

        state = run_flow(
            flow, ctx=RunContext(log=lambda m: print(f"     · {m}")), on_update=on_update
        )
        ok = state["status"] == "done"
        print(f"{'OK' if ok else 'ERRO'}: estado salvo em data/runs/{state['run_id']}.json")
        return 0 if ok else 1

    if args.command == "issues":
        from .issue_graph import build_graph, fetch_issues, format_report

        try:
            raw = fetch_issues(repo=args.repo)
        except FileNotFoundError:
            print("ERRO: `gh` não encontrado no PATH — instale o GitHub CLI.")
            return 1
        except (RuntimeError, json.JSONDecodeError) as exc:
            print(f"ERRO ao consultar as issues: {exc}")
            return 1

        graph = build_graph(raw)
        print(json.dumps(graph.to_dict(), ensure_ascii=False, indent=2)
              if args.json else format_report(graph))
        return 1 if graph.problems else 0  # ciclo/órfã derrubam o comando (serve de gate)

    if args.command == "serve":
        url = f"http://localhost:{args.port}/viz/"
        print(f"Servindo em {url} (Ctrl+C para parar)")
        webbrowser.open(url)
        http.server.ThreadingHTTPServer(("127.0.0.1", args.port), CoeusHandler).serve_forever()

    return 0
