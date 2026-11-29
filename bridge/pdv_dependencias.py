# -*- coding: utf-8 -*-
"""
Resolução das dependências do PDV (bloco r2, Commit 1).

Mixin de ``PdvBridge``: resolve preguiçosamente (ou pelos ganchos ``_*_custom`` injetados nos
testes) os serviços externos e monta os serviços de domínio do PDV, que recebem ``db`` e getters
por parâmetro e nunca conhecem a ponte. Sem SQL e sem regra de negócio aqui.
"""
from __future__ import annotations

from services.checkout_diario_service import CheckoutDiarioService
from services.pdv_catalogo_service import PdvCatalogoService
from services.pdv_pix_service import PdvPixService
from services.pdv_rascunho_service import PdvRascunhoService
from services.pdv_tef_service import PdvTefService
from services.venda_service import PdvVendaService


class PdvDependenciasMixin:
    """Requer ``self._root`` (``EstokeBridge``) e ``self._lock`` definidos pela ponte."""

    # ------------------------------------------------------------------
    # Resolução preguiçosa (ou injetada nos testes) dos serviços auxiliares
    # ------------------------------------------------------------------
    def _mp_service(self):
        if getattr(self._root, "_mp_service_custom", None) is not None:
            return self._root._mp_service_custom
        from services.mercadopago_service import get_mercadopago_service

        return get_mercadopago_service()

    def _outbox_service(self):
        if getattr(self._root, "_outbox_service_custom", None) is not None:
            ob = self._root._outbox_service_custom
            if getattr(ob, "_mp_service_getter", None) is None:
                ob._mp_service_getter = self._mp_service
            return ob
        from services.outbox_service import OutboxService

        return OutboxService(self._root._db, mp_service_getter=self._mp_service)

    def _fiscal_service(self):
        if getattr(self._root, "_fiscal_service_custom", None) is not None:
            return self._root._fiscal_service_custom
        from services.fiscal_service import FiscalService

        return FiscalService(self._root._db, outbox_service=self._outbox_service())

    def _hardware_service(self):
        if getattr(self._root, "_hardware_service_custom", None) is not None:
            return self._root._hardware_service_custom
        from services.hardware_service import HardwareService

        return HardwareService()

    def _impressao_service(self, user: dict):
        from services.impressao_service import ImpressaoService

        if getattr(self._root, "_printer_factory_custom", None) is not None:
            pf = self._root._printer_factory_custom
        else:
            from printer import get_printer

            pf = get_printer
        return ImpressaoService(self._root._db, printer_factory=pf, operador=user)

    def _printer(self):
        if getattr(self._root, "_printer_factory_custom", None) is not None:
            return self._root._printer_factory_custom()
        from printer import get_printer

        return get_printer()

    def _fiscal_disponivel(self, cfg_nota: dict) -> bool:
        """Há emissor NFC-e: token configurado ou serviço fiscal injetado."""
        return bool(cfg_nota.get("token_api") or getattr(self._root, "_fiscal_service_custom", None) is not None)

    # ------------------------------------------------------------------
    # Serviços de domínio do PDV (instanciados por chamada; recebem db e getters)
    # ------------------------------------------------------------------
    def _catalogo(self) -> PdvCatalogoService:
        return PdvCatalogoService(self._root._db)

    def _diario(self) -> CheckoutDiarioService:
        return CheckoutDiarioService(self._root._db)

    def _rascunhos(self) -> PdvRascunhoService:
        return PdvRascunhoService(self._root._db)

    def _pix(self) -> PdvPixService:
        return PdvPixService(self._root._db, mp_service_getter=self._mp_service)

    def _vendas(self) -> PdvVendaService:
        return PdvVendaService(
            self._root._db,
            fiscal_service_getter=self._fiscal_service,
            outbox_service_getter=self._outbox_service,
            printer_getter=self._printer,
            point_configurada_getter=self._point_configurada,
        )

    def _point_configurada(self) -> bool:
        """Mesmo critério do cartão puro: device_id em config_nota + Mercado Pago configurado."""
        try:
            self._tef().validar_configuracao_point()
            return True
        except ValueError:
            return False

    def _tef(self) -> PdvTefService:
        return PdvTefService(
            self._root._db,
            mp_service_getter=self._mp_service,
            outbox_service_getter=self._outbox_service,
            emit=lambda nome, dados: self._root._events.emit(nome, dados),
            lock=self._lock,
        )
