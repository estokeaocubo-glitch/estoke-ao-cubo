# -*- coding: utf-8 -*-
"""
Seleção de arquivo e pasta locais pela ponte (D4 do Marco 4).

O JS nunca recebe nem envia caminho: ``selecionar_arquivo`` / ``selecionar_pasta`` abrem o
diálogo nativo do PyWebView e devolvem um **identificador opaco** com TTL, preso ao usuário da
sessão. Quem importa (services chamados pela ponte) troca o identificador pelo caminho com
``resolver``; qualquer valor que não seja um identificador emitido aqui (ex.: um caminho cru
vindo do JS) é recusado.
"""
from __future__ import annotations

import os
import re
import secrets
import threading
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:  # pragma: no cover
    from bridge import EstokeBridge

TTL_SEGUNDOS = 600.0  # 10 minutos: tempo de validar e confirmar uma importação
MAX_IDENTIFICADORES = 64
_FORMATO_ID = re.compile(r"^arq_[A-Za-z0-9_-]{22,}$")

# Tipos aceitos no diálogo (rótulo -> filtro no formato do PyWebView)
TIPOS_ARQUIVO = {
    "csv": "Planilha CSV (*.csv)",
    "pdf": "Documento PDF (*.pdf)",
    "xml": "XML da NF-e (*.xml)",
    "imagem": "Imagens (*.png;*.jpg;*.jpeg;*.webp)",
}


class ArquivosBridge:
    def __init__(self, root: "EstokeBridge") -> None:
        self._root = root
        self._lock = threading.Lock()
        self._registro: dict[str, dict[str, Any]] = {}

    # --- emissão ---
    def _emitir(self, caminho: str, tipo: str) -> dict:
        user = self._root._session.require_user()
        agora = float(self._root._session._clock())
        ident = "arq_" + secrets.token_urlsafe(24)
        with self._lock:
            self._limpar_expirados(agora)
            if len(self._registro) >= MAX_IDENTIFICADORES:
                mais_antigo = min(self._registro, key=lambda k: self._registro[k]["expira_em"])
                self._registro.pop(mais_antigo, None)
            self._registro[ident] = {
                "caminho": caminho,
                "tipo": tipo,
                "usuario_id": int(user.get("id") or 0),
                "expira_em": agora + TTL_SEGUNDOS,
            }
        # Só o nome do arquivo/pasta vai para a tela; o caminho fica no Python
        return {"id": ident, "nome": os.path.basename(caminho.rstrip("\\/")) or caminho[-40:], "tipo": tipo}

    def _limpar_expirados(self, agora: float) -> None:
        for k in [k for k, v in self._registro.items() if agora > v["expira_em"]]:
            self._registro.pop(k, None)

    def _janela(self) -> Any:
        janela = getattr(self._root, "_window", None)
        if janela is None:
            raise ValueError("Janela do aplicativo indisponível para abrir o seletor.")
        return janela

    def selecionar_arquivo(self, tipos: Any = None) -> Optional[dict]:
        self._root._session.require_user()
        chaves = [tipos] if isinstance(tipos, str) else list(tipos or [])
        invalidos = [t for t in chaves if t not in TIPOS_ARQUIVO]
        if invalidos or not chaves:
            raise ValueError(f"Tipos de arquivo aceitos: {', '.join(sorted(TIPOS_ARQUIVO))}.")
        import webview  # noqa: WPS433 (só existe em runtime de UI)

        escolha = self._janela().create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=False, file_types=tuple(TIPOS_ARQUIVO[t] for t in chaves)
        )
        if not escolha:
            return None  # operador cancelou
        caminho = str(escolha[0] if isinstance(escolha, (list, tuple)) else escolha)
        return self._emitir(caminho, "arquivo")

    def selecionar_pasta(self) -> Optional[dict]:
        self._root._session.require_user()
        import webview  # noqa: WPS433

        escolha = self._janela().create_file_dialog(webview.FileDialog.FOLDER)
        if not escolha:
            return None
        caminho = str(escolha[0] if isinstance(escolha, (list, tuple)) else escolha)
        return self._emitir(caminho, "pasta")

    # --- uso pelo Python (nunca exposto ao JS) ---
    def resolver(self, identificador: Any, tipo: str) -> str:
        """Troca o identificador pelo caminho; recusa caminho cru, id alheio, expirado ou de outro tipo."""
        ident = identificador if isinstance(identificador, str) else ""
        if not _FORMATO_ID.match(ident):
            raise PermissionError("Seleção de arquivo inválida. Escolha o arquivo pelo seletor do aplicativo.")
        user = self._root._session.require_user()
        agora = float(self._root._session._clock())
        with self._lock:
            self._limpar_expirados(agora)
            reg = self._registro.get(ident)
            if reg is None or reg["usuario_id"] != int(user.get("id") or 0) or reg["tipo"] != tipo:
                raise PermissionError("Seleção de arquivo expirada ou inválida. Escolha o arquivo de novo.")
            return str(reg["caminho"])

    def limpar(self) -> None:
        """Descarta todos os identificadores (logout ou troca de usuário)."""
        with self._lock:
            self._registro.clear()
