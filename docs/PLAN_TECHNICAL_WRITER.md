# Coeus — Plano do Technical Writer (`coeus-tech-writer`)

> Agente dedicado a manter a documentação do projeto sincronizada com o código.
> Ele monitora o que mudou nos commits e PRs, corrige `CLAUDE.md`, `docs/` e `README.md`,
> e entrega as correções em **commits e PRs próprios** — liberando as sessões de
> implementação para focarem só em código e testes.

## Por que existe

Documentação envelhece a cada merge: fases do `docs/PLAN.md` concluem sem ganhar o
"**Feito**", comandos de CLI mudam, módulos novos não aparecem na estrutura de pastas,
decisões registradas no `CLAUDE.md` divergem do que o código realmente faz. Em vez de
cada sessão parar a implementação para atualizar docs (e fazer isso de forma
inconsistente), um único agente com contexto e regras fixas faz esse trabalho em lote,
com rastreabilidade (branch + PR revisável).

## Como funciona

- **Definição:** `.claude/agents/coeus-tech-writer.md` — subagente do Claude Code com
  acesso a leitura, escrita e shell (git/gh). O nome exibido é `coeus-tech-writer`.
- **Estado:** `docs/.tech-writer-state.json` guarda o último commit processado
  (`{"last_commit": "<sha>", "last_run": "<data ISO>"}`). A cada execução o agente
  examina só o delta `git log <sha>..HEAD` + PRs mesclados; sem estado, faz revisão
  completa. Idempotente: rodar duas vezes seguidas sem commits novos não gera PR.
- **Escopo estrito:** só `CLAUDE.md`, `docs/**` e `README.md`. Nunca toca código,
  testes, `pyproject.toml` ou `data/`.
- **Entrega:** as alterações são agrupadas por assunto — uma branch `docs/<assunto>`
  por tema (acumulando commits ali se o assunto já tiver PR aberto) → commit
  `docs(<assunto>): <o que mudou> (coeus-tech-writer)` → push → `gh pr create --draft`.
  Nunca commita na `main`, nunca faz force-push.
- **Promoção a ready:** ao final de cada execução, para todo PR de docs ainda em
  draft (novo ou herdado), o agente verifica se algum PR de código aberto toca a
  mesma área; se nenhum tocar, promove com `gh pr ready` (PRs que só atualizam
  `docs/.tech-writer-state.json` são sempre promovidos). O merge continua fora da
  alçada do agente — etapa humana ou auto-merge de docs do `coeus-reviewer`.
- **Regra de ouro:** nada de fatos inventados — toda afirmação escrita deve ser
  verificável no código ou no histórico do git.

## Fases e testes

### Fase 1 — Agente sob demanda (feito, 2026-08-02)
- Definição do subagente em `.claude/agents/coeus-tech-writer.md`; registro no
  `CLAUDE.md` instruindo sessões de implementação a **não** atualizar documentação.
- Gatilhos: o usuário pede "rode o coeus-tech-writer", ou uma sessão dispara o
  subagente (Agent tool, `subagent_type: coeus-tech-writer`) ao final de uma entrega.
- **Teste:** rodar o agente após alguns commits; verificar que (a) só arquivos de
  documentação aparecem no diff do PR, (b) o estado foi atualizado com o SHA do HEAD,
  (c) rodar de novo sem commits novos não cria PR.

### Metadados vivos em `docs/fluxo-de-trabalho.html` (feito, 2026-08-02, issue #12)
- Sempre que uma execução alterar essa página, o agente também atualiza o selo
  "sincronizado em" no `<header class="hero">` e o cartão "Último merge" na seção
  `#rastreabilidade` (PR, data/hora, quem mergeou — `gh pr list --state merged
  --limit 1 --json number,title,mergedAt,author,mergedBy`). Ver seção dedicada em
  `.claude/agents/coeus-tech-writer.md`.
- **Teste:** rodar o agente após um novo merge com alguma outra alteração na página;
  o selo e o cartão devem refletir a execução atual, não ficar congelados na criação.

### Fase 2 — Execução agendada local
- Job recorrente na máquina do usuário (Agendador de Tarefas do Windows ou rotina
  agendada do Claude Code) rodando o agente em modo headless, ex.:
  `claude -p "rode o agente coeus-tech-writer" --permission-mode acceptEdits`.
- Frequência sugerida: diária. Como o agente é idempotente (compara HEAD com o estado),
  execuções sem novidade custam pouco e não geram ruído.
- **Teste:** simular um dia com e outro sem commits; só o primeiro deve produzir PR.

### Fase 3 — CI (GitHub Actions)
- Workflow com `anthropics/claude-code-action` disparado em `push` na `main` (pós-merge),
  com `ANTHROPIC_API_KEY` em secret e permissão de abrir PRs (`GITHUB_TOKEN` com
  `contents: write` + `pull-requests: write`).
- Guarda anti-loop: o workflow ignora pushes cujo último commit começa com `docs:`
  (commits do próprio agente) para não disparar a si mesmo.
- **Teste:** merge de um PR de código dispara o workflow e abre PR de docs; merge do
  PR de docs **não** dispara nova execução.

## Limites conhecidos

- O agente documenta o que o código evidencia; decisões de arquitetura tomadas fora do
  repositório (conversas, e-mails) precisam ser registradas por quem as tomou — o
  agente não tem como conhecê-las.
- PRs do agente nascem em **draft**; o próprio `coeus-tech-writer` os promove a
  **ready** ao final da execução (a mesma que cria/atualiza o PR, ou uma execução
  seguinte), quando nenhum PR de código aberto toca a mesma área (enquanto isso,
  seguem em draft). Uma vez fora do draft, a
  revisão é do `coeus-reviewer` — sem `[bloqueante]`, ele mesmo tira do draft (se
  ainda não estiver) e mergeia (squash + delete branch); com `[bloqueante]`, fica
  para o `coeus-tech-writer` corrigir na próxima rodada. A revisão humana continua
  possível a qualquer momento, mas deixou de ser o único portão para PRs de
  documentação.
