# -*- coding: utf-8 -*-
"""
Sub-ponte de sistema da Frente C (Marco 4): lojas, usuários e Configurações.

Regras:
- sem SQL nem regra de negócio (tudo em ``services/``); aqui entram só os dados da sessão,
  a resolução de arquivo/pasta pelo identificador do seletor e a emissão de eventos;
- operador, perfil e loja vêm de ``self._root._session`` (nunca do JS);
- senha, hash, token, CSC e chave nunca saem daqui (só "configurado: sim/não").
"""
from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Any

import reinicio
from bridge import BridgeError
from bridge.cadastro_bridge import _dados, _inteiro, _txt

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.sistema")
PERFIS = ("admin", "gerente", "vendedor", "caixa")


class SistemaBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root
        self._chat_lock = threading.Lock()
        self._chat_ativos: dict[int, list] = {}  # usuário -> [job_id, evento de cancelamento]

    # -- acesso a services/sessão ------------------------------------------------
    def _cad(self) -> Any:
        from services.cadastro_service import CadastroService

        return CadastroService(self._root._db)

    def _cfg(self) -> Any:
        from services.config_service import ConfigService

        return ConfigService(self._root._db, self._root._config)

    def _operador(self) -> dict:
        return self._root._session.require_user()

    def _emitir(self, dominio: str, acao: str) -> None:
        self._root._events.emit("cadastro_changed", {"dominio": dominio, "acao": acao})

    def _arquivo(self, identificador: Any, tipo: str) -> str:
        """Troca o identificador do seletor pelo caminho (caminho cru do JS é recusado)."""
        return self._root._arquivos().resolver(identificador, tipo)

    # -- lojas ----------------------------------------------------------------------
    @staticmethod
    def _loja_dto(r: dict) -> dict:
        return {k: (int(r["id"]) if k == "id" else _txt(r.get(k))) for k in ("id", "nome", "endereco", "telefone", "cnpj")}

    def loja_listar(self) -> dict:
        self._operador()
        return {"lojas": [self._loja_dto(r) for r in self._cad().listar_lojas()]}

    def loja_criar(self, payload: Any) -> dict:
        self._operador()
        d = _dados(payload)
        novo = self._cad().adicionar_loja(d.get("nome"), d.get("endereco"), d.get("telefone"), d.get("cnpj"))
        self._emitir("loja", "criada")
        return {"id": int(novo), "mensagem": "Loja adicionada!"}

    def loja_remover(self, loja: Any) -> dict:
        self._operador()
        lid = _inteiro(loja, "loja")
        sessao = self._root._session
        ativa = int(sessao.loja_ativa_id or self._operador().get("loja_id") or 1)  # igual às demais pontes
        self._cad().desativar_loja_da_tela(lid, ativa)
        self._emitir("loja", "desativada")
        return {"id": lid, "mensagem": "Loja desativada."}

    # -- usuários -------------------------------------------------------------------
    def usuario_listar(self) -> dict:
        self._operador()
        cad = self._cad()
        nomes = {int(r["id"]): _txt(r.get("nome")) for r in cad.listar_lojas()}
        usuarios = []
        for r in cad.listar_usuarios():
            lid = r.get("loja_id")
            lid = int(lid) if lid is not None and lid == lid else None  # NaN do pandas vira "Todas"
            usuarios.append(
                {
                    "id": int(r["id"]),
                    "nome": _txt(r.get("nome")),
                    "login": _txt(r.get("login")),
                    "perfil": _txt(r.get("perfil")),
                    "ativo": bool(int(r.get("ativo") or 0)),
                    "loja": nomes.get(lid, "Todas") if lid is not None else "Todas",
                }
            )
        return {"usuarios": usuarios, "perfis": list(PERFIS), "lojas": [{"id": i, "nome": n} for i, n in nomes.items()]}

    def usuario_criar(self, payload: Any) -> dict:
        op = self._operador()
        d = _dados(payload)
        bruto = d.get("loja")
        loja = None if bruto in (None, "", "Todas") else _inteiro(bruto, "loja")  # "loja_id" do JS seria descartado
        msg = self._cad().criar_usuario_da_tela(d.get("nome"), d.get("login"), d.get("senha"), d.get("perfil") or "vendedor", loja, op.get("perfil"))
        self._emitir("usuario", "criado")
        return {"mensagem": msg}

    def usuario_desativar(self, usuario: Any) -> dict:
        op = self._operador()
        uid = _inteiro(usuario, "usuario")
        self._cad().desativar_usuario_da_tela(uid, int(op.get("id") or 0), op.get("perfil"))
        self._emitir("usuario", "desativado")
        return {"id": uid, "mensagem": "Usuário desativado."}

    def usuario_alterar_senha(self, usuario: Any, nova_senha: Any) -> dict:
        op = self._operador()
        uid = _inteiro(usuario, "usuario")
        self._cad().redefinir_senha_usuario(uid, nova_senha, op.get("perfil"))
        self._emitir("usuario", "senha")
        return {"id": uid, "mensagem": "Senha alterada!"}

    # -- configurações: impressora --------------------------------------------------
    def config_impressora_obter(self) -> dict:
        self._operador()
        return self._cfg().impressora_obter()

    def config_impressora_salvar(self, payload: Any) -> dict:
        self._operador()
        return {"mensagem": self._cfg().impressora_salvar(payload)}

    def config_impressora_testar(self) -> dict:
        self._operador()
        return {"mensagem": self._cfg().impressora_testar()}

    # -- configurações: backup e relatório ------------------------------------------
    def config_backup_listar(self) -> dict:
        self._operador()
        return {"backups": self._cfg().backup_listar()}

    def config_backup_criar(self) -> dict:
        self._operador()
        return self._cfg().backup_criar()

    def config_backup_exportar(self, pasta: Any) -> dict:
        self._operador()
        return self._cfg().backup_exportar(self._arquivo(pasta, "pasta"))

    def config_backup_restaurar(self, nome: Any, confirmacao: Any) -> dict:
        self._operador()
        res = self._cfg().backup_restaurar(nome, confirmacao)
        self._root._events.emit("config_changed", {"dominio": "backup", "acao": "restaurado"})
        if reinicio.agendar_se_habilitado(self._root):  # C2: encerra em ordem e relança o app; a SPA mostra "Reiniciando…"
            res = {**res, "mensagem": "Backup restaurado. Reiniciando…", "reiniciando": True}
        return res

    def config_relatorio_exportar(self, tipo: Any, periodo: Any, pasta: Any = None) -> dict:
        self._operador()
        destino = self._arquivo(pasta, "pasta") if pasta else None
        return self._cfg().relatorio_exportar(tipo, periodo, destino)

    # -- configurações: nota/recibo -------------------------------------------------
    def config_nota_obter(self) -> dict:
        self._operador()
        return self._cfg().nota_obter()

    def config_nota_salvar(self, payload: Any) -> dict:
        self._operador()
        return {"mensagem": self._cfg().nota_salvar(payload)}

    def config_nota_logo(self, arquivo: Any) -> dict:
        self._operador()
        return {"logo": self._cfg().nota_logo(self._arquivo(arquivo, "arquivo"))}

    def config_nota_preview(self, payload: Any) -> dict:
        self._operador()
        return {"imagem": self._cfg().nota_preview(payload)}

    # -- configurações: calculadora, nicho e credencial administrativa --------------
    def config_calc_margem(self, custo: Any, venda: Any) -> dict:
        self._operador()
        return self._cfg().calcular_margem(custo, venda)

    def config_nicho_obter(self) -> dict:
        self._operador()
        return self._cfg().nicho_obter()

    def config_nicho_salvar(self, tipo: Any) -> dict:
        self._operador()
        msg = self._cfg().nicho_salvar(tipo)
        self._root._events.emit("config_changed", {"dominio": "nicho", "acao": "alterado"})
        return {"mensagem": msg}

    def config_admin_obter(self) -> dict:
        self._operador()
        return self._cfg().admin_obter()

    def config_admin_salvar(self, payload: Any) -> dict:
        if str(self._operador().get("perfil") or "") != "admin":
            raise PermissionError("Apenas administradores podem alterar a credencial administrativa.")
        return {"mensagem": self._cfg().admin_salvar(payload)}

    # -- chat IA (job assíncrono com eventos job_*; uma pergunta por vez por usuário) ----
    def chat_ia_enviar(self, payload: Any) -> dict:
        from services.chat_ia_service import ChatIaService

        op = self._operador()
        uid = int(op.get("id") or 0)
        d = _dados(payload)
        imagem = self._arquivo(d.get("imagem"), "arquivo") if d.get("imagem") else None  # só identificador do seletor
        svc = ChatIaService(self._root._db)
        pergunta = svc.validar(d.get("pergunta"), imagem)
        cancelado = threading.Event()
        with self._chat_lock:
            if uid in self._chat_ativos:
                raise ValueError("Aguarde a resposta anterior ou cancele-a.")
            self._chat_ativos[uid] = [None, cancelado]

        def _executar() -> dict:
            try:
                if cancelado.is_set():
                    raise BridgeError("JOB_CANCELLED", "Operação cancelada.")
                try:
                    res = svc.responder(pergunta, imagem)
                except Exception as exc:  # nunca registra a pergunta (pode conter a chave da API)
                    logger.warning("Chat IA falhou: %s", type(exc).__name__)
                    raise BridgeError("AI_ERROR", "Erro ao consultar IA. Verifique a conexão e a chave de API.") from None
                if res["atualizou"]:  # a IA mexeu no banco: o dashboard já escuta este evento
                    self._root._events.emit("dashboard:tick", {"origem": "chat_ia"})
                if cancelado.is_set():
                    extra = " A ação pedida já tinha sido concluída." if res["atualizou"] else ""
                    raise BridgeError("JOB_CANCELLED", "Resposta descartada porque você cancelou." + extra)
                return res
            finally:
                with self._chat_lock:
                    self._chat_ativos.pop(uid, None)

        try:
            job_id = self._root._jobs.iniciar("chat_ia", _executar)
        except Exception:
            with self._chat_lock:
                self._chat_ativos.pop(uid, None)
            raise
        with self._chat_lock:
            if uid in self._chat_ativos:
                self._chat_ativos[uid][0] = job_id
        return {"job_id": job_id}

    def chat_ia_cancelar(self, job_id: Any) -> dict:
        uid = int(self._operador().get("id") or 0)
        with self._chat_lock:
            ativo = self._chat_ativos.get(uid)
            if not ativo or ativo[0] != job_id:
                return {"cancelado": False}
            ativo[1].set()
        return {"cancelado": True}
