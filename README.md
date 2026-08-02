# Coeus

**Coeus** (Céos, o titã grego da sabedoria) é um pipeline que lê PDFs página a
página, extrai **premissas** estruturadas via LLM (sem perder o contexto
acumulado do documento) e as visualiza como um grafo 3D de conexões. Decisões
de arquitetura e convenções do projeto estão em [`CLAUDE.md`](CLAUDE.md); o
plano de fases em [`docs/PLAN.md`](docs/PLAN.md).

## Requisitos

- Python 3.11+
- Uma chave da API Gemini (free tier) gerada em https://aistudio.google.com/apikey

## Instalação

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .
```

Copie `.env.example` para `.env` na raiz e preencha com sua chave:

```
GEMINI_API_KEY=sua-chave-aqui
```

Valide a credencial e o modelo configurado:

```powershell
.venv\Scripts\python.exe scripts\smoke.py
```

## Uso

```powershell
python -m coeus extract caminho\para\arquivo.pdf   # extrai premissas de um PDF
python -m coeus graph                               # consolida data/*/premises.json -> data/graph.json
python -m coeus link                                # cria pontes semânticas entre documentos
python -m coeus article                              # gera artigo de síntese a partir das pontes
python -m coeus review                               # gera parecer crítico do artigo
python -m coeus fix                                  # reescreve o artigo incorporando o parecer
python -m coeus flow --list                          # lista o catálogo de fluxos (flows/)
python -m coeus flow <slug>                          # roda um fluxo do catálogo
python -m coeus serve                                # serve a visualização 3D em localhost
```

## Testes

```powershell
pytest                # suíte padrão (não chama a API real)
pytest -m live        # inclui os testes marcados @pytest.mark.live (consomem API de verdade)
```

## Abrir no VS Code

1. Abra a pasta do repositório (`File > Open Folder...`).
2. Instale as extensões **Python** e **Pylance** (recomendadas).
3. Crie o `.venv` e instale as dependências como na seção [Instalação](#instalação).
4. Selecione o interpretador: `Ctrl+Shift+P` → `Python: Select Interpreter` →
   escolha `.venv\Scripts\python.exe`.
5. Rode os comandos de [Uso](#uso) e [Testes](#testes) no terminal integrado.

## Abrir no Orca

O repositório já está registrado no Orca como `coeus`. Para trabalhar em uma
tarefa isolada:

```powershell
orca worktree create --repo name:coeus --name <nome-da-tarefa>
```

Isso cria um worktree novo a partir de `origin/main`. Para abrir um terminal
nele e rodar o setup:

```powershell
orca terminal create --worktree active --command "python -m venv .venv; .venv\Scripts\Activate.ps1; pip install -e ."
```

Depois disso, os comandos de [Uso](#uso) e [Testes](#testes) funcionam iguais.
Use `orca worktree current` para confirmar em qual worktree/branch você está e
`orca file open-changed --mode diff` para revisar o que foi alterado antes de
commitar.

## Skills recomendadas (Claude Code)

Este repositório é trabalhado com Claude Code. Plugins já habilitados:

- **`superpowers`** — coleção de skills de processo (TDD, revisão de plano,
  debugging sistemático etc.). Os subagentes `coeus-reviewer` e
  `coeus-tech-writer` (ver `.claude/agents/`) já invocam as skills relevantes
  ao escopo deles (`verification-before-completion`, `finishing-a-development-branch`,
  `using-git-worktrees`).
- **`hookify`** — cria hooks a partir de regras em markdown; útil para reforçar
  automaticamente convenções do projeto (ex.: impedir que sessões de
  implementação editem `CLAUDE.md`/`docs/**`, tarefa que é do `coeus-tech-writer`).
- **`frontend-design`** — direção visual para as páginas em `viz/` (grafo 3D,
  editor de fluxos).

Skills nativas (sem plugin, já disponíveis) úteis neste projeto:

- **`simplify`** — revisão de simplificação/reuso do código alterado.
- **`security-review`** — revisão de segurança do diff pendente (relevante
  porque o projeto lida com chave de API em `.env`).
- **`run`** — sobe a visualização (`python -m coeus serve`) para conferir uma
  mudança na prática.

Recomendados para instalar depois, se fizer sentido (`claude plugin install
<nome>@claude-plugins-official`):

- **`pyright-lsp`** — type checking/intelligence para Python.
- **`feature-dev`** — workflow de exploração/arquitetura/revisão de qualidade,
  útil ao atacar a Fase 10 do plano (agendamento automático de
  `coeus-tech-writer`/`coeus-reviewer` — ver `docs/PLAN.md`) ou qualquer feature
  nova de maior escopo.

**Não instalar** `code-review`, `pr-review-toolkit` ou `claude-md-management`:
esses plugins duplicam o que `coeus-reviewer` e `coeus-tech-writer` já fazem
com as convenções específicas deste projeto — rodar os dois geraria reviews/
edições de documentação conflitantes.
