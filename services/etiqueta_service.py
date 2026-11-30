# -*- coding: utf-8 -*-
"""
Serviço de etiquetas (PNG/PDF) — Frente A, Marco 4.

Contrato de serviço: sem UI, só ``db`` no construtor (nada de estado em ``self``), produtos restritos à loja
informada pela ponte, SQL sob ``db._lock`` e geração/gravação de arquivo fora do lock. A pasta de saída chega já
resolvida pela ponte (identificador opaco -> caminho); este módulo nunca recebe caminho do JS.
"""
from __future__ import annotations

import datetime
import json
import logging
import os
import shutil
import tempfile
from decimal import Decimal, InvalidOperation
from typing import Any

from services.inventario_service import caminho_novo_na_pasta, gravar_na_pasta
from services.pdv_calculo import fmt_dec

logger = logging.getLogger("EstokeAoCubo.services.etiqueta")

MSG_SEM_BIBLIOTECAS = "Bibliotecas de imagem não disponíveis.\nInstale: pip install pillow python-barcode qrcode"
MAX_COPIAS = 50
MAX_PRODUTOS = 200
MAX_ETIQUETAS = 500
LIMITE_LISTA = 2000


def _bool(valor: Any, padrao: bool) -> bool:
    return valor if isinstance(valor, bool) else padrao


class EtiquetaService:
    def __init__(self, db: Any) -> None:
        self.db = db

    @staticmethod
    def disponivel() -> bool:
        import label_generator

        return bool(label_generator.etiquetas_disponiveis())

    def produtos(self, loja_id: int, busca: Any = "") -> dict[str, Any]:
        termo = str(busca or "").strip()[:80]
        sql = "SELECT id, nome, preco, COALESCE(codigo_barras, '') FROM produtos WHERE (loja_id = ? OR loja_id IS NULL)"
        params: list[Any] = [int(loja_id)]
        if termo:
            like = "%" + termo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            sql += " AND (nome LIKE ? ESCAPE '\\' OR codigo_barras LIKE ? ESCAPE '\\')"
            params += [like, like]
        sql += " ORDER BY nome COLLATE NOCASE LIMIT ?"
        params.append(LIMITE_LISTA)
        with self.db._lock:
            linhas = self.db.conn.execute(sql, params).fetchall()
        return {
            "disponivel": self.disponivel(),
            "aviso": "" if self.disponivel() else MSG_SEM_BIBLIOTECAS,
            "produtos": [{"id": int(r[0]), "nome": r[1] or "", "preco": fmt_dec(r[2]), "codigo_barras": r[3] or ""} for r in linhas],
        }

    @staticmethod
    def _opcoes(dados: dict[str, Any]) -> dict[str, Any]:
        ids_brutos = dados.get("produto_ids")
        if not isinstance(ids_brutos, list):
            ids_brutos = []
        ids: list[int] = []
        for v in ids_brutos:
            if isinstance(v, bool) or not isinstance(v, (int, str)):
                continue
            try:
                n = int(v)
            except ValueError:
                continue
            if n > 0 and n not in ids:
                ids.append(n)
        if not ids:
            raise ValueError("Selecione ao menos um produto.")
        if len(ids) > MAX_PRODUTOS:
            raise ValueError(f"Selecione no máximo {MAX_PRODUTOS} produtos por geração.")
        try:
            copias = int(str(dados.get("copias", 1)).strip())
        except ValueError:
            copias = 1  # legado: cópias inválidas viram 1, sem aviso
        if copias < 1:
            copias = 1
        if copias > MAX_COPIAS:
            raise ValueError(f"Cópias por produto: use de 1 a {MAX_COPIAS}.")
        if len(ids) * copias > MAX_ETIQUETAS:
            raise ValueError(f"Limite de {MAX_ETIQUETAS} etiquetas por geração. Reduza produtos ou cópias.")
        formato = str(dados.get("formato") or "png").strip().lower()
        if formato not in ("png", "pdf"):
            raise ValueError("Formato inválido. Use PNG ou PDF.")
        return {
            "ids": ids, "copias": copias, "formato": formato,
            "mostrar_preco": _bool(dados.get("mostrar_preco"), True),
            "mostrar_codigo": _bool(dados.get("mostrar_codigo"), True),
            "mostrar_qrcode": _bool(dados.get("mostrar_qr"), False),
        }

    def gerar(self, dados: Any, loja_id: int, pasta: str) -> dict[str, Any]:
        """Gera as etiquetas dos produtos da loja na pasta escolhida; devolve só nomes de arquivo."""
        import label_generator

        if not isinstance(dados, dict):
            raise ValueError("Parâmetro 'dados' inválido.")
        if not self.disponivel():
            raise ValueError(MSG_SEM_BIBLIOTECAS)
        op = self._opcoes(dados)
        marcas = ",".join("?" * len(op["ids"]))
        with self.db._lock:
            linhas = self.db.conn.execute(
                f"SELECT id, nome, preco, COALESCE(codigo_barras, ''), COALESCE(categoria, '') FROM produtos"
                f" WHERE id IN ({marcas}) AND (loja_id = ? OR loja_id IS NULL)",
                (*op["ids"], int(loja_id)),
            ).fetchall()
            try:
                empresa = str((self.db.get_config_nota() or {}).get("empresa_nome") or "")
            except Exception:  # config ausente não impede a etiqueta
                empresa = ""
        por_id = {int(r[0]): r for r in linhas}
        cfg = {"mostrar_preco": op["mostrar_preco"], "mostrar_codigo": op["mostrar_codigo"], "mostrar_qrcode": op["mostrar_qrcode"], "empresa_nome": empresa}
        if not os.path.isdir(pasta):
            raise ValueError("Pasta de destino inválida. Escolha a pasta de novo.")

        tmp = tempfile.mkdtemp(prefix="estoke_etq_")
        gerados: list[tuple[int, str, str]] = []  # (produto_id, nome seguro, png temporário)
        try:
            for pid in op["ids"]:
                r = por_id.get(pid)
                if r is None:
                    continue  # produto de outra loja ou inexistente: ignorado como no legado
                try:
                    preco = float(Decimal(str(r[2] if r[2] is not None else 0)))
                except (InvalidOperation, ValueError):
                    preco = 0.0
                prod = {"nome": r[1] or "Produto", "preco": preco, "codigo_barras": r[3], "categoria": r[4]}
                png = label_generator.gerar_etiqueta(prod, cfg, os.path.join(tmp, str(pid)))
                if png and os.path.exists(png):
                    seguro = "".join(c for c in prod["nome"] if c.isalnum())[:20] or "produto"
                    gerados.append((pid, seguro, png))
            total = len(gerados) * op["copias"]
            if not gerados:
                raise ValueError("Nenhuma etiqueta gerada.")
            carimbo = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            nomes: list[str] = []
            try:
                if op["formato"] == "pdf":
                    from PIL import Image

                    paginas = []
                    for _, _, png in gerados:
                        for _ in range(op["copias"]):
                            with Image.open(png) as im:
                                paginas.append(im.convert("RGB"))
                    alvo = caminho_novo_na_pasta(pasta, f"etiquetas_{carimbo}", "pdf")
                    paginas[0].save(alvo, "PDF", save_all=True, append_images=paginas[1:])
                    nomes.append(os.path.basename(alvo))
                else:
                    for pid, seguro, png in gerados:
                        for _ in range(op["copias"]):
                            alvo = caminho_novo_na_pasta(pasta, f"etiqueta_{pid}_{seguro}_{carimbo}", "png")
                            shutil.copyfile(png, alvo)
                            nomes.append(os.path.basename(alvo))
            except OSError as exc:  # inclui PermissionError do disco
                logger.warning("Falha ao gravar etiquetas: %s", exc)
                raise ValueError("Não foi possível gravar na pasta escolhida.") from None
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return {"gerados": total, "arquivos": nomes[:20], "total_arquivos": len(nomes), "mensagem": f"{total} etiqueta(s) gerada(s) na pasta escolhida."}

    # ------------------------------------------------------------- QR do produto
    def _qr(self, produto_id: Any, loja_id: int) -> tuple[Any, dict[str, Any]]:
        """Monta o QR (payload JSON do legado) de um produto da loja; devolve (objeto qrcode, dados)."""
        try:
            import qrcode
        except ImportError:
            raise ValueError("A biblioteca 'qrcode' não está instalada.") from None
        if produto_id is None or isinstance(produto_id, bool):
            raise ValueError("Selecione um produto.")
        try:
            pid = int(produto_id)
        except (TypeError, ValueError):
            raise ValueError("Selecione um produto.") from None
        with self.db._lock:
            r = self.db.conn.execute(
                "SELECT nome, preco, COALESCE(codigo_barras, '') FROM produtos WHERE id = ? AND (loja_id = ? OR loja_id IS NULL)",
                (pid, int(loja_id)),
            ).fetchone()
        if r is None:
            raise ValueError("Produto não encontrado.")
        try:
            preco = Decimal(str(r[1] if r[1] is not None else 0))
        except InvalidOperation:
            preco = Decimal(0)
        nome = r[0] or "Produto"
        payload = {"nome": nome, "preco": float(preco), "codigo_barras": r[2] or ""}  # formato lido por leitores externos (legado)
        qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=8, border=2)
        qr.add_data(json.dumps(payload, ensure_ascii=False))
        qr.make(fit=True)
        return qr, {"nome": nome, "preco": fmt_dec(preco), "codigo_barras": r[2] or ""}

    @staticmethod
    def _svg(qr: Any) -> str:
        """SVG só com atributos de apresentação (sem style), compatível com CSP estrita."""
        matriz = qr.get_matrix()  # já inclui a borda branca
        n = len(matriz)
        tracos: list[str] = []
        for y, linha in enumerate(matriz):
            x = 0
            while x < n:
                if linha[x]:
                    ini = x
                    while x < n and linha[x]:
                        x += 1
                    tracos.append(f"M{ini} {y}h{x - ini}v1h-{x - ini}z")
                else:
                    x += 1
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="250" height="250" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="#ffffff"/><path fill="#000000" d="{"".join(tracos)}"/></svg>'
        )

    def qr_produto(self, produto_id: Any, loja_id: int) -> dict[str, Any]:
        qr, dados = self._qr(produto_id, loja_id)
        return {**dados, "svg": self._svg(qr)}

    def qr_salvar_png(self, produto_id: Any, loja_id: int, pasta: str) -> dict[str, Any]:
        """Grava o PNG do QR na pasta escolhida (nome inédito) e devolve só o nome do arquivo."""
        qr, dados = self._qr(produto_id, loja_id)
        img = qr.make_image(fill_color="black", back_color="white")
        nome = gravar_na_pasta(pasta, f"qrcode_{dados['nome']}", "png", lambda alvo: img.save(alvo))
        return {"arquivo": nome, "mensagem": f"QR Code salvo na pasta escolhida: {nome}"}
