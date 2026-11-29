# -*- coding: utf-8 -*-
"""Instala os hooks versionados em tools/git-hooks/ no diretório comum do repositório (vale para todos os worktrees)."""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent


def main() -> int:
    comum = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout.strip()
    destino = (RAIZ / comum).resolve() / "hooks" if not pathlib.Path(comum).is_absolute() else pathlib.Path(comum) / "hooks"
    destino.mkdir(parents=True, exist_ok=True)
    for origem in sorted((RAIZ / "tools" / "git-hooks").iterdir()):
        alvo = destino / origem.name
        if alvo.exists() and alvo.read_bytes() != origem.read_bytes():
            print(f"ATENÇÃO: {alvo} já existe com outro conteúdo; não sobrescrevi.", file=sys.stderr)
            continue
        shutil.copyfile(origem, alvo)
        alvo.chmod(0o755)
        print(f"HOOK_INSTALADO {alvo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
