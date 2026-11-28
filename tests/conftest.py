# -*- coding: utf-8 -*-
"""
Fixtures globais da suíte de testes (Estoke ao Cubo v2.0).

Mantém uma única instância raiz `ctk.CTk()` por sessão pytest para evitar a
corrupção intermitente da inicialização Tcl/Tk no Windows (`TclError` em
`msgs/pt.msg` / `ttk/combobox.tcl`) quando múltiplos módulos de teste criam e
destroem raízes Tk em sequência no mesmo processo Python.
"""
from __future__ import annotations

import os
import sys

import pytest


def _configurar_caminhos_tcl_tk() -> None:
    tcl_base = os.path.join(sys.base_prefix, "tcl")
    tcl_dir = os.path.join(tcl_base, "tcl8.6")
    tk_dir = os.path.join(tcl_base, "tk8.6")
    if os.path.isdir(tcl_dir) and not os.environ.get("TCL_LIBRARY"):
        os.environ["TCL_LIBRARY"] = tcl_dir
    if os.path.isdir(tk_dir) and not os.environ.get("TK_LIBRARY"):
        os.environ["TK_LIBRARY"] = tk_dir


_configurar_caminhos_tcl_tk()


@pytest.fixture(scope="session")
def tk_session_root():
    """Raiz CustomTkinter única e oculta por sessão para testes headless."""
    import customtkinter as ctk

    class _SessionHeadlessApp(ctk.CTk):
        def __init__(self) -> None:
            super().__init__()
            self.withdraw()
            self.reset_state()

        def reset_state(
            self,
            *,
            user_name: str = "Operador Teste",
            business_type: str = "variados",
        ) -> None:
            self.db = None
            self.current_user = {"id": 1, "nome": user_name, "perfil": "admin", "loja_id": 1}
            self.business_type = business_type
            self._pdv_dialog = None
            self.carrinho = []
            self._ultimo_cupom = None
            self.notifier = None
            self.fiscal_service = None
            self.outbox_service = None
            self.dashboard_refreshed = False

        def check_trial_limits(self, *_args, **_kwargs):
            return False

        def refresh_dashboard(self):
            self.dashboard_refreshed = True

        def _exigir_supervisor(self, *_args, **_kwargs):
            return True

        def reimprimir_ultimo_cupom(self, **_kwargs):
            return True

    app = _SessionHeadlessApp()
    try:
        yield app
    finally:
        # Cancelar callbacks pendentes antes de destruir para encerramento limpo
        try:
            after_ids = app.tk.call("after", "info")
            if isinstance(after_ids, str):
                after_ids = after_ids.split()
            for aid in after_ids or ():
                try:
                    app.after_cancel(aid)
                except Exception:
                    pass
        except Exception:
            pass
        try:
            app.update_idletasks()
        except Exception:
            pass
        try:
            app.destroy()
        except Exception:
            pass
