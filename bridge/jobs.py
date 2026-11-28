# -*- coding: utf-8 -*-
"""
Executor assíncrono de tarefas longas da bridge v2.0 (F1c).

- Pool limitado com ``ThreadPoolExecutor(max_workers=4)``.
- ``iniciar(nome, fn, *args, **kwargs)`` devolve ``job_id`` imediatamente (< 50 ms).
- O resultado (``job_done``), progresso (``job_progress``) ou erro sanitizado
  (``job_failed``) é entregue ao JS via :class:`bridge.events.EventDispatcher`
  com o mesmo envelope padrão do ``@safe_call``.
- Cada job captura um snapshot imutável de ``usuario`` e ``loja_ativa_id`` da sessão
  no momento da criação e expõe um ``cancel_event`` cooperativo em ``get_current_job()``.
- Desligamento ordenado (``parar``): recusa novos jobs, sinaliza cancelamento e aguarda
  os em andamento com timeout antes do fechamento do banco.
"""
from __future__ import annotations

import concurrent.futures
import dataclasses
import logging
import secrets
import threading
from typing import Any, Callable, Optional

from bridge import BridgeError, _mapear_excecao, to_jsonable

logger = logging.getLogger("EstokeAoCubo.bridge.jobs")

_JOB_LOCAL = threading.local()


@dataclasses.dataclass(frozen=True)
class JobContext:
    """Contexto imutável capturado no instante em que o job é enfileirado."""

    job_id: str
    nome: str
    usuario: Optional[dict[str, Any]]
    loja_ativa_id: Optional[int]
    cancel_event: threading.Event
    _emit_progress: Callable[[str, str, Any], None] = dataclasses.field(repr=False, compare=False)

    def emit_progress(self, data: Any = None) -> None:
        """Publica evento ``job_progress`` para o frontend durante a execução do job."""
        self._emit_progress(self.job_id, self.nome, data)


def get_current_job() -> Optional[JobContext]:
    """Retorna o :class:`JobContext` ativo na thread trabalhadora atual, se houver."""
    return getattr(_JOB_LOCAL, "current", None)


class JobRunner:
    """Gerenciador assíncrono de jobs longos com desligamento ordenado."""

    def __init__(
        self,
        events: Any,
        session: Any,
        max_workers: int = 4,
    ) -> None:
        self._events = events
        self._session = session
        self._max_workers = max(1, int(max_workers))
        self._lock = threading.Lock()
        self._aceitando = True
        self._executor = self._novo_executor()
        self._ativos: dict[str, tuple[concurrent.futures.Future, threading.Event]] = {}

    def _novo_executor(self) -> concurrent.futures.ThreadPoolExecutor:
        return concurrent.futures.ThreadPoolExecutor(
            max_workers=self._max_workers,
            thread_name_prefix="EstokeJob",
        )

    def _emitir_progresso(self, job_id: str, nome: str, data: Any) -> None:
        self._events.emit(
            "job_progress",
            {"job_id": job_id, "nome": nome, "data": to_jsonable(data)},
        )

    def iniciar(
        self,
        nome: str,
        fn: Callable[..., Any],
        *args: Any,
        pass_context: bool = False,
        **kwargs: Any,
    ) -> str:
        """
        Agenda ``fn(*args, **kwargs)`` no pool e retorna ``job_id`` imediatamente.

        Captura snapshot de usuário e loja ativa da sessão no instante da chamada.
        """
        nome_limpo = str(nome or "").strip()
        if not nome_limpo:
            raise ValueError("Nome do job não informado.")
        if not callable(fn):
            raise ValueError("Função do job inválida.")

        user_snap = self._session.user if self._session is not None else None
        loja_snap = self._session.loja_ativa_id if self._session is not None else None
        job_id = secrets.token_urlsafe(12)
        cancel_evt = threading.Event()
        ctx = JobContext(
            job_id=job_id,
            nome=nome_limpo,
            usuario=dict(user_snap) if user_snap else None,
            loja_ativa_id=loja_snap,
            cancel_event=cancel_evt,
            _emit_progress=self._emitir_progresso,
        )

        def _executar() -> None:
            _JOB_LOCAL.current = ctx
            try:
                if cancel_evt.is_set():
                    raise BridgeError("JOB_CANCELLED", "Operação cancelada.")
                resultado = fn(ctx, *args, **kwargs) if pass_context else fn(*args, **kwargs)
                self._events.emit(
                    "job_done",
                    {
                        "job_id": job_id,
                        "nome": nome_limpo,
                        "ok": True,
                        "data": to_jsonable(resultado),
                        "error": None,
                    },
                )
            except Exception as exc:
                falha = _mapear_excecao(exc, f"job:{nome_limpo}")
                self._events.emit(
                    "job_failed",
                    {
                        "job_id": job_id,
                        "nome": nome_limpo,
                        "ok": False,
                        "data": None,
                        "error": falha["error"],
                    },
                )
            finally:
                _JOB_LOCAL.current = None
                with self._lock:
                    self._ativos.pop(job_id, None)

        with self._lock:
            if not self._aceitando:
                raise BridgeError("SHUTTING_DOWN", "Sistema em desligamento; não é possível iniciar novos jobs.")
            fut = self._executor.submit(_executar)
            self._ativos[job_id] = (fut, cancel_evt)

        return job_id

    def ativos_count(self) -> int:
        with self._lock:
            return len(self._ativos)

    def parar(self, timeout: float = 5.0, reiniciar: bool = False) -> bool:
        """
        Impede novos jobs, sinaliza cancelamento nos ativos e aguarda até ``timeout``.

        Retorna True se todos os jobs encerraram dentro do prazo.
        """
        with self._lock:
            self._aceitando = False
            executor_atual = self._executor
            itens = list(self._ativos.values())
            futures: list[concurrent.futures.Future] = []
            for fut, cancel_evt in itens:
                cancel_evt.set()
                if not fut.cancel():
                    futures.append(fut)

        terminou_tudo = True
        if futures:
            _done, not_done = concurrent.futures.wait(
                futures,
                timeout=max(0.0, float(timeout)),
            )
            terminou_tudo = len(not_done) == 0

        try:
            executor_atual.shutdown(wait=False, cancel_futures=True)
        except TypeError:  # pragma: no cover
            executor_atual.shutdown(wait=False)

        with self._lock:
            if reiniciar:
                self._ativos.clear()
                self._executor = self._novo_executor()
                self._aceitando = True

        return terminou_tudo
