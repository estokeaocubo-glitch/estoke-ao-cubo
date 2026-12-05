# -*- coding: utf-8 -*-
"""
Auditoria de DLLs empacotadas — mapeia imports de runtime C/C++ exigidos.

Uso:
    python tools/auditar_dlls.py [pasta_dist]

Se pasta_dist não for informada, usa dist/EstokeAoCubo/_internal (ou EstokeAoCubo_Trial).
Gera tabela DLL → runtime e retorna exit code 0 se todos os runtimes detectados
tiverem redistribuível correspondente em build_assets/, ou 1 caso contrário.

Em modo --json, imprime a tabela como JSON para consumo pelo build_local.py.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Mapeamento de DLLs de runtime conhecidas → nome do redistribuível
RUNTIME_MAP = {
    # VC++ 2013 (msvcr120) — exigido por pyzbar/libzbar
    "msvcr120.dll": "vc2013",
    "msvcp120.dll": "vc2013",
    "vccorlib120.dll": "vc2013",
    "mfc120.dll": "vc2013",
    "mfc120u.dll": "vc2013",
    # VC++ 2015-2022 (vcruntime140 / vcruntime140_1)
    "vcruntime140.dll": "vc2015_22",
    "vcruntime140_1.dll": "vc2015_22",
    "msvcp140.dll": "vc2015_22",
    "vccorlib140.dll": "vc2015_22",
    "concrt140.dll": "vc2015_22",
    "vcomp140.dll": "vc2015_22",
    # UCRT (api-ms-win-crt-*) — incluído no Windows 10+, mas pode precisar
    # do Universal CRT Redistributable em máquinas antigas
}

# Arquivos de redistribuível esperados em build_assets/
REDIST_FILES = {
    # F8c-r: vc2013 agora é app-local (DLLs copiadas para {app});
    # verificar_redists checa msvcr120.dll e msvcp120.dll em vez do instalador
    "vc2013": ["msvcr120.dll", "msvcp120.dll"],
    "vc2015_22": "vc_redist.x64.exe",
}


def auditar_dlls(pasta_dist: Path) -> dict[str, list[str]]:
    """
    Varre todas as DLLs e PYDs na pasta de distribuição e retorna
    dicionário {runtime: [lista de DLLs que o importam]}.
    """
    try:
        import pefile
    except ImportError:
        print("[ERRO] pefile não instalado. Rode: pip install pefile", file=sys.stderr)
        sys.exit(2)

    runtime_deps: dict[str, list[str]] = {}
    dlls_desconhecidas: list[str] = []

    # Varre recursivamente .dll e .pyd
    extensoes = {".dll", ".pyd"}
    for raiz, _dirs, arquivos in os.walk(pasta_dist):
        for nome in arquivos:
            ext = os.path.splitext(nome)[1].lower()
            if ext not in extensoes:
                continue
            caminho = Path(raiz) / nome
            try:
                pe = pefile.PE(str(caminho), fast_load=True)
                if not hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
                    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
                if not hasattr(pe, "DIRECTORY_ENTRY_IMPORT"):
                    continue
                for entry in pe.DIRECTORY_ENTRY_IMPORT:
                    imp_name = entry.dll.decode("utf-8", errors="replace").lower()
                    if imp_name in RUNTIME_MAP:
                        rt = RUNTIME_MAP[imp_name]
                        rel = str(caminho.relative_to(pasta_dist))
                        runtime_deps.setdefault(rt, []).append(f"{rel} -> {imp_name}")
            except Exception:
                # DLL corrompida ou não-PE; ignora silenciosamente
                pass

    return runtime_deps


def verificar_redists(runtime_deps: dict[str, list[str]], build_assets: Path) -> list[str]:
    """Retorna lista de runtimes exigidos cujo redistribuível/DLL está ausente.
    F8c-r: suporta valores como string (instalador) ou lista de strings (DLLs app-local).
    """
    faltantes = []
    for rt in runtime_deps:
        alvo = REDIST_FILES.get(rt)
        if alvo is None:
            continue
        # F8c-r: vc2013 agora é lista de DLLs app-local; outros são string (instalador)
        if isinstance(alvo, list):
            for dll_name in alvo:
                if not (build_assets / dll_name).exists():
                    faltantes.append(f"{rt} ({dll_name})")
        else:
            if not (build_assets / alvo).exists():
                faltantes.append(f"{rt} ({alvo})")
    return faltantes


def main() -> None:
    parser = argparse.ArgumentParser(description="Audita imports de runtime C/C++ nas DLLs empacotadas.")
    parser.add_argument("pasta_dist", nargs="?", default=None, help="Pasta de distribuição (default: dist/EstokeAoCubo/_internal)")
    parser.add_argument("--json", action="store_true", help="Saída em JSON para consumo automatizado")
    parser.add_argument("--build-assets", default=None, help="Pasta build_assets/ (default: <projeto>/build_assets)")
    args = parser.parse_args()

    projeto = Path(__file__).resolve().parent.parent

    if args.pasta_dist:
        pasta = Path(args.pasta_dist)
    else:
        # Tenta Full primeiro, depois Trial
        full = projeto / "dist" / "EstokeAoCubo" / "_internal"
        trial = projeto / "dist" / "EstokeAoCubo_Trial" / "_internal"
        if full.exists():
            pasta = full
        elif trial.exists():
            pasta = trial
        else:
            print(f"[ERRO] Pasta de distribuição não encontrada em {full} nem {trial}", file=sys.stderr)
            sys.exit(2)

    build_assets = Path(args.build_assets) if args.build_assets else projeto / "build_assets"

    deps = auditar_dlls(pasta)

    if args.json:
        saida = {
            "pasta_analisada": str(pasta),
            "runtimes_detectados": {k: v for k, v in deps.items()},
            "redists_faltantes": verificar_redists(deps, build_assets),
        }
        print(json.dumps(saida, indent=2, ensure_ascii=False))
    else:
        print(f"\n=== Auditoria de DLLs: {pasta} ===\n")
        if not deps:
            print("Nenhum import de runtime C/C++ conhecido detectado.")
        else:
            for rt, dlls in sorted(deps.items()):
                print(f"[{rt}] ({len(dlls)} DLLs):")
                for d in dlls:
                    print(f"  - {d}")
            print()
            faltantes = verificar_redists(deps, build_assets)
            if faltantes:
                print(f"[FALHA] Redistribuíveis ausentes em {build_assets}:")
                for f in faltantes:
                    print(f"  - {f}")
                sys.exit(1)
            else:
                print(f"[OK] Todos os redistribuíveis necessários encontrados em {build_assets}")


if __name__ == "__main__":
    main()