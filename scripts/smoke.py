"""Smoke test da Fase 0: uma chamada mínima à API para validar credencial e modelo.

Uso: .venv\\Scripts\\python.exe scripts\\smoke.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from coeus.config import MODEL, load_env  # noqa: E402


def main() -> int:
    load_env()
    from google import genai
    from google.genai import errors

    try:
        client = genai.Client()
        resp = client.models.generate_content(
            model=MODEL, contents="Responda apenas: ok"
        )
    except errors.ClientError as exc:
        if exc.code in (401, 403):
            print("FALHA: credencial invalida ou ausente.")
            print("Gere uma chave em https://aistudio.google.com/apikey e crie um")
            print("arquivo .env na raiz do projeto com: GEMINI_API_KEY=...")
            return 1
        raise
    except ValueError as exc:
        print(f"FALHA: {exc}")
        print("Defina GEMINI_API_KEY no .env na raiz do projeto.")
        return 1

    usage = resp.usage_metadata
    print(f"modelo:   {resp.model_version}")
    print(f"resposta: {(resp.text or '').strip()}")
    print(f"tokens:   in={usage.prompt_token_count} out={usage.candidates_token_count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
