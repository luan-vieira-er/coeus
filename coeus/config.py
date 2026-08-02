"""Configuração central do Coeus."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

# Modelo barato para validar a ideia; upgrade: "gemini-3.6-flash" (ou volta ao Claude).
# (gemini-2.5-flash foi aposentado para contas novas em 2026.)
MODEL = "gemini-3.5-flash-lite"

# Saída por página (premissas + contexto); com thinking dinâmico precisa de folga.
MAX_TOKENS = 8000


def load_env() -> None:
    """Carrega variáveis de um .env na raiz do projeto, sem sobrescrever as já definidas."""
    env_file = PROJECT_ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
