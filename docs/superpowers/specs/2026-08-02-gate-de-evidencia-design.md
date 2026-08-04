# Gate de evidência — design

**Issue:** [#25](https://github.com/luan-vieira-er/coeus/issues/25) (épico [#17](https://github.com/luan-vieira-er/coeus/issues/17), Horizonte 2)
**Data:** 2026-08-02

## Problema

O agente reporta sucesso com facilidade. Caso real: um ajuste no `fixer.py` foi
entregue sem que os testes tivessem sido executados — não havia venv no worktree.
A falha foi reportada honestamente, mas nada no fluxo *obrigava* a evidência: o PR
podia afirmar "os testes passam" em prosa e seguir para o merge.

Falta um gate que separe "escrevi um teste" de "rodei e vi passar".

## Objetivo

Mudança de comportamento só é aceita acompanhada de artefato de execução real.
PR que não traz esse artefato é bloqueado pelo `coeus-reviewer`.

## Escopo

1. Seção **Evidência** num template de PR novo (`.github/pull_request_template.md`).
2. Regra de bloqueio por falta de evidência no `coeus-reviewer`
   (`.claude/agents/coeus-reviewer.md`).

Fora do escopo: validação automatizada via GitHub Actions (o repositório não tem
CI hoje; seria a primeira Action do projeto e um escopo bem maior) e a atualização
do `CLAUDE.md`, que é território do `coeus-tech-writer`.

## Decisões

### O que conta como evidência

Apenas artefato produzido por **execução real**:

- trecho da saída do `pytest`, com a contagem (`N passed`);
- log de execução do CLI (`python -m coeus ...`);
- screenshot da visualização, para mudanças em `viz/`.

Teste novo no diff, sozinho, **não** é evidência. Foi exatamente esse o buraco do
caso do `fixer.py`: o teste existia como código e nunca havia rodado. Prosa do tipo
"testei localmente e passou" também não conta — o artefato é a saída, não a
afirmação sobre ela.

### Quando a evidência é exigida

Regra objetiva por caminho de arquivo, para que qualquer pessoa consiga contestar
o veredito sem depender do juízo do agente.

**Exige evidência** quando o diff toca código executável:

- `coeus/**/*.py`
- `viz/**` (HTML/JS com lógica)
- `flows/*.json`

**Isento:**

- PRs só de documentação (`docs/`, `*.md`, `README`);
- PRs só de testes (`tests/**`);
- mudanças só em comentários e docstrings;
- `.claude/agents/*` e outros arquivos de configuração de agente.

### Sem válvula de escape

Falta de evidência é `[bloqueante]`, sem exceção automática. "Não havia venv no
worktree" e "não tenho `GEMINI_API_KEY`" são obstáculos a resolver (criar o venv,
rodar a suíte não-`live`), não justificativas — abrir um campo "por que não há
evidência" no template transformaria a exceção na regra.

O gate informa, não impõe: o humano continua podendo mergear por cima da label
`review:bloqueado` quando julgar necessário.

### Profundidade da verificação

O reviewer confere **presença e coerência**, e não roda nada:

- a seção Evidência traz artefato de execução, não prosa;
- o artefato cobre a mudança do diff — saída de `pytest` que não menciona o módulo
  alterado não conta;
- a execução de fato aconteceu — `0 passed` ou `collected 0 items` não conta.

Reproduzir a suíte a cada review seria caro, lento e esbarraria nos mesmos
obstáculos (venv, API key) que originaram a issue.

## Componentes

### `.github/pull_request_template.md` (novo)

Corpo padrão em pt-BR com os cabeçalhos que o `CLAUDE.md` já fixa (`## Resumo`,
`## Plano de teste`), mais `## Evidência` e `## Issues relacionadas`. Cada seção
carrega um comentário HTML explicando o que preencher; o da Evidência enuncia a
regra completa (quando é obrigatória, o que vale como artefato, o que não vale),
para que o autor conheça a exigência antes de abrir o PR — e não ao ser bloqueado.

### `.claude/agents/coeus-reviewer.md` (edição)

- **Passo 4 (Análise):** a bullet *Testes* passa a *Testes e evidência* e recebe a
  regra de gatilho por caminho, os critérios de aceitação do artefato e a instrução
  explícita de não executar nada.
- **Passo 5 (Comentários):** a lista de motivos de `[bloqueante]` ganha "mudança de
  comportamento sem evidência de execução".
- **Relatório final:** uma linha por PR indicando se a evidência foi exigida e se
  foi considerada suficiente.

## Verificação

Não há código Python novo, logo não há teste unitário a escrever. O gate se prova
em si mesmo: o `coeus-reviewer` é executado sobre o PR desta issue e a saída da
execução vai na seção Evidência do próprio PR.

Além disso, este PR é o primeiro caso de controle da regra de isenção — toca apenas
`.github/` e `.claude/agents/`, portanto **não** exige evidência de execução de
código. Se o reviewer bloqueá-lo por falta de evidência, a regra de isenção está
escrita errada.

## Riscos

- **Falso positivo em PR misto** (código + docs no mesmo PR): o gatilho por caminho
  dispara e a evidência passa a ser exigida. É o comportamento desejado — o pedaço
  de código continua sendo mudança de comportamento.
- **Evidência colada de outra execução** (artefato real, mas de outro código): a
  checagem de coerência com o diff mitiga parcialmente; contra má-fé deliberada
  nenhum gate barato resolve.
