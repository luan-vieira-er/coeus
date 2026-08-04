# Coeus

**Coeus** (Céos, o titã grego da sabedoria) lê documentos (PDF, .txt, .md) página a página,
extrai **premissas** estruturadas via LLM — sem perder o contexto acumulado do documento —,
cria pontes semânticas entre documentos e visualiza tudo como um grafo 3D de conexões. A
partir das pontes mais fortes, também gera (e revisa) um artigo de síntese relacionando as
obras. As etapas do pipeline podem ser combinadas livremente num **editor visual de fluxos**.

Plano detalhado, fases e critérios de aceite: [`docs/PLAN.md`](docs/PLAN.md) (arquitetura
de flows/nós na Fase 9) e [`docs/PLAN_REORGANIZE.md`](docs/PLAN_REORGANIZE.md) (reorganização
em nós, etapa a etapa).

## Como funciona

```
PDF ──► [Leitor] ──► página é texto? ──sim──► texto extraído (PyMuPDF)
                     └──não (escaneada)──► página renderizada como imagem (visão do modelo)
.txt/.md ──► [Leitor] ──► fatiado em blocos de ~3k caracteres (kind=text)
                                 │
                                 ▼
     [Extrator Gemini] ◄── contexto acumulado do documento (caching implícito)
                                 │  devolve premissas + conexões + contexto atualizado
                                 ▼
     [Storage JSON]  data/<doc>/pages/*.json + premises.json + data/graph.json
                                 │
              ┌──────────────────┼───────────────────┐
              ▼                  ▼                    ▼
     [Pontes semânticas]   [Grafo 3D]           [Artigo → parecer → correção]
     data/links.json       viz/graph.html       data/article.md / review.md
```

Cada chamada ao modelo recebe o **running context** do documento (resumo do que já foi
lido) e as premissas já extraídas, e devolve — além das novas premissas — o contexto
atualizado e as referências (`related_to`) às premissas anteriores conectadas. Como o
prefixo (system prompt + contexto estável) não muda, o **caching implícito** do Gemini
reduz o custo do input já visto (best-effort).

## Instalação

Requer Python 3.11+.

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (no Linux/macOS: source .venv/bin/activate)
pip install -e .
pip install pytest            # para rodar os testes
```

Copie `.env.example` para `.env` e preencha `GEMINI_API_KEY` (chave gratuita em
https://aistudio.google.com/apikey). Coloque os documentos a processar (PDF, .txt ou .md)
em `samples/`.

## Uso rápido

```bash
python -m coeus extract samples/meu-arquivo.pdf   # extrai premissas de um documento (PDF, .txt ou .md)
python -m coeus graph                              # consolida data/*/premises.json em data/graph.json
python -m coeus link                               # cria pontes semânticas entre documentos
python -m coeus article                            # gera data/article.md a partir das pontes
python -m coeus review                              # gera data/review.md (parecer crítico)
python -m coeus fix                                 # reescreve data/article.md incorporando o parecer
python -m coeus flow pipeline-completo              # roda um fluxo do catálogo de ponta a ponta
python -m coeus serve                               # abre a visualização local (porta 8347)
```

`python -m coeus flow --list` lista o catálogo de fluxos disponíveis. `python -m coeus <comando> -h`
mostra as opções de cada comando (ex.: `extract --slug`, `link --threshold/--top-k`,
`article --bridges`).

## Fluxos (nós e editor visual)

Cada etapa do pipeline é um **nó** com entradas/saídas tipadas (`docs`, `links`, `graph`,
`text`), que pode ser ligado a outros nós formando um **fluxo** (DAG):

| Nó (`type`)   | Params                                                  | Entradas                        | Saídas         |
|---------------|----------------------------------------------------------|----------------------------------|----------------|
| `extract`     | `pdfs` (vazio = todos de `samples/`: PDF, .txt, .md), `reprocess` | —                       | `docs`         |
| `graph`       | —                                                         | `docs`                           | `graph`        |
| `link`        | `threshold`, `top_k`                                     | `docs`                           | `links`        |
| `article`     | `bridges`                                                 | `links`                          | `text`         |
| `text_source` | `source` (`file`\|`text`), `file` (.md de `data/`), `text` | —                              | `text`         |
| `review`      | —                                                         | `text`                           | `text`         |
| `fix`         | —                                                         | `article` (`text`), `review` (`text`) | `text`   |

Catálogo embutido em `flows/*.json`: `pipeline-completo` (extract → graph + link →
article → review → fix), `so-extracao` (extract → graph) e `ciclo-de-revisao`
(lê o artigo salvo → parecer → correção). Fluxos salvos pela UI ficam em `data/flows/`
e sobrepõem embutidos de mesmo slug.

Com `python -m coeus serve` rodando, o editor fica em `viz/flows.html`: arraste nós da
paleta, ligue as portas, rode e acompanhe o status de cada nó (pendente/rodando/ok/erro).

## Visualização

- `viz/index.html` — biblioteca: inventário dos documentos processados e PDFs pendentes.
- `viz/graph.html` — grafo 3D (`3d-force-graph`) de todas as premissas e conexões.
- `viz/flows.html` — editor visual de fluxos.

## Custo aproximado

Modelo padrão: `gemini-3.5-flash-lite` ($0.30/M tokens de input, $2.50/M de output; free
tier no AI Studio). Estimativa grosseira: um livro de 200 páginas mistas (texto +
escaneadas) custa **< US$ 1**; páginas escaneadas custam mais (~1,5–5k tokens de imagem
cada). Toda chamada registra `usage` (tokens de input/output/cache) em log.

## Testes

```bash
pytest                 # suíte completa, sem chamadas reais à API
pytest -m live          # inclui os testes que chamam a API de verdade (precisa de GEMINI_API_KEY)
```

## Fluxo de trabalho

O trabalho no Coeus é organizado em issues executáveis, PRs pequenos e dois agentes
dedicados. As convenções abaixo valem para qualquer contribuição — humana ou de agente.

**1. Issue = prompt autocontido.** Toda issue nova nasce do template
[`.github/ISSUE_TEMPLATE/tarefa.md`](.github/ISSUE_TEMPLATE/tarefa.md): problema e porquê,
escopo, fora do escopo, comportamento esperado, arquivos afetados, critérios de aceite,
cenários de teste, dependências (`blockedBy: #N`) e rollout. Quem pega a issue não deveria
precisar perguntar nada para começar. Regras de higiene embutidas no template: teste anda
junto com a entrega (nunca uma issue só de testes), mudança de schema anda junto com a
migração, nada de issue "foundation" (toda issue entrega comportamento observável).

**2. Main sempre fresco.** Todo trabalho novo nasce de um `origin/main` recém-buscado.
No início da sessão — e de novo antes do primeiro commit, se o main andou:

```bash
git fetch origin
git merge origin/main        # ou: git rebase origin/main
```

Branch atrás do main é apontada pelo `coeus-reviewer` como `[bloqueante]`, antes de
qualquer outra revisão.

**3. PR de ~400 linhas.** PR não trivial mira ~400 linhas de diff (adições + remoções).
Issue que claramente não cabe nesse alvo é quebrada em issues menores **antes** de começar
a implementação, encadeadas via `blockedBy`. O alvo é heurística, não teto: volume
mecânico (lockfiles, dados em `data/`, renomeações em massa) não conta. PR muito acima do
alvo recebe `[sugestão]` pedindo quebra — nunca bloqueio.

**4. Evidência de execução no PR.** PR que toca código executável (`coeus/**/*.py`,
`scripts/**/*.py`, `viz/**`, `flows/*.json`) preenche a seção `## Evidência` do
[template de PR](.github/pull_request_template.md) com o artefato de uma execução real
(saída do `pytest` com a contagem, log de `python -m coeus ...`, ou screenshot da viz) —
prosa sem execução não conta. Isento: PR só de documentação, testes, comentários/docstrings,
ou que só toca `.claude/agents/*`. Sem venv ou `GEMINI_API_KEY`? O caminho é criar o venv e
rodar a suíte não-`live`, não pular a evidência.

**Agentes.** A revisão de PRs é do [`coeus-reviewer`](.claude/agents/coeus-reviewer.md),
que comenta por severidade (`[bloqueante]`/`[sugestão]`/`[nit]`/`[pergunta]`) e conclui com
a label `review:aprovado` ou `review:bloqueado` — o merge é etapa humana, exceto em PRs de
documentação (branch `docs/*`) sem bloqueantes. A documentação (`README.md`, `CLAUDE.md`,
`docs/`) é mantida pelo [`coeus-tech-writer`](.claude/agents/coeus-tech-writer.md) em
commits e PRs próprios: sessões de implementação cuidam de código e testes (docstrings e
comentários inclusos), não dos docs.

Detalhes e o restante das convenções (idioma, IDs de premissa, validação Pydantic, marca
`@pytest.mark.live`) estão em [`CLAUDE.md`](CLAUDE.md).

## Estrutura de pastas

Ver "Estrutura planejada" em [`CLAUDE.md`](CLAUDE.md) para a lista módulo a módulo.

## Abrir no VS Code

1. Abra a pasta do repositório (`File > Open Folder...`).
2. Instale as extensões **Python** e **Pylance** (recomendadas).
3. Crie o `.venv` e instale as dependências como na seção [Instalação](#instalação).
4. Selecione o interpretador: `Ctrl+Shift+P` → `Python: Select Interpreter` →
   escolha `.venv\Scripts\python.exe` (Windows) ou `.venv/bin/python` (Linux/macOS).
5. Rode os comandos de [Uso rápido](#uso-rápido) e [Testes](#testes) no terminal integrado.

## Abrir no Orca

Este repositório é trabalhado com o Orca (ferramenta interna de orquestração de
worktrees/terminais usada pela equipe). Para começar uma tarefa isolada a partir de um
`origin/main` recém-buscado (convenção "Main sempre fresco" — ver [`CLAUDE.md`](CLAUDE.md)):

```powershell
orca worktree create --repo name:coeus --name <nome-da-tarefa>
```

Isso cria um worktree novo a partir de `origin/main`. Para abrir um terminal nele e rodar
o setup:

```powershell
orca terminal create --worktree active --command "python -m venv .venv; .venv\Scripts\Activate.ps1; pip install -e ."
```

Depois disso, os comandos de [Uso rápido](#uso-rápido) e [Testes](#testes) funcionam iguais.
Use `orca worktree current` para confirmar em qual worktree/branch você está e
`orca file open-changed --mode diff` para revisar o que foi alterado antes de commitar.

## Skills recomendadas (Claude Code)

Este repositório é trabalhado com Claude Code. Plugins habilitados:

- **`superpowers`** — coleção de skills de processo (TDD, revisão de plano, debugging
  sistemático etc.). Os subagentes `coeus-reviewer` e `coeus-tech-writer` (ver
  `.claude/agents/`) já invocam as skills do plugin relevantes ao escopo deles: o
  `coeus-tech-writer` usa `verification-before-completion`, `finishing-a-development-branch`
  e `using-git-worktrees`; o `coeus-reviewer` usa `verification-before-completion`.
- **`frontend-design`** — direção visual para as páginas em `viz/` (grafo 3D, editor de
  fluxos).

Instalado mas **desabilitado** hoje — habilite se o seu fluxo de trabalho se beneficiar:

- **`hookify`** — cria hooks a partir de regras em markdown; útil para reforçar
  automaticamente convenções do projeto (ex.: impedir que sessões de implementação editem
  `CLAUDE.md`/`docs/**`, tarefa que é do `coeus-tech-writer`).

Skills nativas (sem plugin, já disponíveis) úteis neste projeto:

- **`simplify`** — revisão de simplificação/reuso do código alterado.
- **`security-review`** — revisão de segurança do diff pendente (relevante porque o
  projeto lida com chave de API em `.env`).
- **`run`** — sobe a visualização (`python -m coeus serve`) para conferir uma mudança na
  prática.

Recomendados para instalar depois, se fizer sentido (`claude plugin install
<nome>@claude-plugins-official`):

- **`pyright-lsp`** — type checking/intelligence para Python.
- **`feature-dev`** — workflow de exploração/arquitetura/revisão de qualidade, útil ao
  atacar a Fase 10 do plano (agendamento automático de `coeus-tech-writer`/`coeus-reviewer`
  — ver `docs/PLAN.md`) ou qualquer feature nova de maior escopo.

**Não instalar** `code-review`, `pr-review-toolkit` ou `claude-md-management`: esses
plugins duplicam o que `coeus-reviewer` e `coeus-tech-writer` já fazem com as convenções
específicas deste projeto — rodar os dois geraria reviews/edições de documentação
conflitantes.
