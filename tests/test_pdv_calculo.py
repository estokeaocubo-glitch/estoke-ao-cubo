# -*- coding: utf-8 -*-
"""
Testes unitários mínimos de ``services/pdv_calculo`` (bloco r2, Commit 1).

Sem rede e sem banco: ``urllib.request.urlopen`` é bloqueado e Focus/MP/Point são sempre dublês.
"""
from __future__ import annotations

import base64
import decimal
import urllib.request

import pytest

from services import pdv_calculo as calc
from services.pdv_tef_service import PdvTefService, normalizar_poll_interval, timeout_tef_config

D = decimal.Decimal


@pytest.fixture(autouse=True)
def _bloquear_urlopen(monkeypatch):
    def _bloqueado(*_args, **_kwargs):
        raise AssertionError("Chamada HTTP real via urlopen proibida durante os testes!")

    monkeypatch.setattr(urllib.request, "urlopen", _bloqueado)


def _item(**extra):
    base = {"id": 1, "nome": "Arroz", "qtd": "2", "preco": "10.00"}
    base.update(extra)
    return base


# ---------------------------------------------------------------------------
# Parse de valores
# ---------------------------------------------------------------------------
def test_parse_decimal_aceita_pt_br_e_quantiza():
    assert calc.parse_decimal("1.234,565", "valor") == D("1234.57")
    assert calc.parse_decimal("R$ 10", "valor") == D("10.00")
    assert calc.parse_decimal("", "valor") == D("0.00")


@pytest.mark.parametrize("valor", [1.5, True])
def test_parse_decimal_recusa_float_e_bool(valor):
    with pytest.raises(ValueError, match="nunca float/booleano"):
        calc.parse_decimal(valor, "valor")


def test_parse_decimal_zero_negativo_e_invalido():
    with pytest.raises(ValueError, match="deve ser maior que zero"):
        calc.parse_decimal("0", "valor", permitir_zero=False)
    with pytest.raises(ValueError, match="não pode ser negativo"):
        calc.parse_decimal("-1", "valor")
    with pytest.raises(ValueError, match="Valor inválido"):
        calc.parse_decimal("abc", "valor")
    with pytest.raises(ValueError, match="Informe 'valor'"):
        calc.parse_decimal("", "valor", permitir_zero=False)


def test_fmt_dec_e_quantidades():
    assert calc.fmt_dec(None) == "0.00"
    assert calc.fmt_dec("nan") == "0.00"
    assert calc.fmt_dec("3.456") == "3.46"
    assert calc.parse_qtd_decimal("1,2345") == D("1.235")
    assert calc.qtd_para_db(D("2.000")) == 2
    assert calc.qtd_para_db(D("0.5")) == 0.5
    assert calc.quantizar_peso_kg(1.23456) == "1.235"
    with pytest.raises(ValueError, match="maior que zero"):
        calc.parse_qtd_decimal("0")


# ---------------------------------------------------------------------------
# Carrinho, totais e desconto
# ---------------------------------------------------------------------------
def test_normalizar_itens_erros():
    with pytest.raises(ValueError, match="Carrinho vazio"):
        calc.normalizar_itens([])
    with pytest.raises(ValueError, match="sem nome"):
        calc.normalizar_itens([_item(nome="")])
    with pytest.raises(ValueError, match="ID inválido"):
        calc.normalizar_itens([_item(id=0)])
    with pytest.raises(ValueError, match="Tipo de item inválido"):
        calc.normalizar_itens([_item(type="servico")])


def test_resumo_desconto_percentual_e_hash_estavel():
    itens = calc.normalizar_itens([_item(), _item(id=2, nome="Feijão", qtd="1", preco="5.00", preco_original="6.00")])
    res = calc.calcular_resumo_itens(itens, desconto_raw="10", tipo_desconto="%")
    assert res["subtotal"] == "25.00"
    assert res["desconto_itens"] == "1.00"
    assert res["desconto_geral"] == "2.50"
    assert res["total"] == "22.50"
    assert isinstance(res["total_d"], D)
    assert res["exige_supervisor_desconto"] is True  # 3.50 / 26.00 = 13.46% > 10%
    res2 = calc.calcular_resumo_itens(itens, desconto_raw="10", tipo_desconto="%")
    assert res2["hash_carrinho"] == res["hash_carrinho"]


def test_resumo_desconto_limites():
    itens = calc.normalizar_itens([_item()])
    with pytest.raises(ValueError, match="ultrapassar 100%"):
        calc.calcular_resumo_itens(itens, desconto_raw="101", tipo_desconto="%")
    with pytest.raises(ValueError, match="Tipo de desconto inválido"):
        calc.calcular_resumo_itens(itens, desconto_raw="1", tipo_desconto="x")
    res = calc.calcular_resumo_itens(itens, desconto_raw="999", tipo_desconto="R$", limite_desc_pct="100")
    assert res["total"] == "0.00"
    assert res["exige_supervisor_desconto"] is False


def test_limite_desconto_pct_padrao_e_invalido():
    assert calc.limite_desconto_pct(None) == D("10.00")
    assert calc.limite_desconto_pct({"desconto_max_sem_senha": "15"}) == D("15.00")
    assert calc.limite_desconto_pct({"desconto_max_sem_senha": "-1"}) == D("10.00")
    assert calc.limite_desconto_pct({"desconto_max_sem_senha": "abc"}) == D("10.00")


def test_calcular_totais_com_pagamentos():
    res = calc.calcular_resumo_itens(calc.normalizar_itens([_item()]))
    out = calc.calcular_totais(res, [{"forma": "PIX", "valor": "5"}, {"forma": "Dinheiro", "valor": ""}])
    assert out["soma_pagamentos"] == "5.00"
    assert out["falta_pagar"] == "15.00"
    assert out["pagamentos_suficientes"] is False
    assert "soma_pagamentos" not in calc.calcular_totais(res)


def test_parse_indice_e_parcelas():
    assert calc.parse_indice_item("1", 2) == 1
    with pytest.raises(ValueError, match="fora do carrinho"):
        calc.parse_indice_item(2, 2)
    with pytest.raises(ValueError, match="Índice do item inválido"):
        calc.parse_indice_item(True, 2)
    assert calc.parse_parcelas(None) == 1
    assert calc.parse_parcelas("20") == 12
    with pytest.raises(ValueError, match="parcelas inválido"):
        calc.parse_parcelas("x")


# ---------------------------------------------------------------------------
# Pagamentos, grant e frame
# ---------------------------------------------------------------------------
def test_validar_pagamentos_troco_e_fiado():
    out = calc.validar_pagamentos(
        {"pagamentos": [{"forma": "Dinheiro", "valor": "20.00"}], "valor_recebido_dinheiro": "50"},
        D("20.00"),
        exigir_pagamentos=True,
    )
    assert out["troco_d"] == D("30.00")
    assert out["cliente_nome"] == "Consumidor Final"
    with pytest.raises(ValueError, match="insuficiente"):
        calc.validar_pagamentos({"pagamentos": [{"forma": "PIX", "valor": "5"}]}, D("20.00"), exigir_pagamentos=True)
    with pytest.raises(ValueError, match="Cliente obrigatório para venda fiado"):
        calc.validar_pagamentos({"pagamentos": [{"forma": "Fiado", "valor": "20"}]}, D("20.00"), exigir_pagamentos=True)
    with pytest.raises(ValueError, match="Forma de pagamento inválida"):
        calc.validar_pagamentos({"pagamentos": [{"forma": "Cheque", "valor": "20"}]}, D("20.00"), exigir_pagamentos=True)
    with pytest.raises(ValueError, match="ao menos uma forma"):
        calc.validar_pagamentos({}, D("20.00"), exigir_pagamentos=True)
    assert calc.validar_pagamentos({}, D("20.00"), exigir_pagamentos=False)["formas_usadas"] == []


def test_grant_desconto_confere():
    res = calc.calcular_resumo_itens(calc.normalizar_itens([_item()]), desconto_raw="5")
    grant = {"hash_carrinho": res["hash_carrinho"], "subtotal": res["subtotal"], "desconto_d": D("5.00")}
    assert calc.grant_desconto_confere(grant, res) is True
    assert calc.grant_desconto_confere({**grant, "desconto_d": D("4.99")}, res) is False
    assert calc.grant_desconto_confere({**grant, "hash_carrinho": "outro"}, res) is False


def test_decodificar_frame_base64():
    raw = b"\x89PNG-teste"
    b64 = base64.b64encode(raw).decode()
    assert calc.decodificar_frame_base64(f"data:image/png;base64,{b64}", 1024) == raw
    with pytest.raises(ValueError, match="não informado"):
        calc.decodificar_frame_base64("", 1024)
    with pytest.raises(ValueError, match="base64 inválido"):
        calc.decodificar_frame_base64("@@@", 1024)
    with pytest.raises(ValueError, match="excede o limite"):
        calc.decodificar_frame_base64(base64.b64encode(b"x" * 64).decode(), 16)


# ---------------------------------------------------------------------------
# TEF (Point/MP sempre dublês)
# ---------------------------------------------------------------------------
def test_timeout_e_poll_tef():
    assert timeout_tef_config({}) == 120.0
    assert timeout_tef_config({"tef_timeout_seconds": "1"}) == 5.0
    assert timeout_tef_config({"tef_timeout_seconds": 999}) == 180.0
    assert timeout_tef_config({"tef_timeout_seconds": "nan"}) == 120.0
    assert normalizar_poll_interval("x") == 1.0
    assert normalizar_poll_interval(100) == 5.0


class _DbFake:
    def __init__(self, cfg):
        self._cfg = cfg

    def get_config_nota(self):
        return self._cfg


class _MpFake:
    def __init__(self, configurado):
        self._configurado = configurado

    def esta_configurado(self):
        return self._configurado


def _tef(cfg, mp):
    import threading

    return PdvTefService(
        _DbFake(cfg), mp_service_getter=lambda: mp, outbox_service_getter=lambda: None,
        emit=lambda *_a: None, lock=threading.RLock(),
    )


def test_validar_configuracao_point_com_mp_mockado():
    with pytest.raises(ValueError, match="Maquininha Point não configurada"):
        _tef({}, _MpFake(True)).validar_configuracao_point()
    with pytest.raises(ValueError, match="Mercado Pago não configurado"):
        _tef({"mp_point_device_id": "DEV1"}, _MpFake(False)).validar_configuracao_point()
    mp = _MpFake(True)
    assert _tef({"mp_point_device_id": " DEV1 "}, mp).validar_configuracao_point() == ("DEV1", mp)
