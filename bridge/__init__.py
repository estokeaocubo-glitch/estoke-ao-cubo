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
import secrets
import threading
import time
from typing import Any, Callable, Optional

logger = logging.getLogger("EstokeAoCubo.bridge")

__all__ = [
    "BridgeError", "BridgeSession", "EstokeBridge", "envelope_fail", "envelope_ok",
    "publico", "requer_login", "requer_permissao", "safe_call", "to_jsonable",
]

PERFIS_MULTI_LOJA = frozenset({"admin", "gerente"})
GRANT_TTL_SEGUNDOS = 60.0
SUPERVISOR_MAX_FALHAS = 5
SUPERVISOR_BLOQUEIO_SEGUNDOS = 300.0
_CAMPOS_SESSAO_PROIBIDOS = frozenset({"usuario_id", "loja_id", "operador", "operador_id", "user_id"})
_CHAVES_TETO_GRANT = frozenset({"valor", "desconto", "desconto_pct", "limite", "total"})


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


def requer_login(func: Callable[..., Any]) -> Callable[..., Any]:
    """Exige apenas sessão autenticada (sem chave RBAC específica)."""

    @functools.wraps(func)
    def _wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        self._session.require_user()
        return func(self, *args, **kwargs)

    _wrapper._bridge_access = "autenticado"
    _wrapper._bridge_permissao = None
    return _wrapper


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

def _normalizar_contexto_grant(contexto: Any) -> dict[str, Any]:
    """Valida e normaliza o contexto de um grant de supervisor em ``Decimal`` quando numérico."""
    if contexto is None:
        return {}
    if not isinstance(contexto, dict):
        raise ValueError("Contexto do grant deve ser um objeto (dict).")
    norm: dict[str, Any] = {}
    for k, v in contexto.items():
        chave = str(k).strip()
        if not chave or chave in {"motivo", "exigir_motivo"}:
            continue
        if chave in _CHAVES_TETO_GRANT:
            try:
                dec = decimal.Decimal(str(v))
            except (decimal.InvalidOperation, ValueError, TypeError) as exc:
                raise ValueError(f"Valor inválido em contexto['{chave}'].") from exc
            if not dec.is_finite() or dec < decimal.Decimal("0"):
                raise ValueError(f"Valor negativo ou não finito em contexto['{chave}'].")
            norm[chave] = dec
        else:
            norm[chave] = v
    return norm


class SupervisorRateLimiter:
    """Controle de falhas de autorização de supervisor em nível de app (por supervisor e por operador)."""

    def __init__(self, clock_provider: Callable[[], float]) -> None:
        self._lock = threading.Lock()
        self._clock_provider = clock_provider
        self._registros: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _chaves(supervisor_login: str, operador_id: Any) -> list[str]:
        chaves: list[str] = []
        sup_norm = str(supervisor_login or "").strip().lower()
        if sup_norm:
            chaves.append(f"sup:{sup_norm}")
        if operador_id is not None:
            chaves.append(f"op:{operador_id}")
        return chaves

    def _limpar_se_expirado(self, chave: str, agora: float) -> None:
        rec = self._registros.get(chave)
        if not rec:
            return
        bloqueado_ate = float(rec.get("bloqueado_ate") or 0.0)
        if bloqueado_ate > 0.0:
            if agora >= bloqueado_ate:
                self._registros.pop(chave, None)
        elif agora - float(rec.get("primeira_em") or agora) >= SUPERVISOR_BLOQUEIO_SEGUNDOS:
            self._registros.pop(chave, None)

    def verificar_bloqueio(self, supervisor_login: str, operador_id: Any) -> None:
        """Bloqueia por 5 min se conta do supervisor ou operador atingiu 5 falhas nos últimos 5 min."""
        agora = float(self._clock_provider())
        with self._lock:
            for chave in self._chaves(supervisor_login, operador_id):
                self._limpar_se_expirado(chave, agora)
                rec = self._registros.get(chave)
                if rec and float(rec.get("bloqueado_ate") or 0.0) > agora:
                    raise PermissionError("Muitas tentativas. Aguarde alguns minutos.")

    def registrar_falha(self, supervisor_login: str, operador_id: Any) -> tuple[int, bool]:
        """Registra falha por conta de supervisor e por operador; bloqueia na 5ª falha na janela de 5 min."""
        agora = float(self._clock_provider())
        max_falhas = 0
        bloqueado = False
        with self._lock:
            for chave in self._chaves(supervisor_login, operador_id):
                self._limpar_se_expirado(chave, agora)
                rec = self._registros.get(chave)
                if rec is None:
                    rec = {"contagem": 0, "primeira_em": agora, "bloqueado_ate": 0.0}
                    self._registros[chave] = rec
                rec["contagem"] += 1
                if rec["contagem"] >= SUPERVISOR_MAX_FALHAS:
                    rec["bloqueado_ate"] = agora + SUPERVISOR_BLOQUEIO_SEGUNDOS
                    bloqueado = True
                if rec["contagem"] > max_falhas:
                    max_falhas = rec["contagem"]
        return max_falhas, bloqueado

    def limpar_falhas(self, supervisor_login: str, operador_id: Any) -> None:
        with self._lock:
            for chave in self._chaves(supervisor_login, operador_id):
                self._registros.pop(chave, None)


class BridgeSession:
    """Usuário autenticado, loja ativa e grants temporários de supervisor da janela web."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._lock = threading.RLock()
        self._user: Optional[dict] = None
        self._loja_ativa_id: Optional[int] = None
        self._fullscreen = False
        self._clock = clock
        self._grants: dict[str, dict[str, Any]] = {}

    def start(self, user: dict) -> None:
        with self._lock:
            self._user = dict(user)
            self._loja_ativa_id = int(user.get("loja_id") or 1)
            self._grants.clear()

    def clear(self) -> None:
        with self._lock:
            self._user = None
            self._loja_ativa_id = None
            self._grants.clear()

    def criar_grant(
        self,
        acao: str,
        autorizado_por: dict[str, Any],
        contexto: Any = None,
        ttl_s: Optional[float] = None,
    ) -> str:
        """Registra um grant efêmero e de uso único na sessão, retornando apenas ``grant_id``."""
        acao_limpa = str(acao or "").strip()
        if not acao_limpa:
            raise ValueError("Ação do grant não informada.")
        ctx_norm = _normalizar_contexto_grant(contexto)
        ttl = GRANT_TTL_SEGUNDOS if ttl_s is None else float(ttl_s)
        grant_id = secrets.token_urlsafe(16)
        with self._lock:
            self._grants[grant_id] = {
                "id": grant_id,
                "acao": acao_limpa,
                "contexto": ctx_norm,
                "autorizado_por": {
                    "approved": True,
                    "supervisor_id": autorizado_por.get("supervisor_id"),
                    "supervisor_nome": autorizado_por.get("supervisor_nome"),
                    "supervisor_perfil": autorizado_por.get("supervisor_perfil"),
                    "motivo": autorizado_por.get("motivo") or "",
                },
                "expira_em": float(self._clock()) + ttl,
                "usado": False,
            }
        return grant_id

    def consumir_grant(
        self,
        acao: str,
        grant_id: Any = None,
        contexto: Any = None,
    ) -> dict[str, Any]:
        """
        Valida e consome atomicamente um grant de supervisor.

        Gerente/admin autenticados na sessão têm isenção decidida no servidor.
        """
        user = self.require_user()
        perfil = str(user.get("perfil") or "")
        if perfil in PERFIS_MULTI_LOJA:
            return {
                "approved": True,
                "isento": True,
                "supervisor_id": user.get("id"),
                "supervisor_nome": user.get("nome") or "Supervisor",
                "supervisor_perfil": perfil,
                "motivo": "Operador gerente/admin isento.",
            }

        acao_limpa = str(acao or "").strip()
        gid = str(grant_id or "").strip()
        if not gid:
            raise PermissionError("Autorização de supervisor obrigatória para esta operação.")
        ctx_req = _normalizar_contexto_grant(contexto)

        with self._lock:
            grant = self._grants.get(gid)
            if grant is None:
                raise PermissionError("Autorização de supervisor inválida ou inexistente.")
            if grant["usado"]:
                raise PermissionError("Autorização de supervisor já utilizada.")
            if float(self._clock()) > grant["expira_em"]:
                raise PermissionError("Autorização de supervisor expirada.")
            if grant["acao"] != acao_limpa:
                raise PermissionError("Autorização emitida para outra operação.")

            ctx_grant = grant["contexto"]
            for chave, val_req in ctx_req.items():
                if chave in _CHAVES_TETO_GRANT:
                    if chave not in ctx_grant:
                        raise PermissionError(f"Autorização não cobre limite de '{chave}'.")
                    if val_req > ctx_grant[chave]:
                        raise PermissionError(f"Valor de '{chave}' excede o autorizado pelo supervisor.")
                elif chave in ctx_grant and str(ctx_grant[chave]) != str(val_req):
                    raise PermissionError(f"Contexto divergente para '{chave}'.")
            for chave, val_grant in ctx_grant.items():
                if chave not in _CHAVES_TETO_GRANT and chave not in ctx_req:
                    raise PermissionError(f"Contexto obrigatório ausente para '{chave}'.")

            grant["usado"] = True
            auth_info = dict(grant["autorizado_por"])
            auth_info["isento"] = False
            auth_info["grant_id"] = gid
            return auth_info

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

from bridge.fachada_comum import FachadaComumMixin  # noqa: E402  (precisa dos decoradores acima)
from bridge.fachada_catalogo import FachadaCatalogoMixin  # noqa: E402
from bridge.fachada_financeiro import FachadaFinanceiroMixin  # noqa: E402
from bridge.fachada_operacao import FachadaOperacaoMixin  # noqa: E402


class EstokeBridge(FachadaComumMixin, FachadaCatalogoMixin, FachadaFinanceiroMixin, FachadaOperacaoMixin):
    """
    Objeto ``js_api`` do PyWebView. Métodos das frentes do Marco 4 vêm dos mixins ``bridge/fachada_*.py``.

    Só métodos públicos (sem ``_``) ficam visíveis ao JS. Atributos internos começam com ``_``
    para o pywebview não introspectar Database, serviços etc.
    """

    def __init__(
        self,
        db: Any = None,
        config_module: Any = None,
        update_fetcher: Optional[Callable[..., Any]] = None,
        on_session_started: Optional[Callable[[dict], None]] = None,
        mp_service: Any = None,
        fiscal_service: Any = None,
        outbox_service: Any = None,
        hardware_service: Any = None,
        printer_factory: Optional[Callable[[], Any]] = None,
    ) -> None:
        from bridge.events import EventDispatcher
        from bridge.app_bridge import AppBridge
        from bridge.auth_bridge import AuthBridge
        from bridge.caixa_bridge import CaixaBridge
        from bridge.dashboard_bridge import DashboardBridge
        from bridge.jobs import JobRunner
        from bridge.pdv_bridge import PdvBridge
        from bridge.servico_bridge import ServicoBridge

        if db is None:
            import database
            db = database.Database()
        if config_module is None:
            import config as config_module  # noqa: WPS433

        self._db = db
        self._config = config_module
        self._session = BridgeSession()
        self._sup_limiter = SupervisorRateLimiter(lambda: self._session._clock())
        self._events = EventDispatcher()
        self._jobs = JobRunner(self._events, self._session, max_workers=4)
        self._window = None
        self._update_fetcher = update_fetcher
        self._mp_service_custom = mp_service
        self._fiscal_service_custom = fiscal_service
        self._outbox_service_custom = outbox_service
        self._hardware_service_custom = hardware_service
        self._printer_factory_custom = printer_factory
        self._on_session_started_externo = on_session_started
        self._on_session_started = self._sessao_iniciada
        self._app = AppBridge(self)
        self._auth = AuthBridge(self)
        self._dash = DashboardBridge(self)
        self._caixa = CaixaBridge(self)
        self._servico = ServicoBridge(self)
        self._pdv = PdvBridge(self)

    def _on_window_closing(self) -> bool:
        """Impede fechar a janela web enquanto houver cobrança ativa na maquininha Point."""
        if self._pdv.tem_tef_ativo():
            msg = "Há um pagamento em andamento na maquininha. Cancele ou aguarde."
            self._events.emit("tef_close_blocked", {"message": msg})
            return False
        return True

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
        self._jobs.parar(timeout=5.0, reiniciar=False)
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
    @publico
    def get_efeitos_visuais(self) -> dict:
        return self._app.get_efeitos_visuais()

    @safe_call
    @requer_login
    def set_efeitos_visuais(self, nivel: Any) -> dict:
        return self._app.set_efeitos_visuais(nivel)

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
    @requer_login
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
        self,
        login: str,
        senha: str,
        acao: str,
        contexto: Any = None,
        motivo: str = "",
        exigir_motivo: Any = False,
    ) -> dict:
        return self._auth.autorizar_supervisor(login, senha, acao, contexto, motivo, exigir_motivo)

    # -- caixa_bridge (Marco 3) --
    @safe_call
    @requer_permissao("caixa")
    def caixa_obter_estado(self) -> dict:
        return self._caixa.caixa_obter_estado()

    @safe_call
    @requer_permissao("caixa")
    def caixa_abrir(self, valor_inicial: Any, observacao: str = "") -> dict:
        return self._caixa.caixa_abrir(valor_inicial, observacao)

    @safe_call
    @requer_permissao("caixa")
    def caixa_fechar(
        self,
        valor_dinheiro: Any = None,
        valor_pix: Any = None,
        valor_cartao: Any = None,
        observacao: str = "",
    ) -> dict:
        return self._caixa.caixa_fechar(valor_dinheiro, valor_pix, valor_cartao, observacao)

    @safe_call
    @requer_permissao("caixa")
    def caixa_registrar_suprimento(
        self, valor: Any, motivo: str = "Reforço de troco", observacao: str = ""
    ) -> dict:
        return self._caixa.caixa_registrar_suprimento(valor, motivo, observacao)

    @safe_call
    @requer_permissao("caixa")
    def caixa_registrar_sangria(
        self, valor: Any, motivo: str, observacao: str = "", grant_id: Any = None
    ) -> dict:
        return self._caixa.caixa_registrar_sangria(valor, motivo, observacao, grant_id)

    @safe_call
    @requer_permissao("caixa")
    def caixa_abrir_gaveta(self, grant_id: Any = None) -> dict:
        return self._caixa.caixa_abrir_gaveta(grant_id)

    # -- servico_bridge (Marco 3) --
    @safe_call
    @requer_permissao("vender")
    def servico_carregar_config_e_auxiliares(self) -> dict:
        return self._servico.servico_carregar_config_e_auxiliares()

    @safe_call
    @requer_permissao("vender")
    def servico_listar(self, dias: Any = 90, status: str = "", busca: str = "") -> dict:
        return self._servico.servico_listar(dias, status, busca)

    @safe_call
    @requer_permissao("vender")
    def servico_registrar(self, payload: Any) -> dict:
        return self._servico.servico_registrar(payload)

    @safe_call
    @requer_permissao("vender")
    def servico_avancar_status(self, servico_id: Any) -> dict:
        return self._servico.servico_avancar_status(servico_id)

    @safe_call
    @requer_permissao("vender")
    def servico_gerar_nota(self, servico_id: Any) -> dict:
        return self._servico.servico_gerar_nota(servico_id)

    # -- pdv_bridge (Marco 3 Parte 2) --
    @safe_call
    @requer_permissao("vender")
    def pdv_carregar_auxiliares(self) -> dict:
        return self._pdv.pdv_carregar_auxiliares()

    @safe_call
    @requer_permissao("vender")
    def pdv_buscar_produtos(self, termo: str = "", limite: Any = 50) -> dict:
        return self._pdv.pdv_buscar_produtos(termo, limite)

    @safe_call
    @requer_permissao("vender")
    def pdv_calcular_totais(
        self,
        itens: Any,
        desconto: Any = "0.00",
        tipo_desconto: str = "R$",
        pagamentos: Any = None,
    ) -> dict:
        return self._pdv.pdv_calcular_totais(itens, desconto, tipo_desconto, pagamentos)

    @safe_call
    @requer_permissao("vender")
    def pdv_remover_item(
        self,
        itens: Any,
        indice: Any,
        grant_id: Any = None,
        checkout_id: Any = None,
    ) -> dict:
        return self._pdv.pdv_remover_item(itens, indice, grant_id, checkout_id)

    @safe_call
    @requer_permissao("vender")
    def pdv_iniciar_checkout(self) -> dict:
        return self._pdv.pdv_iniciar_checkout()

    @safe_call
    @requer_permissao("vender")
    def pdv_iniciar_tef_point(
        self,
        checkout_id: Any,
        valor: Any,
        tipo_cartao: str = "credit_card",
        parcelas: Any = 1,
        poll_interval: Any = 1.0,
        timeout_seconds: Any = None,
        dados_venda: Any = None,
    ) -> dict:
        return self._pdv.pdv_iniciar_tef_point(
            checkout_id, valor, tipo_cartao, parcelas, poll_interval, timeout_seconds, dados_venda
        )

    @safe_call
    @requer_permissao("vender")
    def pdv_cancelar_tef_point(self, job_id: Any) -> dict:
        return self._pdv.pdv_cancelar_tef_point(job_id)

    @safe_call
    @requer_permissao("vender")
    def pdv_gerar_pix_pdv(
        self, checkout_id: Any, valor: Any, cliente_nome: str = "Consumidor Final"
    ) -> dict:
        return self._pdv.pdv_gerar_pix_pdv(checkout_id, valor, cliente_nome)

    @safe_call
    @requer_permissao("vender")
    def pdv_finalizar_venda(self, payload: Any) -> dict:
        return self._pdv.pdv_finalizar_venda(payload)

    @safe_call
    @requer_permissao("vender")
    def pdv_salvar_rascunho(self, payload: Any) -> dict:
        return self._pdv.pdv_salvar_rascunho(payload)

    @safe_call
    @requer_permissao("vender")
    def pdv_limpar_rascunho(self) -> dict:
        return self._pdv.pdv_limpar_rascunho()

    @safe_call
    @requer_permissao("vender")
    def pdv_suspender_venda(self, payload: Any) -> dict:
        return self._pdv.pdv_suspender_venda(payload)

    @safe_call
    @requer_permissao("vender")
    def pdv_listar_suspensas(self) -> dict:
        return self._pdv.pdv_listar_suspensas()

    @safe_call
    @requer_permissao("vender")
    def pdv_retomar_suspensa(self, suspensa_id: Any) -> dict:
        return self._pdv.pdv_retomar_suspensa(suspensa_id)

    @safe_call
    @requer_permissao("vender")
    def pdv_excluir_suspensa(self, suspensa_id: Any, motivo: str = "") -> dict:
        return self._pdv.pdv_excluir_suspensa(suspensa_id, motivo)

    @safe_call
    @requer_permissao("vender")
    def pdv_ler_peso_balanca(self, porta: Optional[str] = None, timeout: Any = 0.6) -> dict:
        return self._pdv.pdv_ler_peso_balanca(porta, timeout)

    @safe_call
    @requer_permissao("vender")
    def pdv_decodificar_barcode_imagem(self, frame_b64: Any) -> dict:
        return self._pdv.pdv_decodificar_barcode_imagem(frame_b64)

    @safe_call
    @requer_permissao("vender")
    def pdv_reimprimir_ultimo_cupom(self) -> dict:
        return self._pdv.pdv_reimprimir_ultimo_cupom()

    @safe_call
    @requer_permissao("vender")
    def pdv_cancelar_venda(self, transacao_id: Any, motivo: str, grant_id: Any = None) -> dict:
        return self._pdv.pdv_cancelar_venda(transacao_id, motivo, grant_id)
