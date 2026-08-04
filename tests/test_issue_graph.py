"""Grafo de dependências entre issues: parsing do `blockedBy`, onda e validação de DAG."""

from __future__ import annotations

from coeus.issue_graph import build_graph, format_report, parse_blocked_by


def _raw(
    number: int,
    *,
    title: str = "",
    state: str = "OPEN",
    body: str = "",
    blocked_by: tuple[int, ...] = (),
    sub_issues: tuple[tuple[int, str], ...] = (),
) -> dict:
    """Issue no formato devolvido por `gh issue list --json`."""
    return {
        "number": number,
        "title": title or f"Issue {number}",
        "url": f"https://github.com/o/r/issues/{number}",
        "state": state,
        "body": body,
        "blockedBy": {
            "nodes": [{"number": n, "state": "OPEN"} for n in blocked_by],
            "totalCount": len(blocked_by),
        },
        "subIssues": {
            "nodes": [{"number": n, "state": s} for n, s in sub_issues],
            "totalCount": len(sub_issues),
        },
    }


# ---------------------------------------------------------------------------
# parsing do campo no corpo


def test_travessao_significa_sem_dependencia():
    assert parse_blocked_by("## Dependências\n\nblockedBy: —\n") == []


def test_extrai_numero_ignorando_a_prosa_da_linha():
    body = "blockedBy: #20 (template de issue — o campo nasce lá)"
    assert parse_blocked_by(body) == [20]


def test_soma_varias_linhas_e_varios_numeros_na_mesma_linha():
    body = "blockedBy: #16 (Horizonte 1), #17\nalgo no meio\nblockedBy: #18\n"
    assert parse_blocked_by(body) == [16, 17, 18]


def test_ignora_o_campo_dentro_de_comentario_html():
    body = (
        "<!--\n"
        "Use exatamente o formato blockedBy: #12 (uma por linha).\n"
        "-->\n"
        "blockedBy: —\n"
    )
    assert parse_blocked_by(body) == []


def test_corpo_sem_o_campo_nao_declara_dependencia():
    assert parse_blocked_by("## Problema\n\nqualquer coisa #42 no meio do texto") == []


def test_aceita_variacoes_de_caixa_e_espaco():
    assert parse_blocked_by("Blocked by: #7") == [7]


# ---------------------------------------------------------------------------
# onda: quem está desbloqueado agora


def test_bloqueador_fechado_libera_a_issue():
    graph = build_graph([_raw(1, state="CLOSED"), _raw(2, body="blockedBy: #1")])
    assert [i.number for i in graph.unblocked] == [2]
    assert graph.blocked == []


def test_bloqueador_aberto_mantem_a_issue_bloqueada():
    graph = build_graph([_raw(1), _raw(2, body="blockedBy: #1")])
    assert [i.number for i in graph.unblocked] == [1]
    assert [(i.number, i.pending) for i in graph.blocked] == [(2, [1])]


def test_issue_fechada_fica_fora_das_duas_listas():
    graph = build_graph([_raw(1, state="CLOSED"), _raw(2, state="CLOSED")])
    assert graph.unblocked == []
    assert graph.blocked == []


def test_onda_sai_ordenada_por_numero():
    graph = build_graph([_raw(9), _raw(3), _raw(5)])
    assert [i.number for i in graph.unblocked] == [3, 5, 9]


# ---------------------------------------------------------------------------
# épicos: sub-issue aberta bloqueia o pai


def test_epico_fica_bloqueado_por_sub_issue_aberta():
    graph = build_graph(
        [_raw(17, sub_issues=((23, "OPEN"), (24, "CLOSED"))), _raw(23), _raw(24, state="CLOSED")]
    )
    assert [(i.number, i.pending) for i in graph.blocked] == [(17, [23])]
    assert [i.number for i in graph.unblocked] == [23]


def test_epico_libera_quando_todas_as_sub_issues_fecham():
    graph = build_graph(
        [_raw(17, sub_issues=((23, "CLOSED"),)), _raw(23, state="CLOSED")]
    )
    assert [i.number for i in graph.unblocked] == [17]


# ---------------------------------------------------------------------------
# união das fontes


def test_une_relacao_nativa_e_corpo_sem_duplicar():
    graph = build_graph(
        [_raw(1), _raw(2), _raw(3, body="blockedBy: #1, #2", blocked_by=(1,))]
    )
    assert graph.issues[3].blocked_by == [1, 2]


# ---------------------------------------------------------------------------
# validação de DAG


def test_ciclo_vira_problema_e_tira_as_duas_da_onda():
    graph = build_graph([_raw(1, body="blockedBy: #2"), _raw(2, body="blockedBy: #1")])
    assert graph.unblocked == []
    assert any("ciclo" in p for p in graph.problems)
    assert any("#1" in p and "#2" in p for p in graph.problems)


def test_bloqueador_inexistente_vira_problema_e_segue_bloqueando():
    graph = build_graph([_raw(1, body="blockedBy: #999")])
    assert graph.unblocked == []
    assert [(i.number, i.pending) for i in graph.blocked] == [(1, [999])]
    assert any("#999" in p for p in graph.problems)


def test_auto_referencia_vira_problema_e_nao_bloqueia():
    graph = build_graph([_raw(1, body="blockedBy: #1")])
    assert [i.number for i in graph.unblocked] == [1]
    assert any("si mesma" in p for p in graph.problems)


# ---------------------------------------------------------------------------
# saídas


def test_relatorio_de_texto_lista_as_secoes():
    graph = build_graph([_raw(1, title="Primeira"), _raw(2, body="blockedBy: #1")])
    report = format_report(graph)
    assert "Desbloqueadas agora (1):" in report
    assert "#1  Primeira" in report
    assert "Bloqueadas (1):" in report
    assert "<- #1" in report
    assert "Problemas do grafo" not in report  # seção some quando não há problemas


def test_relatorio_de_texto_mostra_os_problemas():
    graph = build_graph([_raw(1, body="blockedBy: #999")])
    assert "Problemas do grafo (1):" in format_report(graph)


def test_json_expoe_onda_bloqueadas_e_problemas():
    graph = build_graph([_raw(1, title="Primeira"), _raw(2, body="blockedBy: #1")])
    data = graph.to_dict()
    assert data["unblocked"] == [
        {"number": 1, "title": "Primeira", "url": "https://github.com/o/r/issues/1"}
    ]
    assert data["blocked"] == [
        {
            "number": 2,
            "title": "Issue 2",
            "url": "https://github.com/o/r/issues/2",
            "blocked_by": [1],
        }
    ]
    assert data["problems"] == []
