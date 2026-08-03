# Coeus — Plano de Implementação

> Coeus (Céos), o titã grego da sabedoria e da inteligência inquisitiva.
> Pipeline que lê documentos (PDF, .txt, .md) página a página, extrai **premissas**
> estruturadas via Gemini API sem perder o contexto do documento, e as visualiza como um
> grafo 3D de conexões. As premissas serão usadas futuramente para derivar novas teorias.

## Visão geral da arquitetura

```
PDF ──► [1. Leitor] ──► página é texto? ──sim──► texto extraído (PyMuPDF)
                        └──não (escaneada)──► página renderizada como imagem (visão do modelo)
                                    │
                                    ▼
        [2. Extrator Gemini] ◄── contexto acumulado do documento (caching implícito)
                                    │  devolve JSON validado (Pydantic):
                                    │  premissas + conexões + contexto atualizado
                                    ▼
        [3. Storage JSON]  data/<doc>/pages/*.json + premises.json + data/graph.json
                                    │
                                    ▼
        [4. Grafo 3D]  viz/index.html (3d-force-graph) — nós = premissas, arestas = conexões
```

### Como o contexto não se perde

A cada página, o modelo recebe:

1. **Running context** — resumo denso de tudo que já foi lido no documento;
2. **Premissas já extraídas** — lista compacta (IDs + texto curto).

Ao devolver as premissas da página, ele também devolve o contexto atualizado e as
**referências às premissas anteriores** conectadas às novas (`related_to`) — é daí que
nascem as arestas do grafo. Como o prefixo (system prompt + contexto estável) não muda,
o **caching implícito** do Gemini cobra ~10% do custo de input sobre o prefixo já visto
(best-effort: hits não são garantidos, mas o prefixo estável maximiza a chance).

### Modelo e custo (provedor trocado do Claude para o Gemini em 2026-07-30)

- **Padrão: `gemini-3.5-flash-lite`** — $0.30/M input, $2.50/M output; free tier no AI Studio.
  Escolhido para validar a ideia com custo mínimo (~7x mais barato que o plano original
  com `claude-sonnet-5`; `gemini-2.5-flash` era a primeira escolha, mas foi aposentado
  para contas novas em 2026).
- Upgrade opcional: `gemini-3.6-flash` ($1.50/$7.50) — ou volta ao Claude — se a qualidade
  das premissas precisar melhorar; troca de uma linha na config.
- Estimativa grosseira com 3.5 Flash-Lite: livro de 200 páginas mistas ≈ **< US$ 1**
  (páginas escaneadas custam mais: ~1,5–5k tokens de imagem cada; caching corta bastante).
- Toda chamada registra `usage` em log para acompanhar o gasto real.

## Fases e testes

Cada fase só começa com os testes da anterior verdes.

### Fase 0 — Setup e sanity check
- `venv` + `pip install google-genai pymupdf pydantic pytest`; estrutura de pastas;
  checagem de credencial (`GEMINI_API_KEY` no `.env`, gerada no AI Studio).
- **Teste:** `scripts/smoke.py` faz 1 chamada mínima à API e imprime o modelo da resposta.

### Fase 1 — Leitor de PDF (texto x escaneado)
- `pdf_reader.py`: por página, se o texto extraível tem < ~50 caracteres úteis, trata como
  escaneada e renderiza PNG (~150 DPI, máx. 2576px no lado maior).
- **Testes (pytest, sem API):** fixtures geradas pelos próprios testes (1 PDF de texto,
  1 só imagem, 1 misto). Verifica classificação por página, texto extraído e dimensões do PNG.

### Fase 2 — Extração de uma página isolada
- `schemas.py`: `Premise` (id, texto, tipo — axioma/definição/afirmação/inferência —, página,
  conceitos-chave, `related_to: [ids]`) e `PageExtraction` (premissas + `updated_context`).
- `extractor.py`: monta a mensagem (texto ou imagem) e chama `client.models.generate_content()`
  com `response_schema` — API garante JSON válido, Pydantic valida (`response.parsed`).
- **Testes:** unitários de schema sem API; teste `@pytest.mark.live` extrai de uma página real
  e verifica ≥1 premissa com página e IDs corretos.

### Fase 3 — Pipeline com contexto acumulado + caching
- `pipeline.py`: loop sequencial; injeta running context + premissas anteriores; persiste por
  página (retomável em caso de falha); prefixo estável (system + histórico) para o caching implícito.
- **Testes:** com API mockada, verifica que a página N recebe o contexto da N-1 e nada é
  descartado; `@pytest.mark.live` com PDF de 3 páginas encadeadas — premissas da página 3
  devem referenciar IDs da página 1; `cached_tokens` é registrado (hit implícito é best-effort,
  só gera warning se não ocorrer).

### Fase 4 — Storage JSON e grafo consolidado
- `graph.py`: varre `data/*/premises.json` e gera `data/graph.json`
  (`{nodes: [...], links: [...]}`; nós carregam documento, página, tipo).
- **Testes (sem API):** IDs únicos globais, nenhuma aresta órfã, idempotência
  (reprocessar não duplica), contagens batem com os arquivos de origem.

### Fase 5 — Visualização 3D
- `viz/graph.html` com 3d-force-graph: nós coloridos por documento, tamanho por nº de conexões,
  hover mostra o texto, clique foca e destaca vizinhos. `python -m coeus serve` para servir local.
  (`viz/index.html` é a biblioteca — inventário dos documentos processados, com link para o
  grafo e para o editor de fluxos.)
- **Teste:** carrega `graph.json` de fixture no navegador e confere que
  `Graph.graphData().nodes.length` bate com o JSON + validação visual do usuário.

### Fase 6 — Conexões entre documentos e futuro
- **Feito (2026-07-30):** arestas por similaridade semântica — `linker.py` embeda cada premissa
  (`gemini-embedding-001`, 768 dims, cache em `data/<doc>/embeddings.json`) e cria pontes
  `kind: semantic` entre documentos (corte adaptativo: piso 0.78 + só as ~15% mais fortes,
  máx. 3 por premissa) em `data/links.json`;
  `python -m coeus link` gera e mescla no grafo. No grafo global, cada documento é uma bolha
  (força de cluster por doc no viz) e as pontes aparecem em roxo.
### Fase 7 — Síntese: artigo relacionando as obras
- **Feito (2026-07-30):** `writer.py` — envia os resumos (`context.txt`) das obras + as
  N pontes semânticas mais fortes (padrão 40) e pede um artigo curto (600-1000 palavras)
  com tese própria, seções temáticas, citações de premissas por ID e uma hipótese nova na
  conclusão. `python -m coeus article [--bridges N]` -> `data/article.md`.
- Futuro: busca "quais premissas sustentam X?"; modo batch (50% de desconto) para vários
  documentos; derivação de teorias em escala (múltiplos artigos por aglomerado de pontes).
### Fase 8 — Revisão e correção do artigo (reviewer + fixer)
- **Feito (2026-07-30):** duas IAs em ciclo (prompts em `data/prompt.md`):
  - `reviewer.py` — "professor/parecerista": avalia `data/article.md` (precisão conceitual,
    coerência, objeções de banca, estilo) e salva o parecer em `data/review.md`.
    `python -m coeus review`.
  - `fixer.py` — "editor acadêmico/coautor": reescreve o artigo incorporando o parecer
    e sobrescreve `data/article.md`. `python -m coeus fix`.
  - O ciclo `review -> fix` pode ser repetido até o veredito ficar bom.

### Fase 9 — Flows: etapas como nós (entradas/saídas), editor no HTML e catálogo

**Feito (2026-08-02):** `coeus/nodes.py`, `coeus/flows.py`, `coeus/runner.py`, catálogo em
`flows/*.json`, comando `python -m coeus flow` e os endpoints `/api/nodes`, `/api/flows`,
`/api/flows/run`, `/api/runs/<id>` em `cli.py`, e o editor `viz/flows.html` — detalhamento
nas subseções abaixo. (Ordem de execução completa desta reorganização: `docs/PLAN_REORGANIZE.md`.)

Cada etapa do projeto vira um **nó** com **entradas e saídas tipadas**, que pode ser
ligado a outros nós formando um **fluxo** (DAG). Os fluxos são montados/customizados
numa tela HTML (editor visual) e ficam salvos num **catálogo**.

#### 9.1 Modelo de nó (`coeus/nodes.py`)

Um `NodeSpec` declara: `type` (identificador), `label`, `description`,
`params` (configuração estática do nó, com tipo/default/widget),
`inputs` e `outputs` (portas tipadas) e a função `run(params, inputs) -> outputs`.

Tipos de dado das portas (só portas de tipos iguais podem ser ligadas):

| Tipo    | Conteúdo                                                        |
|---------|-----------------------------------------------------------------|
| `docs`  | lista de documentos processados (`[{doc, premises_path}]`)      |
| `links` | pontes semânticas (`{path, count}` de `data/links.json`)        |
| `graph` | grafo consolidado (`{path, nodes, links}` de `data/graph.json`) |
| `text`  | texto/markdown (artigo, parecer…)                               |

Nós (mapeiam 1:1 para os módulos já existentes):

| Nó (`type`) | Params                                        | Entradas                          | Saídas         |
|-------------|-----------------------------------------------|-----------------------------------|----------------|
| `extract`   | `pdfs: list` (vazio = todos de `samples/`), `reprocess: bool` | —                 | `docs: docs`   |
| `graph`     | —                                             | `docs: docs`                      | `graph: graph` |
| `link`      | `threshold: float?`, `top_k: int`             | `docs: docs`                      | `links: links` |
| `article`   | `bridges: int`                                | `links: links`                    | `text: text`   |
| `text_source` | `source: file\|text`, `file: .md de data/`, `text: str` | —                | `text: text`   |
| `review`    | —                                             | `text: text`                      | `text: text`   |
| `fix`       | —                                             | `article: text`, `review: text`   | `text: text`   |

- `extract` com `reprocess=false` **pula** documentos que já têm `premises.json`
  (só processa os novos); com `reprocess=true` apaga `data/<slug>/` e refaz.
- Refactors mínimos para as portas serem reais (dados fluem entre nós, não só arquivos):
  `write_article` passa a devolver também o texto; `review_article(article=...)` e
  `fix_article(article=..., review=...)` aceitam o texto vindo da porta (continuam
  salvando os `.md` em `data/` como efeito colateral).

#### 9.2 Fluxos e validação (`coeus/flows.py`)

Fluxo é JSON validado por Pydantic:

```json
{
  "slug": "pipeline-completo",
  "name": "Pipeline completo",
  "description": "PDFs -> premissas -> grafo -> pontes -> artigo -> parecer -> correção",
  "nodes": [
    {"id": "n1", "type": "extract", "params": {"pdfs": [], "reprocess": false}, "x": 40,  "y": 120},
    {"id": "n2", "type": "link",    "params": {"top_k": 3},                     "x": 320, "y": 120}
  ],
  "edges": [
    {"source": "n1", "source_port": "docs", "target": "n2", "target_port": "docs"}
  ]
}
```

Validações (todas sem API): IDs únicos; arestas referenciam nós/portas existentes;
tipos das portas compatíveis; sem ciclos (DAG); no máximo 1 aresta por porta de entrada;
entradas obrigatórias conectadas; params desconhecidos rejeitados.

#### 9.3 Execução (`coeus/runner.py`)

- Ordena topologicamente e roda nó a nó, entregando as saídas de um às entradas do outro.
- Cada execução tem `run_id`; estado por nó (`pending | running | done | error` + resumo
  e erro) é persistido em `data/runs/<run_id>.json` a cada transição — a UI acompanha por polling.
- No servidor a execução roda numa **thread** (uma execução por vez; segunda tentativa
  responde 409 enquanto houver flow rodando).

#### 9.4 Catálogo de fluxos

- **Embutidos** (versionados em `flows/*.json`): `pipeline-completo` (extract → graph +
  link → article → review → fix), `so-extracao` (extract → graph) e `ciclo-de-revisao`
  (article → review → fix).
- **Do usuário**: salvos pela UI em `data/flows/*.json` (sobrepõem embutidos de mesmo slug).
- API no servidor (`python -m coeus serve`):
  - `GET /api/nodes` — specs dos nós (portas, params, defaults) para a UI montar a paleta;
  - `GET /api/flows` — catálogo (embutidos + do usuário); `GET /api/flows/<slug>` — um fluxo;
  - `POST /api/flows` — salva/atualiza fluxo do usuário (validado antes);
  - `POST /api/flows/run` — dispara execução (fluxo inline ou por slug), devolve `run_id`;
  - `GET /api/runs/<run_id>` — status ao vivo da execução.
- CLI: `python -m coeus flow <slug|arquivo.json>` roda um fluxo do catálogo no terminal.

#### 9.5 Editor visual (`viz/flows.html`)

- Canvas com os nós (arrastáveis), portas de entrada à esquerda / saída à direita,
  arestas em SVG; ligar = clicar numa porta de saída e depois numa de entrada
  (recusa tipos incompatíveis); clique na aresta remove.
- Painel lateral: paleta de nós (de `/api/nodes`), params do nó selecionado
  (ex.: multi-select dos PDFs de `samples/`, checkbox `reprocess`), catálogo
  (carregar/salvar fluxo).
- Rodar: valida no servidor, dispara e mostra o status pintado em cada nó
  (pendente/rodando/ok/erro) via polling de `/api/runs/<id>`.
- Link para o editor na toolbar de `viz/index.html`.

#### 9.6 Testes (pytest, sem API)

- Validação de fluxo: ciclo, aresta órfã, tipos incompatíveis, entrada obrigatória solta.
- Runner com nós fake: ordem topológica respeitada; saída de um nó chega como entrada
  do seguinte; erro num nó marca dependentes como não executados; `data/runs/` reflete
  as transições.
- Catálogo: embutidos carregam; salvar/recarregar fluxo do usuário é idempotente;
  fluxo do usuário sobrepõe embutido de mesmo slug.
- `extract`: `reprocess=false` pula documento pronto; `reprocess=true` refaz (client mockado).

### Fase 10 — Agendamento dos agentes (coeus-tech-writer e coeus-reviewer)

Rodar os dois agentes automaticamente, sem disparo manual:

- **Periodicidade (igual para os dois):** a cada **30 minutos**, das **09:00 às 18:00**.
- **coeus-tech-writer:** verifica o delta de commits desde a última execução e
  sincroniza a documentação (branches `docs/<assunto>` + PRs em draft, promovidos a
  ready pelo próprio agente quando nenhum PR de código aberto toca a área). Sem
  delta, só atualiza o estado e encerra.
- **coeus-reviewer:** varre os PRs abertos e revisa os que ainda não revisou (ou que
  receberam commits novos), aplicando as labels `review:aprovado`/`review:bloqueado`;
  também cruza issues abertas com PRs mergeados, fechando as resolvidas por referência
  explícita, e abre issue (label `review:melhoria`) para achados não-bloqueantes com
  impacto real. Sem PR novo/alterado, pula a etapa de review mas ainda roda a
  varredura de issues (passo 9).
- **Mecanismo:** a definir — candidatos: agendador do Claude Code (cron de sessões
  headless), Task Scheduler do Windows chamando `claude -p`, ou GitHub Actions com
  schedule. Requisitos: `gh` autenticado no ambiente de execução e execuções
  concorrentes proibidas (uma instância por agente por vez).
- O merge de PRs de documentação (`docs/*`) sem bloqueantes é feito pelo próprio
  `coeus-reviewer` (tira do draft e mergeia sozinho); para PRs de código (`feat/*`,
  `fix/*` etc.) o merge continua sendo **etapa humana**.

Testes/aceite: duas execuções consecutivas sem mudanças no repo não geram commit,
PR nem comentário duplicado (idempotência); execução fora da janela 09–18 não dispara.

## Estrutura de pastas

Estrutura atual detalhada (módulo a módulo): ver "Estrutura planejada" em `CLAUDE.md`.
Resumo:

```
coeus/
├── coeus/                 # pdf_reader, text_reader, extractor, schemas, pipeline, graph,
│                          # linker, writer, reviewer, fixer, library, nodes, flows, runner, cli
├── flows/                 # catálogo de fluxos embutidos (*.json)
├── viz/                   # index.html (biblioteca), graph.html (grafo 3D), flows.html (editor)
├── docs/PLAN.md           # este arquivo
├── samples/               # documentos do usuário para teste (PDF, .txt, .md)
├── data/                  # saída do pipeline (gitignored)
└── tests/
```
