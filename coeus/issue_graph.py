"""Grafo de dependências entre issues do GitHub — a "próxima onda" como dado consultável.

Mesma ideia do DAG de `flows.py`, aplicada às issues: monta o grafo a partir do que
cada issue declara, valida (ciclo, referência órfã) e responde quais issues estão
desbloqueadas agora.

Bloqueadores de uma issue vêm da união de três fontes:

1. `blockedBy: #N` no corpo (formato do template `.github/ISSUE_TEMPLATE/tarefa.md`);
2. a relação nativa `blockedBy` do GitHub, quando preenchida;
3. as sub-issues ainda abertas, quando a issue é um épico — guarda-chuva não é
   unidade de trabalho: só entra na onda quando as filhas fecham.
"""

from __future__ import annotations

import json
import re
import subprocess
from graphlib import CycleError, TopologicalSorter
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Linha do campo no corpo da issue: tolera caixa/espaço (`blockedBy:`, `Blocked by:`)
# e qualquer prosa depois dos números (`blockedBy: #20 (o campo nasce lá)`).
_FIELD_RE = re.compile(
    r"^[ \t]*blocked[ _-]?by[ \t]*:(?P<rest>.*)$", re.IGNORECASE | re.MULTILINE
)
_ISSUE_REF_RE = re.compile(r"#(\d+)")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)

TITLE_WIDTH = 72


def parse_blocked_by(body: str) -> list[int]:
    """Números das issues declaradas em linhas `blockedBy:` do corpo (sem duplicar).

    Comentários HTML são removidos antes: o próprio template cita o formato dentro
    de um comentário e isso não é uma dependência real.
    """
    numbers: list[int] = []
    for match in _FIELD_RE.finditer(_HTML_COMMENT_RE.sub("", body or "")):
        for ref in _ISSUE_REF_RE.findall(match.group("rest")):
            number = int(ref)
            if number not in numbers:
                numbers.append(number)
    return numbers


# ---------------------------------------------------------------------------
# modelos


class _Related(BaseModel):
    """Issue referenciada por outra (relação nativa ou sub-issue)."""

    number: int
    state: str = "OPEN"


class _RelatedNodes(BaseModel):
    nodes: list[_Related] = Field(default_factory=list)


class GhIssue(BaseModel):
    """Issue como o `gh issue list --json` devolve."""

    model_config = ConfigDict(populate_by_name=True)

    number: int
    title: str = ""
    url: str = ""
    state: str = "OPEN"
    body: str = ""
    blocked_by: _RelatedNodes = Field(default_factory=_RelatedNodes, alias="blockedBy")
    sub_issues: _RelatedNodes = Field(default_factory=_RelatedNodes, alias="subIssues")

    @field_validator("body", "title", "url", mode="before")
    @classmethod
    def _none_as_empty(cls, value: Any) -> Any:
        return "" if value is None else value


class Issue(BaseModel):
    """Issue já resolvida no grafo."""

    number: int
    title: str
    url: str
    state: str
    blocked_by: list[int] = Field(default_factory=list)
    """Todos os bloqueadores declarados, de todas as fontes."""
    pending: list[int] = Field(default_factory=list)
    """Bloqueadores que ainda travam: abertos ou desconhecidos."""

    @property
    def is_open(self) -> bool:
        return self.state.upper() == "OPEN"


class IssueGraph(BaseModel):
    issues: dict[int, Issue]
    unblocked: list[Issue]
    blocked: list[Issue]
    problems: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Forma consumível por script/orquestrador (`--json`)."""
        return {
            "unblocked": [
                {"number": i.number, "title": i.title, "url": i.url} for i in self.unblocked
            ],
            "blocked": [
                {
                    "number": i.number,
                    "title": i.title,
                    "url": i.url,
                    "blocked_by": i.pending,
                }
                for i in self.blocked
            ],
            "problems": self.problems,
        }


# ---------------------------------------------------------------------------
# construção do grafo


def build_graph(raw_issues: list[dict[str, Any]]) -> IssueGraph:
    """Monta o grafo a partir da saída do `gh` (função pura — não toca a rede)."""
    parsed = [GhIssue.model_validate(raw) for raw in raw_issues]
    states = {gh.number: gh.state.upper() for gh in parsed}
    problems: list[str] = []

    issues: dict[int, Issue] = {}
    for gh in sorted(parsed, key=lambda g: g.number):
        blockers = _declared_blockers(gh)
        if gh.number in blockers:
            blockers.remove(gh.number)
            problems.append(f"#{gh.number} declara bloqueio por si mesma")
        pending = [n for n in blockers if states.get(n, "OPEN") == "OPEN"]
        for number in blockers:
            if number not in states:
                problems.append(f"#{gh.number} referencia issue inexistente: #{number}")
        issues[gh.number] = Issue(
            number=gh.number,
            title=gh.title,
            url=gh.url,
            state=gh.state.upper(),
            blocked_by=blockers,
            pending=pending,
        )

    problems.extend(_cycles(issues))

    open_issues = [i for i in issues.values() if i.is_open]
    return IssueGraph(
        issues=issues,
        unblocked=[i for i in open_issues if not i.pending],
        blocked=[i for i in open_issues if i.pending],
        problems=problems,
    )


def _declared_blockers(gh: GhIssue) -> list[int]:
    """União das três fontes, preservando a ordem de descoberta e sem duplicar."""
    blockers: list[int] = parse_blocked_by(gh.body)
    for related in gh.blocked_by.nodes:
        if related.number not in blockers:
            blockers.append(related.number)
    for child in gh.sub_issues.nodes:  # épico: filha aberta trava o pai
        if child.state.upper() == "OPEN" and child.number not in blockers:
            blockers.append(child.number)
    return blockers


def _cycles(issues: dict[int, Issue]) -> list[str]:
    """Ciclos entre issues abertas — nelas o bloqueio nunca se resolve sozinho.

    Ciclo que passa por issue fechada não trava ninguém e é ignorado.
    """
    graph = {
        number: {b for b in issue.pending if b in issues and issues[b].is_open}
        for number, issue in issues.items()
        if issue.is_open
    }
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as exc:
        path = " -> ".join(f"#{n}" for n in exc.args[1])
        return [f"ciclo entre issues: {path}"]
    return []


# ---------------------------------------------------------------------------
# saída


def format_report(graph: IssueGraph) -> str:
    """Relatório de texto: onda atual, bloqueadas e problemas do grafo."""
    blocks: list[str] = [
        _section(f"Desbloqueadas agora ({len(graph.unblocked)}):", graph.unblocked, False),
        _section(f"Bloqueadas ({len(graph.blocked)}):", graph.blocked, True),
    ]
    if graph.problems:
        blocks.append(
            "\n".join(
                [f"Problemas do grafo ({len(graph.problems)}):"]
                + [f"  {p}" for p in graph.problems]
            )
        )
    return "\n\n".join(blocks)


def _section(header: str, issues: list[Issue], show_blockers: bool) -> str:
    if not issues:
        return f"{header}\n  (nenhuma)"
    width = max(len(str(i.number)) for i in issues)
    lines = [header]
    for issue in issues:
        title = issue.title
        if len(title) > TITLE_WIDTH:
            title = title[: TITLE_WIDTH - 1].rstrip() + "…"
        line = f"  #{str(issue.number).ljust(width)}  {title}"
        if show_blockers:
            line += "  <- " + ", ".join(f"#{n}" for n in issue.pending)
        lines.append(line)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# coleta (único ponto de IO)

FIELDS = "number,title,url,state,body,blockedBy,subIssues"


def fetch_issues(repo: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
    """Busca todas as issues (abertas e fechadas) via `gh`."""
    cmd = ["gh", "issue", "list", "--state", "all", "--limit", str(limit), "--json", FIELDS]
    if repo:
        cmd += ["--repo", repo]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip() or "falha ao chamar o gh")
    return json.loads(result.stdout)
