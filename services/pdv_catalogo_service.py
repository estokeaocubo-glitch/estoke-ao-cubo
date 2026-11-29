# -*- coding: utf-8 -*-
"""
Leituras de apoio do PDV: caixa aberto da loja, clientes/vendedores/turno,
configuração do PDV, catálogo (produtos + kits) e auditoria de remoção de item.

Extraído de ``bridge/pdv_bridge.py`` (bloco r2, Commit 1) sem mudança de comportamento.
Operador e loja chegam por parâmetro (a ponte os resolve pela sessão).
"""
from __future__ import annotations

import logging
from typing import Any, Callable

from services.pdv_calculo import fmt_dec

logger = logging.getLogger("EstokeAoCubo.bridge.pdv")


class PdvCatalogoService:
    def __init__(self, db: Any) -> None:
        self.db = db

    def caixa_aberto_da_loja(self, uid: int, loja_id: int) -> dict | None:
        cx = self.db.caixa_aberto(usuario_id=uid, loja_id=loja_id)
        if not cx:
            cx = self.db.caixa_aberto(loja_id=loja_id)
        if not cx:
            return None
        return {
            "id": int(cx["id"]),
            "data_abertura": str(cx.get("data_abertura") or ""),
            "valor_abertura": fmt_dec(cx.get("valor_abertura")),
            "loja_id": int(cx.get("loja_id") or loja_id),
        }

    def listar_clientes(self) -> list[dict[str, Any]]:
        clientes: list[dict[str, Any]] = [{"id": None, "nome": "Consumidor Final", "contato": ""}]
        try:
            df_c = self.db.listar_clientes()
            if df_c is not None and not df_c.empty:
                for _, r in df_c.iterrows():
                    nome = str(r.get("nome") or "").strip()
                    if nome and nome != "Consumidor Final":
                        clientes.append(
                            {
                                "id": int(r["id"]) if r.get("id") is not None else None,
                                "nome": nome,
                                "contato": str(r.get("contato") or "").strip(),
                            }
                        )
        except Exception:
            logger.debug("Falha ao listar clientes no PDV.", exc_info=True)
        return clientes

    def listar_vendedores(self, loja_id: int) -> list[str]:
        vendedores = [""]
        try:
            df_v = self.db.listar_vendedores(loja_id=loja_id)
            if df_v is not None and not df_v.empty:
                vendedores.extend(str(x) for x in df_v["nome"].tolist() if str(x or "").strip())
        except Exception:
            logger.debug("Falha ao listar vendedores no PDV.", exc_info=True)
        return vendedores

    def vendedor_no_turno(self, loja_id: int) -> str:
        try:
            return str(self.db.vendedor_no_turno(loja_id=loja_id) or "")
        except Exception:
            return ""

    @staticmethod
    def config_pdv(cfg_nota: dict, *, nfce_ok: bool, mp_configurado: Any, tef_timeout: Any) -> dict[str, Any]:
        """Bloco ``config_pdv`` de ``pdv_carregar_auxiliares``.

        ``mp_configurado`` e ``tef_timeout`` são callables, avaliados na mesma ordem do dict original
        (``mp_configurado`` só se houver device — curto-circuito do ``and``).
        """
        device_id = str(cfg_nota.get("mp_point_device_id") or "").strip()
        chave_pix = str(cfg_nota.get("chave_pix") or cfg_nota.get("pix_key") or "").strip()
        return {
            "desconto_max_sem_senha": fmt_dec(cfg_nota.get("desconto_max_sem_senha", 10.0) or 10.0),
            "emitir_nfce_automatico": bool(cfg_nota.get("emitir_nfce_automatico", 0)),
            "nfce_configurada": nfce_ok,
            "tef_configurado": bool(device_id and mp_configurado()),
            "tef_timeout_seconds": str(tef_timeout()),
            "mp_point_device_id": device_id,
            "pix_estatico_configurado": bool(chave_pix),
            "imprimir_direto": bool(cfg_nota.get("imprimir_direto", 0)),
        }

    def buscar_produtos(self, termo: Any, limite: Any, loja_id: int) -> dict:
        from services.venda_service import parse_scan_input

        try:
            lim = max(1, min(50, int(limite or 50)))
        except (TypeError, ValueError):
            lim = 50

        bruto = str(termo or "").strip()
        qtd_detectada = "1"
        mult_exp = False
        busca_limpa = bruto

        if bruto and "*" in bruto:
            qtd_parsed, cod_limpo, mult_exp = parse_scan_input(bruto)
            qtd_detectada = str(qtd_parsed)
            busca_limpa = cod_limpo

        busca_low = busca_limpa.lower()
        db = self.db
        itens: list[dict[str, Any]] = []

        df_p = db.listar_produtos(loja_id=loja_id)
        if df_p is not None and not df_p.empty:
            # Match exato de código de barras sobe primeiro
            exatos: list[dict[str, Any]] = []
            parciais: list[dict[str, Any]] = []
            for _, r in df_p.iterrows():
                nome = str(r.get("nome") or "").strip()
                cod = str(r.get("codigo_barras") or "").strip()
                cat = str(r.get("categoria") or "").strip()
                unid = str(r.get("unidade_medida") or "un").strip() or "un"
                est = r.get("quantidade", 0)
                reg = {
                    "id": int(r["id"]),
                    "type": "produto",
                    "nome": nome,
                    "codigo_barras": cod,
                    "categoria": cat,
                    "unidade_medida": unid,
                    "preco": fmt_dec(r.get("preco_venda", 0)),
                    "preco_compra": fmt_dec(r.get("preco_compra", 0)),
                    "estoque": str(est if est is not None else 0),
                    "preco_por_peso": bool(r.get("preco_por_peso", 0)),
                }
                if not busca_low:
                    parciais.append(reg)
                elif cod and cod.lower() == busca_low:
                    exatos.append(reg)
                elif busca_low in f"{nome} {cod} {cat}".lower():
                    parciais.append(reg)
            itens.extend(exatos + parciais)

        if len(itens) < lim:
            try:
                df_k = db.listar_kits(loja_id=loja_id)
                if df_k is not None and not df_k.empty:
                    for _, r in df_k.iterrows():
                        nome = str(r.get("nome") or "").strip()
                        if busca_low and busca_low not in f"{nome} kit".lower():
                            continue
                        itens.append(
                            {
                                "id": int(r["id"]),
                                "type": "kit",
                                "nome": nome,
                                "codigo_barras": "",
                                "categoria": "Kit",
                                "unidade_medida": "kit",
                                "preco": fmt_dec(r.get("preco_venda", 0)),
                                "preco_compra": "0.00",
                                "estoque": str(db.verificar_disponibilidade_kit(int(r["id"]))),
                                "preco_por_peso": False,
                            }
                        )
            except Exception:
                logger.debug("Falha ao listar kits no PDV.", exc_info=True)

        return {
            "itens": itens[:lim],
            "quantidade_detectada": qtd_detectada,
            "multiplicador_explicito": mult_exp,
            "termo_busca": busca_limpa,
            "loja_id": loja_id,
        }

    def registrar_remocao_item(self, user: dict, alvo: dict, checkout_ou_hash: str, auth_info: dict, loja_id: int) -> None:
        try:
            self.db.registrar_alteracao(
                "PDV Remover Item",
                f"Operador {user.get('nome') or user.get('id')} removeu '{alvo['nome']}' x{alvo['qtd_d']}",
                usuario_id=int(user.get("id") or 1),
                entidade="pdv",
                depois={
                    "item_id": int(alvo["id"]),
                    "nome": alvo["nome"],
                    "qtd": str(alvo["qtd_d"]),
                    "checkout_ou_hash": checkout_ou_hash,
                    "supervisor": auth_info.get("supervisor_nome"),
                },
                loja_id=loja_id,
            )
        except Exception:
            logger.debug("Falha ao registrar auditoria de remoção de item.", exc_info=True)

    def carregar_auxiliares(
        self,
        uid: int,
        loja_id: int,
        *,
        pode_abrir_caixa: Callable[[], bool],
        mp_service_getter: Callable[[], Any],
        fiscal_disponivel: Callable[[dict], bool],
        tef_timeout: Callable[[], float],
        ultimo_cupom_disponivel: Callable[[], bool],
        isento_supervisor: Callable[[], bool],
    ) -> dict:
        """Monta o payload de ``pdv_carregar_auxiliares`` na mesma ordem de leituras do original."""
        from services.pdv_calculo import FORMAS_PAGAMENTO_PDV
        from services.pdv_rascunho_service import PdvRascunhoService

        rasc = PdvRascunhoService(self.db)
        caixa = self.caixa_aberto_da_loja(uid, loja_id)
        pode = pode_abrir_caixa()
        clientes, vendedores, turno = self.listar_clientes(), self.listar_vendedores(loja_id), self.vendedor_no_turno(loja_id)
        cfg_nota = self.db.get_config_nota() or {}
        mp = mp_service_getter()
        nfce_ok = fiscal_disponivel(cfg_nota)
        rascunho, suspensas_count = rasc.obter_rascunho_ativo(uid), rasc.contar_suspensas(loja_id)
        return {
            "caixa_aberto": caixa is not None,
            "caixa": caixa,
            "pode_abrir_caixa": pode,
            "clientes": clientes,
            "vendedores": vendedores,
            "vendedor_turno": turno,
            "formas_pagamento": list(FORMAS_PAGAMENTO_PDV),
            "config_pdv": self.config_pdv(cfg_nota, nfce_ok=nfce_ok, mp_configurado=mp.esta_configurado, tef_timeout=tef_timeout),
            "rascunho": rascunho,
            "suspensas_count": suspensas_count,
            "ultimo_cupom_disponivel": ultimo_cupom_disponivel(),
            "isento_supervisor": isento_supervisor(),
            "loja_id": loja_id,
        }
