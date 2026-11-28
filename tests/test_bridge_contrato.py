# -*- coding: utf-8 -*-
"""
Testes de contrato e segurança da ponte v2.0 (F1c):
- Introspecção obrigatória de @publico / @requer_permissao em EstokeBridge
- RBAC por método (sem login -> NOT_AUTHENTICATED, sem chave -> PERMISSION_DENIED, com chave -> OK)
- Ignorar loja_id / usuario_id / operador vindos do JS com aviso no log
- Envelope de erro seguro (sem stacktrace ou caminhos internos)
"""
from __future__ import annotations

import logging
import pathlib
import urllib.request

import pytest

from bridge import EstokeBridge, publico, requer_permissao, safe_call
from database import Database

RAIZ = pathlib.Path(__file__).resolve().parent.parent
ADMIN_LOGIN = "admincentral"
ADMIN_SENHA = "admin9438"
SENHA_FORTE = "Senha@Forte2026"


@pytest.fixture(autouse=True)
def _bloquear_urlopen(monkeypatch):
    def _bloqueado(*_args, **_kwargs):
        raise AssertionError("Chamada HTTP real via urlopen proibida durante os testes!")

    monkeypatch.setattr(urllib.request, "urlopen", _bloqueado)


def _ok(res):
    assert res["ok"] is True, f"Esperava ok=True, veio {res!r}"
    assert res["error"] is None
    return res["data"]


def _fail(res, code=None):
    assert res["ok"] is False, f"Esperava ok=False, veio {res!r}"
    assert res["data"] is None
    assert isinstance(res["error"], dict)
    if code is not None:
        assert res["error"]["code"] == code, f"Esperava code={code}, veio {res!r}"
    return res["error"]


def _fetcher_offline(_url):
    raise ConnectionError("sem rede")


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    import database as db_mod
    import paths

    monkeypatch.setenv("ESTOKE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(paths, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    monkeypatch.setattr(db_mod, "get_app_data_path", lambda *p: str(tmp_path.joinpath(*p)))
    db = Database()
    yield db
    try:
        db.close()
    except Exception:
        pass


@pytest.fixture
def bridge(isolated_db):
    b = EstokeBridge(db=isolated_db, update_fetcher=_fetcher_offline)
    yield b
    b._shutdown()


class TestIntrospeccaoEContratoDecoradores:
    def test_todo_metodo_publico_tem_decorador_acesso(self, bridge):
        sem_decorador = []
        invalidos = []
        for nome in dir(bridge):
            if nome.startswith("_"):
                continue
            attr = getattr(bridge, nome)
            assert callable(attr), f"Atributo público não chamável exposto ao JS: {nome}"
            modo = getattr(attr, "_bridge_access", None)
            if modo is None:
                sem_decorador.append(nome)
            elif modo not in {"publico", "protegido"}:
                invalidos.append((nome, modo))
            elif modo == "protegido" and not getattr(attr, "_bridge_permissao", None):
                invalidos.append((nome, "sem chave"))
        assert not sem_decorador, f"Métodos sem @publico/@requer_permissao: {sem_decorador}"
        assert not invalidos, f"Metadados de permissão inválidos: {invalidos}"

    def test_metodo_novo_sem_decorador_falha_checagem(self):
        class BridgeSemDecorador(EstokeBridge):
            @safe_call
            def endpoint_esquecido(self):
                return {"ok": 1}

        fn = getattr(BridgeSemDecorador, "endpoint_esquecido")
        assert getattr(fn, "_bridge_access", None) not in {"publico", "protegido"}

    def test_chave_desconhecida_em_requer_permissao_falha(self):
        with pytest.raises(ValueError):
            requer_permissao("permissao_inexistente")


class TestPermissoesPorMetodo:
    def test_matriz_protegidos_sem_login_e_por_perfil(self, bridge, isolated_db):
        assert isolated_db.adicionar_usuario("Caixa 1", "caixa1", SENHA_FORTE, perfil="caixa", loja_id=1)[0]
        assert isolated_db.adicionar_usuario("Gerente 1", "gerente1", SENHA_FORTE, perfil="gerente", loja_id=1)[0]

        protegidos = []
        for nome in sorted(dir(bridge)):
            if nome.startswith("_"):
                continue
            attr = getattr(bridge, nome)
            if getattr(attr, "_bridge_access", None) == "protegido":
                protegidos.append((nome, getattr(attr, "_bridge_permissao")))

        assert len(protegidos) >= 9

        # Chamadas de exemplo mínimas para cada método protegido
        chamadas = {
            "list_lojas": lambda: bridge.list_lojas(),
            "set_loja_ativa": lambda: bridge.set_loja_ativa(1),
            "get_resumo": lambda: bridge.get_resumo("hoje"),
            "get_graficos": lambda: bridge.get_graficos("hoje"),
            "get_alertas": lambda: bridge.get_alertas(),
            "list_metas": lambda: bridge.list_metas(),
            "create_meta": lambda: bridge.create_meta("Meta Contrato"),
            "toggle_meta": lambda: bridge.toggle_meta(1),
            "delete_meta": lambda: bridge.delete_meta(1),
            "autorizar_supervisor": lambda: bridge.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "sangria"),
        }
        assert set(chamadas) == {n for n, _ in protegidos}

        # 1) Sem login -> NOT_AUTHENTICATED em todos os protegidos
        for nome, _ in protegidos:
            _fail(chamadas[nome](), "NOT_AUTHENTICATED")

        # 2) Perfil 'caixa' tem 'vender', mas NÃO tem 'ver_relatorio' nem 'ver_config'
        _ok(bridge.login("caixa1", SENHA_FORTE))
        _ok(bridge.list_lojas())
        _ok(bridge.get_resumo("hoje"))
        _ok(bridge.get_graficos("hoje"))
        _ok(bridge.get_alertas())
        _ok(bridge.autorizar_supervisor(ADMIN_LOGIN, ADMIN_SENHA, "sangria"))

        for restrito in ("set_loja_ativa", "list_metas", "create_meta", "toggle_meta", "delete_meta"):
            _fail(chamadas[restrito](), "PERMISSION_DENIED")

        # 3) Perfil 'gerente' tem todas as chaves protegidas atuais
        _ok(bridge.login("gerente1", SENHA_FORTE))
        _ok(bridge.set_loja_ativa(1))
        criada = _ok(bridge.create_meta("Meta Gerente"))
        assert criada["titulo"] == "Meta Gerente"
        assert len(_ok(bridge.list_metas())) == 1
        _ok(bridge.toggle_meta(criada["id"]))
        _ok(bridge.delete_meta(criada["id"]))

        # 4) Perfil desconhecido sem nenhuma chave falha até nos endpoints 'vender'
        bridge._session._user["perfil"] = "sem_papel"
        _fail(bridge.get_resumo("hoje"), "PERMISSION_DENIED")
        _fail(bridge.list_lojas(), "PERMISSION_DENIED")

    def test_campos_de_sessao_no_payload_sao_ignorados(self, bridge, isolated_db, caplog):
        loja2 = isolated_db.adicionar_loja("Filial Secundária")
        ok, _ = isolated_db.adicionar_usuario("Vend", "vend_s", SENHA_FORTE, perfil="vendedor", loja_id=1)
        assert ok
        _ok(bridge.login("vend_s", SENHA_FORTE))

        with caplog.at_level(logging.WARNING, logger="EstokeAoCubo.bridge"):
            # Tentativa via kwargs proibidos em endpoint protegido: loja_id e usuario_id são descartados
            res = bridge.get_resumo("hoje", loja_id=loja2, usuario_id=999, operador="invasor")
        dados = _ok(res)
        assert dados["loja_id"] == 1
        assert any("ignorado(s)" in rec.message for rec in caplog.records)

        # Em create_meta com admin/gerente: payload dict ou kwarg extra com usuario_id/loja_id é limpo
        _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="EstokeAoCubo.bridge"):
            res_meta = bridge.create_meta("Meta Limpa", loja_id=loja2, usuario_id=999)
        meta = _ok(res_meta)
        assert meta["titulo"] == "Meta Limpa"
        assert any("loja_id" in rec.message and "usuario_id" in rec.message for rec in caplog.records)


class TestEnvelopeSeguro:
    def test_excecao_interna_nunca_expoe_traceback_ou_caminhos(self, caplog):
        @safe_call
        @publico
        def boom():
            raise RuntimeError("C:\\segredo\\banco_privado.db senha=12345")

        with caplog.at_level(logging.ERROR, logger="EstokeAoCubo.bridge"):
            res = boom()
        err = _fail(res, "INTERNAL_ERROR")
        assert err["message"] == "Erro interno. Consulte o log."
        assert "segredo" not in err["message"]
        assert "banco_privado" not in err["message"]
        assert "Traceback" not in str(res)
        assert any(r.exc_info is not None for r in caplog.records)


class TestGrantsSupervisor:
    def test_grant_valido_uso_unico_expirado_acao_valor_sem_grant_e_gerente_isento(self, bridge, isolated_db):
        assert isolated_db.adicionar_usuario("Caixa Grant", "caixa_g", SENHA_FORTE, perfil="caixa", loja_id=1)[0]
        assert isolated_db.adicionar_usuario("Gerente Grant", "gerente_g", SENHA_FORTE, perfil="gerente", loja_id=1)[0]

        relogio = [1000.0]
        bridge._session._clock = lambda: relogio[0]

        _ok(bridge.login("caixa_g", SENHA_FORTE))

        # 1) Sem grant (caixa/vendedor) -> falha
        with pytest.raises(PermissionError):
            bridge._session.consumir_grant("sangria", grant_id=None, contexto={"valor": "50.00"})

        # 2) Grant válido -> retorna apenas grant_id ao JS e consome no servidor
        res_g1 = _ok(bridge.autorizar_supervisor("gerente_g", SENHA_FORTE, "sangria", {"valor": "100.00"}))
        assert set(res_g1) == {"grant_id"}
        auth1 = bridge._session.consumir_grant("sangria", grant_id=res_g1["grant_id"], contexto={"valor": "80.00"})
        assert auth1["approved"] is True
        assert auth1["isento"] is False
        assert auth1["supervisor_perfil"] == "gerente"

        # 3) Reutilizado -> falha
        with pytest.raises(PermissionError, match="utilizada"):
            bridge._session.consumir_grant("sangria", grant_id=res_g1["grant_id"], contexto={"valor": "80.00"})

        # 4) Expirado (> 60s) -> falha
        res_g2 = _ok(bridge.autorizar_supervisor("gerente_g", SENHA_FORTE, "sangria", {"valor": "100.00"}))
        relogio[0] += 61.0
        with pytest.raises(PermissionError, match="expirada"):
            bridge._session.consumir_grant("sangria", grant_id=res_g2["grant_id"], contexto={"valor": "50.00"})

        # 5) Outra ação -> falha
        res_g3 = _ok(bridge.autorizar_supervisor("gerente_g", SENHA_FORTE, "gaveta", {"valor": "0"}))
        with pytest.raises(PermissionError, match="outra operação"):
            bridge._session.consumir_grant("cancelar_venda", grant_id=res_g3["grant_id"])

        # 6) Valor acima do autorizado -> falha
        res_g4 = _ok(bridge.autorizar_supervisor("gerente_g", SENHA_FORTE, "desconto_excedido", {"desconto_pct": "15.0"}))
        with pytest.raises(PermissionError, match="excede"):
            bridge._session.consumir_grant("desconto_excedido", grant_id=res_g4["grant_id"], contexto={"desconto_pct": "20.0"})

        # 7) Gerente logado -> isento sem precisar de grant_id
        _ok(bridge.login("gerente_g", SENHA_FORTE))
        auth_ger = bridge._session.consumir_grant("sangria", grant_id=None, contexto={"valor": "500.00"})
        assert auth_ger["approved"] is True
        assert auth_ger["isento"] is True
        assert auth_ger["supervisor_perfil"] == "gerente"
