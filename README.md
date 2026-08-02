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

## Estrutura de pastas

Ver "Estrutura planejada" em [`CLAUDE.md`](CLAUDE.md) para a lista módulo a módulo.
