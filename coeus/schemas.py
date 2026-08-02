"""Modelos Pydantic do Coeus — o contrato entre o modelo e o pipeline."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

PremiseKind = Literal["axiom", "definition", "claim", "inference"]


class Premise(BaseModel):
    id: str = Field(description="ID no formato <slug-do-doc>-p<página>-<seq>, ex.: etica-p12-3")
    text: str = Field(description="A premissa, autocontida: compreensível sem ler a página")
    kind: PremiseKind = Field(
        description="axiom (assumida sem prova) | definition (define conceito) | "
        "claim (afirmação defendida) | inference (conclusão derivada)"
    )
    page: int = Field(description="Página de origem (1-indexada)")
    concepts: list[str] = Field(
        default_factory=list, description="1 a 5 conceitos-chave, em minúsculas"
    )
    related_to: list[str] = Field(
        default_factory=list,
        description="IDs de premissas ANTERIORES das quais esta depende, que reforça ou contradiz",
    )


class PageExtraction(BaseModel):
    premises: list[Premise] = Field(
        description="Todas as premissas da página; vazio se a página não contém premissas"
    )
    updated_context: str = Field(
        description="Resumo denso e atualizado do documento até aqui, incorporando esta página "
        "sem descartar informação dos resumos anteriores"
    )
