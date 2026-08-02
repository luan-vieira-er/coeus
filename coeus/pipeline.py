"""Orquestra o documento inteiro: lê -> extrai -> acumula contexto -> salva.

O histórico da conversa (página -> extração -> página...) é reenviado a cada página;
o caching implícito do Gemini reaproveita o prefixo estável. Nada do documento se
perde: cada página enxerga as extrações anteriores na íntegra, mais o running context.

Retomável: cada página processada vira um JSON em data/<slug>/pages/; se o processo
cair, a próxima execução reconstrói o histórico a partir do disco e continua.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Callable

from .config import DATA_DIR, MODEL
from .extractor import build_page_content, extract_page
from .pdf_reader import Page, read_pdf
from .schemas import PageExtraction
from .text_reader import read_text

# Acima disso (~200k tokens estimados), colapsa o histórico antigo no running context.
MAX_HISTORY_CHARS = 700_000
KEEP_RECENT_PAGES = 8

TEXT_SUFFIXES = {".txt", ".md"}


def read_document(path: Path) -> list[Page]:
    """Lê o documento (PDF ou texto) e devolve as páginas classificadas, na ordem."""
    if path.suffix.lower() == ".pdf":
        return read_pdf(path)
    if path.suffix.lower() in TEXT_SUFFIXES:
        return read_text(path)
    raise ValueError(f"tipo de arquivo não suportado: {path.suffix}")


def slugify(name: str) -> str:
    norm = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-")
    return slug or "doc"


class DocumentStore:
    """Persistência em JSON de um documento processado."""

    def __init__(self, slug: str, data_dir: Path = DATA_DIR):
        self.slug = slug
        self.root = data_dir / slug
        self.pages_dir = self.root / "pages"
        self.pages_dir.mkdir(parents=True, exist_ok=True)

    def page_path(self, number: int) -> Path:
        return self.pages_dir / f"p{number:04d}.json"

    def save_meta(self, meta: dict[str, Any]) -> None:
        (self.root / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def save_page(self, number: int, extraction: PageExtraction, page_kind: str) -> None:
        payload = {"page": number, "kind": page_kind, **extraction.model_dump()}
        self.page_path(number).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def load_page(self, number: int) -> dict[str, Any] | None:
        path = self.page_path(number)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def log_usage(self, number: int, usage: Any) -> None:
        entry = {
            "page": number,
            "input_tokens": getattr(usage, "prompt_token_count", None),
            "output_tokens": getattr(usage, "candidates_token_count", None),
            "cached_tokens": getattr(usage, "cached_content_token_count", None),
            "thinking_tokens": getattr(usage, "thoughts_token_count", None),
        }
        with (self.root / "usage.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def finalize(self) -> dict[str, Any]:
        """Consolida pages/*.json em premises.json + context.txt e devolve o resumo."""
        premises: list[dict[str, Any]] = []
        context = ""
        for path in sorted(self.pages_dir.glob("p*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            premises.extend(data["premises"])
            context = data["updated_context"]
        (self.root / "premises.json").write_text(
            json.dumps({"doc": self.slug, "premises": premises}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (self.root / "context.txt").write_text(context, encoding="utf-8")
        return {"doc": self.slug, "premises": len(premises)}


def _history_from_disk(store: DocumentStore, pages: list[Page], slug: str) -> list[dict[str, Any]]:
    """Reconstrói os turnos user/model das páginas já processadas."""
    history: list[dict[str, Any]] = []
    for page in pages:
        saved = store.load_page(page.number)
        if saved is None:
            break
        history.append(
            {"role": "user", "parts": _history_user_content(slug, page, len(pages))}
        )
        extraction = PageExtraction(
            premises=saved["premises"], updated_context=saved["updated_context"]
        )
        history.append({"role": "model", "parts": [{"text": extraction.model_dump_json()}]})
    return history


def _history_user_content(slug: str, page: Page, total: int) -> list[dict[str, Any]]:
    """Turno de usuário como fica NO HISTÓRICO: páginas escaneadas viram placeholder
    (a informação já está na extração do turno model seguinte)."""
    if page.kind == "text":
        return build_page_content(slug, page, total)
    return [
        {
            "text": f"Documento: {slug}\nPágina {page.number} de {total}. "
            "(página escaneada — conteúdo extraído na resposta a seguir)",
        }
    ]


def _collapse_history(history: list[dict[str, Any]], context: str) -> list[dict[str, Any]]:
    """Se o histórico passou do limite, troca os turnos antigos por um resumo único."""
    if _history_chars(history) <= MAX_HISTORY_CHARS:
        return history
    keep = KEEP_RECENT_PAGES * 2
    if len(history) <= keep:
        return history
    summary_turn = [
        {
            "role": "user",
            "parts": [
                {
                    "text": "Resumo consolidado das páginas anteriores "
                    f"(histórico compactado):\n\n{context}",
                }
            ],
        },
        {"role": "model", "parts": [{"text": "Entendido. Contexto incorporado; continue."}]},
    ]
    return summary_turn + history[-keep:]


def _history_chars(history: list[dict[str, Any]]) -> int:
    return len(json.dumps(history, ensure_ascii=False))


def process_document(
    path: str | Path,
    *,
    slug: str | None = None,
    client: Any = None,
    data_dir: Path = DATA_DIR,
    model: str = MODEL,
    on_page: Callable[[int, int, PageExtraction], None] | None = None,
) -> dict[str, Any]:
    """Processa um documento (PDF, .txt ou .md) inteiro.

    Retomável: pula páginas já salvas em disco."""
    path = Path(path)
    slug = slug or slugify(path.stem)
    store = DocumentStore(slug, data_dir)

    if client is None:
        from .config import load_env

        load_env()
        from google import genai

        client = genai.Client()

    pages = read_document(path)
    total = len(pages)
    store.save_meta(
        {
            "doc": slug,
            "source": path.name,
            "total_pages": total,
            "text_pages": sum(1 for p in pages if p.kind == "text"),
            "image_pages": sum(1 for p in pages if p.kind == "image"),
            "model": model,
        }
    )
    history = _history_from_disk(store, pages, slug)
    done = len(history) // 2
    context = ""
    if done:
        saved = store.load_page(pages[done - 1].number)
        context = saved["updated_context"] if saved else ""

    for page in pages[done:]:
        history = _collapse_history(history, context)
        extraction, usage = extract_page(
            client, slug=slug, page=page, total_pages=total, history=history, model=model
        )
        store.save_page(page.number, extraction, page.kind)
        store.log_usage(page.number, usage)
        history.append({"role": "user", "parts": _history_user_content(slug, page, total)})
        history.append({"role": "model", "parts": [{"text": extraction.model_dump_json()}]})
        context = extraction.updated_context
        if on_page:
            on_page(page.number, total, extraction)

    return store.finalize()
