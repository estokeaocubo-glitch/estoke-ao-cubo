# -*- coding: utf-8 -*-
"""
Serviço do Chat IA (Frente C, Marco 4): conversa com o ``ai_module`` (comandos locais e Gemini).

Contrato:
- sem estado em ``self`` (a ponte cria uma instância por pergunta, dentro do JobRunner);
- a imagem chega como caminho já resolvido pela ponte (identificador do seletor), nunca do JS;
- a pergunta pode conter a chave da API ("Chave para ia: ..."): este módulo nunca a registra em log.
"""
from __future__ import annotations

import os
from typing import Any

MAX_PERGUNTA = 2000
EXTENSOES_IMAGEM = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")
MARCA_ACAO = "✅"  # o legado atualizava o dashboard quando a resposta trazia este sinal


class ChatIaService:
    def __init__(self, db: Any, ia_fabrica: Any = None):
        self.db = db
        self._ia_fabrica = ia_fabrica

    def validar(self, pergunta: Any, imagem: str | None) -> str:
        """Normaliza a pergunta e confere a imagem; devolve a pergunta limpa."""
        if pergunta is not None and not isinstance(pergunta, str):
            raise ValueError("Pergunta inválida.")
        texto = (pergunta or "").strip()
        if not texto:
            raise ValueError("Digite uma pergunta ou comando.")
        if len(texto) > MAX_PERGUNTA:
            raise ValueError(f"A pergunta deve ter no máximo {MAX_PERGUNTA} caracteres.")
        if imagem is not None and os.path.splitext(imagem)[1].lower() not in EXTENSOES_IMAGEM:
            raise ValueError("Anexe uma imagem PNG, JPG, BMP, GIF ou WEBP.")
        return texto

    def _ia(self) -> Any:
        if self._ia_fabrica is not None:
            return self._ia_fabrica(self.db)
        import ai_module

        return ai_module.ExpensePredictor(self.db)

    def responder(self, pergunta: str, imagem: str | None = None) -> dict[str, Any]:
        resposta = str(self._ia().process_query(pergunta, imagem_path=imagem))
        return {"resposta": resposta, "atualizou": MARCA_ACAO in resposta}
