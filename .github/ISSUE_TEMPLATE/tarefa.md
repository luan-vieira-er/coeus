---
name: Tarefa
about: Issue executável e autocontida — serve de prompt completo para quem implementa (humano ou agente)
title: ""
labels: ""
---

<!--
TÍTULO: verbo no imperativo + objeto
(ex.: "Adicionar suporte a .txt no pdf_reader").

REGRAS DE HIGIENE (convenção do projeto — leia antes de abrir a issue):

1. Teste junto: os cenários de teste fazem parte DESTA issue. Nunca abra uma
   issue separada só para testes.
2. Migration + schema juntos: mudança de schema/modelo e a migração de dados
   correspondente andam na mesma issue.
3. Nada de issue "foundation": toda issue entrega comportamento observável.
   Se a fundação é necessária, ela entra como parte da issue que a usa.
4. 1 issue = 1 PR revisável: se o escopo não cabe num PR de ~400 linhas,
   quebre em issues menores ANTES de começar (encadeadas via blockedBy).

Uma issue bem escrita é um prompt autocontido: quem pega a issue não deveria
precisar perguntar nada para começar. Apague os comentários ao preencher.
-->

## Problema e porquê

<!-- Que dor/limitação existe hoje e por que vale resolver agora.
     Contexto suficiente para alguém que não participou da discussão. -->

## Escopo

<!-- O que ESTA issue entrega. Liste itens concretos e verificáveis. -->

-

## Fora do escopo

<!-- O que deliberadamente NÃO entra — evita o PR crescer além do combinado.
     Se algo daqui virar necessidade, é outra issue. -->

-

## Comportamento esperado

<!-- Como o sistema se comporta depois da mudança, do ponto de vista de quem
     usa (CLI, API, viz). Antes/depois quando ajudar. -->

## Módulos/arquivos afetados

<!-- Caminhos prováveis (ex.: `coeus/pipeline.py`, `viz/graph.html`).
     Orienta quem implementa e dimensiona a revisão. -->

-

## Critérios de aceite

<!-- Condições objetivas para considerar a issue concluída.
     Cada item deve ser verificável (comando, tela, arquivo gerado). -->

- [ ]

## Cenários de teste

<!-- Casos que os testes desta entrega cobrem (unitários e, se aplicável,
     `@pytest.mark.live`). Teste faz parte desta issue — nunca de outra. -->

- [ ]

## Dependências

<!-- Issues que bloqueiam esta. Use exatamente o formato `blockedBy: #N`
     (uma por linha); se não há bloqueio, use `blockedBy: —`. -->

blockedBy: —

## Rollout / kill switch

<!-- Preencher quando a mudança for arriscada (toca dados em `data/`, muda
     formato de saída, altera chamadas à API paga). Como ativar gradualmente
     e como desligar rápido (flag de config, variável de ambiente, revert
     simples). Se não se aplica, escreva "N/A". -->

N/A
