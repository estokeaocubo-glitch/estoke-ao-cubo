# -*- coding: utf-8 -*-
"""
Testes da Bridge de Caixa v2.0 (#/m/caixa — Marco 3 Commit 1):
- RBAC (vendedor sem chave 'caixa' -> PERMISSION_DENIED)
- Fechamento cego (estado aberto não vaza esperado/totais; só fecha após confirmação)
- Sangria e gaveta com grants de supervisor (uso único, valor limite, ação, isenção gerente)
- Loja e operador exclusivamente da BridgeSession + rejeição de float
"""
from __future__ import annotations

import logging
import urllib.request

import pytest

from bridge import EstokeBridge
from database import Database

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
    if code is not None:
        assert res["error"]["code"] == code, f"Esperava code={code}, veio {res!r}"
    return res["error"]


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
    b = EstokeBridge(db=isolated_db, update_fetcher=lambda _u: (_ for _ in ()).throw(ConnectionError("offline")))
    yield b
    b._shutdown()


def test_perfil_sem_chave_caixa_recusado(bridge, isolated_db):
    assert isolated_db.adicionar_usuario("Vend Cx", "vend_cx", SENHA_FORTE, perfil="vendedor", loja_id=1)[0]
    _ok(bridge.login("vend_cx", SENHA_FORTE))

    _fail(bridge.caixa_obter_estado(), "PERMISSION_DENIED")
    _fail(bridge.caixa_abrir("100.00"), "PERMISSION_DENIED")
    _fail(bridge.caixa_fechar("100.00"), "PERMISSION_DENIED")
    _fail(bridge.caixa_registrar_suprimento("20.00"), "PERMISSION_DENIED")
    _fail(bridge.caixa_registrar_sangria("10.00", "Retirada"), "PERMISSION_DENIED")
    _fail(bridge.caixa_abrir_gaveta(), "PERMISSION_DENIED")


def test_fechamento_cego_e_rejeicao_float(bridge, isolated_db):
    assert isolated_db.adicionar_usuario("Caixa Op", "caixa_op", SENHA_FORTE, perfil="caixa", loja_id=1)[0]
    _ok(bridge.login("caixa_op", SENHA_FORTE))

    # Float rejeitado — obriga texto decimal / Decimal
    _fail(bridge.caixa_abrir(100.0), "INVALID_INPUT")

    _ok(bridge.caixa_abrir("100.00", "Turno manhã"))
    estado = _ok(bridge.caixa_obter_estado())
    assert estado["aberto"] is True
    assert estado["isento_supervisor"] is False
    cx = estado["caixa"]
    assert cx["valor_abertura"] == "100.00"
    for proibido in ("esperado", "esperado_dinheiro", "total_vendas", "total_dinheiro", "total_pix", "total_cartao"):
        assert proibido not in cx
        assert proibido not in estado

    # Fechamento cego exige os 3 campos (vazio ou omitido -> INVALID_INPUT)
    _fail(bridge.caixa_fechar("125.00"), "INVALID_INPUT")
    _fail(bridge.caixa_fechar("125.00", "", "0.00"), "INVALID_INPUT")
    err_vazio = _fail(bridge.caixa_fechar("125.00", "0.00", None), "INVALID_INPUT")
    assert "digite 0 se não houver" in err_vazio["message"]

    # Suprimento + fechamento cego -> esperado/diferença só aparecem após fechar
    _ok(bridge.caixa_registrar_suprimento("30.00", "Troco", "Notas de 2"))
    res_fecha = _ok(bridge.caixa_fechar("125.00", "0.00", "0.00", "Conferido"))
    assert res_fecha["esperado_dinheiro"] == "130.00"
    assert res_fecha["informado_dinheiro"] == "125.00"
    assert res_fecha["diferenca_dinheiro"] == "-5.00"

    estado_pos = _ok(bridge.caixa_obter_estado())
    assert estado_pos["aberto"] is False
    assert len(estado_pos["historico"]) == 1


def test_sangria_e_gaveta_grants_caixa_vs_isencao_gerente(bridge, isolated_db, monkeypatch, caplog):
    assert isolated_db.adicionar_usuario("Caixa San", "caixa_san", SENHA_FORTE, perfil="caixa", loja_id=1)[0]
    assert isolated_db.adicionar_usuario("Gerente San", "ger_san", SENHA_FORTE, perfil="gerente", loja_id=1)[0]
    loja2 = isolated_db.adicionar_loja("Filial Caixa")

    aberturas = []

    class DummyPrinter:
        def abrir_gaveta(self):
            aberturas.append("pulso")

    monkeypatch.setattr("printer.get_printer", lambda: DummyPrinter())

    # 1) Perfil caixa exige grant válido por valor e uso único
    _ok(bridge.login("caixa_san", SENHA_FORTE))
    _ok(bridge.caixa_abrir("200.00"))

    _fail(bridge.caixa_registrar_sangria("50.00", "Depósito"), "PERMISSION_DENIED")
    _fail(bridge.caixa_abrir_gaveta(), "PERMISSION_DENIED")

    g_50 = _ok(bridge.autorizar_supervisor("ger_san", SENHA_FORTE, "sangria", {"valor": "50.00"}))["grant_id"]
    # Grant de R$ 50 NÃO pode ser usado para R$ 80
    _fail(bridge.caixa_registrar_sangria("80.00", "Depósito", "", g_50), "PERMISSION_DENIED")
    # Mesmo grant ainda vale para R$ 50 e depois é consumido
    _ok(bridge.caixa_registrar_sangria("50.00", "Depósito", "Envio banco", g_50))
    _fail(bridge.caixa_registrar_sangria("10.00", "Outra", "", g_50), "PERMISSION_DENIED")

    g_gav = _ok(bridge.autorizar_supervisor("ger_san", SENHA_FORTE, "gaveta"))["grant_id"]
    assert _ok(bridge.caixa_abrir_gaveta(g_gav))["enviado"] is True
    assert aberturas == ["pulso"]
    _fail(bridge.caixa_abrir_gaveta(g_gav), "PERMISSION_DENIED")

    # Loja e operador no payload são ignorados e ficam presos à sessão (loja 1)
    with caplog.at_level(logging.WARNING, logger="EstokeAoCubo.bridge"):
        estado = _ok(bridge.caixa_obter_estado(loja_id=loja2, usuario_id=999))
    assert estado["loja_id"] == 1
    assert any("ignorado(s)" in r.message for r in caplog.records)

    # 2) Gerente logado é isento para sangria e gaveta (sem precisar grant_id)
    _ok(bridge.login("ger_san", SENHA_FORTE))
    _ok(bridge.caixa_abrir("150.00"))
    estado_ger = _ok(bridge.caixa_obter_estado())
    assert estado_ger["isento_supervisor"] is True
    _ok(bridge.caixa_registrar_sangria("40.00", "Pagamento"))
    assert _ok(bridge.caixa_abrir_gaveta())["enviado"] is True
    assert len(aberturas) == 2
