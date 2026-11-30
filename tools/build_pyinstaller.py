"""Compila o app com o EstokeAoCubo.spec (PyInstaller --onedir), sem assinar nada.

Uso: python tools/build_pyinstaller.py <pasta_dist> [full|trial]

Rode com o python do venv; o PyInstaller vem do Python global, adicionado no
FIM do sys.path para não sobrepor os pacotes do venv.
"""
import os
import sys
import tempfile

# site-packages do Python global que contém o PyInstaller (sobrescrevível por ambiente)
GLOBAL_SITE = os.environ.get(
    "ESTOKE_PYI_SITE",
    r"C:\Users\xavie\AppData\Local\Python\pythoncore-3.14-64\Lib\site-packages",
)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    destino = os.path.abspath(argv[0])
    edicao = argv[1] if len(argv) > 1 else "full"
    if edicao not in ("full", "trial"):
        print(f"Edição inválida: {edicao!r}")
        return 2
    os.environ["ESTOKE_EDITION"] = edicao
    sys.path.append(GLOBAL_SITE)
    # Subprocessos isolados do PyInstaller também precisam achar o pacote (sempre depois do venv)
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [os.environ.get("PYTHONPATH", ""), GLOBAL_SITE]))
    import PyInstaller.__main__

    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.chdir(raiz)
    PyInstaller.__main__.run([
        "EstokeAoCubo.spec",
        "--noconfirm",
        "--clean",
        "--distpath", destino,
        "--workpath", os.path.join(tempfile.gettempdir(), f"estoke-pyi-work-{edicao}"),
    ])
    print("BUILD_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
