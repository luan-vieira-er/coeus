# Coeus — Extrator de Premissas de PDFs

**Coeus** (Céos, o titã grego da sabedoria) — pipeline que lê documentos (PDF, .txt, .md)
página a página, extrai **premissas** estruturadas via LLM (sem perder o contexto
acumulado do documento) e as visualiza como um grafo 3D de conexões. As premissas serão
usadas futuramente para derivar novas teorias.

Plano detalhado com fases e testes: `docs/PLAN.md`.

## Decisões de arquitetura (2026-07-29; provedor trocado em 2026-07-30)

- **Extração:** Gemini API — modelo padrão **`gemini-3.5-flash-lite`** (trocado do Claude em
  2026-07-30: ~7x mais barato e com free tier no AI Studio para validar a ideia; o plano era
  `gemini-2.5-flash`, mas foi aposentado para contas novas. Upgrade para `gemini-3.6-flash` —
  ou volta ao Claude — é uma linha de config se a qualidade pedir).
  Structured outputs via `response_schema` (SDK `google-genai`) + Pydantic.
- **PDFs:** mistos — o pipeline detecta por página se há texto nativo (extração direta via PyMuPDF) ou se é escaneada (envia a página renderizada como imagem para a visão do modelo).
- **Textos (.txt/.md):** aceitos como documentos de entrada além de PDF — o leitor fatia o
  conteúdo em blocos de ~3k caracteres (por parágrafo), cada bloco virando uma "página"
  `kind: text` no mesmo formato usado pelo leitor de PDF; pipeline, contexto acumulado e
  storage não mudam.
- **Stack:** Python 3.11+ (PyMuPDF, google-genai, pydantic, pytest).
- **Storage:** JSON simples — um diretório por documento em `data/`, mais um `data/graph.json` global consolidado.
- **Contexto:** contexto acumulado (running context) passado a cada página + **caching implícito**
  do Gemini reaproveitando o prefixo estável (sem marcação manual; hits são best-effort).
  Nada de contexto se perde entre páginas.
- **Credencial:** `GEMINI_API_KEY` no `.env` da raiz (gerada em https://aistudio.google.com/apikey).
- **Visualização:** três páginas HTML estáticas servidas localmente (`python -m coeus serve`),
  lendo `data/*.json` via API do próprio servidor: `viz/index.html` (biblioteca — inventário
  dos documentos processados), `viz/graph.html` (grafo 3D com `3d-force-graph`/three.js) e
  `viz/flows.html` (editor visual de fluxos).

## Estrutura planejada

```
coeus/
├── coeus/
│   ├── __init__.py
│   ├── __main__.py        # entrypoint de `python -m coeus`
│   ├── config.py          # PROJECT_ROOT, DATA_DIR, MODEL, load_env()
│   ├── pdf_reader.py      # abre PDF, classifica página (texto|imagem), extrai conteúdo
│   ├── text_reader.py     # fatia .txt/.md em blocos (~3k chars) como páginas kind=text
│   ├── extractor.py       # chamada Gemini: página + contexto acumulado -> premissas
│   ├── schemas.py         # modelos Pydantic (Premise, PageResult, DocumentContext)
│   ├── pipeline.py        # orquestra: lê -> extrai -> acumula contexto -> salva
│   ├── graph.py           # consolida premissas de todos os docs em graph.json
│   ├── linker.py          # pontes semânticas entre docs (embeddings + cosseno)
│   ├── writer.py          # artigo de síntese a partir das pontes (data/article.md)
│   ├── reviewer.py        # parecer crítico do artigo (data/review.md)
│   ├── fixer.py           # reescreve o artigo incorporando o parecer
│   ├── library.py         # inventário da biblioteca (status dos docs, documentos pendentes)
│   ├── nodes.py           # etapas como nós: portas de entrada/saída tipadas + params
│   ├── flows.py           # schema/validação de fluxos (DAG) + catálogo
│   ├── runner.py          # executa um fluxo nó a nó (estado em data/runs/)
│   └── cli.py             # `python -m coeus extract|graph|link|article|review|fix|flow|serve`
├── flows/                 # catálogo de fluxos embutidos (*.json)
├── viz/index.html         # biblioteca (inventário dos documentos)
├── viz/graph.html         # grafo 3D (3d-force-graph)
├── viz/flows.html         # editor visual de fluxos (nós + arestas + catálogo)
├── data/                  # saída (gitignore se virar repo)
├── tests/
└── CLAUDE.md
```

## Convenções

- Sempre validar saída do modelo com Pydantic; nunca fazer parse manual de JSON solto.
- IDs de premissa: `<slug-do-doc>-p<página>-<seq>` (ex.: `etica-p12-3`). Únicos e estáveis.
- Toda chamada à API registra `usage` (input/output/cached/thinking) em log para controle de custo.
- Prompt do sistema é **congelado** (sem timestamps/UUIDs) para o caching implícito funcionar.
- Testes: pytest. Testes que chamam a API de verdade são marcados `@pytest.mark.live` e rodam só com `pytest -m live`.
- Idioma do usuário: português (pt-BR). Respostas e docs em português; código/identificadores em inglês.
- Comunicação dos agentes (`.claude/agents/*.md`, os atuais e qualquer agente futuro): toda prosa
  em **pt-BR** — comentários, relatórios, corpos de PR/issue e mensagens de commit —, inclusive os
  cabeçalhos de seção de corpos de PR/issue (`## Resumo`, `## Plano de teste`; nunca `## Summary`,
  `## Test plan` herdados de template). Identificadores de código, nomes de branch, labels e
  prefixos de conventional commit (`feat:`, `fix:`, `docs:`) continuam em inglês.
- **Main sempre fresco:** todo trabalho novo nasce de um `origin/main` recém-buscado. Toda
  sessão/worktree roda `git fetch origin` e faz merge (ou rebase) de `origin/main` **antes do
  primeiro commit** — e atualiza de novo se o main andar durante o trabalho. O `coeus-reviewer`
  verifica isso em todo PR: branch atrás do main recebe `[bloqueante]` pedindo atualização
  antes de qualquer outra revisão.
- **Tamanho de PR:** PR não trivial mira **~400 linhas** de diff (adições + remoções).
  Issue que claramente não cabe nesse alvo é **quebrada em issues menores antes** de
  começar a implementação, não no meio dela. O alvo é heurística, não teto rígido:
  volume mecânico/gerado (lockfiles, dados em `data/`, renomeações em massa) não conta
  na prática. PRs muito acima do alvo recebem `[sugestão]` do coeus-reviewer pedindo
  quebra — sugestão, nunca bloqueio.
- **Gate de evidência:** PR que toca código executável (`coeus/**/*.py`,
  `scripts/**/*.py`, `viz/**`, `flows/*.json`) preenche a seção `## Evidência` do
  [template de PR](.github/pull_request_template.md) com o artefato de uma execução
  real — saída do `pytest` com a contagem (`N passed`), log de `python -m coeus ...`
  ou screenshot da viz. Prosa sem execução ("testei localmente") não conta, nem teste
  novo sem a saída de tê-lo rodado. Isento: PR só de documentação, só de testes, só de
  comentários/docstrings, ou que só toca `.claude/agents/*`. Falta de venv/`GEMINI_API_KEY`
  não dispensa a evidência — o caminho é criar o venv e rodar a suíte não-`live`.

## Documentação — responsabilidade do agente `coeus-tech-writer`

A documentação do projeto (`CLAUDE.md`, `docs/`, `README.md`) é mantida pelo agente
dedicado **`coeus-tech-writer`** (definição em `.claude/agents/coeus-tech-writer.md`;
plano em `docs/PLAN_TECHNICAL_WRITER.md`).

- **Sessões de implementação NÃO devem atualizar documentação** — foquem em código e
  testes. O agente monitora o delta de commits/PRs (estado em
  `docs/.tech-writer-state.json` — não editar manualmente) e sincroniza os docs depois,
  em commits e PRs próprios (uma branch `docs/<assunto>` por tema, PRs em draft — o
  próprio agente promove a `ready` ao final da execução quando nenhum PR de código
  aberto toca a área documentada).
- Exceção: docstrings e comentários no código continuam sendo responsabilidade de quem
  implementa.
- Para disparar manualmente: peça "rode o coeus-tech-writer" ou invoque o subagente ao
  final de uma entrega (Agent tool, `subagent_type: coeus-tech-writer`).

## Revisão de PRs — responsabilidade do agente `coeus-reviewer`

Pull requests são revisados pelo agente dedicado **`coeus-reviewer`** (definição em
`.claude/agents/coeus-reviewer.md`), que lê o diff, comenta por severidade
(`[bloqueante]`/`[sugestão]`/`[nit]`/`[pergunta]`) e conclui com aprovação ou pedido de
mudanças. Ele nunca altera código e nunca faz push.

- **Veredito por label** (fonte de verdade para o humano decidir o merge quando o merge
  automático abaixo não se aplica, já que PRs em draft ou de autoria própria não aceitam
  approve/request-changes do GitHub): `review:aprovado` (sem bloqueantes) ou
  `review:bloqueado` (há bloqueantes).
- **Merge automático, só para PRs de documentação:** PRs de branch `docs/*` (padrão
  exclusivo do `coeus-tech-writer`) sem `[bloqueante]` são tirados do draft e mergeados
  (squash + delete branch) pelo próprio `coeus-reviewer`. Para qualquer outra branch
  (`feat/*`, `fix/*` etc.) **o merge continua sendo etapa humana** — o agente só prepara
  e sinaliza.
- Também cruza issues abertas com PRs mergeados: fecha automaticamente as que têm
  referência explícita (`closes`/`fixes`/`resolves`) e de fato resolvidas pelo diff;
  correspondência só temática nunca fecha sozinha — vira comentário pedindo confirmação
  humana.
- Achados não-bloqueantes com impacto real (dívida técnica, lacuna de teste relevante
  etc.) viram issue com a label `review:melhoria` — dedupe contra issues abertas antes
  de criar, referenciando o PR de origem; `[nit]`/`[pergunta]` e observações sem
  consequência prática não geram issue.
- Comentários `[bloqueante]`/`[sugestão]` sobre um problema objetivo (bug, quebra de
  convenção do `CLAUDE.md`) com correção conhecida e sem depender de decisão do autor
  podem vir com um bloco extra "Instrução de IA (copiar/colar)" — prompt pronto para
  colar numa sessão de implementação do Claude Code.
- Mudança de comportamento sem o artefato de evidência exigido (ver "Gate de
  evidência" nas convenções acima) é `[bloqueante]`; o agente confere presença e
  coerência do artefato, mas nunca roda a suíte ele mesmo para reproduzir.
- PR conflitado com a base (`mergeable: CONFLICTING`) recebe um comentário `[sugestão]`
  por arquivo conflitado, explicando o que cada lado mudou desde o merge-base e propondo
  a resolução — nunca `[bloqueante]`, já que o conflito bloqueia o merge por si só; o
  agente só orienta, nunca resolve o conflito (sem tocar no working tree). Mesmo fluxo
  cobre a falha por conflito no merge automático de docs do passo 7.
- Ambos os agentes (`coeus-tech-writer` e `coeus-reviewer`) têm agendamento automático
  planejado — ver Fase 10 em `docs/PLAN.md`.
