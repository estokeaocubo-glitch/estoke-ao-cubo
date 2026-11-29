# -*- coding: utf-8 -*-
"""
PIX do PDV: cobrança dinâmica no Mercado Pago com fallback para QR estático
(chave PIX da configuração) e geração de QR Code em SVG sanitizado.

Extraído de ``bridge/pdv_bridge.py`` (bloco r2, Commit 1) sem mudança de comportamento.
"""
from __future__ import annotations

import decimal
import io
import re
import xml.etree.ElementTree as ET
from typing import Any, Callable

_RE_VIEWBOX = re.compile(r"^[\d.\s]+$")
_RE_PATH_D = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9.,\s-]+$")


def gerar_qr_svg_sanitizado(payload_pix: str) -> str:
    """Gera QR Code em SVG puro em Python contendo apenas viewBox e <path> validados."""
    import qrcode
    import qrcode.image.svg

    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(payload_pix)
    qr.make(fit=True)
    img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)

    root = ET.fromstring(buf.getvalue().decode("utf-8"))
    viewbox = str(root.attrib.get("viewBox") or "0 0 100 100").strip()
    if not _RE_VIEWBOX.match(viewbox):
        viewbox = "0 0 100 100"

    paths: list[str] = []
    for elem in root.iter():
        if elem.tag.split("}")[-1] == "path":
            d_attr = str(elem.attrib.get("d") or "").strip()
            if d_attr and _RE_PATH_D.match(d_attr):
                paths.append(f'<path d="{d_attr}" fill="currentColor"/>')
    if not paths:
        raise ValueError("Não foi possível gerar o QR Code SVG.")
    return f'<svg viewBox="{viewbox}" role="img" aria-label="QR Code PIX">{"".join(paths)}</svg>'


class PdvPixService:
    def __init__(self, db: Any, *, mp_service_getter: Callable[[], Any]) -> None:
        self.db = db
        self._mp_service = mp_service_getter

    def gerar_pix(self, transacao_id: str, val_d: decimal.Decimal, cliente_nome: str) -> dict[str, Any]:
        """Retorna os campos do PIX (sem ``checkout_id``, que a ponte acrescenta)."""
        from printer import gerar_payload_pix

        cfg = self.db.get_config_nota() or {}
        mp_srv = self._mp_service()

        if mp_srv.esta_configurado():
            res = mp_srv.criar_cobranca_pix(
                valor=float(val_d),
                descricao=f"Venda PDV #{transacao_id}",
                cliente_nome=str(cliente_nome or "Consumidor Final"),
                id_venda=transacao_id,
            )
            if res.get("sucesso") and res.get("qr_code"):
                copia = str(res["qr_code"])
                return {
                    "modo": "dinamico",
                    "copia_e_cola": copia,
                    "qr_svg": gerar_qr_svg_sanitizado(copia),
                    "payment_id": str(res.get("payment_id") or ""),
                    "valor": str(val_d),
                    "aviso": "",
                }

        chave = str(cfg.get("chave_pix") or cfg.get("pix_key") or "").strip()
        if not chave:
            raise ValueError("Mercado Pago offline e nenhuma chave PIX estática configurada.")
        recebedor = str(cfg.get("pix_recebedor") or cfg.get("empresa_nome") or "ESTOKE AO CUBO").strip() or "ESTOKE AO CUBO"
        cidade = str(cfg.get("pix_cidade") or "BRASIL").strip() or "BRASIL"
        copia_est = gerar_payload_pix(
            chave=chave,
            valor=float(val_d),
            nome_recebedor=recebedor,
            cidade_recebedor=cidade,
            txid=transacao_id[:25],
        )
        return {
            "modo": "estatico_fallback",
            "copia_e_cola": copia_est,
            "qr_svg": gerar_qr_svg_sanitizado(copia_est),
            "payment_id": "",
            "valor": str(val_d),
            "aviso": "Mercado Pago offline — QR PIX estático com valor gerado.",
        }
