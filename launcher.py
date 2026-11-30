"""
Despacho de argumentos do ``main.py`` (cutover F8a): a UI web é o padrão.

- sem flag ou ``--ui=web``: UI web (app_desktop.main);
- ``--ui=legacy``: CustomTkinter (fallback por uma versão);
- ``--self-test``: segue no main.py (valida também o caminho web, sem abrir janela).
"""
from __future__ import annotations

from typing import Callable, Optional, Sequence


def escolher_ui(argv: Sequence[str]) -> str:
    """Retorna "self-test", "legacy" ou "web" a partir do argv (sem o nome do programa)."""
    args = list(argv)
    if "--self-test" in args:
        return "self-test"
    if "--ui=legacy" in args:
        return "legacy"
    return "web"  # padrão e sinônimo --ui=web


def _args_para_web(argv: Sequence[str]) -> list[str]:
    return [a for a in argv if a not in ("--ui=web", "--ui=legacy")]


def rodar_web(argv: Sequence[str], web_main: Optional[Callable[[list[str]], int]] = None) -> int:
    """Boot web com instância única; a segunda abertura só foca a janela existente e sai com 0."""
    import instancia_unica

    if not instancia_unica.garantir_instancia_unica():
        return 0
    if web_main is None:
        from app_desktop import main as web_main
    return int(web_main(_args_para_web(argv)) or 0)
