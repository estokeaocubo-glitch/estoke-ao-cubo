"""
Serviço de Restaurante (mesas, comandas, cozinha, fechamento e divisão de conta).

Contrato de serviço (F1b Lote 8A):
- Python puro, sem dependências de UI (tkinter/customtkinter).
- Dependência injetada no construtor (db).
- Retorna dados de domínio e lança ValueError/RuntimeError com a mensagem exibida pela UI.
- Dinheiro em Decimal (ROUND_HALF_UP, 2 casas); o banco continua gravando REAL.
"""
from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

logger = logging.getLogger("EstokeAoCubo.services.restaurante")

_CENTAVOS = Decimal("0.01")


# tipos de atendimento sem mesa aceitos (chave normalizada -> valor gravado, como no legado)
_TIPOS_SEM_MESA = {"balcao": "balcão", "balcão": "balcão", "delivery": "delivery", "retirada": "retirada"}


def _df_to_records(df: Any) -> list[dict[str, Any]]:
    """Converte DataFrame (ou lista) para list[dict] preservando vazio como []."""
    if df is None:
        return []
    if isinstance(df, list):
        return list(df)
    if getattr(df, "empty", False):
        return []
    return df.to_dict(orient="records")


def _parse_decimal(valor: Any, padrao: Decimal | None = None) -> Decimal:
    """Converte entrada numérica/texto (vírgula ou ponto) em Decimal de 2 casas."""
    if valor in (None, ""):
        if padrao is not None:
            return padrao
        raise ValueError("Valor inválido.")
    try:
        d = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError, AttributeError) as exc:
        if padrao is not None:
            return padrao
        raise ValueError("Valor inválido.") from exc
    if not d.is_finite():
        if padrao is not None:
            return padrao
        raise ValueError("Valor inválido.")
    return d.quantize(_CENTAVOS, rounding=ROUND_HALF_UP)


class RestauranteService:
    """Centraliza operações de mesas, comandas, painel da cozinha e fechamento."""

    def __init__(self, db: Any):
        self.db = db

    @staticmethod
    def calcular_taxa_10(subtotal: Any) -> Decimal:
        """Calcula a taxa de serviço opcional de 10% em Decimal (ROUND_HALF_UP, 2 casas)."""
        sub_dec = _parse_decimal(subtotal, padrao=Decimal("0.00"))
        if sub_dec <= Decimal("0.00"):
            return Decimal("0.00")
        return (sub_dec * Decimal("0.10")).quantize(_CENTAVOS, rounding=ROUND_HALF_UP)

    # ------------------------------------------------------------------
    # Mesas
    # ------------------------------------------------------------------

    def criar_mesas(self, quantidade: Any, capacidade: Any = 4, area: str = "Salão", loja_id: int | None = None) -> int:
        try:
            qtd = int(quantidade)
        except (TypeError, ValueError):
            qtd = 1
        try:
            cap = int(capacidade)
        except (TypeError, ValueError):
            cap = 4
        if qtd < 1:
            raise ValueError("Quantidade de mesas deve ser maior que zero.")
        if qtd > 100:
            raise ValueError("Quantidade máxima por criação: 100 mesas.")
        if cap < 1:
            raise ValueError("Capacidade da mesa deve ser maior que zero.")
        area_limpa = str(area or "Salão").strip() or "Salão"
        return int(self.db.criar_mesas(qtd, cap, area_limpa, loja_id=loja_id))

    def listar_mesas(self, loja_id: int | None = None) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_mesas(loja_id=loja_id))

    def atualizar_status_mesa(self, mesa_id: int, status: str) -> None:
        self.db.atualizar_status_mesa(int(mesa_id), str(status).strip())

    def remover_mesa(self, mesa_id: int) -> None:
        self.db.remover_mesa(int(mesa_id))

    # ------------------------------------------------------------------
    # Comandas e Cozinha
    # ------------------------------------------------------------------

    def abrir_comanda(
        self,
        mesa_id: int | None = None,
        tipo_atendimento: str = "mesa",
        cliente: str = "Consumidor Final",
        garcom: str = "",
        loja_id: int | None = None,
    ) -> int:
        return int(
            self.db.abrir_comanda(
                mesa_id=mesa_id,
                tipo_atendimento=str(tipo_atendimento or "mesa").strip(),
                cliente=str(cliente or "Consumidor Final").strip() or "Consumidor Final",
                garcom=str(garcom or "").strip(),
                loja_id=loja_id,
            )
        )

    def get_comanda(self, comanda_id: int) -> dict[str, Any] | None:
        return self.db.get_comanda(int(comanda_id))

    def get_comanda_por_mesa(self, mesa_id: int) -> dict[str, Any] | None:
        return self.db.get_comanda_por_mesa(int(mesa_id))

    def listar_comandas_abertas(self, loja_id: int | None = None) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_comandas_abertas(loja_id=loja_id))

    def listar_comandas_historico(self, dias: int = 7, loja_id: int | None = None) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_comandas_historico(int(dias), loja_id=loja_id))

    def adicionar_item_comanda(
        self,
        comanda_id: int,
        produto_id: int,
        produto_nome: str,
        quantidade: Any,
        preco_unitario: Any,
        observacao: str = "",
    ) -> None:
        try:
            qtd = int(quantidade)
        except (TypeError, ValueError):
            qtd = 1
        if qtd < 1:
            raise ValueError("Quantidade do item deve ser maior que zero.")
        preco_dec = _parse_decimal(preco_unitario, padrao=Decimal("0.00"))
        self.db.adicionar_item_comanda(
            int(comanda_id),
            int(produto_id),
            str(produto_nome or "").strip(),
            qtd,
            float(preco_dec),
            str(observacao or "").strip(),
        )

    def remover_item_comanda(self, item_id: int) -> None:
        self.db.remover_item_comanda(int(item_id))

    def atualizar_status_item_comanda(self, item_id: int, status: str) -> None:
        self.db.atualizar_status_item_comanda(int(item_id), str(status).strip())

    def listar_itens_comanda(self, comanda_id: int) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_itens_comanda(int(comanda_id)))

    def itens_cozinha_pendentes(self, loja_id: int | None = None) -> list[dict[str, Any]]:
        return _df_to_records(self.db.itens_cozinha_pendentes(loja_id=loja_id))

    # ------------------------------------------------------------------
    # Fechamento e Divisão de Conta
    # ------------------------------------------------------------------

    def fechar_comanda(
        self,
        comanda_id: int,
        forma_pagamento: str,
        aplicar_taxa_10: bool = False,
        desconto: Any = 0.0,
        observacao: str = "",
        loja_id: int | None = None,
        pagamentos: dict[str, Any] | None = None,
        emitir_nfce: bool | None = None,
        fiscal_service: Any = None,
        outbox_service: Any = None,
        consumidor_cpf_cnpj: str = "",
    ) -> dict[str, Any]:
        """Calcula taxa de 10%/desconto/pagamentos em Decimal, fecha a comanda e emite NFC-e pós-commit."""
        from services.fiscal_service import FiscalService

        comanda = self.db.get_comanda(comanda_id)
        if not comanda or comanda.get("status") != "aberta":
            raise ValueError("Comanda não encontrada ou já fechada.")

        cfg_nota = self.db.get_config_nota() if hasattr(self.db, "get_config_nota") else {}
        nfce_ativa = (
            bool((cfg_nota or {}).get("emitir_nfce_automatico", 0))
            if emitir_nfce is None
            else bool(emitir_nfce)
        )
        if nfce_ativa:
            FiscalService.validar_modo_taxa_servico_nfce(cfg_nota)

        subtotal_dec = _parse_decimal(comanda.get("total") or 0, padrao=Decimal("0.00"))
        taxa_dec = self.calcular_taxa_10(subtotal_dec) if aplicar_taxa_10 else Decimal("0.00")
        desc_dec = _parse_decimal(desconto, padrao=Decimal("0.00"))
        if desc_dec < Decimal("0.00"):
            desc_dec = Decimal("0.00")

        valor_fiscal_dec = max(subtotal_dec - desc_dec, Decimal("0.00")).quantize(
            _CENTAVOS, rounding=ROUND_HALF_UP
        )
        total_final_dec = max(subtotal_dec + taxa_dec - desc_dec, Decimal("0.00")).quantize(
            _CENTAVOS, rounding=ROUND_HALF_UP
        )

        pagamentos_norm: dict[str, float] | None = None
        if pagamentos is not None:
            if not isinstance(pagamentos, dict):
                raise ValueError("Pagamentos por forma inválidos.")
            chaves_ok = {"dinheiro", "pix", "debito", "credito", "fiado"}
            pagos_dec: dict[str, Decimal] = {}
            for k, v in pagamentos.items():
                k_norm = str(k or "").strip().lower()
                if k_norm not in chaves_ok:
                    raise ValueError(f"Forma de pagamento desconhecida: '{k}'.")
                val_dec = _parse_decimal(0 if v in (None, "") else v)
                if val_dec < Decimal("0.00"):
                    raise ValueError(f"Valor negativo não permitido em '{k}'.")
                pagos_dec[k_norm] = (pagos_dec.get(k_norm, Decimal("0.00")) + val_dec).quantize(
                    _CENTAVOS, rounding=ROUND_HALF_UP
                )
            soma_pag = sum(pagos_dec.values(), Decimal("0.00")).quantize(_CENTAVOS, rounding=ROUND_HALF_UP)
            if soma_pag != total_final_dec:
                raise ValueError(
                    f"A soma dos pagamentos (R$ {float(soma_pag):.2f}) deve ser igual ao total cobrado (R$ {float(total_final_dec):.2f})."
                )
            pagamentos_norm = {k: float(v) for k, v in pagos_dec.items()}
        elif str(forma_pagamento or "").strip() == "Misto":
            raise ValueError("Informe os valores por forma para pagamento Misto.")

        obs_limpa = str(observacao or "").strip()
        res_db = self.db.fechar_comanda(
            comanda_id,
            forma_pagamento,
            float(taxa_dec),
            float(desc_dec),
            obs_limpa,
            loja_id=loja_id,
            pagamentos=pagamentos_norm,
        )
        ok, msg = res_db
        if not ok:
            raise RuntimeError(str(msg))

        tx_id = getattr(res_db, "transacao_id", "")
        nfce_res: dict[str, Any] | None = None
        if nfce_ativa and tx_id:
            fsrv = (
                fiscal_service
                or getattr(self.db, "_fiscal_service", None)
                or FiscalService(self.db, outbox_service=outbox_service)
            )
            outbox_eff = outbox_service or getattr(fsrv, "outbox_service", None)
            nfce_res = fsrv.emitir_pos_venda(
                tx_id,
                emitir_habilitado=True,
                consumidor_cpf_cnpj=consumidor_cpf_cnpj,
                tef_integrado=False,
                troco=0.0,
                outbox_service=outbox_eff,
            )

        return {
            "comanda_id": comanda_id,
            "subtotal": float(subtotal_dec),
            "taxa_servico": float(taxa_dec),
            "desconto": float(desc_dec),
            "valor_fiscal": float(valor_fiscal_dec),
            "total_final": float(total_final_dec),
            "forma_pagamento": forma_pagamento,
            "pagamentos": pagamentos_norm,
            "transacao_id": tx_id,
            "token_recibo": getattr(res_db, "token_recibo", ""),
            "venda_ids": list(getattr(res_db, "venda_ids", []) or []),
            "nfce": nfce_res,
            "mensagem": msg,
        }

    def dividir_conta(self, comanda_id: int, num_pessoas: Any) -> dict[str, Any]:
        """Divide o total da comanda em centavos inteiros delegando ao Database."""
        try:
            n = int(num_pessoas)
        except (TypeError, ValueError):
            n = 1
        if n < 1:
            n = 1

        resultado = self.db.dividir_conta(comanda_id, n)
        if not resultado:
            raise ValueError("Comanda não encontrada.")
        return resultado

    # ------------------------------------------------------------------
    # Operação por loja (usada pela ponte da Frente C)
    # ------------------------------------------------------------------

    def obter_mesa(self, mesa_id: Any, loja_id: int | None) -> dict[str, Any]:
        """Mesa da loja informada ou ValueError (impede mexer em mesa de outra loja)."""
        try:
            mid = int(mesa_id)
        except (TypeError, ValueError):
            raise ValueError("Mesa inválida.") from None
        for m in self.listar_mesas(loja_id=loja_id):
            if int(m.get("id") or 0) == mid:
                return m
        raise ValueError("Mesa não encontrada.")

    def abrir_comanda_da_mesa(self, mesa_id: Any, loja_id: int | None) -> dict[str, Any]:
        """Abre comanda em mesa livre; em mesa ocupada devolve a comanda aberta existente."""
        mesa = self.obter_mesa(mesa_id, loja_id)
        existente = self.get_comanda_por_mesa(int(mesa["id"]))
        if existente:
            return {"comanda_id": int(existente["id"]), "nova": False}
        if str(mesa.get("status") or "") != "livre":
            raise ValueError("Só é possível abrir comanda em mesa livre.")
        novo = self.abrir_comanda(mesa_id=int(mesa["id"]), tipo_atendimento="mesa", loja_id=loja_id)
        return {"comanda_id": novo, "nova": True}

    def remover_mesa_da_loja(self, mesa_id: Any, loja_id: int | None) -> None:
        mesa = self.obter_mesa(mesa_id, loja_id)
        self.remover_mesa(int(mesa["id"]))

    # -- comandas e cozinha por loja --
    FLUXO_ITEM = ("Recebido", "Preparando", "Pronto", "Entregue")

    def comanda_da_loja(self, comanda_id: Any, loja_id: int | None) -> dict[str, Any]:
        """Comanda da loja informada ou ValueError (impede ler/alterar comanda de outra loja)."""
        try:
            cid = int(comanda_id)
        except (TypeError, ValueError):
            raise ValueError("Comanda inválida.") from None
        c = self.get_comanda(cid)
        dono = c.get("loja_id") if c else None
        if not c or (loja_id is not None and dono is not None and int(dono) != int(loja_id)):
            raise ValueError("Comanda não encontrada.")
        return c

    def comanda_aberta_da_loja(self, comanda_id: Any, loja_id: int | None) -> dict[str, Any]:
        c = self.comanda_da_loja(comanda_id, loja_id)
        if str(c.get("status") or "") != "aberta":
            raise ValueError("Comanda não encontrada ou já fechada.")
        return c

    def abrir_comanda_sem_mesa(self, tipo: Any, loja_id: int | None) -> int:
        chave = str(tipo or "").strip().lower()
        if chave not in _TIPOS_SEM_MESA:
            raise ValueError("Tipo de atendimento inválido. Use: Balcão, Delivery ou Retirada.")
        return self.abrir_comanda(mesa_id=None, tipo_atendimento=_TIPOS_SEM_MESA[chave], loja_id=loja_id)

    def listar_produtos_vendaveis(self) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_produtos_vendaveis())

    def adicionar_produto_na_comanda(
        self, comanda_id: Any, produto_id: Any, quantidade: Any, observacao: Any, loja_id: int | None
    ) -> None:
        """Adiciona item com nome e preço lidos do cadastro (o cliente não informa preço)."""
        self.comanda_aberta_da_loja(comanda_id, loja_id)
        try:
            pid = int(produto_id)
        except (TypeError, ValueError):
            raise ValueError("Produto inválido.") from None
        prod = next((p for p in self.listar_produtos_vendaveis() if int(p["id"]) == pid), None)
        if not prod:
            raise ValueError("Produto não encontrado.")
        self.adicionar_item_comanda(int(comanda_id), pid, prod["nome"], quantidade, prod["preco"], str(observacao or "")[:200])

    def _item_da_comanda(self, comanda_id: Any, item_id: Any, loja_id: int | None) -> dict[str, Any]:
        self.comanda_aberta_da_loja(comanda_id, loja_id)
        try:
            iid = int(item_id)
        except (TypeError, ValueError):
            raise ValueError("Item inválido.") from None
        for it in self.listar_itens_comanda(int(comanda_id)):
            if int(it["id"]) == iid:
                return it
        raise ValueError("Item não encontrado.")

    def remover_item_da_comanda(self, comanda_id: Any, item_id: Any, loja_id: int | None) -> None:
        self.remover_item_comanda(int(self._item_da_comanda(comanda_id, item_id, loja_id)["id"]))

    def avancar_item_da_comanda(self, comanda_id: Any, item_id: Any, loja_id: int | None) -> str:
        it = self._item_da_comanda(comanda_id, item_id, loja_id)
        return self._avancar(it, int(it["id"]))

    def avancar_item_da_cozinha(self, item_id: Any, loja_id: int | None) -> str:
        try:
            iid = int(item_id)
        except (TypeError, ValueError):
            raise ValueError("Item inválido.") from None
        it = next((i for i in self.itens_cozinha_pendentes(loja_id=loja_id) if int(i["id"]) == iid), None)
        if not it:
            raise ValueError("Item não encontrado.")
        return self._avancar(it, iid)

    def _avancar(self, item: dict[str, Any], item_id: int) -> str:
        status = str(item.get("status") or "")
        if status not in self.FLUXO_ITEM[:-1]:
            raise ValueError("Item já entregue.")
        proximo = self.FLUXO_ITEM[self.FLUXO_ITEM.index(status) + 1]
        self.atualizar_status_item_comanda(item_id, proximo)
        return proximo
