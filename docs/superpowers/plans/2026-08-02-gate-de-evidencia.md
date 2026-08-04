# Gate de evidência — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fazer com que mudança de comportamento só seja aceita com artefato de execução real, via seção "Evidência" no template de PR e regra de bloqueio no `coeus-reviewer`.

**Architecture:** Duas mudanças de texto, sem código executável. Um arquivo novo (`.github/pull_request_template.md`) que o GitHub carrega automaticamente no corpo de todo PR novo, e edições cirúrgicas em três pontos do prompt do agente `coeus-reviewer` (passo 4, passo 5 e relatório final). O gate é uma convenção enunciada em dois lugares — onde o autor escreve e onde o revisor lê — não uma automação.

**Tech Stack:** Markdown. Nenhuma dependência, nenhum código Python, nenhum teste automatizado (ver "Verificação" ao final).

**Spec:** `docs/superpowers/specs/2026-08-02-gate-de-evidencia-design.md`

## Global Constraints

- Toda prosa em **pt-BR**. Em inglês apenas: nomes de arquivo, caminhos, labels, nomes de branch e prefixos de conventional commit (`feat:`, `fix:`, `docs:`).
- Cabeçalhos de seção do corpo de PR são `## Resumo` e `## Plano de teste` — nunca `## Summary` / `## Test plan`.
- **Não editar `CLAUDE.md`, `README.md` nem `docs/PLAN.md`** — são território do `coeus-tech-writer`. Os arquivos sob `docs/superpowers/` são artefatos de processo desta sessão e podem ser commitados normalmente.
- Alvo de diff do projeto: ~400 linhas. Este plano fica em ~80.
- Caminhos que **exigem** evidência (valor exato, usado nos dois arquivos): `coeus/**/*.py`, `viz/**`, `flows/*.json`.
- Caminhos **isentos** (valor exato, usado nos dois arquivos): PRs só de documentação (`docs/`, `*.md`), só de testes (`tests/**`), só de comentários/docstrings, e `.claude/agents/*`.
- Mensagens de commit terminam com o trailer `Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>`.

---

### Task 1: Template de PR com a seção Evidência

**Files:**
- Create: `.github/pull_request_template.md`

**Interfaces:**
- Consumes: nada (primeira task).
- Produces: o texto da regra de evidência (quais caminhos disparam o gate, o que vale como artefato, o que não vale). A Task 2 escreve a **mesma** regra no prompt do reviewer — as duas redações precisam concordar nos caminhos e nos critérios, senão autor e revisor operam com regras diferentes.

- [ ] **Step 1: Criar o arquivo**

Criar `.github/pull_request_template.md` com exatamente este conteúdo (a cerca externa tem **quatro** crases porque o conteúdo contém um bloco de três):

````markdown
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
OBRIGATÓRIA quando o diff toca código executável — `coeus/**/*.py`, `viz/**`
ou `flows/*.json`.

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
````

Nota para quem implementa: o bloco ```` ```text ```` vazio dentro da seção Evidência é intencional — é onde o autor cola a saída, já formatada como bloco de código.

- [ ] **Step 2: Verificar que o arquivo está no lugar certo**

Run: `git status --short .github/`
Expected: `?? .github/pull_request_template.md` (nome exato — o GitHub só reconhece `pull_request_template.md`, em `.github/`, na raiz ou em `docs/`).

- [ ] **Step 3: Verificar a estrutura do arquivo**

Run:
```bash
grep -c '^## ' .github/pull_request_template.md
grep -c '<!--' .github/pull_request_template.md
grep -c -- '-->' .github/pull_request_template.md
grep -c '^```' .github/pull_request_template.md
```
Expected, em ordem: `4` (os cabeçalhos Resumo, Plano de teste, Evidência, Issues relacionadas), `5` e `5` (cada `<!--` com seu `-->`; um comentário de topo mais um por seção), e `2` (o bloco `text` vazio abre e fecha). Contagem de `<!--` diferente da de `-->` significa comentário não fechado — o GitHub renderizaria o resto do template como texto visível no corpo de todo PR.

- [ ] **Step 4: Commit**

```bash
git add .github/pull_request_template.md
git commit -m "feat: adiciona template de PR com secao Evidencia

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: Regra de evidência no coeus-reviewer

**Files:**
- Modify: `.claude/agents/coeus-reviewer.md:69-70` (bullet **Testes** do passo 4)
- Modify: `.claude/agents/coeus-reviewer.md:84-86` (item `[bloqueante]` do passo 5)
- Modify: `.claude/agents/coeus-reviewer.md:298-305` (relatório final)

**Interfaces:**
- Consumes: da Task 1, a redação da regra — os mesmos caminhos de gatilho (`coeus/**/*.py`, `viz/**`, `flows/*.json`), a mesma lista de isenções e os mesmos critérios de artefato inválido (`0 passed`, prosa, teste sem saída).
- Produces: nada para tasks posteriores.

Atenção: os números de linha acima valem para o arquivo como está em `ab42fcd`. Localize os trechos pelo texto citado em cada step, não pela linha.

- [ ] **Step 1: Substituir a bullet Testes no passo 4**

Localizar, dentro do passo 4 (**Análise**), estas duas linhas:

```
   - **Testes:** mudanças de comportamento vêm com testes? Testes que chamam API
     real estão marcados `@pytest.mark.live`?
```

Substituir por:

```
   - **Testes e evidência:** mudanças de comportamento vêm com testes? Testes que
     chamam API real estão marcados `@pytest.mark.live`? E, principalmente: o PR
     traz **evidência de execução**?
     - **Quando exigir.** O gate dispara quando o diff toca código executável:
       `coeus/**/*.py`, `viz/**` (HTML/JS com lógica) ou `flows/*.json`. São
       **isentos** PRs só de documentação (`docs/`, `*.md`), só de testes
       (`tests/**`), só de comentários/docstrings, e os que mexem apenas em
       `.claude/agents/*`. Regra por caminho, não por juízo — o autor precisa
       conseguir contestar o veredito lendo a mesma regra.
     - **O que aceita.** Artefato de execução real na seção `## Evidência` do
       corpo do PR: trecho da saída do `pytest` com a contagem (`N passed`), log
       de `python -m coeus ...`, ou screenshot da viz.
     - **O que não aceita.** Teste novo no diff sem a saída de tê-lo rodado (é
       exatamente o buraco que este gate fecha); prosa do tipo "testei localmente
       e passou"; saída sem execução efetiva (`0 passed`, `collected 0 items`);
       saída incoerente com o diff — por exemplo, `pytest` que não menciona o
       módulo alterado.
     - **Sem válvula de escape.** Ausência de venv ou de `GEMINI_API_KEY` não
       dispensa: o caminho é criar o venv e rodar a suíte não-`live`. Não aceite
       justificativa no lugar do artefato. O merge por cima do bloqueio continua
       sendo prerrogativa do humano — o gate informa, não impõe.
     - **Você não roda nada.** Confira presença e coerência do artefato; não faça
       `gh pr checkout` para reproduzir a suíte. Reproduzir a cada review seria
       caro e esbarraria nos mesmos obstáculos (venv, API key) que originaram o
       problema.
```

- [ ] **Step 2: Adicionar o motivo de bloqueio no passo 5**

Localizar, no passo 5 (**Comentários**), estas linhas:

```
   - `[bloqueante]` — precisa ser resolvido antes do merge (bug, quebra de
     convenção declarada no CLAUDE.md, segredo exposto, teste faltando para
     mudança de comportamento).
```

Substituir por:

```
   - `[bloqueante]` — precisa ser resolvido antes do merge (bug, quebra de
     convenção declarada no CLAUDE.md, segredo exposto, teste faltando para
     mudança de comportamento, mudança de comportamento sem evidência de
     execução — passo 4).
```

- [ ] **Step 3: Registrar a evidência no relatório final**

Localizar, na seção **Relatório final**, o fim do primeiro parágrafo:

```
Mencione quantos comentários vieram com
"Instrução de IA" anexada e em quais (arquivo:linha).
```

Substituir por:

```
Mencione quantos comentários vieram com
"Instrução de IA" anexada e em quais (arquivo:linha). Para cada PR, diga também
se o gate de evidência foi exigido (o diff toca código executável?) e, se sim,
se o artefato apresentado foi considerado suficiente — e por quê, quando não foi.
```

- [ ] **Step 4: Conferir a consistência entre os dois arquivos**

Run:
```bash
grep -c 'coeus/\*\*/\*\.py' .claude/agents/coeus-reviewer.md .github/pull_request_template.md
grep -c '0 passed' .claude/agents/coeus-reviewer.md .github/pull_request_template.md
```
Expected: cada arquivo com pelo menos 1 ocorrência de cada padrão. Se algum der `0`, as duas redações da regra divergiram — corrija antes de commitar.

- [ ] **Step 5: Conferir que o resto do prompt não foi alterado**

Run: `git diff --stat .claude/agents/coeus-reviewer.md`
Expected: apenas esse arquivo, com aproximadamente 30 adições e 6 remoções. Se aparecerem outros arquivos ou um volume muito maior, algo além dos três trechos foi tocado.

- [ ] **Step 6: Commit**

```bash
git add .claude/agents/coeus-reviewer.md
git commit -m "feat: coeus-reviewer bloqueia mudanca de comportamento sem evidencia

Closes #25

Co-Authored-By: Claude Opus 5 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: Abrir o PR e provar o gate contra ele mesmo

**Files:**
- Nenhum arquivo alterado. Esta task exercita o que as Tasks 1 e 2 escreveram.

**Interfaces:**
- Consumes: o template da Task 1 e a regra da Task 2, ambos commitados.
- Produces: o PR da issue #25 e a execução do reviewer sobre ele.

- [ ] **Step 1: Confirmar que a branch está em dia com o main**

Run: `git fetch origin && git rev-list --count HEAD..origin/main`
Expected: `0`. Se for maior que zero, faça merge de `origin/main` antes de seguir — o `coeus-reviewer` bloqueia branch atrasada no passo 3 e nem chega a revisar o conteúdo.

- [ ] **Step 2: Fazer push da branch**

```bash
git push -u origin luan-vieira-er/issue-25-mudan-a-de-comportamento
```

- [ ] **Step 3: Abrir o PR usando o template recém-criado**

O template ainda não se aplica sozinho a este PR (o GitHub o carrega no formulário web; via `gh pr create --body` o corpo é o que você passar). Escreva o corpo seguindo o template, com as quatro seções. A seção Evidência declara a isenção:

```
## Evidência

Isento pela própria regra: o diff toca apenas `.github/` e `.claude/agents/`,
nenhum dos caminhos que disparam o gate (`coeus/**/*.py`, `viz/**`,
`flows/*.json`). Este PR é o caso de controle da regra de isenção — se o
coeus-reviewer bloqueá-lo por falta de evidência, a isenção está escrita errada.
```

Abrir com `gh pr create --title "..." --body "..." --draft`.

- [ ] **Step 4: Rodar o coeus-reviewer sobre o PR**

Invocar o subagente `coeus-reviewer` (Agent tool, `subagent_type: coeus-reviewer`) passando o número do PR.

Expected: o reviewer **não** levanta `[bloqueante]` por falta de evidência, e o relatório final registra explicitamente que o gate não foi exigido porque o diff não toca código executável. Qualquer outro resultado é falha desta entrega, não do PR: volte à Task 2 e corrija a redação da isenção.

- [ ] **Step 5: Colar a execução do reviewer no PR**

Comentar no PR (`gh pr comment`) com o trecho do relatório do reviewer que mostra o veredito sobre o gate. É a evidência de que o gate funciona — a única evidência de execução que esta entrega pode produzir, já que não há código executável nela.

---

## Verificação

Não há teste automatizado neste plano, e isso é uma decisão, não uma omissão: a entrega inteira são dois arquivos de texto que ninguém importa nem executa. Um teste que fizesse `assert "## Evidência" in open(".github/pull_request_template.md").read()` verificaria a existência da string, não o comportamento do gate — e o comportamento aqui é o de um agente lendo um prompt, que só se observa executando o agente.

A verificação real é a Task 3: o gate rodando sobre o primeiro PR sujeito a ele.

## Ordem e dependências

Task 1 → Task 2 → Task 3, estritamente sequencial. A Task 2 precisa da redação da Task 1 para não divergir; a Task 3 precisa das duas commitadas.
