# -*- coding: utf-8 -*-
"""
Estoke Ao Cubo - Serviço Fiscal NFC-e Modelo 65 (Arquitetura de Adaptadores REST)
Suporta provedores externos via API REST (Focus NFe como adaptador inicial)
sem exigir certificado A1 local ou ACBr, com validação estrita de NCM/centavos,
sanitização de segredos e fila Outbox para emissão pendente sem fingir tpEmis=9.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import logging
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Literal

logger = logging.getLogger("EstokeAoCubo.fiscal")

FiscalStatus = Literal[
    "autorizado",
    "processando",
    "rejeitado",
    "pendente_emissao",
    "cancelado",
    "cancelamento_pendente",
    "cancelamento_recusado",
    "erro_comunicacao",
]

NFCE_PRAZO_CANCELAMENTO_MIN_DEFAULT = 30


def obter_prazo_cancelamento_min(config_nota: dict[str, Any] | None = None) -> int:
    """Retorna o prazo legal de cancelamento da NFC-e em minutos (padrão 30 min)."""
    env_val = os.environ.get("NFCE_PRAZO_CANCELAMENTO_MIN", "").strip()
    if env_val:
        try:
            return max(1, int(env_val))
        except ValueError:
            pass
    if isinstance(config_nota, dict) and config_nota.get("nfce_prazo_cancelamento_min"):
        try:
            return max(1, int(config_nota["nfce_prazo_cancelamento_min"]))
        except (TypeError, ValueError):
            pass
    return NFCE_PRAZO_CANCELAMENTO_MIN_DEFAULT


def classificar_resposta_cancelamento(
    code: int | None,
    resp: dict[str, Any] | None = None,
    exc: Exception | None = None,
) -> tuple[str, str, bool]:
    """
    Classifica resposta HTTP/exceção de cancelamento da Focus NFe.
    Retorna (status_fiscal, mensagem, permanente):
    - ('cancelado', msg, True) para sucesso ou 'já cancelada' (idempotência)
    - ('cancelamento_pendente', msg, False) para timeout, rede, HTTP 5xx ou 429
    - ('cancelamento_recusado', msg, True) para rejeição SEFAZ, HTTP 4xx ou prazo expirado
    """
    if exc is not None:
        return "cancelamento_pendente", f"Sem conexão ao tentar cancelar NFC-e: {exc}", False

    raw = sanitizar_payload_fiscal(resp if isinstance(resp, dict) else {})
    status_api = str(raw.get("status") or "").strip().lower()
    codigo_api = str(raw.get("codigo") or "").strip().lower()
    status_sefaz = str(raw.get("status_sefaz") or "").strip()
    msg_sefaz = str(
        raw.get("mensagem_sefaz")
        or raw.get("mensagem")
        or f"HTTP {code}"
    ).strip()
    msg_lower = msg_sefaz.lower()

    # 1. Credencial inválida/expirada (HTTP 401/403) -> retentativa com motivo de credencial (nunca recusado)
    if code in (401, 403):
        return (
            "cancelamento_pendente",
            "credencial Focus NFe inválida — verificar token em Configurações",
            False,
        )

    # 2. Erros transitórios de infraestrutura/limite -> retentativa
    if code in (429, 500, 502, 503, 504):
        return "cancelamento_pendente", msg_sefaz or f"HTTP {code} ao cancelar NFC-e", False

    # 3. Idempotência: nota já cancelada na SEFAZ/Focus NFe
    if (
        status_api == "cancelado"
        or codigo_api == "nfe_cancelada"
        or status_sefaz in ("135", "155", "573")
        or "já cancelada" in msg_lower
        or "ja cancelada" in msg_lower
        or "cancelamento ja registrado" in msg_lower
        or "cancelamento já registrado" in msg_lower
    ):
        return "cancelado", msg_sefaz or "NFC-e cancelada na SEFAZ.", True

    # 4. Sucesso HTTP 2xx sem status de erro
    if code is not None and 200 <= code < 300 and status_api not in ("erro_cancelamento", "rejeitado"):
        return "cancelado", msg_sefaz or "NFC-e cancelada na SEFAZ.", True

    # 5. Prazo legal de cancelamento expirado SOMENTE com cStat 501 ou frases específicas de prazo
    if status_sefaz == "501" or any(
        frase in msg_lower
        for frase in ("prazo de cancelamento", "fora do prazo", "superior ao previsto")
    ):
        detalhe = msg_sefaz if "prazo expirado" in msg_lower else f"prazo expirado: {msg_sefaz}"
        return "cancelamento_recusado", detalhe, True

    # 6. Demais rejeições definitivas da SEFAZ / HTTP 4xx de validação
    return "cancelamento_recusado", msg_sefaz or f"Cancelamento recusado pela SEFAZ (HTTP {code})", True

_SECRET_KEYS = {"token_api", "token", "csc", "id_csc", "authorization", "access_token", "secret"}


def _only_digits(val: Any) -> str:
    return re.sub(r"\D", "", str(val or ""))


def sanitizar_payload_fiscal(obj: Any) -> Any:
    """Remove recursivamente segredos fiscais (token_api, csc, id_csc, Authorization)."""
    if isinstance(obj, dict):
        cleaned = {}
        for k, v in obj.items():
            if str(k).lower() in _SECRET_KEYS:
                cleaned[k] = "***REDACTED***"
            else:
                cleaned[k] = sanitizar_payload_fiscal(v)
        return cleaned
    if isinstance(obj, list):
        return [sanitizar_payload_fiscal(item) for item in obj]
    return obj


@dataclass
class FiscalItemPayload:
    numero_item: int
    produto_id: int
    codigo: str
    descricao: str
    ncm: str = "00000000"
    cfop: str = "5102"
    unidade: str = "UN"
    quantidade: float = 1.0
    valor_unitario: float = 0.0
    valor_bruto: float = 0.0
    valor_desconto: float = 0.0
    origem: str = "0"
    cst_csosn: str = "102"


@dataclass
class FiscalPagamentoPayload:
    forma_sefaz: str
    valor: float
    tipo_integracao: str = "2"  # "1" = TEF/PIX integrado, "2" = POS avulso / dinheiro


@dataclass
class FiscalDocumentoPayload:
    referencia: str
    ambiente: Literal["homologacao", "producao"] = "homologacao"
    emitente_cnpj: str = ""
    emitente_nome: str = ""
    emitente_ie: str = ""
    emitente_regime_tributario: str = "1"
    csc: str = ""
    id_csc: str = ""
    consumidor_cpf_cnpj: str = ""
    consumidor_nome: str = ""
    itens: list[FiscalItemPayload] = field(default_factory=list)
    pagamentos: list[FiscalPagamentoPayload] = field(default_factory=list)
    valor_total: float = 0.0
    valor_desconto: float = 0.0
    valor_troco: float = 0.0
    presenca_comprador: str = "1"
    modalidade_frete: str = "9"


@dataclass
class FiscalEmitResult:
    sucesso: bool
    status: FiscalStatus
    referencia: str
    chave_acesso: str = ""
    numero: str = ""
    serie: str = ""
    protocolo: str = ""
    qrcode_url: str = ""
    url_danfe: str = ""
    xml_url: str = ""
    mensagem_sefaz: str = ""
    contingencia: bool = False
    raw_response: dict[str, Any] = field(default_factory=dict)


def ajustar_centavos_documento(doc: FiscalDocumentoPayload) -> None:
    """Garante fechamento exato de centavos entre soma dos itens, descontos e valor total."""
    if not doc.itens:
        return
    soma_bruta = 0.0
    soma_desc = 0.0
    for it in doc.itens:
        it.valor_bruto = round(float(it.quantidade) * float(it.valor_unitario), 2)
        it.valor_desconto = round(max(0.0, float(it.valor_desconto)), 2)
        soma_bruta = round(soma_bruta + it.valor_bruto, 2)
        soma_desc = round(soma_desc + it.valor_desconto, 2)

    liquido_calculado = round(soma_bruta - soma_desc, 2)
    alvo_total = round(float(doc.valor_total), 2)
    diff = round(liquido_calculado - alvo_total, 2)

    # Absorve diferença residual de centavos no desconto do último item compatível
    if abs(diff) >= 0.009 and doc.itens:
        ultimo = doc.itens[-1]
        novo_desc = round(ultimo.valor_desconto + diff, 2)
        if 0.0 <= novo_desc <= ultimo.valor_bruto:
            ultimo.valor_desconto = novo_desc
            doc.valor_desconto = round(sum(i.valor_desconto for i in doc.itens), 2)


def validar_documento_nfce(doc: FiscalDocumentoPayload) -> None:
    """Valida regras fiscais mínimas de NFC-e antes de transmitir ao provedor REST."""
    if not doc.referencia:
        raise ValueError("Referência (transacao_id) obrigatória para emissão de NFC-e.")
    if not doc.itens:
        raise ValueError("A NFC-e deve conter ao menos um item.")
    cnpj = _only_digits(doc.emitente_cnpj)
    if len(cnpj) != 14:
        raise ValueError("CNPJ do emitente inválido (deve conter 14 dígitos).")
    if doc.ambiente not in ("homologacao", "producao"):
        raise ValueError(f"Ambiente fiscal inválido: {doc.ambiente!r}.")

    ajustar_centavos_documento(doc)

    for it in doc.itens:
        ncm = _only_digits(it.ncm or "")
        it.ncm = ncm.zfill(8) if ncm and len(ncm) <= 8 else ncm
        if not re.fullmatch(r"\d{8}", it.ncm):
            raise ValueError(f"NCM inválido ('{it.ncm}') para o item '{it.descricao}'. Deve ter 8 dígitos.")
        if doc.ambiente == "producao" and it.ncm == "00000000":
            raise ValueError(f"NCM '00000000' não é permitido em produção para o item '{it.descricao}'.")

        cfop = _only_digits(it.cfop or "5102")
        if not re.fullmatch(r"\d{4}", cfop):
            raise ValueError(f"CFOP inválido ('{it.cfop}') para o item '{it.descricao}'.")
        it.cfop = cfop

    soma_liquida_itens = round(sum(round(i.valor_bruto - i.valor_desconto, 2) for i in doc.itens), 2)
    if abs(soma_liquida_itens - round(doc.valor_total, 2)) > 0.01:
        raise ValueError(
            f"Fechamento de centavos divergente: itens líquidos R$ {soma_liquida_itens:.2f} != total R$ {doc.valor_total:.2f}."
        )

    if doc.pagamentos:
        soma_pgtos = round(sum(float(p.valor) for p in doc.pagamentos) - float(doc.valor_troco or 0.0), 2)
        if abs(soma_pgtos - round(doc.valor_total, 2)) > 0.01:
            raise ValueError(
                f"Soma de pagamentos líquida de troco (R$ {soma_pgtos:.2f}) diverge do total da nota (R$ {doc.valor_total:.2f})."
            )


def mapear_forma_sefaz(forma: str) -> str:
    """Converte nome da forma de pagamento do PDV para código tPag oficial da SEFAZ."""
    f = str(forma or "").strip().lower()
    if "pix" in f:
        return "17"
    if "créd" in f or "cred" in f:
        return "03"
    if "déb" in f or "deb" in f:
        return "04"
    if "fiado" in f:
        return "05"
    if "dinheiro" in f:
        return "01"
    return "99"


class FiscalProvider(ABC):
    """Contrato desacoplado para provedores REST de NFC-e modelo 65."""

    @abstractmethod
    def emitir_nfce(self, doc: FiscalDocumentoPayload) -> FiscalEmitResult:
        """Transmite uma NFC-e para autorização."""

    @abstractmethod
    def consultar_nfce(self, referencia: str) -> FiscalEmitResult:
        """Consulta o estado de uma NFC-e previamente enviada."""

    @abstractmethod
    def cancelar_nfce(self, referencia: str, justificativa: str) -> FiscalEmitResult:
        """Cancela uma NFC-e autorizada junto à SEFAZ."""


class FocusNFeProvider(FiscalProvider):
    """Adaptador REST inicial compatível com a API v2 da Focus NFe."""

    BASE_URLS = {
        "homologacao": "https://homologacao.focusnfe.com.br",
        "producao": "https://api.focusnfe.com.br",
    }

    def __init__(
        self,
        token_api: str,
        ambiente: str = "homologacao",
        timeout: float = 15.0,
        http_requester: Callable[[urllib.request.Request, float], tuple[int, dict[str, Any]]] | None = None,
    ) -> None:
        self.token_api = str(token_api or "").strip()
        self.ambiente = "producao" if str(ambiente or "").strip().lower() == "producao" else "homologacao"
        self.timeout = float(timeout)
        self._http_requester = http_requester or self._default_http_requester

    @staticmethod
    def _default_http_requester(req: urllib.request.Request, timeout: float) -> tuple[int, dict[str, Any]]:
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = int(getattr(resp, "status", 200) or 200)
                body = resp.read().decode("utf-8", errors="replace")
                return code, (json.loads(body) if body.strip() else {})
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
            try:
                parsed = json.loads(body) if body.strip() else {}
            except Exception:
                parsed = {"mensagem": body or exc.reason}
            return int(exc.code), parsed

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        if not self.token_api:
            raise ValueError("Token da API Fiscal não configurado em config_nota.")
        base = self.BASE_URLS[self.ambiente]
        url = f"{base}{path}"
        auth_b64 = base64.b64encode(f"{self.token_api}:".encode("utf-8")).decode("ascii")
        headers = {
            "Authorization": f"Basic {auth_b64}",
            "Content-Type": "application/json",
            "User-Agent": "EstokeAoCubo/4.6",
        }
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=raw, headers=headers, method=method)
        return self._http_requester(req, self.timeout)

    def build_focus_payload(self, doc: FiscalDocumentoPayload) -> dict[str, Any]:
        """Monta payload JSON compatível com /v2/nfce (sem incluir segredos como token_api)."""
        payload: dict[str, Any] = {
            "natureza_operacao": "Venda ao consumidor",
            "data_emissao": dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "tipo_documento": 1,
            "finalidade_emissao": 1,
            "cnpj_emitente": _only_digits(doc.emitente_cnpj),
            "nome_emitente": str(doc.emitente_nome or "Estoke Ao Cubo")[:60],
            "regime_tributario_emitente": str(doc.emitente_regime_tributario or "1"),
            "presenca_comprador": str(doc.presenca_comprador or "1"),
            "modalidade_frete": str(doc.modalidade_frete or "9"),
            "valor_desconto": round(float(doc.valor_desconto or 0.0), 2),
            "valor_troco": round(float(doc.valor_troco or 0.0), 2),
            "valor_total": round(float(doc.valor_total or 0.0), 2),
            "items": [
                {
                    "numero_item": int(it.numero_item),
                    "codigo_produto": str(it.codigo)[:60],
                    "descricao": str(it.descricao)[:120],
                    "codigo_ncm": str(it.ncm),
                    "cfop": str(it.cfop),
                    "unidade_comercial": str(it.unidade or "UN")[:6].upper(),
                    "quantidade_comercial": round(float(it.quantidade), 4),
                    "valor_unitario_comercial": round(float(it.valor_unitario), 4),
                    "valor_bruto": round(float(it.valor_bruto), 2),
                    "valor_desconto": round(float(it.valor_desconto), 2),
                    "icms_origem": str(it.origem or "0"),
                    "icms_situacao_tributaria": str(it.cst_csosn or "102"),
                }
                for it in doc.itens
            ],
            "formas_pagamento": [
                {
                    "forma_pagamento": str(pg.forma_sefaz),
                    "valor_pagamento": round(float(pg.valor), 2),
                    "tipo_integracao": str(pg.tipo_integracao or "2"),
                }
                for pg in doc.pagamentos
            ],
        }
        if doc.emitente_ie:
            payload["inscricao_estadual_emitente"] = _only_digits(doc.emitente_ie)
        doc_cli = _only_digits(doc.consumidor_cpf_cnpj)
        if len(doc_cli) == 11:
            payload["cpf_destinatario"] = doc_cli
        elif len(doc_cli) == 14:
            payload["cnpj_destinatario"] = doc_cli
        if doc.consumidor_nome and doc.consumidor_nome != "Consumidor Final":
            payload["nome_destinatario"] = str(doc.consumidor_nome)[:60]
        return payload

    def _parse_api_result(self, referencia: str, code: int, resp: dict[str, Any]) -> FiscalEmitResult:
        raw_sanitized = sanitizar_payload_fiscal(resp if isinstance(resp, dict) else {})
        if code in (429, 500, 502, 503, 504):
            return FiscalEmitResult(
                sucesso=False,
                status="erro_comunicacao",
                referencia=referencia,
                mensagem_sefaz=str(raw_sanitized.get("mensagem") or f"HTTP {code} transitório na API fiscal"),
                raw_response=raw_sanitized,
            )

        status_api = str(raw_sanitized.get("status") or "").strip().lower()
        msg_sefaz = str(
            raw_sanitized.get("mensagem_sefaz")
            or raw_sanitized.get("mensagem")
            or raw_sanitized.get("status_sefaz")
            or ""
        )

        if code >= 400 or status_api in ("erro_autorizacao", "rejeitado", "denegado"):
            return FiscalEmitResult(
                sucesso=False,
                status="rejeitado",
                referencia=referencia,
                mensagem_sefaz=msg_sefaz or f"Rejeição fiscal HTTP {code}",
                raw_response=raw_sanitized,
            )

        if status_api in ("processando_autorizacao", "processando"):
            return FiscalEmitResult(
                sucesso=True,
                status="processando",
                referencia=referencia,
                mensagem_sefaz=msg_sefaz or "Aguardando retorno da SEFAZ",
                raw_response=raw_sanitized,
            )

        if status_api == "cancelado":
            return FiscalEmitResult(
                sucesso=True,
                status="cancelado",
                referencia=referencia,
                chave_acesso=str(raw_sanitized.get("chave_nfe") or raw_sanitized.get("chave_acesso") or ""),
                protocolo=str(raw_sanitized.get("protocolo") or ""),
                mensagem_sefaz=msg_sefaz or "NFC-e cancelada.",
                raw_response=raw_sanitized,
            )

        return FiscalEmitResult(
            sucesso=True,
            status="autorizado",
            referencia=referencia,
            chave_acesso=str(raw_sanitized.get("chave_nfe") or raw_sanitized.get("chave_acesso") or ""),
            numero=str(raw_sanitized.get("numero") or ""),
            serie=str(raw_sanitized.get("serie") or "1"),
            protocolo=str(raw_sanitized.get("protocolo") or ""),
            qrcode_url=str(raw_sanitized.get("qrcode_url") or raw_sanitized.get("url_consulta_nf") or ""),
            url_danfe=str(raw_sanitized.get("caminho_danfe") or raw_sanitized.get("url_danfe") or ""),
            xml_url=str(raw_sanitized.get("caminho_xml_nota_fiscal") or raw_sanitized.get("xml_url") or ""),
            mensagem_sefaz=msg_sefaz or "Autorizado o uso da NFC-e",
            raw_response=raw_sanitized,
        )

    def emitir_nfce(self, doc: FiscalDocumentoPayload) -> FiscalEmitResult:
        validar_documento_nfce(doc)
        payload = self.build_focus_payload(doc)
        try:
            ref_q = urllib.parse.quote(doc.referencia, safe="")
            code, resp = self._request("POST", f"/v2/nfce?ref={ref_q}", body=payload)
            return self._parse_api_result(doc.referencia, code, resp)
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            logger.warning("Falha de comunicação ao emitir NFC-e ref=%s: %s", doc.referencia, exc)
            return FiscalEmitResult(
                sucesso=False,
                status="erro_comunicacao",
                referencia=doc.referencia,
                mensagem_sefaz=f"Falha de conexão com API fiscal: {exc}",
            )

    def consultar_nfce(self, referencia: str) -> FiscalEmitResult:
        ref_q = urllib.parse.quote(str(referencia), safe="")
        try:
            code, resp = self._request("GET", f"/v2/nfce/{ref_q}")
            if code == 404:
                return FiscalEmitResult(
                    sucesso=False,
                    status="erro_comunicacao",
                    referencia=referencia,
                    mensagem_sefaz="NFC-e ainda não localizada na API fiscal (404).",
                    raw_response={"http_code": 404, "nao_encontrada": True},
                )
            if code in (401, 403):
                return FiscalEmitResult(
                    sucesso=False,
                    status="erro_comunicacao",
                    referencia=referencia,
                    mensagem_sefaz="credencial Focus NFe inválida — verificar token em Configurações",
                    raw_response={"http_code": code},
                )
            return self._parse_api_result(referencia, code, resp)
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            return FiscalEmitResult(
                sucesso=False,
                status="erro_comunicacao",
                referencia=referencia,
                mensagem_sefaz=f"Falha de conexão ao consultar NFC-e: {exc}",
            )

    def cancelar_nfce(self, referencia: str, justificativa: str) -> FiscalEmitResult:
        just = str(justificativa or "").strip()
        if len(just) < 15:
            just = f"Cancelamento de venda PDV: {just or 'Desistencia do consumidor'}"
        just = just[:255]
        ref_q = urllib.parse.quote(str(referencia), safe="")
        try:
            code, resp = self._request("DELETE", f"/v2/nfce/{ref_q}", body={"justificativa": just})
            raw_sanitized = sanitizar_payload_fiscal(resp if isinstance(resp, dict) else {})
            status_class, msg_class, _ = classificar_resposta_cancelamento(code, raw_sanitized)
            if status_class == "cancelamento_pendente":
                return FiscalEmitResult(
                    sucesso=False,
                    status="erro_comunicacao",
                    referencia=referencia,
                    mensagem_sefaz=msg_class,
                    raw_response=raw_sanitized,
                )
            if status_class == "cancelamento_recusado":
                return FiscalEmitResult(
                    sucesso=False,
                    status="cancelamento_recusado",
                    referencia=referencia,
                    mensagem_sefaz=msg_class,
                    raw_response=raw_sanitized,
                )
            return FiscalEmitResult(
                sucesso=True,
                status="cancelado",
                referencia=referencia,
                protocolo=str(raw_sanitized.get("protocolo") or ""),
                mensagem_sefaz=msg_class,
                raw_response=raw_sanitized,
            )
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            _, msg_class, _ = classificar_resposta_cancelamento(None, None, exc=exc)
            return FiscalEmitResult(
                sucesso=False,
                status="erro_comunicacao",
                referencia=referencia,
                mensagem_sefaz=msg_class,
            )


class FiscalService:
    """Orquestrador local de emissão, fila Outbox (pendente_emissao) e cancelamento NFC-e."""

    def __init__(self, db: Any, provider: FiscalProvider | None = None, outbox_service: Any = None) -> None:
        self.db = db
        self._explicit_provider = provider
        self.outbox_service = outbox_service
        if outbox_service is not None:
            self.registrar_outbox(outbox_service)

    def _get_provider(self) -> FiscalProvider:
        if self._explicit_provider is not None:
            return self._explicit_provider
        cfg = self.db.get_config_nota()
        return FocusNFeProvider(
            token_api=cfg.get("token_api", ""),
            ambiente=cfg.get("ambiente", "homologacao"),
        )

    def registrar_outbox(self, outbox_service: Any) -> None:
        self.outbox_service = outbox_service
        if outbox_service is not None and hasattr(outbox_service, "register_handler"):
            outbox_service.register_handler("nfce_pendente", self.processar_outbox_nfce)
            outbox_service.register_handler("nfce_cancelamento", self.processar_outbox_cancelamento)
            if hasattr(outbox_service, "register_backoff_policy"):
                outbox_service.register_backoff_policy("nfce_cancelamento", [15, 60, 180, 300])

    def construir_documento_da_venda(
        self,
        transacao_id: str,
        consumidor_cpf_cnpj: str = "",
        tef_integrado: bool = False,
        troco: float = 0.0,
    ) -> FiscalDocumentoPayload:
        """Lê venda + produtos + pagamentos_mp + config_nota e monta FiscalDocumentoPayload validado."""
        cfg = self.db.get_config_nota()
        with self.db._lock:
            cur = self.db.conn.cursor()
            rows = cur.execute(
                """
                SELECT v.id, v.produto_id, v.quantidade, v.valor_total, COALESCE(v.desconto, 0),
                       v.cliente, v.forma_pagamento,
                       COALESCE(v.valor_dinheiro, 0), COALESCE(v.valor_pix, 0),
                       COALESCE(v.valor_cartao_debito, 0), COALESCE(v.valor_cartao_credito, 0),
                       COALESCE(v.valor_fiado, 0),
                       COALESCE(p.nome, 'Item PDV'), COALESCE(p.codigo_barras, ''),
                       COALESCE(p.ncm, '00000000'), COALESCE(p.cfop, '5102'),
                       COALESCE(p.cst_csosn, '102'), COALESCE(p.origem, '0'),
                       COALESCE(p.unidade_medida, 'UN')
                FROM vendas v
                LEFT JOIN produtos p ON v.produto_id = p.id
                WHERE v.transacao_id = ?
                ORDER BY v.id ASC
                """,
                (str(transacao_id),),
            ).fetchall()
            if not rows:
                raise ValueError(f"Venda não encontrada para transacao_id='{transacao_id}'.")

            cli_nome = str(rows[0][5] or "Consumidor Final")
            cli_doc = str(consumidor_cpf_cnpj or "").strip()
            if not cli_doc and cli_nome != "Consumidor Final":
                row_cli = cur.execute("SELECT cpf_cnpj FROM clientes WHERE nome = ? LIMIT 1", (cli_nome,)).fetchone()
                if row_cli and row_cli[0]:
                    cli_doc = str(row_cli[0])

            # Detectar pagamentos integrados no Mercado Pago (Point ou PIX webhook)
            mp_rows = cur.execute(
                "SELECT tipo FROM pagamentos_mp WHERE external_reference = ? AND status = 'approved'",
                (str(transacao_id),),
            ).fetchall()
            mp_tipos = {str(r[0]).lower() for r in mp_rows}

        itens: list[FiscalItemPayload] = []
        total_bruto = 0.0
        total_desc = 0.0
        tot_din = tot_pix = tot_deb = tot_cred = tot_fiado = 0.0

        for idx, r in enumerate(rows, 1):
            qtd = float(r[2] or 1.0)
            v_bruto = round(float(r[3] or 0.0), 2)
            v_desc = round(float(r[4] or 0.0), 2)
            v_unit = round(v_bruto / qtd, 4) if qtd > 0 else v_bruto
            total_bruto = round(total_bruto + v_bruto, 2)
            total_desc = round(total_desc + v_desc, 2)
            tot_din = round(tot_din + float(r[7] or 0.0), 2)
            tot_pix = round(tot_pix + float(r[8] or 0.0), 2)
            tot_deb = round(tot_deb + float(r[9] or 0.0), 2)
            tot_cred = round(tot_cred + float(r[10] or 0.0), 2)
            tot_fiado = round(tot_fiado + float(r[11] or 0.0), 2)

            itens.append(
                FiscalItemPayload(
                    numero_item=idx,
                    produto_id=int(r[1] or 0),
                    codigo=str(r[13] or r[1] or idx),
                    descricao=str(r[12]),
                    ncm=str(r[14] or "00000000"),
                    cfop=str(r[15] or "5102"),
                    cst_csosn=str(r[16] or "102"),
                    origem=str(r[17] or "0"),
                    unidade=str(r[18] or "UN").upper(),
                    quantidade=qtd,
                    valor_unitario=v_unit,
                    valor_bruto=v_bruto,
                    valor_desconto=v_desc,
                )
            )

        total_liquido = round(total_bruto - total_desc, 2)
        troco_f = round(max(0.0, float(troco or 0.0)), 2)

        pagamentos: list[FiscalPagamentoPayload] = []
        if tot_din > 0:
            pagamentos.append(FiscalPagamentoPayload("01", round(tot_din + troco_f, 2), tipo_integracao="2"))
        if tot_pix > 0:
            tipo_int_pix = "1" if ("pix" in mp_tipos or tef_integrado) else "2"
            pagamentos.append(FiscalPagamentoPayload("17", tot_pix, tipo_integracao=tipo_int_pix))
        if tot_deb > 0:
            tipo_int_card = "1" if ("point" in mp_tipos or tef_integrado) else "2"
            pagamentos.append(FiscalPagamentoPayload("04", tot_deb, tipo_integracao=tipo_int_card))
        if tot_cred > 0:
            tipo_int_card = "1" if ("point" in mp_tipos or tef_integrado) else "2"
            pagamentos.append(FiscalPagamentoPayload("03", tot_cred, tipo_integracao=tipo_int_card))
        if tot_fiado > 0:
            pagamentos.append(FiscalPagamentoPayload("05", tot_fiado, tipo_integracao="2"))

        if not pagamentos:
            forma_sefaz = mapear_forma_sefaz(rows[0][6])
            pagamentos.append(
                FiscalPagamentoPayload(
                    forma_sefaz,
                    round(total_liquido + troco_f, 2),
                    tipo_integracao=("1" if tef_integrado else "2"),
                )
            )

        ambiente_cfg = "producao" if str(cfg.get("ambiente") or "").lower() == "producao" else "homologacao"
        doc = FiscalDocumentoPayload(
            referencia=str(transacao_id),
            ambiente=ambiente_cfg,
            emitente_cnpj=_only_digits(cfg.get("empresa_cnpj", "")),
            emitente_nome=str(cfg.get("empresa_nome") or "Estoke Ao Cubo"),
            emitente_ie=_only_digits(cfg.get("empresa_ie", "")),
            emitente_regime_tributario=str(cfg.get("regime_tributario") or "1"),
            csc=str(cfg.get("csc") or ""),
            id_csc=str(cfg.get("id_csc") or ""),
            consumidor_cpf_cnpj=cli_doc,
            consumidor_nome=cli_nome,
            itens=itens,
            pagamentos=pagamentos,
            valor_total=total_liquido,
            valor_desconto=total_desc,
            valor_troco=troco_f,
            presenca_comprador="1",
            modalidade_frete="9",
        )
        ajustar_centavos_documento(doc)
        return doc

    def _salvar_documento_db(self, referencia: str, ambiente: str, res: FiscalEmitResult, payload_sanitizado: dict) -> None:
        agora = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        autorizado_ts = agora if res.status == "autorizado" else None
        payload_json = json.dumps(sanitizar_payload_fiscal(payload_sanitizado), ensure_ascii=False)
        with self.db._lock:
            self.db.conn.execute(
                """
                INSERT INTO nfce_documentos (
                    transacao_id, status, ambiente, chave_acesso, numero, serie,
                    protocolo, qrcode_url, url_danfe, xml_url, mensagem_sefaz, payload_json,
                    criado_em, atualizado_em, autorizado_em
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(transacao_id) DO UPDATE SET
                    status = excluded.status,
                    ambiente = excluded.ambiente,
                    chave_acesso = COALESCE(NULLIF(excluded.chave_acesso, ''), nfce_documentos.chave_acesso),
                    numero = COALESCE(NULLIF(excluded.numero, ''), nfce_documentos.numero),
                    serie = COALESCE(NULLIF(excluded.serie, ''), nfce_documentos.serie),
                    protocolo = COALESCE(NULLIF(excluded.protocolo, ''), nfce_documentos.protocolo),
                    qrcode_url = COALESCE(NULLIF(excluded.qrcode_url, ''), nfce_documentos.qrcode_url),
                    url_danfe = COALESCE(NULLIF(excluded.url_danfe, ''), nfce_documentos.url_danfe),
                    xml_url = COALESCE(NULLIF(excluded.xml_url, ''), nfce_documentos.xml_url),
                    mensagem_sefaz = excluded.mensagem_sefaz,
                    payload_json = excluded.payload_json,
                    atualizado_em = excluded.atualizado_em,
                    autorizado_em = COALESCE(nfce_documentos.autorizado_em, excluded.autorizado_em)
                """,
                (
                    str(referencia),
                    res.status,
                    ambiente,
                    res.chave_acesso,
                    res.numero,
                    res.serie,
                    res.protocolo,
                    res.qrcode_url,
                    res.url_danfe,
                    res.xml_url,
                    str(res.mensagem_sefaz or "")[:500],
                    payload_json,
                    agora,
                    agora,
                    autorizado_ts,
                ),
            )
            self.db.conn.commit()

    def obter_documento(self, transacao_id: str) -> dict[str, Any] | None:
        with self.db._lock:
            row = self.db.conn.execute(
                """
                SELECT id, transacao_id, status, ambiente, chave_acesso, numero, serie,
                       protocolo, qrcode_url, url_danfe, xml_url, mensagem_sefaz, payload_json,
                       criado_em, atualizado_em, autorizado_em
                FROM nfce_documentos WHERE transacao_id = ? LIMIT 1
                """,
                (str(transacao_id),),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "transacao_id": row[1],
            "status": row[2],
            "ambiente": row[3],
            "chave_acesso": row[4],
            "numero": row[5],
            "serie": row[6],
            "protocolo": row[7],
            "qrcode_url": row[8],
            "url_danfe": row[9],
            "xml_url": row[10],
            "mensagem_sefaz": row[11],
            "payload_json": row[12],
            "criado_em": row[13],
            "atualizado_em": row[14],
            "autorizado_em": row[15],
        }

    def emitir_para_venda(
        self,
        transacao_id: str,
        consumidor_cpf_cnpj: str = "",
        tef_integrado: bool = False,
        troco: float = 0.0,
        outbox_service: Any = None,
    ) -> FiscalEmitResult:
        """
        Emite NFC-e para uma venda já gravada.
        Em falha de comunicação/timeout/5xx grava 'pendente_emissao' (sem fingir tpEmis=9)
        e enfileira na Outbox para transmissão posterior.
        """
        outbox = outbox_service or self.outbox_service
        doc = self.construir_documento_da_venda(
            transacao_id,
            consumidor_cpf_cnpj=consumidor_cpf_cnpj,
            tef_integrado=tef_integrado,
            troco=troco,
        )
        doc_dict_clean = sanitizar_payload_fiscal(asdict(doc))

        try:
            validar_documento_nfce(doc)
        except ValueError as err:
            rej = FiscalEmitResult(
                sucesso=False,
                status="rejeitado",
                referencia=str(transacao_id),
                mensagem_sefaz=str(err),
            )
            self._salvar_documento_db(transacao_id, doc.ambiente, rej, doc_dict_clean)
            return rej

        provider = self._get_provider()
        try:
            res = provider.emitir_nfce(doc)
        except Exception as exc:
            logger.warning("Exceção inesperada ao transmitir NFC-e ref=%s: %s", transacao_id, exc)
            res = FiscalEmitResult(
                sucesso=False,
                status="erro_comunicacao",
                referencia=str(transacao_id),
                mensagem_sefaz=f"Falha ao transmitir NFC-e: {exc}",
            )

        if res.status in ("erro_comunicacao", "pendente_emissao"):
            pend = FiscalEmitResult(
                sucesso=False,
                status="pendente_emissao",
                referencia=str(transacao_id),
                mensagem_sefaz=res.mensagem_sefaz or "NFC-e pendente de transmissão por falta de conexão.",
                contingencia=True,
                raw_response=res.raw_response,
            )
            self._salvar_documento_db(transacao_id, doc.ambiente, pend, doc_dict_clean)
            if outbox is not None:
                outbox.enfileirar(
                    "nfce_pendente",
                    {"transacao_id": str(transacao_id)},
                    chave_idempotencia=f"nfce:{transacao_id}",
                    max_tentativas=8,
                )
            return pend

        if res.status == "processando":
            self._salvar_documento_db(transacao_id, doc.ambiente, res, doc_dict_clean)
            if outbox is not None:
                outbox.enfileirar(
                    "nfce_pendente",
                    {"transacao_id": str(transacao_id)},
                    chave_idempotencia=f"nfce:{transacao_id}",
                    max_tentativas=8,
                )
            return res

        self._salvar_documento_db(transacao_id, doc.ambiente, res, doc_dict_clean)
        return res

    @staticmethod
    def validar_modo_taxa_servico_nfce(config_nota: dict[str, Any] | None) -> str:
        """Valida config_nota.taxa_servico_nfce; só aceita 'fora' até confirmação contábil de 'vOutro'."""
        modo = str((config_nota or {}).get("taxa_servico_nfce") or "fora").strip()
        if modo == "vOutro":
            raise ValueError(
                "Modo taxa_servico_nfce='vOutro' aguarda confirmação do contador e não está implementado."
            )
        if modo != "fora":
            raise ValueError(f"Valor inválido para taxa_servico_nfce: {modo!r}. Use 'fora'.")
        return modo

    @staticmethod
    def _resultado_para_dict(
        res: FiscalEmitResult | dict[str, Any],
        ambiente: str,
    ) -> dict[str, Any]:
        if isinstance(res, dict):
            status = str(res.get("status") or "")
            contingencia = status in ("pendente_emissao", "erro_comunicacao")
            reemissivel = status in ("pendente_emissao", "rejeitado", "erro_comunicacao")
            return {
                "sucesso": status == "autorizado",
                "status": status,
                "chave_acesso": str(res.get("chave_acesso") or ""),
                "numero": str(res.get("numero") or ""),
                "serie": str(res.get("serie") or ""),
                "protocolo": str(res.get("protocolo") or ""),
                "qrcode_url": str(res.get("qrcode_url") or ""),
                "url_danfe": str(res.get("url_danfe") or ""),
                "ambiente": str(res.get("ambiente") or ambiente),
                "mensagem_sefaz": str(res.get("mensagem_sefaz") or ""),
                "contingencia": contingencia,
                "reemissivel": reemissivel,
            }
        reemissivel = res.status in ("pendente_emissao", "rejeitado", "erro_comunicacao")
        return {
            "sucesso": res.sucesso,
            "status": res.status,
            "chave_acesso": res.chave_acesso,
            "numero": res.numero,
            "serie": res.serie,
            "protocolo": res.protocolo,
            "qrcode_url": res.qrcode_url,
            "url_danfe": res.url_danfe,
            "ambiente": ambiente,
            "mensagem_sefaz": res.mensagem_sefaz,
            "contingencia": bool(res.contingencia or res.status == "pendente_emissao"),
            "reemissivel": reemissivel,
        }

    def emitir_pos_venda(
        self,
        transacao_id: str,
        *,
        emitir_habilitado: bool | None = None,
        consumidor_cpf_cnpj: str = "",
        tef_integrado: bool = False,
        troco: float = 0.0,
        outbox_service: Any = None,
    ) -> dict[str, Any] | None:
        """
        Orquestra a emissão NFC-e pós-venda (PDV e fechamento de comanda).
        Executa fora do lock após o commit local, respeitando toggle, taxa='fora'
        e idempotência por nfce:{transacao_id}.
        """
        tx_id = str(transacao_id or "").strip()
        if not tx_id:
            return None

        config_nota = self.db.get_config_nota() or {}
        ativo = (
            bool(config_nota.get("emitir_nfce_automatico", 0))
            if emitir_habilitado is None
            else bool(emitir_habilitado)
        )
        if not ativo:
            return None

        if not (config_nota.get("token_api") or self._explicit_provider is not None):
            return None

        self.validar_modo_taxa_servico_nfce(config_nota)
        ambiente_cfg = str(config_nota.get("ambiente") or "homologacao")
        outbox = outbox_service or self.outbox_service

        # Idempotência: nunca emite duas vezes uma transação já autorizada/enfileirada
        atual = self.obter_documento(tx_id)
        if atual and atual.get("status") in ("autorizado", "processando", "pendente_emissao"):
            return self._resultado_para_dict(atual, ambiente_cfg)

        try:
            f_res = self.emitir_para_venda(
                tx_id,
                consumidor_cpf_cnpj=consumidor_cpf_cnpj,
                tef_integrado=tef_integrado,
                troco=troco,
                outbox_service=outbox,
            )
            return self._resultado_para_dict(f_res, ambiente_cfg)
        except Exception as f_exc:
            logger.warning("Erro na emissão NFC-e (venda %s mantida): %s", tx_id, f_exc)
            pend = FiscalEmitResult(
                sucesso=False,
                status="pendente_emissao",
                referencia=tx_id,
                mensagem_sefaz=str(f_exc)[:500],
                contingencia=True,
            )
            self._salvar_documento_db(tx_id, ambiente_cfg, pend, {"erro_fallback": str(f_exc)})
            if outbox is not None:
                outbox.enfileirar(
                    "nfce_pendente",
                    {"transacao_id": tx_id},
                    chave_idempotencia=f"nfce:{tx_id}",
                    max_tentativas=8,
                )
            return self._resultado_para_dict(pend, ambiente_cfg)

    def reemitir_nfce(
        self,
        transacao_id: str,
        consumidor_cpf_cnpj: str = "",
        tef_integrado: bool = False,
        troco: float = 0.0,
        outbox_service: Any = None,
    ) -> FiscalEmitResult:
        """
        Reemite NFC-e pendente, em erro de comunicação ou rejeitada sem alterar a venda já gravada.
        Idempotente quando já autorizada; consulta previamente se estiver em processamento.
        """
        tx_id = str(transacao_id or "").strip()
        if not tx_id:
            raise ValueError("transacao_id obrigatório para reemissão de NFC-e.")

        atual = self.obter_documento(tx_id)
        if atual and atual.get("status") == "autorizado":
            return FiscalEmitResult(
                sucesso=True,
                status="autorizado",
                referencia=tx_id,
                chave_acesso=str(atual.get("chave_acesso") or ""),
                numero=str(atual.get("numero") or ""),
                serie=str(atual.get("serie") or ""),
                protocolo=str(atual.get("protocolo") or ""),
                qrcode_url=str(atual.get("qrcode_url") or ""),
                url_danfe=str(atual.get("url_danfe") or ""),
                xml_url=str(atual.get("xml_url") or ""),
                mensagem_sefaz=str(atual.get("mensagem_sefaz") or "NFC-e já autorizada."),
            )

        if atual and atual.get("status") == "processando":
            provider = self._get_provider()
            try:
                cons = provider.consultar_nfce(tx_id)
            except Exception as exc:
                cons = FiscalEmitResult(
                    sucesso=False,
                    status="erro_comunicacao",
                    referencia=tx_id,
                    mensagem_sefaz=f"Falha ao consultar NFC-e em processamento: {exc}",
                )
            if cons.status == "autorizado":
                try:
                    payload_doc = json.loads(atual.get("payload_json") or "{}")
                except Exception:
                    payload_doc = {}
                self._salvar_documento_db(tx_id, atual.get("ambiente") or "homologacao", cons, payload_doc)
                return cons
            if cons.status == "processando":
                return cons
            if cons.status == "erro_comunicacao" and "404" not in str(cons.mensagem_sefaz):
                return cons

        return self.emitir_para_venda(
            tx_id,
            consumidor_cpf_cnpj=consumidor_cpf_cnpj,
            tef_integrado=tef_integrado,
            troco=troco,
            outbox_service=outbox_service,
        )

    def processar_outbox_nfce(self, payload: dict[str, Any]) -> tuple[bool, str, bool] | tuple[bool, str]:
        """
        Handler da fila Outbox para transmitir ou consultar NFC-e pendente.
        Quando status anterior for 'processando', consulta via consultar_nfce antes de reenviar.
        """
        tx_id = str((payload or {}).get("transacao_id") or "").strip()
        if not tx_id:
            return False, "transacao_id ausente no payload da outbox fiscal.", True

        atual = self.obter_documento(tx_id)
        if not atual:
            return False, f"Documento NFC-e '{tx_id}' não encontrado.", True
        if atual["status"] == "autorizado":
            return True, "NFC-e já autorizada."
        if atual["status"] == "cancelado":
            return True, "Venda cancelada antes da transmissão da NFC-e."

        provider = self._get_provider()
        ambiente = atual.get("ambiente") or "homologacao"
        try:
            payload_doc = json.loads(atual.get("payload_json") or "{}")
        except Exception:
            payload_doc = {}

        # Se estava em processamento na SEFAZ, consultar primeiro antes de tentar nova emissão
        if atual["status"] == "processando":
            cons = provider.consultar_nfce(tx_id)
            if cons.status == "autorizado":
                self._salvar_documento_db(tx_id, ambiente, cons, payload_doc)
                return True, f"NFC-e autorizada via consulta (chave {cons.chave_acesso})."
            if cons.status == "processando":
                return False, "NFC-e ainda em processamento na SEFAZ."
            if cons.status == "rejeitado":
                self._salvar_documento_db(tx_id, ambiente, cons, payload_doc)
                return False, cons.mensagem_sefaz or "NFC-e rejeitada pela SEFAZ.", True
            if cons.status == "erro_comunicacao" and "404" not in str(cons.mensagem_sefaz):
                return False, cons.mensagem_sefaz

        # Reconstruir documento atualizado do banco para transmissão
        doc = self.construir_documento_da_venda(tx_id)
        try:
            validar_documento_nfce(doc)
        except ValueError as exc:
            rej = FiscalEmitResult(sucesso=False, status="rejeitado", referencia=tx_id, mensagem_sefaz=str(exc))
            self._salvar_documento_db(tx_id, doc.ambiente, rej, sanitizar_payload_fiscal(asdict(doc)))
            return False, str(exc), True

        res = provider.emitir_nfce(doc)
        doc_clean = sanitizar_payload_fiscal(asdict(doc))
        if res.status == "autorizado":
            self._salvar_documento_db(tx_id, doc.ambiente, res, doc_clean)
            return True, f"NFC-e transmitida e autorizada (chave {res.chave_acesso})."
        if res.status == "processando":
            self._salvar_documento_db(tx_id, doc.ambiente, res, doc_clean)
            return False, "NFC-e em processamento assíncrono na SEFAZ."
        if res.status == "rejeitado":
            self._salvar_documento_db(tx_id, doc.ambiente, res, doc_clean)
            return False, res.mensagem_sefaz or "Rejeição fiscal definitiva.", True

        return False, res.mensagem_sefaz or "API fiscal temporariamente indisponível."

    def _obter_info_outbox_emissao(self, transacao_id: str) -> tuple[str | None, int]:
        """Consulta (status, tentativas) atuais do job de emissão nfce:<tx> na outbox."""
        with self.db._lock:
            row = self.db.conn.execute(
                """
                SELECT status, COALESCE(tentativas, 0) FROM outbox
                WHERE chave_idempotencia = ?
                ORDER BY id DESC LIMIT 1
                """,
                (f"nfce:{transacao_id}",),
            ).fetchone()
        if not row:
            return None, 0
        return (str(row[0]) if row[0] else None), int(row[1] or 0)

    def _atualizar_status_documento(
        self,
        transacao_id: str,
        novo_status: str,
        mensagem: str,
        usuario_id: Any = None,
        acao_auditoria: str = "Status Fiscal NFC-e",
        agora_str: str | None = None,
    ) -> None:
        """Atualiza nfce_documentos e registra trilha de auditoria sob lock curto."""
        ts = agora_str or dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.db._lock:
            self.db.conn.execute(
                "UPDATE nfce_documentos SET status = ?, mensagem_sefaz = ?, atualizado_em = ? WHERE transacao_id = ?",
                (novo_status, str(mensagem or "")[:500], ts, str(transacao_id)),
            )
            self.db.conn.commit()
        try:
            self.db.registrar_alteracao(
                acao_auditoria,
                f"NFC-e venda #{transacao_id} -> {novo_status}: {str(mensagem or '')[:200]}",
                usuario_id=usuario_id,
                entidade="nfce_documentos",
                entidade_id=str(transacao_id),
                depois={"status_fiscal": novo_status, "detalhe": str(mensagem or "")[:300]},
            )
        except Exception:
            pass

    def agendar_cancelamento_nfce(
        self,
        transacao_id: str,
        justificativa: str,
        usuario_id: Any = None,
    ) -> tuple[str, str]:
        """
        Fase local de cancelamento NFC-e (executada sob lock, ZERO HTTP):
        - Desarma imediatamente o job de emissão nfce:<tx> se estiver pendente/falha_temporaria.
        - Marca nfce_documentos.status = 'cancelamento_pendente' (quando diferente de 'cancelado' e não 'processando').
        - Grava status_anterior e tentativas_emissao no payload (nunca autorizado_em).
        - Enfileira job idempotente tipo='nfce_cancelamento' com chave 'nfce_cancel:<tx>'.
        """
        tx_id = str(transacao_id)
        atual = self.obter_documento(tx_id)
        if not atual:
            return "sem_nfce", ""

        st_atual = str(atual.get("status") or "")
        if st_atual == "cancelado":
            return "ja_cancelado", "NFC-e já estava cancelada."

        st_emissao_outbox, tentativas_emissao = self._obter_info_outbox_emissao(tx_id)
        em_processamento = (st_atual == "processando") or (st_emissao_outbox == "processando")
        agora = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Desarmar IMEDIATAMENTE emissão ainda na fila (evita corrida FIFO de enviar POST de venda cancelada)
        if not em_processamento and st_emissao_outbox in ("pendente", "falha_temporaria"):
            with self.db._lock:
                self.db.conn.execute(
                    """
                    UPDATE outbox
                    SET status = 'erro_permanente',
                        erro_ultimo = 'venda cancelada',
                        atualizado_em = ?
                    WHERE chave_idempotencia = ? AND status IN ('pendente', 'falha_temporaria')
                    """,
                    (agora, f"nfce:{tx_id}"),
                )
                self.db.conn.commit()

        # Preserva 'processando' durante corrida emissão x cancelamento para o handler detectar ao reler
        if not em_processamento and st_atual != "cancelamento_pendente":
            with self.db._lock:
                self.db.conn.execute(
                    "UPDATE nfce_documentos SET status = 'cancelamento_pendente', atualizado_em = ? WHERE transacao_id = ?",
                    (agora, tx_id),
                )
                self.db.conn.commit()

        payload_job = {
            "transacao_id": tx_id,
            "justificativa": str(justificativa or "").strip(),
            "usuario_id": usuario_id,
            "status_anterior": st_atual,
            "tentativas_emissao": int(tentativas_emissao),
        }
        chave_idem = f"nfce_cancel:{tx_id}"

        # Enfileirar de forma idempotente (cancelar 2x não gera 2 jobs)
        if self.outbox_service is not None and hasattr(self.outbox_service, "enfileirar"):
            self.outbox_service.enfileirar(
                tipo="nfce_cancelamento",
                payload=payload_job,
                chave_idempotencia=chave_idem,
                max_tentativas=20,
            )
        else:
            with self.db._lock:
                cur = self.db.conn.cursor()
                cur.execute(
                    """
                    SELECT id FROM outbox
                    WHERE chave_idempotencia = ? AND status IN ('pendente', 'processando', 'falha_temporaria', 'enviado')
                    ORDER BY id DESC LIMIT 1
                    """,
                    (chave_idem,),
                )
                if not cur.fetchone():
                    cur.execute(
                        """
                        INSERT INTO outbox (
                            tipo, payload, tentativas, max_tentativas,
                            proximo_envio, status, erro_ultimo, chave_idempotencia,
                            criado_em, atualizado_em
                        )
                        VALUES ('nfce_cancelamento', ?, 0, 20, ?, 'pendente', '', ?, ?, ?)
                        """,
                        (json.dumps(payload_job, ensure_ascii=False, sort_keys=True), agora, chave_idem, agora, agora),
                    )
                    self.db.conn.commit()

        try:
            self.db.registrar_alteracao(
                "Agendar Cancelamento NFC-e",
                f"Cancelamento NFC-e da venda #{tx_id} agendado na Outbox (status anterior: {st_atual}).",
                usuario_id=usuario_id,
                entidade="nfce_documentos",
                entidade_id=tx_id,
                antes={"status_fiscal": st_atual},
                depois={"status_fiscal": "processando" if em_processamento else "cancelamento_pendente"},
            )
        except Exception:
            pass

        if st_atual in ("pendente_emissao", "rejeitado") and tentativas_emissao == 0 and not em_processamento:
            return "local", "Cancelamento local agendado para NFC-e não transmitida."
        return "sefaz", "Cancelamento da NFC-e enfileirado para transmissão à SEFAZ."

    def processar_outbox_cancelamento(self, payload: dict[str, Any]) -> dict[str, Any]:
        """
        Handler assíncrono da Outbox (tipo='nfce_cancelamento', executa FORA de db._lock):
        - Decide combinando o status atual relido do banco e os metadados de ambiguidade.
        - Nunca recusa por prazo local: a SEFAZ decide; o prazo só faz clamp do backoff e alerta de auditoria.
        """
        tx_id = str(payload.get("transacao_id") or "").strip()
        if not tx_id:
            return {"ok": False, "detalhe": "transacao_id ausente no job de cancelamento NFC-e.", "permanente": True}

        justificativa = str(payload.get("justificativa") or "Cancelamento de venda PDV").strip()
        usuario_id = payload.get("usuario_id")
        status_anterior = str(payload.get("status_anterior") or "").strip()
        tentativas_emissao_payload = int(payload.get("tentativas_emissao") or 0)
        tentativa_cancelamento = int(payload.get("_tentativa") or 1)
        max_tentativas = int(payload.get("_max_tentativas") or 20)
        ref_dt_str = payload.get("_ref_dt")
        try:
            ref_dt = dt.datetime.strptime(str(ref_dt_str), "%Y-%m-%d %H:%M:%S") if ref_dt_str else dt.datetime.now()
        except ValueError:
            ref_dt = dt.datetime.now()
        agora_str = ref_dt.strftime("%Y-%m-%d %H:%M:%S")

        # 1. Reler estado REAL da NFC-e (incluindo autorizado_em do banco) e do job de emissão
        atual = self.obter_documento(tx_id)
        if not atual:
            return {"ok": True, "detalhe": "Sem documento NFC-e vinculado.", "permanente": True}

        st_atual = str(atual.get("status") or "")
        if st_atual == "cancelado":
            return {"ok": True, "detalhe": "NFC-e já cancelada.", "permanente": True}

        st_emissao_outbox, tentativas_emissao_db = self._obter_info_outbox_emissao(tx_id)
        tentativas_emissao = max(tentativas_emissao_payload, tentativas_emissao_db)

        # 2. Corrida emissão x cancelamento: emissão 'processando' -> reagenda sem consumir tentativa
        if st_atual == "processando" or st_emissao_outbox == "processando":
            return {
                "ok": False,
                "detalhe": "Emissão ainda em processamento; cancelamento reagendado.",
                "permanente": False,
                "consumir_tentativa": False,
            }

        # 3. Rejeitada -> cancelado local, zero HTTP
        if st_atual == "rejeitado" or status_anterior == "rejeitado":
            self._atualizar_status_documento(
                tx_id,
                "cancelado",
                f"Cancelado localmente (emissão rejeitada): {justificativa}",
                usuario_id=usuario_id,
                acao_auditoria="Cancelamento Local NFC-e",
                agora_str=agora_str,
            )
            return {"ok": True, "detalhe": "NFC-e rejeitada — cancelada localmente.", "permanente": True}

        possui_autorizacao = bool(atual.get("protocolo") or atual.get("chave_acesso"))
        exige_get_previo = (
            (not possui_autorizacao and tentativas_emissao > 0)
            or (status_anterior == "pendente_emissao" and tentativas_emissao > 0)
            or status_anterior == "erro_comunicacao"
            or tentativa_cancelamento > 1
        )

        # 4. tentativas_emissao == 0 e sem protocolo (e não erro_comunicacao) -> cancelado local, zero HTTP
        if not possui_autorizacao and not exige_get_previo:
            with self.db._lock:
                self.db.conn.execute(
                    """
                    UPDATE outbox
                    SET status = 'erro_permanente',
                        erro_ultimo = 'venda cancelada',
                        atualizado_em = ?
                    WHERE chave_idempotencia = ? AND status IN ('pendente', 'falha_temporaria')
                    """,
                    (agora_str, f"nfce:{tx_id}"),
                )
                self.db.conn.commit()
            self._atualizar_status_documento(
                tx_id,
                "cancelado",
                f"Cancelado localmente antes da autorização: {justificativa}",
                usuario_id=usuario_id,
                acao_auditoria="Cancelamento Local NFC-e",
                agora_str=agora_str,
            )
            return {"ok": True, "detalhe": "NFC-e não havia sido transmitida — cancelada localmente.", "permanente": True}

        # Helper para alerta e clamp de prazo lendo autorizado_em EXCLUSIVAMENTE do banco
        cfg = self.db.get_config_nota() or {}
        prazo_min = obter_prazo_cancelamento_min(cfg)

        def _avaliar_prazo_db(doc_ref: dict[str, Any]) -> int | None:
            aut_str = str(doc_ref.get("autorizado_em") or "").strip()
            if not aut_str:
                return None
            try:
                dt_aut = dt.datetime.strptime(aut_str[:19], "%Y-%m-%d %H:%M:%S")
            except ValueError:
                return None
            segundos_ate_prazo = (dt_aut + dt.timedelta(minutes=prazo_min) - ref_dt).total_seconds()
            if segundos_ate_prazo <= 300:
                try:
                    self.db.registrar_alteracao(
                        "Alerta Prazo Cancelamento NFC-e",
                        f"Venda #{tx_id}: prazo de cancelamento se aproximando/vencido — aguardando confirmação da SEFAZ",
                        usuario_id=usuario_id,
                        entidade="nfce_documentos",
                        entidade_id=tx_id,
                        depois={"segundos_ate_prazo": round(segundos_ate_prazo, 1)},
                    )
                except Exception:
                    pass
            if segundos_ate_prazo > 15:
                return int(segundos_ate_prazo - 10)
            return None

        def _falha_transitoria(msg_falha: str, doc_ref: dict[str, Any]) -> dict[str, Any]:
            clamp_sec = _avaliar_prazo_db(doc_ref)
            if tentativa_cancelamento >= max_tentativas:
                msg_esgotado = "sem confirmação da SEFAZ — verificar com o contador"
                self._atualizar_status_documento(
                    tx_id,
                    "cancelamento_recusado",
                    msg_esgotado,
                    usuario_id=usuario_id,
                    acao_auditoria="Alerta Fiscal Cancelamento",
                    agora_str=agora_str,
                )
                return {"ok": False, "detalhe": msg_esgotado, "permanente": True}
            self._atualizar_status_documento(
                tx_id,
                "cancelamento_pendente",
                msg_falha,
                usuario_id=usuario_id,
                acao_auditoria="Retentativa Cancelamento NFC-e",
                agora_str=agora_str,
            )
            return {
                "ok": False,
                "detalhe": msg_falha,
                "permanente": False,
                "max_backoff_seconds": clamp_sec,
            }

        provider = self._get_provider()

        # 5. Casos ambíguos ou retentativas -> GET primeiro na Focus NFe
        if exige_get_previo:
            cons = provider.consultar_nfce(tx_id)
            raw_cons = cons.raw_response if isinstance(cons.raw_response, dict) else {}
            if raw_cons.get("nao_encontrada") or raw_cons.get("http_code") == 404:
                self._atualizar_status_documento(
                    tx_id,
                    "cancelado",
                    f"NFC-e não encontrada na SEFAZ/Focus (404) — cancelada localmente: {justificativa}",
                    usuario_id=usuario_id,
                    acao_auditoria="Cancelamento Local NFC-e",
                    agora_str=agora_str,
                )
                return {"ok": True, "detalhe": "NFC-e não encontrada na API fiscal — cancelada localmente.", "permanente": True}

            if cons.status == "cancelado":
                self._atualizar_status_documento(
                    tx_id,
                    "cancelado",
                    cons.mensagem_sefaz or "NFC-e já cancelada na SEFAZ (confirmado via GET).",
                    usuario_id=usuario_id,
                    acao_auditoria="Cancelamento NFC-e Confirmado",
                    agora_str=agora_str,
                )
                return {"ok": True, "detalhe": cons.mensagem_sefaz or "NFC-e já cancelada na SEFAZ.", "permanente": True}

            if cons.status == "rejeitado":
                self._atualizar_status_documento(
                    tx_id,
                    "cancelado",
                    f"NFC-e rejeitada na SEFAZ (confirmado via GET) — cancelada localmente: {justificativa}",
                    usuario_id=usuario_id,
                    acao_auditoria="Cancelamento Local NFC-e",
                    agora_str=agora_str,
                )
                return {"ok": True, "detalhe": "NFC-e rejeitada na SEFAZ — cancelada localmente.", "permanente": True}

            if cons.status == "processando":
                return {
                    "ok": False,
                    "detalhe": "Emissão ainda em processamento na SEFAZ (GET); cancelamento reagendado.",
                    "permanente": False,
                    "consumir_tentativa": False,
                }

            if cons.status == "erro_comunicacao":
                return _falha_transitoria(
                    cons.mensagem_sefaz or "Falha de comunicação ao consultar status da NFC-e.",
                    atual,
                )

            # GET confirmou 'autorizado': persistir protocolo/chave/autorizado_em se faltavam antes do DELETE
            if cons.status == "autorizado":
                with self.db._lock:
                    self.db.conn.execute(
                        """
                        UPDATE nfce_documentos
                        SET chave_acesso = COALESCE(NULLIF(?, ''), chave_acesso),
                            protocolo = COALESCE(NULLIF(?, ''), protocolo),
                            autorizado_em = COALESCE(autorizado_em, ?),
                            atualizado_em = ?
                        WHERE transacao_id = ?
                        """,
                        (cons.chave_acesso or "", cons.protocolo or "", agora_str, agora_str, tx_id),
                    )
                    self.db.conn.commit()
                atual = self.obter_documento(tx_id) or atual

        # Avaliar alerta de prazo antes do DELETE (sem bloquear envio)
        _avaliar_prazo_db(atual)

        # 6. Dispara DELETE na Focus NFe
        res = provider.cancelar_nfce(tx_id, justificativa)
        if res.sucesso or res.status == "cancelado":
            self._atualizar_status_documento(
                tx_id,
                "cancelado",
                res.mensagem_sefaz or "NFC-e cancelada na SEFAZ.",
                usuario_id=usuario_id,
                acao_auditoria="Cancelamento NFC-e SEFAZ",
                agora_str=agora_str,
            )
            return {"ok": True, "detalhe": res.mensagem_sefaz or "NFC-e cancelada na SEFAZ.", "permanente": True}

        if res.status == "erro_comunicacao":
            return _falha_transitoria(
                res.mensagem_sefaz or "Falha temporária de comunicação com a SEFAZ.",
                atual,
            )

        # Recusa definitiva da SEFAZ (ex.: cStat 501 ou 4xx de validação) -> erro_permanente
        msg_rec = res.mensagem_sefaz or "Cancelamento recusado pela SEFAZ."
        self._atualizar_status_documento(
            tx_id,
            "cancelamento_recusado",
            msg_rec,
            usuario_id=usuario_id,
            acao_auditoria="Alerta Fiscal Cancelamento",
            agora_str=agora_str,
        )
        return {"ok": False, "detalhe": msg_rec, "permanente": True}

    def cancelar_nfce_venda(self, transacao_id: str, justificativa: str) -> tuple[bool, str]:
        """
        Agenda o cancelamento fiscal na Outbox sem bloquear com HTTP sob lock.
        Mantida por retrocompatibilidade para chamadas diretas.
        """
        modo, detalhe = self.agendar_cancelamento_nfce(str(transacao_id), justificativa)
        if self.outbox_service is not None and hasattr(self.outbox_service, "acordar_worker"):
            self.outbox_service.acordar_worker()
        if modo == "sem_nfce":
            return True, "Sem documento NFC-e vinculado."
        if modo == "ja_cancelado":
            return True, detalhe
        return True, detalhe
