# PLAN_REORGANIZE — de pipeline fixo a organizador de fluxos de IA

> **Objetivo:** reposicionar o Coeus como um **organizador de fluxos de IA bem simples**:
> as etapas já existentes (extrair premissas, montar grafo, criar pontes, escrever artigo,
> revisar, corrigir) viram **nós** com entradas/saídas tipadas, que o usuário liga num
> **fluxo** (DAG) por uma tela visual — servindo para gerar grafos que unem premissas de
> **documentos (PDF) ou textos**.
>
> Detalhamento técnico da arquitetura de flows: `docs/PLAN.md`, Fase 9.
> Este arquivo organiza a **ordem de execução**, o que muda em cada arquivo e o critério
> de aceite de cada etapa. Nada aqui quebra o que já funciona.

## Onde estamos

O que já existe e **não muda**:

| Já pronto | Onde |
|---|---|
| Extração de premissas por página (texto e escaneada), retomável, com contexto acumulado | `pipeline.py`, `extractor.py`, `pdf_reader.py` |
| Grafo consolidado + pontes semânticas entre docs | `graph.py`, `linker.py` |
| Ciclo artigo → parecer → correção | `writer.py`, `reviewer.py`, `fixer.py` |
| Biblioteca (status dos docs) + grafo 3D | `library.py`, `viz/index.html`, `viz/graph.html` |
| Servidor local com `/api/library` | `cli.py` (`serve`) |

Refactors que a Fase 9.1 pedia e **já foram feitos** na sessão anterior:
`write_article` devolve `text`; `review_article(article=...)` e
`fix_article(article=..., review=...)` aceitam texto injetado (portas de fluxo).
Resta só um detalhe: `fix_article` ainda não devolve `text` no resultado (etapa 1).

## Princípios da reorganização

1. **Simples de verdade** — zero dependências novas: servidor continua `http.server`
   (stdlib), editor visual em HTML/JS vanilla, fluxos em JSON validado por Pydantic.
2. **Nós são fachadas** — cada nó chama a função que já existe; nenhuma lógica de
   negócio migra de lugar.
3. **Portas carregam referências leves** (paths + contagens), não blobs — exceto `text`,
   que carrega o texto em si.
4. **Cada etapa termina com pytest verde** (sem API real; `-m live` continua opcional).

## Etapas

### Etapa 1 — `coeus/nodes.py`: etapas como nós (Feito, 2026-08-02)

- `NodeSpec`: `type`, `label`, `description`, `params` (tipo/default/widget),
  `inputs`/`outputs` (portas tipadas: `docs` | `links` | `graph` | `text`) e
  `run(params, inputs) -> outputs`.
- Registro com os 6 nós mapeando 1:1 para os módulos atuais
  (tabela completa na Fase 9.1 do PLAN.md):
  `extract` → `graph` | `link` → `article` → `review` → `fix`.
- `extract` ganha um wrapper `run_extract(pdfs, reprocess)`:
  - `pdfs: []` = todos os arquivos de `samples/` ainda não processados
    (reusa `library.scan_library`);
  - `reprocess=false` **pula** docs que já têm `premises.json`;
  - `reprocess=true` apaga `data/<slug>/` e refaz.
- Ajuste mínimo: `fix_article` passa a devolver `"text"` no dict de resultado.
- **Testes** (`tests/test_nodes.py`, client mockado): specs expõem portas/params
  corretos; `extract` pula doc pronto e refaz com `reprocess`; cada nó devolve a
  porta declarada.

### Etapa 2 — `coeus/flows.py`: schema, validação e catálogo (Feito, 2026-08-02)

- `Flow` (Pydantic): `slug`, `name`, `description`, `nodes[{id, type, params, x, y}]`,
  `edges[{source, source_port, target, target_port}]`.
- Validações (todas sem API): IDs únicos; arestas apontam para nós/portas existentes;
  tipos de porta compatíveis; DAG (sem ciclos); máx. 1 aresta por porta de entrada;
  entradas obrigatórias conectadas; params desconhecidos rejeitados.
- Catálogo:
  - **Embutidos**, versionados em `flows/*.json`: `pipeline-completo`
    (extract → graph + link → article → review → fix), `so-extracao`
    (extract → graph) e `ciclo-de-revisao` (article → review → fix);
  - **Do usuário**, salvos em `data/flows/*.json` — sobrepõem embutidos de mesmo slug.
- **Testes** (`tests/test_flows.py`): cada validação com um caso que falha; embutidos
  carregam e validam; salvar/recarregar é idempotente; override por slug funciona.

### Etapa 3 — `coeus/runner.py`: execução (Feito, 2026-08-02)

- Ordenação topológica; roda nó a nó entregando saídas → entradas.
- Cada execução tem `run_id`; estado por nó
  (`pending | running | done | error` + resumo/erro) persistido em
  `data/runs/<run_id>.json` a cada transição (a UI acompanha por polling).
- Erro num nó marca os dependentes como não executados; nós independentes seguem.
- **Testes** (`tests/test_runner.py`, nós fake): ordem respeitada; dados fluem entre
  nós; propagação de erro; arquivo de run reflete as transições.

### Etapa 4 — CLI e API (código feito, 2026-08-02; testes pendentes)

- CLI: `python -m coeus flow <slug|arquivo.json>` roda um fluxo no terminal
  (progresso por nó no stdout).
- `serve` ganha os endpoints (Fase 9.4):
  `GET /api/nodes`, `GET /api/flows`, `GET /api/flows/<slug>`,
  `POST /api/flows` (salva validando antes), `POST /api/flows/run` (devolve `run_id`),
  `GET /api/runs/<run_id>`.
- Execução no servidor roda numa **thread**; uma por vez (segunda tentativa → 409).
- **Testes**: implementado no código (`coeus/cli.py`), mas ainda **sem testes automatizados**
  — não há `tests/test_cli.py` nem cobertura do comando `flow` ou dos handlers HTTP
  (`CoeusHandler`/`do_GET`/`do_POST`). Pendente: CLI `flow` com runner mockado; handlers
  testados via `http.client` contra um servidor de teste (ou chamando as funções por trás
  dos endpoints — o que ficar mais simples).

### Etapa 5 — `viz/flows.html`: editor visual (Feito, 2026-08-02)

- Canvas com nós arrastáveis; portas de entrada à esquerda, saída à direita; arestas
  em SVG; ligar = clicar saída → entrada (recusa tipos incompatíveis); clique na
  aresta remove.
- Painel lateral: paleta (de `/api/nodes`), params do nó selecionado (multi-select de
  PDFs de `samples/`, checkbox `reprocess`, números), catálogo (carregar/salvar).
- Rodar: valida no servidor, dispara e pinta o status em cada nó via polling.
- Link para o editor na toolbar da biblioteca (`viz/index.html`).
- **Aceite:** validação manual no navegador (montar `so-extracao` do zero, salvar,
  rodar e ver os status mudarem).

### Etapa 6 — Textos como entrada (além de PDFs) (Feito, 2026-08-02)

Novo escopo (da descrição do projeto): premissas também de **textos**.

- `samples/*.txt` e `samples/*.md` passam a ser documentos válidos: `coeus/text_reader.py`
  fatia o texto em blocos de ~3k caracteres e cada bloco vira uma "página" `kind: text` —
  o pipeline, o contexto acumulado e o storage não mudam em nada.
- `library.scan_library`/`sample_files` e o nó `extract` (`coeus/nodes.py`) passam a
  listar/aceitar esses arquivos; `pipeline.process_document` despacha por extensão
  (`.pdf` → `read_pdf`, `.txt`/`.md` → `read_text`); CLI e `viz/index.html`/`viz/flows.html`
  ajustados para não dizer só "PDF".
- **Testes**: `tests/test_text_reader.py` (fatiamento em blocos), `tests/test_pipeline.py`
  (pipeline completo com `.txt`, client mockado), `tests/test_library.py` e
  `tests/test_flows.py` (listagem de amostras mistas na biblioteca e no nó `extract`).

### Etapa 7 — README.md e apresentação (pedido original) (Feito, 2026-08-02)

Por último, porque o README descreve o projeto **já reorganizado**:

- **Feito (2026-08-02):** `README.md` na raiz — visão geral, quickstart (instalar →
  `.env` com `GEMINI_API_KEY` → `python -m coeus serve`), tabela dos nós, exemplos de
  CLI, estrutura de pastas, custo aproximado e como rodar os testes.
- **Feito (2026-08-02):** reposicionamento do parágrafo de abertura do `CLAUDE.md` e do
  `README.md` para "lê documentos (PDF, .txt, .md)", agora que a Etapa 6 tornou isso
  verdade para o nó `extract`.
- **Pendente (fora do escopo do coeus-tech-writer — exige sessão de código):**
  screenshot/GIF do editor e do grafo; atualizar a descrição do `pyproject.toml`
  (ainda "Extrator de premissas de PDFs com grafo 3D de conexões").
- Já existente (não pendente): `git init` + `.gitignore` (`data/`, `.env`,
  `__pycache__/`, `.venv/`) — o projeto já tem remoto (`origin` no GitHub).

## Decisões já tomadas (para não rediscutir no meio)

- Servidor continua stdlib (`http.server`) — sem Flask/FastAPI.
- Uma execução de fluxo por vez no servidor (409 nas demais) — simplicidade > paralelismo.
- Fluxos do usuário vivem em `data/flows/` (fora do versionamento), embutidos em `flows/`.
- `run_id` = timestamp legível (`20260802-153000`); runs antigas ficam em `data/runs/`
  (limpeza manual por enquanto).

## Riscos

- **Editor visual é a etapa mais incerta** (drag & drop + SVG na mão). Mitigação: começar
  com layout fixo por coordenadas salvas no JSON (`x`, `y`) e interações mínimas —
  nada de zoom/pan/undo na v1.
- **Nó `extract` é demorado** (minutos por PDF). Mitigação: estado por nó + progresso por
  página já persistido pelo pipeline; a UI mostra "rodando" com contagem de páginas via
  `/api/library`.

## Ordem e aceite

Etapas 1→7, em sequência; cada uma só começa com a anterior verde
(`pytest` completo, sem regressões). Estimativa: etapas 1–4 são código puro e testável;
a 5 é a maior em volume; 6 e 7 são pequenas.
