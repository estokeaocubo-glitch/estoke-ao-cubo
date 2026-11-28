# -*- coding: utf-8 -*-
"""
Camada bridge da Interface v2.0 (PyWebView).

Python puro: só valida parâmetros, delega para ``services/*`` e ``database.py`` e serializa
a resposta. Nenhuma regra de negócio mora aqui.

Todo método público de :class:`EstokeBridge` (exposto ao JS como ``window.pywebview.api``)
devolve o envelope::

    {"ok": bool, "data": <json>, "error": {"code": str, "message": str} | None}

Exceções nunca vazam stacktrace para o frontend: o traceback vai para o logger.
"""
from __future__ import annotations

import datetime as _dt
import decimal
import functools
import logging
import math
import threading
from typing import Any, Callable, Optional

logger = logging.getLogger("EstokeAoCubo.bridge")

__all__ = [
    "BridgeError",
    "BridgeSession",
    "EstokeBridge",
    "envelope_fail",
    "envelope_ok",
    "publico",
    "requer_permissao",
    "safe_call",
    "to_jsonable",
]

PERFIS_MULTI_LOJA = frozenset({"admin", "gerente"})
_CAMPOS_SESSAO_PROIBIDOS = frozenset({"usuario_id", "loja_id", "operador", "operador_id", "user_id"})


class BridgeError(Exception):
    """Erro de domínio da bridge com código estável para o frontend."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = str(code)
        self.message = str(message)


# ---------------------------------------------------------------------------
# Serialização determinística
# ---------------------------------------------------------------------------

def to_jsonable(value: Any) -> Any:
    """
    Converte ``value`` em estrutura JSON determinística.

    - ``Decimal`` vira string (dinheiro nunca trafega como float); NaN/Infinity viram ``None``.
    - ``date``/``datetime``/``time`` viram ISO-8601.
    - ``float`` NaN/Infinity viram ``None``.
    - ``dict`` tem as chaves convertidas para ``str``; ``set`` vira lista ordenada.
    - ``pandas.DataFrame`` vira lista de dicts; escalares numpy/pandas viram nativos.
    """
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, decimal.Decimal):
        return str(value) if value.is_finite() else None
    if isinstance(value, (_dt.datetime, _dt.date, _dt.time)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, (set, frozenset)):
        itens = [to_jsonable(v) for v in value]
        return sorted(itens, key=lambda x: (str(type(x)), str(x)))
    if isinstance(value, (bytes, bytearray)):
        return None

    # pandas / numpy sem importar os módulos quando não usados
    mod = type(value).__module__ or ""
    if mod.startswith("pandas"):
        if hasattr(value, "to_dict") and hasattr(value, "columns"):
            return [to_jsonable(r) for r in value.to_dict(orient="records")]
        if hasattr(value, "to_dict"):
            return to_jsonable(value.to_dict())
        if hasattr(value, "isoformat"):
            try:
                return value.isoformat()
            except Exception:  # NaT
                return None
        try:
            import pandas as pd  # noqa: WPS433
            if pd.isna(value):
                return None
        except Exception:
            pass
    if mod.startswith("numpy"):
        if hasattr(value, "tolist"):
            return to_jsonable(value.tolist())
        if hasattr(value, "item"):
            return to_jsonable(value.item())
    return str(value)


def envelope_ok(data: Any = None) -> dict:
    return {"ok": True, "data": to_jsonable(data), "error": None}


def envelope_fail(code: str, message: str) -> dict:
    return {"ok": False, "data": None, "error": {"code": str(code), "message": str(message)}}


def _mapear_excecao(exc: Exception, origem: str) -> dict:
    """Converte exceção interna ou de domínio para o envelope de erro padrão da bridge."""
    if isinstance(exc, BridgeError):
        return envelope_fail(exc.code, exc.message)
    if isinstance(exc, PermissionError):
        return envelope_fail("PERMISSION_DENIED", str(exc) or "Permissão negada.")
    if isinstance(exc, ValueError):
        logger.info("Bridge %s: entrada inválida: %s", origem, exc)
        return envelope_fail("INVALID_INPUT", str(exc) or "Entrada inválida.")
    if isinstance(exc, TypeError):
        logger.info("Bridge %s: parâmetros inválidos: %s", origem, exc)
        return envelope_fail("INVALID_INPUT", "Parâmetros inválidos.")
    logger.exception("Bridge %s: erro interno", origem, exc_info=exc)
    return envelope_fail("INTERNAL_ERROR", "Erro interno. Consulte o log.")


def _sanitizar_valor(valor: Any, campos_ignorados: set[str]) -> Any:
    if isinstance(valor, dict):
        limpo: dict[Any, Any] = {}
        for k, v in valor.items():
            if isinstance(k, str) and k in _CAMPOS_SESSAO_PROIBIDOS:
                campos_ignorados.add(k)
                continue
            limpo[k] = _sanitizar_valor(v, campos_ignorados)
        return limpo
    if isinstance(valor, list):
        return [_sanitizar_valor(v, campos_ignorados) for v in valor]
    if isinstance(valor, tuple):
        return tuple(_sanitizar_valor(v, campos_ignorados) for v in valor)
    return valor


def _sanitizar_argumentos(func: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]) -> tuple[tuple[Any, ...], dict[str, Any]]:
    """Remove campos controlados pela sessão vindos do JS e registra aviso sem vazar valores."""
    campos_ignorados: set[str] = set()
    permitir_loja_kw = func.__name__ == "set_loja_ativa"
    new_args = tuple(args[:1]) + tuple(_sanitizar_valor(a, campos_ignorados) for a in args[1:]) if args and hasattr(args[0], "_session") else tuple(_sanitizar_valor(a, campos_ignorados) for a in args)
    new_kwargs: dict[str, Any] = {}
    for k, v in kwargs.items():
        if k in _CAMPOS_SESSAO_PROIBIDOS and not (permitir_loja_kw and k == "loja_id"):
            campos_ignorados.add(k)
            continue
        new_kwargs[k] = _sanitizar_valor(v, campos_ignorados)
    if campos_ignorados:
        logger.warning(
            "Bridge %s: campo(s) controlado(s) pela sessão ignorado(s) (%s).",
            func.__name__,
            ", ".join(sorted(campos_ignorados)),
        )
    return new_args, new_kwargs


def publico(func: Callable[..., Any]) -> Callable[..., Any]:
    """Marca método da bridge como acessível sem login/permissão prévia."""
    func._bridge_access = "publico"
    func._bridge_permissao = None
    return func


def requer_permissao(chave: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Exige sessão autenticada e permissão ``chave`` via ``AuthService.tem_permissao``."""
    from services.auth_service import AuthService, CHAVES_PERMISSAO_VALIDAS

    if chave not in CHAVES_PERMISSAO_VALIDAS:
        raise ValueError(f"Chave de permissão desconhecida na bridge: {chave!r}")

    def _decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def _wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
            user = self._session.require_user()
            auth = AuthService(self._db, self._config)
            if not auth.tem_permissao(user, chave):
                raise PermissionError(f"Seu perfil não possui permissão para esta operação ({chave}).")
            return func(self, *args, **kwargs)

        _wrapper._bridge_access = "protegido"
        _wrapper._bridge_permissao = chave
        return _wrapper

    return _decorator


def safe_call(func: Callable[..., Any]) -> Callable[..., dict]:
    """Decorador: sanitiza campos de sessão, executa ``func`` e devolve sempre o envelope."""

    @functools.wraps(func)
    def _wrapper(*args: Any, **kwargs: Any) -> dict:
        try:
            args_limpos, kwargs_limpos = _sanitizar_argumentos(func, args, kwargs)
            return envelope_ok(func(*args_limpos, **kwargs_limpos))
        except Exception as exc:
            return _mapear_excecao(exc, func.__name__)

    return _wrapper


# ---------------------------------------------------------------------------
# Estado de sessão (thread-safe: o pywebview chama a js_api em threads)
# ---------------------------------------------------------------------------

class BridgeSession:
    """Usuário autenticado e loja ativa da janela web."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._user: Optional[dict] = None
        self._loja_ativa_id: Optional[int] = None
        self._fullscreen = False

    def start(self, user: dict) -> None:
        with self._lock:
            self._user = dict(user)
            self._loja_ativa_id = int(user.get("loja_id") or 1)

    def clear(self) -> None:
        with self._lock:
            self._user = None
            self._loja_ativa_id = None

    @property
    def user(self) -> Optional[dict]:
        with self._lock:
            return dict(self._user) if self._user else None

    @property
    def loja_ativa_id(self) -> Optional[int]:
        with self._lock:
            return self._loja_ativa_id

    def set_loja_ativa(self, loja_id: int) -> None:
        with self._lock:
            self._loja_ativa_id = int(loja_id)

    def toggle_fullscreen(self) -> bool:
        with self._lock:
            self._fullscreen = not self._fullscreen
            return self._fullscreen

    def require_user(self) -> dict:
        user = self.user
        if not user:
            raise BridgeError("NOT_AUTHENTICATED", "Faça login para continuar.")
        return user


# ---------------------------------------------------------------------------
# Agregadora exposta ao JS
# ---------------------------------------------------------------------------

class EstokeBridge:
    """
    Objeto ``js_api`` do PyWebView.

    Só métodos públicos (sem ``_``) ficam visíveis ao JS. Atributos internos começam com ``_``
    para o pywebview não introspectar Database, serviços etc.
    """

    def __init__(
        self,
        db: Any = None,
        config_module: Any = None,
        update_fetcher: Optional[Callable[..., Any]] = None,
        on_session_started: Optional[Callable[[dict], None]] = None,
    ) -> None:
        from bridge.events import EventDispatcher
        from bridge.app_bridge import AppBridge
        from bridge.auth_bridge import AuthBridge
        from bridge.dashboard_bridge import DashboardBridge

        if db is None:
            import database
            db = database.Database()
        if config_module is None:
            import config as config_module  # noqa: WPS433

        self._db = db
        self._config = config_module
        self._session = BridgeSession()
        self._events = EventDispatcher()
        self._window = None
        self._update_fetcher = update_fetcher
        self._on_session_started_externo = on_session_started
        self._on_session_started = self._sessao_iniciada
        self._app = AppBridge(self)
        self._auth = AuthBridge(self)
        self._dash = DashboardBridge(self)

    def _sessao_iniciada(self, user: dict) -> None:
        """Pós-login: monitor do dashboard (alertas, tick, update) e rotinas do app (workers)."""
        try:
            self._dash._on_login()
        except Exception:
            logger.exception("Falha ao iniciar o monitor do dashboard.")
        if self._on_session_started_externo is not None:
            self._on_session_started_externo(user)

    # -- integração com a janela (não exposto ao JS) --
    def _bind_window(self, window: Any) -> None:
        self._window = window
        self._events.bind_window(window)

    def _shutdown(self) -> None:
        self._dash._shutdown()
        self._events.close()

    # -- utilitário --
    @safe_call
    @publico
    def ping(self) -> dict:
        return {"pong": True}

    # -- app_bridge --
    @safe_call
    @publico
    def get_bootstrap(self) -> dict:
        return self._app.get_bootstrap()

    @safe_call
    @publico
    def get_theme(self) -> str:
        return self._app.get_theme()

    @safe_call
    @publico
    def set_theme(self, theme: str) -> str:
        return self._app.set_theme(theme)

    @safe_call
    @requer_permissao("vender")
    def list_lojas(self) -> dict:
        return self._app.list_lojas()

    @safe_call
    @requer_permissao("ver_config")
    def set_loja_ativa(self, loja_id: Any) -> dict:
        return self._app.set_loja_ativa(loja_id)

    @safe_call
    @publico
    def toggle_fullscreen(self) -> dict:
        return self._app.toggle_fullscreen()

    @safe_call
    @publico
    def get_sidebar_menu(self) -> dict:
        return self._app.get_sidebar_menu()

    @safe_call
    @publico
    def check_updates_status(self) -> dict:
        return self._app.check_updates_status()

    # -- dashboard_bridge --
    @safe_call
    @requer_permissao("vender")
    def get_resumo(self, periodo: Any = "30d") -> dict:
        return self._dash.get_resumo(periodo)

    @safe_call
    @requer_permissao("vender")
    def get_graficos(self, periodo: Any = "30d") -> dict:
        return self._dash.get_graficos(periodo)

    @safe_call
    @requer_permissao("ver_relatorio")
    def list_metas(self) -> list:
        return self._dash.list_metas()

    @safe_call
    @requer_permissao("ver_relatorio")
    def create_meta(self, titulo: Any, prazo: Any = None, descricao: Any = "") -> dict:
        return self._dash.create_meta(titulo, prazo, descricao)

    @safe_call
    @requer_permissao("ver_relatorio")
    def toggle_meta(self, meta_id: Any) -> dict:
        return self._dash.toggle_meta(meta_id)

    @safe_call
    @requer_permissao("ver_relatorio")
    def delete_meta(self, meta_id: Any) -> dict:
        return self._dash.delete_meta(meta_id)

    @safe_call
    @requer_permissao("vender")
    def get_alertas(self) -> dict:
        return self._dash.get_alertas()

    # -- auth_bridge --
    @safe_call
    @publico
    def get_first_access_catalog(self) -> dict:
        return self._auth.get_first_access_catalog()

    @safe_call
    @publico
    def complete_first_access(self, nicho: str, aceite_termos: Any = False) -> dict:
        return self._auth.complete_first_access(nicho, aceite_termos)

    @safe_call
    @publico
    def login(self, login: str, senha: str) -> dict:
        return self._auth.login(login, senha)

    @safe_call
    @publico
    def logout(self) -> dict:
        return self._auth.logout()

    @safe_call
    @publico
    def get_current_session(self) -> dict:
        return self._auth.get_current_session()

    @safe_call
    @requer_permissao("vender")
    def autorizar_supervisor(
        self, login: str, senha: str, acao: str, motivo: str = "", exigir_motivo: Any = False
    ) -> dict:
        return self._auth.autorizar_supervisor(login, senha, acao, motivo, exigir_motivo)
