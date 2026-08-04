<!--
Corpo de PR do Coeus. Preencha as quatro seções e apague os comentários.

A seção "Evidência" é um gate: PR de mudança de comportamento sem artefato de
execução é bloqueado pelo coeus-reviewer. Leia o comentário daquela seção antes
de abrir o PR — a exigência é conhecida de antemão, não uma surpresa na review.
-->

## Resumo

<!-- O que muda e por quê, em poucas linhas. Contexto suficiente para quem
     não acompanhou a implementação. -->

## Plano de teste

<!-- Como esta mudança foi (ou deve ser) verificada: comandos rodados,
     cenários cobertos, o que ficou de fora. -->

## Evidência

<!--
OBRIGATÓRIA quando o diff toca código executável — `coeus/**/*.py`,
`scripts/**/*.py`, `viz/**` ou `flows/*.json`.

ISENTOS: PRs só de documentação (`docs/`, `*.md`), só de testes (`tests/**`),
só de comentários/docstrings, e `.claude/agents/*`.

Cole aqui o artefato de uma EXECUÇÃO REAL:
- trecho da saída do `pytest`, incluindo a contagem (`N passed`);
- log de execução do CLI (`python -m coeus ...`);
- screenshot da visualização, para mudanças em `viz/`.

NÃO conta como evidência:
- teste novo no diff sem a saída de tê-lo rodado — o que vale é a prova de que
  rodou, não a existência do arquivo;
- prosa do tipo "testei localmente e passou";
- saída sem execução efetiva (`0 passed`, `collected 0 items`);
- saída que não menciona o módulo alterado.

Não há campo de justificativa: falta de venv ou de `GEMINI_API_KEY` é obstáculo
a resolver (criar o venv, rodar a suíte não-`live`), não motivo de dispensa.
-->

```text

```

## Issues relacionadas

<!-- Use `closes #N` / `fixes #N` para as issues que este PR resolve;
     mencione sem palavra-chave as apenas relacionadas. -->
