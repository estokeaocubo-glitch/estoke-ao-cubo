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
from typing import TYPE_CHECKING, Any

from bridge.cadastro_bridge import _dados, _inteiro, _txt

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

logger = logging.getLogger("EstokeAoCubo.bridge.sistema")
PERFIS = ("admin", "gerente", "vendedor", "caixa")


class SistemaBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root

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
        self._cad().desativar_loja_da_tela(lid, self._root._session.loja_ativa_id)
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
