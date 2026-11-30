"""
Reinício ordenado do app depois de restaurar um backup (pedido C2).

Ordem: jobs parados -> finalizadores (workers) -> monitor do dashboard -> db.close
-> libera o lock de instância única -> relança o processo -> fecha a janela.
O lock é liberado ANTES do Popen para o novo processo conseguir virar a instância única.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Optional, Sequence

logger = logging.getLogger("EstokeAoCubo.reinicio")

# Pequena folga para a resposta da ponte chegar à SPA ("Reiniciando…") antes de derrubar a janela.
ATRASO_PADRAO_S = 0.6


def argv_relancar(
    frozen: Optional[bool] = None,
    executable: Optional[str] = None,
    argv: Optional[Sequence[str]] = None,
) -> list[str]:
    """Linha de comando do relançamento. Congelado: só o executável; senão: python + script + flags."""
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    exe = executable or sys.executable
    if frozen:
        return [exe]
    args = list(sys.argv if argv is None else argv)
    script = os.path.abspath(args[0]) if args and args[0] else None
    flags = [a for a in args[1:] if a != "--self-test"]
    return [exe] + ([script] if script else []) + flags


def encerrar_e_relancar(
    bridge: Any,
    popen: Callable[..., Any] = subprocess.Popen,
    argv: Optional[Sequence[str]] = None,
) -> None:
    """Encerra o app na ordem segura e sobe uma nova instância."""
    linha = list(argv) if argv is not None else argv_relancar()
    try:
        bridge._jobs.parar(timeout=5.0, reiniciar=False)
    except Exception:
        logger.exception("Falha ao parar os jobs antes de reiniciar.")
    for finalizador in list(getattr(bridge, "_finalizadores", [])):
        try:
            finalizador()
        except Exception:
            logger.exception("Falha em finalizador antes de reiniciar.")
    try:
        bridge._dash._shutdown()
    except Exception:
        logger.exception("Falha ao parar o monitor do dashboard.")
    try:
        bridge._db.close()
    except Exception:
        logger.exception("Falha ao fechar o banco antes de reiniciar.")
    import instancia_unica

    instancia_unica.liberar()
    try:
        popen(linha, cwd=os.getcwd(), close_fds=True)
    except Exception:
        logger.exception("Falha ao relançar o app: %s", linha)
    janela = getattr(bridge, "_window", None)
    if janela is not None:
        try:
            janela.destroy()
        except Exception:
            logger.exception("Falha ao fechar a janela no reinício.")


def habilitar(bridge: Any, *finalizadores: Callable[[], Any]) -> None:
    """Liga o reinício pós-restauração na ponte; ``finalizadores`` (ex.: workers.stop) rodam antes do db.close."""
    bridge._reinicio_habilitado = True
    bridge._finalizadores = list(finalizadores)


def agendar_se_habilitado(bridge: Any) -> bool:
    """Agenda o reinício só no app real (habilitado e com janela). Testes nunca relançam processo."""
    if not getattr(bridge, "_reinicio_habilitado", False) or getattr(bridge, "_window", None) is None:
        return False
    agendar(bridge)
    return True


def agendar(bridge: Any, atraso: float = ATRASO_PADRAO_S, popen: Callable[..., Any] = subprocess.Popen) -> threading.Thread:
    """Dispara o reinício numa thread curta (não bloqueia a chamada da ponte)."""

    def _rodar() -> None:
        time.sleep(atraso)
        encerrar_e_relancar(bridge, popen=popen)

    t = threading.Thread(target=_rodar, name="estoke-reinicio", daemon=True)
    t.start()
    return t
