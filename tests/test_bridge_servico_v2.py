# -*- coding: utf-8 -*-
"""
Testes da Bridge de Serviço / OS v2.0 (#/t/servico — Marco 3 Commit 2):
- Nota gerada nunca contém custo interno (text_content, wpp_content e resposta)
- Campos e trilha de status variam por nicho (NichoService.get_os_config)
- Perfil sem chave 'vender' -> PERMISSION_DENIED
- Avanço de status grava data_conclusao ao atingir terminal e respeita loja_id
"""
from __future__ import annotations

import urllib.request

import pytest

import config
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


def test_nota_gerada_pela_ponte_nunca_expoe_custo_interno(bridge):
    config.set_business_type("variados")
    _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))

    reg = _ok(
        bridge.servico_registrar(
            {
                "cliente": "João Silva",
                "contato_cliente": "11999998888",
                "descricao": "Troca de display completo",
                "valor": "450.00",
                "custo": "173.89",
                "forma_pagamento": "PIX",
                "equipamento": "Samsung S24",
                "status_os": "Recebido",
            }
        )
    )
    assert reg["valor"] == "450.00"
    assert reg["custo"] == "173.89"

    nota = _ok(bridge.servico_gerar_nota(reg["servico_id"]))
    assert set(nota) == {"servico_id", "text_content", "wpp_content"}
    junto = f"{nota['text_content']}\n{nota['wpp_content']}"
    assert "450.00" in junto or "450,00" in junto
    for vazar in ("173.89", "173,89", "custo"):
        assert vazar not in junto.lower(), f"Custo vazou na nota: {vazar!r}"


def test_campos_e_trilha_variam_por_nicho(bridge):
    _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))

    config.set_business_type("restaurante")
    cfg_rest = _ok(bridge.servico_carregar_config_e_auxiliares())
    assert cfg_rest["nicho"] == "restaurante"
    assert cfg_rest["os_config"]["titulo_limpo"] == "Pedidos"
    assert cfg_rest["os_config"]["status_inicial_padrao"] == "Concluído"
    assert "Prato" in cfg_rest["os_config"]["equip_label"]
    assert "Preparando" in cfg_rest["os_config"]["statuses"]

    # Na UI antiga (main.py:7262-7263 e 7388), nova OS nasce "Concluído" quando status_os não é sobrescrito
    reg_padrao = _ok(bridge.servico_registrar({"descricao": "Serviço padrão legado", "valor": "90.00"}))
    assert reg_padrao["status_os"] == "Concluído"

    config.set_business_type("loja_roupa")
    cfg_roupa = _ok(bridge.servico_carregar_config_e_auxiliares())
    assert cfg_roupa["nicho"] == "loja_roupa"
    assert cfg_roupa["os_config"]["titulo_limpo"] == "Ajustes e Costuras"
    assert "Peça" in cfg_roupa["os_config"]["equip_label"]
    assert "Em Ajuste" in cfg_roupa["os_config"]["statuses"]

    config.set_business_type("variados")
    cfg_var = _ok(bridge.servico_carregar_config_e_auxiliares())
    assert cfg_var["nicho"] == "variados"
    assert "Equipamento" in cfg_var["os_config"]["equip_label"]
    assert "Em Análise" in cfg_var["os_config"]["statuses"]

    assert cfg_rest["os_config"]["equip_label"] != cfg_roupa["os_config"]["equip_label"]
    assert cfg_rest["os_config"]["statuses"] != cfg_var["os_config"]["statuses"]


def test_perfil_sem_vender_recusado_e_avanco_status_com_loja(bridge, isolated_db):
    assert isolated_db.adicionar_usuario("Sem Venda", "sem_venda", SENHA_FORTE, perfil="vendedor", loja_id=1)[0]
    loja2 = isolated_db.adicionar_loja("Filial OS")

    # Simular perfil customizado sem a chave 'vender'
    _ok(bridge.login("sem_venda", SENHA_FORTE))
    bridge._session._user["perfil"] = "apenas_leitura"
    _fail(bridge.servico_carregar_config_e_auxiliares(), "PERMISSION_DENIED")
    _fail(bridge.servico_listar(), "PERMISSION_DENIED")
    _fail(bridge.servico_registrar({"descricao": "Teste", "valor": "50.00"}), "PERMISSION_DENIED")
    _fail(bridge.servico_avancar_status(1), "PERMISSION_DENIED")
    _fail(bridge.servico_gerar_nota(1), "PERMISSION_DENIED")

    # Avanço de status até Concluído (grava data_conclusao) e isolamento na loja 2
    config.set_business_type("loja_roupa")
    _ok(bridge.login(ADMIN_LOGIN, ADMIN_SENHA))
    reg = _ok(
        bridge.servico_registrar(
            {
                "descricao": "Barra de calça social",
                "valor": "180.00",
                "custo": "30.00",
                "status_os": "Recebido",
                "equipamento": "Calça Alfaiataria",
            }
        )
    )
    sid = reg["servico_id"]
    assert _ok(bridge.servico_avancar_status(sid))["status_os"] == "Em Ajuste"
    assert _ok(bridge.servico_avancar_status(sid))["status_os"] == "Pronto p/ Retirada"
    assert _ok(bridge.servico_avancar_status(sid))["status_os"] == "Entregue"
    assert _ok(bridge.servico_avancar_status(sid))["status_os"] == "Concluído"

    with isolated_db._lock:
        cur = isolated_db.conn.cursor()
        cur.execute("SELECT status_os, data_conclusao FROM servicos WHERE id = ?", (sid,))
        st_db, data_concl = cur.fetchone()
    assert st_db == "Concluído"
    assert data_concl is not None and str(data_concl).strip() != ""

    # Outro turno na loja 2 não vê a OS da loja 1
    _ok(bridge.set_loja_ativa(loja2))
    assert _ok(bridge.servico_listar())["servicos"] == []
    _fail(bridge.servico_avancar_status(sid), "PERMISSION_DENIED")
    _fail(bridge.servico_gerar_nota(sid), "PERMISSION_DENIED")


def test_service_buscar_os_da_loja_valida_id_existencia_e_loja(isolated_db):
    """Commit 1b: a leitura da OS saiu da ponte para ServicoService, com os mesmos erros."""
    from services.servico_service import ServicoService

    svc = ServicoService(isolated_db)
    for invalido in (None, "abc", 0, -3):
        with pytest.raises(ValueError, match="ID de serviço inválido"):
            svc.buscar_os_da_loja(invalido, 1)
    with pytest.raises(ValueError, match="não encontrado"):
        svc.buscar_os_da_loja(999999, 1)

    with isolated_db._lock:
        cur = isolated_db.conn.cursor()
        cur.execute(
            "INSERT INTO servicos (data, cliente, descricao, valor, custo, status_os, loja_id) "
            "VALUES ('2026-11-29', 'Ana', 'Ajuste', 12.5, 3, 'Aberto', 2)"
        )
        sid = cur.lastrowid
        isolated_db.conn.commit()
    with pytest.raises(PermissionError, match="outra loja"):
        svc.buscar_os_da_loja(sid, 1)
    os_row = svc.buscar_os_da_loja(str(sid), 2)
    assert os_row["id"] == sid and os_row["valor"] == "12.50" and os_row["custo"] == "3.00"
    assert os_row["status_os"] == "Aberto" and os_row["cliente"] == "Ana"
