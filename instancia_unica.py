"""
Instância única do Estoke ao Cubo.

Windows: mutex nomeado (kernel32.CreateMutexW; ERROR_ALREADY_EXISTS = 183) com nome derivado da
pasta de dados (ESTOKE_DATA_DIR ou padrão), de modo que bancos isolados (testes) não colidem.
Fora do Windows: arquivo de bloqueio ``estoke.lock`` dentro da pasta de dados.

A segunda abertura localiza a janela já existente pelo título e a traz para frente.
"""
from __future__ import annotations

import hashlib
import logging
import os
import sys
from typing import Any, Optional

import paths

logger = logging.getLogger("EstokeAoCubo.instancia")

TITULO_JANELA = "Estoke ao Cubo"
ERROR_ALREADY_EXISTS = 183
SW_RESTORE = 9

# Guarda o recurso do lock enquanto o processo viver (handle do mutex ou arquivo aberto).
_recurso: Any = None
_backend_ativo: Optional[str] = None


def pasta_resolvida(data_dir: Optional[str] = None) -> str:
    """Pasta de dados em forma canônica: absoluta, sem ``..``/barra final, links e nomes curtos (8.3)
    resolvidos e caixa normalizada. Sem argumento usa ESTOKE_DATA_DIR ou o padrão do app (paths.py),
    então a mesma pasta escrita de formas diferentes dá sempre o mesmo valor."""
    base = data_dir if data_dir else paths.get_app_data_path()
    return os.path.normcase(os.path.realpath(os.path.abspath(base)))


def nome_mutex(data_dir: Optional[str] = None) -> str:
    """Nome do mutex: prefixo fixo + hash da pasta de dados resolvida (pasta diferente = instância diferente)."""
    digest = hashlib.sha1(pasta_resolvida(data_dir).encode("utf-8")).hexdigest()[:16]
    return "Local\\" + f"{paths.APP_DIR_NAME}_{digest}"


def _adquirir_mutex(nome: str) -> bool:
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, nome)
    erro = ctypes.get_last_error()
    if not handle:
        # Sem mutex não dá para provar nada: não bloqueia o boot.
        logger.warning("CreateMutexW falhou (erro %s); seguindo sem trava de instância.", erro)
        return True
    if erro == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle(handle)
        return False
    global _recurso
    _recurso = ("mutex", handle)
    return True


def _adquirir_arquivo(data_dir: str) -> bool:
    caminho = os.path.join(data_dir, "estoke.lock")
    os.makedirs(data_dir, exist_ok=True)
    arq = open(caminho, "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            arq.seek(0)
            msvcrt.locking(arq.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(arq.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        arq.close()
        return False
    global _recurso
    _recurso = ("arquivo", arq)
    return True


def adquirir(data_dir: Optional[str] = None, backend: Optional[str] = None) -> bool:
    """Tenta virar a instância única. True = somos a primeira; False = já existe outra."""
    global _backend_ativo
    if _recurso is not None:
        return True
    pasta = pasta_resolvida(data_dir)
    escolhido = backend or ("mutex" if os.name == "nt" else "arquivo")
    ok = _adquirir_mutex(nome_mutex(pasta)) if escolhido == "mutex" else _adquirir_arquivo(pasta)
    if ok:
        _backend_ativo = escolhido
    return ok


def liberar() -> None:
    """Solta o lock (antes de relançar o app, para o novo processo conseguir adquirir)."""
    global _recurso, _backend_ativo
    recurso, _recurso, _backend_ativo = _recurso, None, None
    if recurso is None:
        return
    tipo, obj = recurso
    try:
        if tipo == "mutex":
            import ctypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle(obj)
        else:
            obj.close()  # fechar o arquivo libera o bloqueio
    except Exception:
        logger.debug("Falha ao liberar o lock de instância única.", exc_info=True)


def focar_janela_existente(titulo: str = TITULO_JANELA) -> bool:
    """Restaura e traz para frente a janela com ``titulo`` (só Windows). True se achou a janela."""
    if os.name != "nt":
        return False
    try:
        import ctypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        user32.FindWindowW.restype = ctypes.c_void_p
        user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        hwnd = user32.FindWindowW(None, titulo)
        if not hwnd:
            return False
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        logger.debug("Falha ao focar a janela existente.", exc_info=True)
        return False


def garantir_instancia_unica(data_dir: Optional[str] = None) -> bool:
    """True = pode seguir o boot. False = já havia outra instância (janela focada); o chamador sai com 0."""
    if adquirir(data_dir):
        return True
    logger.info("Outra instância já está aberta; trazendo a janela para frente.")
    focar_janela_existente()
    return False
