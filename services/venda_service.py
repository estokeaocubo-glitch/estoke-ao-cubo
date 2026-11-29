"""
Serviço de vendas — lógica de negócios separada da UI.

Centraliza: validação de carrinho, cálculo de desconto,
dedução de estoque, registro financeiro e geração de invoice.
"""
import datetime
from decimal import Decimal, ROUND_HALF_UP
import logging
import re

logger = logging.getLogger('EstokeAoCubo.services.venda')


def parse_scan_input(raw_text: str):
    """
    Analisa entrada do leitor de código de barras suportando sintaxe `qtd*codigo`
    (ex: '3*7891234567895' -> (3, '7891234567895', True), '0,450*2001' -> (0.45, '2001', True)).

    Retorna:
        (quantidade: int|float, codigo_limpo: str, multiplicador_explicito: bool)
    Levanta ValueError se o multiplicador ou código forem inválidos.
    """
    texto = (raw_text or "").strip()
    if not texto:
        raise ValueError("Código de barras vazio.")

    m = re.match(r"^\s*([0-9]+(?:[.,][0-9]+)?)\s*\*\s*(.+?)\s*$", texto)
    if m:
        qtd_raw = float(m.group(1).replace(",", "."))
        codigo = m.group(2).strip()
        if qtd_raw <= 0:
            raise ValueError("A quantidade informada antes de '*' deve ser maior que zero.")
        if not codigo:
            raise ValueError("Código de barras após '*' não pode ser vazio.")
        qtd = int(qtd_raw) if qtd_raw.is_integer() else round(qtd_raw, 3)
        return qtd, codigo, True

    return 1, texto, False


class VendaService:
    """Orquestra o fluxo completo de uma venda."""

    parse_scan_input = staticmethod(parse_scan_input)

    def __init__(self, db):
        self.db = db

    def validar_carrinho(self, carrinho):
        """Valida se todos os itens do carrinho têm estoque suficiente.
        
        Args:
            carrinho: lista de dicts com keys 'nome', 'quantidade', 'tipo' ('produto' ou 'kit')
        
        Returns:
            (ok: bool, erros: list[str])
        """
        erros = []
        for item in carrinho:
            nome = item.get('nome', '')
            qtd = item.get('quantidade', 0)
            tipo = item.get('tipo', 'produto')

            if qtd <= 0:
                erros.append(f"Quantidade inválida para '{nome}'.")
                continue

            if tipo == 'kit':
                kit_id = item.get('kit_id')
                if kit_id:
                    disponivel = self.db.verificar_disponibilidade_kit(kit_id)
                    if qtd > disponivel:
                        erros.append(f"Kit '{nome}': estoque insuficiente ({disponivel} disponíveis).")
            else:
                df = self.db.listar_produtos()
                match = df[df['nome'] == nome]
                if match.empty:
                    erros.append(f"Produto '{nome}' não encontrado.")
                else:
                    estoque = int(match.iloc[0].get('quantidade', 0))
                    if qtd > estoque:
                        erros.append(f"'{nome}': estoque insuficiente ({estoque} disponíveis).")

        return (len(erros) == 0, erros)

    def calcular_totais(self, carrinho, desconto_valor=0, desconto_tipo='R$'):
        """Calcula subtotal, desconto aplicado e total final em Decimal (ROUND_HALF_UP)."""
        subtotal_d = Decimal("0.00")
        for item in carrinho:
            preco_d = Decimal(str(item.get('preco_unitario', 0) or 0))
            qtd_d = Decimal(str(item.get('quantidade', 0) or 0))
            subtotal_d += (preco_d * qtd_d).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        desc_in_d = Decimal(str(desconto_valor or 0))
        if desconto_tipo == '%':
            desconto_d = (subtotal_d * desc_in_d / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            desconto_d = desc_in_d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        desconto_d = min(max(Decimal("0.00"), desconto_d), subtotal_d)
        total_d = (subtotal_d - desconto_d).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        return {
            'subtotal': float(subtotal_d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            'desconto': float(desconto_d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            'total': float(total_d),
        }

    def calcular_troco(self, total, valor_recebido):
        """Calcula troco para pagamento em dinheiro em Decimal (ROUND_HALF_UP).
        
        Returns:
            (troco: float, suficiente: bool)
        """
        troco_d = (Decimal(str(valor_recebido or 0)) - Decimal(str(total or 0))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return (float(troco_d), troco_d >= Decimal("0.00"))

    def finalizar_venda(self, carrinho, total, desconto, cliente, forma_pagamento,
                        vendedor='', observacao='', loja_id=None, usuario_id=None,
                        formas_usadas=None, transacao_id=None):
        """Executa o fluxo completo de finalização de venda de forma atômica na loja ativa."""
        try:
            itens = []
            for item in carrinho:
                preco_unitario = item.get('preco_unitario', item.get('preco', 0))
                preco_custo = item.get('preco_custo', item.get('preco_compra', 0))
                itens.append({
                    'id': item.get('id') or item.get('produto_id'),
                    'nome': item.get('nome', ''),
                    'qtd': item.get('quantidade', item.get('qtd', 0)),
                    'preco': preco_unitario,
                    'preco_compra': preco_custo,
                    'type': item.get('type', item.get('tipo', 'produto')),
                })

            fiado_info = None
            if 'fiado' in str(forma_pagamento or '').lower() and cliente != 'Consumidor Final':
                cursor = self.db.conn.cursor()
                cursor.execute("SELECT id FROM clientes WHERE nome = ? LIMIT 1", (cliente,))
                c_row = cursor.fetchone()
                if c_row:
                    vencimento = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
                    fiado_info = {
                        "cliente_id": c_row[0],
                        "valor": float(Decimal(str(total or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                        "descricao": observacao or f"Venda fiado: {cliente}",
                        "data_vencimento": vencimento,
                    }

            resultado = self.db.registrar_venda_detalhada(
                itens,
                total,
                desconto,
                cliente,
                forma_pagamento,
                vendedor,
                formas_usadas=formas_usadas,
                usuario_id=usuario_id,
                loja_id=loja_id,
                transacao_id=transacao_id,
                fiado_info=fiado_info,
            )

            if isinstance(resultado, tuple):
                sucesso, payload = resultado
                if not sucesso:
                    return {'venda_id': None, 'sucesso': False, 'mensagem': str(payload)}
                venda_id = payload[0] if isinstance(payload, list) and payload else None
                return {
                    'venda_id': venda_id,
                    'transacao_id': getattr(resultado, 'transacao_id', ''),
                    'token_recibo': getattr(resultado, 'token_recibo', ''),
                    'sucesso': True,
                    'mensagem': 'Venda registrada com sucesso.',
                }

            if resultado:
                return {'venda_id': None, 'sucesso': True, 'mensagem': 'Venda registrada com sucesso.'}

            return {'venda_id': None, 'sucesso': False, 'mensagem': 'Falha ao registrar venda.'}

        except Exception as e:
            logger.error("Erro ao finalizar venda: %s", e)
            return {'venda_id': None, 'sucesso': False, 'mensagem': str(e)}

    def cancelar_venda(self, venda_id, motivo="Cancelamento via serviço", usuario_id=None):
        """Cancela uma venda: restaura estoque e faz estorno financeiro.
        
        Returns:
            (sucesso: bool, mensagem: str)
        """
        try:
            return self.db.cancelar_venda(venda_id, motivo=motivo, usuario_id=usuario_id)
        except Exception as e:
            logger.error("Erro ao cancelar venda %s: %s", venda_id, e)
            return (False, str(e))


# ----------------------------------------------------------------------
# PDV v2 (bridge pywebview) — gravação, NFC-e, cupom/impressão e cancelamento.
# Extraído de bridge/pdv_bridge.py (bloco r2, Commit 1) sem mudança de comportamento.
# ----------------------------------------------------------------------
_logger_pdv = logging.getLogger("EstokeAoCubo.bridge.pdv")


class PdvVendaService:
    """Acesso a dados da venda do PDV v2; serviços externos chegam por fábricas (getters)."""

    def __init__(self, db, *, fiscal_service_getter=None, outbox_service_getter=None, printer_getter=None, point_configurada_getter=None):
        self.db = db
        self._point_configurada = point_configurada_getter
        self._fiscal_service = fiscal_service_getter
        self._outbox_service = outbox_service_getter
        self._printer = printer_getter

    def pre_validar(self, itens_venda, desconto_geral_d, uid, loja_id, cliente_nome, formas_db, total_d):
        """Pré-validação antes de cobrar/gravar (bloqueia falta de estoque)."""
        ok_pre, pre_res = self.db.validar_pre_venda(
            itens_venda,
            desconto=float(desconto_geral_d),
            usuario_id=uid,
            loja_id=loja_id,
            cliente=cliente_nome,
            formas_usadas=formas_db or [{"forma": "Cartão Crédito", "valor": float(total_d)}],
        )
        if not ok_pre:
            raise ValueError(str(pre_res))

    def resolver_fiado(self, cliente_nome, valor_fiado_d, observacao, qtd_itens):
        """Localiza o cliente do Fiado (mesma consulta e mesmo lock de antes) e monta ``fiado_info``."""
        db = self.db
        with db._lock:
            row_c = db.conn.execute("SELECT id FROM clientes WHERE nome = ? LIMIT 1", (cliente_nome,)).fetchone()
        if not row_c:
            raise ValueError(f"Cliente '{cliente_nome}' não encontrado para venda fiado.")
        return {
            "cliente_id": int(row_c[0]),
            "valor": float(valor_fiado_d),
            "descricao": str(observacao or "").strip() or f"Venda PDV ({qtd_itens} itens)",
        }

    def preparar(
        self, payload, uid, loja_id, *, limite_desc_pct_getter, exigir_pagamentos, autorizar_desconto, checkout_id="",
    ):
        """Valida caixa, itens, estoque, pagamentos e Fiado (mesma ordem de antes).

        ``autorizar_desconto(resumo)`` só é chamado quando o desconto excede o limite: a ponte
        valida/consome o grant de supervisor (sessão + lock do checkout) e levanta se não houver.
        """
        from services.pdv_calculo import (
            calcular_resumo_itens, montar_dados_venda, normalizar_itens, validar_pagamentos, valor_fiado,
        )
        from services.pdv_catalogo_service import PdvCatalogoService

        if not PdvCatalogoService(self.db).caixa_aberto_da_loja(uid, loja_id):
            raise ValueError("Abra o caixa para vender.")

        itens_norm = normalizar_itens(payload.get("itens"))
        resumo = calcular_resumo_itens(
            itens_norm,
            desconto_raw=payload.get("desconto", "0.00"),
            tipo_desconto=payload.get("tipo_desconto", "R$"),
            limite_desc_pct=limite_desc_pct_getter(),
        )
        total_d = resumo["total_d"]
        pg = validar_pagamentos(payload, total_d, exigir_pagamentos=exigir_pagamentos)

        # Desconto acima do limite -> grant amarrado ao hash + subtotal + desconto
        if resumo["exige_supervisor_desconto"]:
            autorizar_desconto(resumo)

        dv = montar_dados_venda(itens_norm, pg["formas_usadas"])
        self.pre_validar(
            dv["itens_venda"], resumo["desconto_geral_d"], uid, loja_id, pg["cliente_nome"], dv["formas_db"], total_d
        )
        fiado_info = None
        if any(f["forma"] == "Fiado" for f in dv["formas_db"]):
            fiado_info = self.resolver_fiado(
                pg["cliente_nome"], valor_fiado(pg["formas_usadas"]), payload.get("observacao"), len(dv["itens_venda"])
            )
        from services.checkout_diario_service import CheckoutDiarioService

        CheckoutDiarioService(self.db).registrar_etapa(
            checkout_id, "pre_validado", hash_carrinho=resumo.get("hash_carrinho"), valor=total_d,
            operador_id=uid, loja_id=loja_id,
        )
        return {
            "itens_norm": itens_norm,
            "resumo": resumo,
            "total_d": total_d,
            "troco_d": pg["troco_d"],
            "formas_usadas": pg["formas_usadas"],
            "formas_db": dv["formas_db"],
            "forma_pgto_str": dv["forma_pgto_str"],
            "itens_venda": dv["itens_venda"],
            "itens_nota": dv["itens_nota"],
            "cliente_nome": pg["cliente_nome"],
            "fiado_info": fiado_info,
        }

    @staticmethod
    def resultado_finalizacao(checkout_id, tx_id, prep, pos, tef_aprovados, loja_id):
        """Envelope de retorno de ``pdv_finalizar_venda`` (mesmas chaves, mesma ordem)."""
        resumo = prep["resumo"]
        return {
            "checkout_id": checkout_id,
            "venda_id": pos["venda_id"],
            "transacao_id": tx_id,
            "token_recibo": pos["token_recibo"],
            "subtotal": str(resumo["subtotal_d"]),
            "desconto": str(resumo["desconto_geral_d"]),
            "total": str(prep["total_d"]),
            "troco": str(prep["troco_d"]),
            "forma_pagamento": prep["forma_pgto_str"],
            "tef_integrado": bool(tef_aprovados),
            "nfce": pos["nfce"],
            "impressao_ok": pos["impressao_ok"],
            "impressao_erro": pos["impressao_erro"],
            "reimpressao_disponivel": pos["reimpressao_disponivel"],
            "cupom_texto": pos["cupom_texto"],
            "loja_id": loja_id,
            "idempotente": False,
        }

    # --- Pagamento Misto com cartão: com Point configurada passa pela Point (no máximo 1 parcela de cartão);
    # sem Point segue manual, como antes (sem limite de parcelas de cartão) ---
    MSG_MISTO_UMA_PARCELA_CARTAO = "O pagamento misto aceita só uma parcela de cartão por venda."

    @classmethod
    def parcela_cartao_misto(cls, formas_usadas):
        """Parcela de cartão de um Misto (mais de uma forma) ou ``None``; 2+ cartões levantam erro.

        Só deve ser chamada quando a Point está configurada (fluxo TEF); sem Point o Misto é manual.

        Cartão puro (uma única forma) não é Misto e mantém o comportamento de sempre.
        """
        if len(formas_usadas) < 2:
            return None
        cartoes = [f for f in formas_usadas if f["forma"] in ("Cartão Débito", "Cartão Crédito")]
        if len(cartoes) > 1:
            raise ValueError(cls.MSG_MISTO_UMA_PARCELA_CARTAO)
        return cartoes[0] if cartoes else None

    @staticmethod
    def _centavos(valor):
        import decimal

        return int((decimal.Decimal(str(valor)) * 100).to_integral_value(rounding=decimal.ROUND_HALF_UP))

    def validar_misto_tef(self, prep, val_d, tipo_cartao, tef_aprovados):
        """Ao cobrar na Point um Misto: valor == parcela de cartão, tipo == forma e nenhum TEF prévio."""
        parcela = self.parcela_cartao_misto(prep["formas_usadas"])
        if parcela is None:
            return
        if self._centavos(val_d) != self._centavos(parcela["valor_d"]):
            raise ValueError(
                f"O valor da cobrança na maquininha (R$ {val_d:.2f}) deve ser igual à parcela de cartão "
                f"do pagamento misto (R$ {parcela['valor_d']:.2f})."
            )
        debito = "deb" in str(tipo_cartao or "").lower()
        if debito != (parcela["forma"] == "Cartão Débito"):
            raise ValueError(f"O tipo de cartão da maquininha não corresponde à forma {parcela['forma']} do pagamento misto.")
        if tef_aprovados:
            raise ValueError("A parcela de cartão deste pagamento misto já foi aprovada na maquininha.")

    def point_configurada(self) -> bool:
        """True se a Point está configurada para a loja (getter injetado); sem getter, False."""
        return bool(self._point_configurada and self._point_configurada())

    def exigir_tef_misto(self, prep, tef_aprovados, usar_point=True):
        """Misto com cartão e Point configurada (e ligada pelo operador) só grava com um TEF aprovado de valor igual à parcela.

        Sem Point, ou com o interruptor "usar Point" desligado (D8, igual ao cartão puro), o Misto grava
        a parcela de cartão manual, sem limite de parcelas. Se já houver TEF aprovado no checkout, a regra
        da Point vale mesmo com o interruptor desligado (não grava cobrança integrada como manual).
        """
        if not self.point_configurada():
            return
        if usar_point is False and not tef_aprovados:
            return
        parcela = self.parcela_cartao_misto(prep["formas_usadas"])
        if parcela is None:
            return
        aprovados = list(tef_aprovados or [])
        if len(aprovados) != 1 or self._centavos(aprovados[0].get("valor")) != self._centavos(parcela["valor_d"]):
            raise ValueError(
                f"Pagamento misto: aprove na maquininha a parcela de cartão de R$ {parcela['valor_d']:.2f} antes de finalizar."
            )

    def registrar(self, prep, payload, uid, loja_id, tx_id, tef_aprovados):
        self.exigir_tef_misto(prep, tef_aprovados, usar_point=payload.get("usar_point", True) is not False)
        res_venda = self.db.registrar_venda_detalhada(
            prep["itens_venda"],
            float(prep["resumo"]["subtotal_d"]),
            float(prep["resumo"]["desconto_geral_d"]),
            prep["cliente_nome"],
            prep["forma_pgto_str"],
            vendedor=str(payload.get("vendedor") or "").strip(),
            formas_usadas=prep["formas_db"],
            usuario_id=uid,
            loja_id=loja_id,
            registrar_entrada=True,
            transacao_id=tx_id,
            fiado_info=prep["fiado_info"],
            pagamentos_mp_registros=tef_aprovados or None,
        )
        if isinstance(res_venda, tuple) and not res_venda[0]:
            raise ValueError(str(res_venda[1]))
        from services.checkout_diario_service import CheckoutDiarioService

        CheckoutDiarioService(self.db).registrar_etapa(
            payload.get("checkout_id"), "gravado", operador_id=uid, loja_id=loja_id, valor=prep["total_d"],
        )
        return res_venda

    def pos_venda(self, res_venda, prep, payload, uid, tx_id, tef_aprovados, *, fiscal_disponivel, registrar_cupom):
        """Rascunho, NFC-e (erro fiscal nunca desfaz venda) e recibo/impressão (idem para impressora).

        ``fiscal_disponivel(cfg_nota)`` decide se há emissor; ``registrar_cupom(dict)`` guarda o
        último cupom na sessão (a ponte faz isso sob o próprio lock).
        """
        db = self.db
        resumo = prep["resumo"]
        total_d = prep["total_d"]
        troco_d = prep["troco_d"]
        itens_nota = prep["itens_nota"]

        venda_ids = res_venda[1] if isinstance(res_venda, tuple) else []
        venda_id = int(venda_ids[0]) if venda_ids else None
        token_recibo = getattr(res_venda, "token_recibo", "") or ""

        try:
            db.limpar_rascunho_pdv(uid)
        except Exception:
            _logger_pdv.debug("Falha ao limpar rascunho pós-venda.", exc_info=True)

        # NFC-e (Decisão b: erro fiscal nunca desfaz venda)
        cfg_nota = db.get_config_nota() or {}
        emitir_nfce = bool(payload.get("emitir_nfce", False))
        nfce_dict = None
        if emitir_nfce and fiscal_disponivel(cfg_nota):
            fsrv = self._fiscal_service()
            nfce_dict = fsrv.emitir_pos_venda(
                tx_id,
                emitir_habilitado=True,
                consumidor_cpf_cnpj=str(payload.get("cpf_cnpj_nota") or "").strip(),
                tef_integrado=bool(tef_aprovados),
                troco=float(troco_d),
                outbox_service=self._outbox_service(),
            )

        # Recibo e impressão (Decisão c: erro na impressora nunca desfaz venda)
        import os

        import invoice_generator

        impressao_ok = True
        impressao_erro = ""
        reimpressao_disponivel = False
        cupom_texto = ""
        try:
            dados_cli = {"nome": prep["cliente_nome"], "contato": str(payload.get("contato_cliente") or "").strip()}
            file_path, text_content, _wpp = invoice_generator.gerar_nota_txt(
                itens_nota,
                dados_cli,
                float(total_d),
                desconto=float(resumo["desconto_geral_d"]),
                abrir_arquivo=False,
                config_nota=cfg_nota,
            )
            cupom_texto = text_content
            logo_path = None
            logo_file = cfg_nota.get("empresa_logo", "")
            if logo_file:
                cand_logo = os.path.join(db.data_dir, "product_images", logo_file)
                if os.path.isfile(cand_logo):
                    logo_path = cand_logo

            registrar_cupom(
                {
                    "text": text_content,
                    "logo_path": logo_path,
                    "venda_id": venda_id,
                    "transacao_id": tx_id,
                    "file_path": file_path,
                }
            )
            reimpressao_disponivel = True

            if bool(payload.get("imprimir", False)):
                try:
                    printer = self._printer()
                    if nfce_dict and nfce_dict.get("status") == "autorizado":
                        printer.imprimir_danfe_nfce(
                            nfce_dict,
                            itens_nota,
                            cfg_nota,
                            valor_total=float(total_d),
                            valor_desconto=float(resumo["desconto_geral_d"]),
                            valor_troco=float(troco_d),
                            logo_path=logo_path,
                            venda_id=venda_id,
                        )
                    elif nfce_dict and nfce_dict.get("status") in ("pendente_emissao", "processando"):
                        printer.imprimir_comprovante_pendente_nfce(
                            tx_id,
                            itens_nota,
                            cfg_nota,
                            valor_total=float(total_d),
                            valor_desconto=float(resumo["desconto_geral_d"]),
                            logo_path=logo_path,
                            venda_id=venda_id,
                        )
                    else:
                        printer.print_text(text_content, logo_path=logo_path, venda_id=venda_id)
                except Exception as exc_imp:
                    impressao_ok = False
                    impressao_erro = str(exc_imp)
                    _logger_pdv.warning("Erro ao imprimir cupom da venda %s (venda mantida): %s", tx_id, exc_imp)
        except Exception as exc_rec:
            impressao_ok = False
            impressao_erro = str(exc_rec)
            _logger_pdv.warning("Erro ao gerar recibo (venda %s mantida): %s", tx_id, exc_rec)

        return {
            "venda_id": venda_id,
            "token_recibo": token_recibo,
            "nfce": nfce_dict,
            "impressao_ok": impressao_ok,
            "impressao_erro": impressao_erro,
            "reimpressao_disponivel": reimpressao_disponivel,
            "cupom_texto": cupom_texto,
        }

    def obter_venda_da_loja(self, tx, loja_id):
        venda = self.db.obter_venda_por_transacao(tx)
        if not venda:
            raise ValueError("Venda não encontrada.")
        v_loja = venda.get("loja_id")
        if v_loja is not None and int(v_loja) != loja_id:
            raise PermissionError("Venda pertence a outra loja.")
        return venda

    def cancelar_com_nfce(self, tx, mot, uid):
        ok, msg = self.db.cancelar_venda(tx, motivo=mot, usuario_id=uid, cancelar_transacao=True)
        if not ok:
            raise ValueError(str(msg))

        nfce_cancel = None
        try:
            fsrv = self._fiscal_service()
            st_nfce, msg_nfce = fsrv.agendar_cancelamento_nfce(tx, mot, usuario_id=uid)
            if st_nfce != "sem_nfce":
                nfce_cancel = {"status": st_nfce, "mensagem": msg_nfce}
        except Exception as exc_nfce:
            _logger_pdv.warning("Venda %s cancelada, mas falha ao agendar cancelamento NFC-e: %s", tx, exc_nfce)
            nfce_cancel = {"status": "erro", "mensagem": str(exc_nfce)}
        return {"transacao_id": tx, "mensagem": str(msg), "nfce_cancelamento": nfce_cancel}
