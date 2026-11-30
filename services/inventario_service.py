# -*- coding: utf-8 -*-
"""
Serviço de inventário físico (contagem cega) — Frente A, Marco 4.

Contrato de serviço:
- Python puro, sem UI; só ``db`` injetado no construtor (nada de estado em ``self``).
- Toda consulta é restrita à loja informada (a ponte passa a loja da sessão, nunca a do payload).
- SQL sob ``db._lock``; gravação de arquivo SEMPRE fora do lock.
- Dinheiro sai como texto decimal; quantidades saem como número.
"""
from __future__ import annotations

import csv
import datetime
import io
import logging
import os
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from services.pdv_calculo import fmt_dec

logger = logging.getLogger("EstokeAoCubo.services.inventario")

CABECALHO_CSV = ["Codigo Barras", "Produto", "Qtd Sistema", "Qtd Contada", "Divergencia", "Impacto R$"]
_Q2 = Decimal("0.01")


def caminho_novo_na_pasta(pasta: str, base: str, extensao: str) -> str:
    """Caminho inédito dentro de ``pasta`` (nunca sobrescreve): ``base.ext``, ``base_2.ext``..."""
    if not pasta or not os.path.isdir(pasta):
        raise ValueError("Pasta de destino inválida. Escolha a pasta de novo.")
    seguro = "".join(c for c in base if c.isalnum() or c in "_-") or "arquivo"
    for n in range(1, 1000):
        nome = f"{seguro}{'' if n == 1 else f'_{n}'}.{extensao}"
        alvo = os.path.join(pasta, nome)
        if not os.path.exists(alvo):
            return alvo
    raise ValueError("Não foi possível escolher um nome livre na pasta de destino.")


def gravar_na_pasta(pasta: str, base: str, extensao: str, escrever: Any) -> str:
    """Chama ``escrever(caminho)`` e devolve só o NOME do arquivo; falha de disco vira ValueError."""
    alvo = caminho_novo_na_pasta(pasta, base, extensao)
    try:
        escrever(alvo)
    except OSError as exc:  # inclui PermissionError do disco (não confundir com recusa de permissão da ponte)
        logger.warning("Falha ao gravar %s: %s", alvo, exc)
        raise ValueError("Não foi possível gravar na pasta escolhida.") from None
    return os.path.basename(alvo)


def _celula_texto(valor: Any) -> str:
    """Neutraliza injeção de fórmula em planilhas (texto que começa com = + - @ vira texto literal)."""
    texto = str(valor or "")
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto


def _qtd(valor: Any) -> Any:
    n = float(valor or 0)
    return int(n) if n.is_integer() else round(n, 3)


def _dec(valor: Any) -> Decimal:
    try:
        return Decimal(str(valor if valor is not None else 0))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _brl(valor: Decimal) -> str:
    return str(valor.quantize(_Q2, rounding=ROUND_HALF_UP)).replace(".", ",")


class InventarioService:
    def __init__(self, db: Any) -> None:
        self.db = db

    # ------------------------------------------------------------------ sessões
    def listar_sessoes(self, loja_id: int) -> list[dict[str, Any]]:
        with self.db._lock:
            linhas = self.db.conn.execute(
                "SELECT id, data_inicio, data_fim, status, observacoes FROM inventarios WHERE loja_id = ? ORDER BY id DESC LIMIT 25",
                (int(loja_id),),
            ).fetchall()
        return [
            {"id": int(r[0]), "data_inicio": r[1] or "", "data_fim": r[2] or "", "status": r[3] or "aberto", "observacoes": r[4] or ""}
            for r in linhas
        ]

    def criar_sessao(self, usuario_id: int, loja_id: int, observacoes: Any = "") -> dict[str, Any]:
        obs = str(observacoes or "").strip()[:200] or "Nova contagem física"
        ok, res = self.db.criar_sessao_inventario(observacoes=obs, usuario_id=usuario_id, loja_id=int(loja_id))
        if not ok:
            raise ValueError(str(res))
        return {"sessao_id": int(res), "mensagem": f"Sessão #{int(res)} criada."}

    def sessao_da_loja(self, sessao_id: Any, loja_id: int) -> dict[str, Any]:
        try:
            sid = int(sessao_id)
        except (TypeError, ValueError):
            raise ValueError("Crie ou selecione uma sessão de inventário.") from None
        if isinstance(sessao_id, bool) or sid <= 0:
            raise ValueError("Crie ou selecione uma sessão de inventário.")
        with self.db._lock:
            r = self.db.conn.execute(
                "SELECT id, status, data_inicio, data_fim, observacoes FROM inventarios WHERE id = ? AND loja_id = ?",
                (sid, int(loja_id)),
            ).fetchone()
        if not r:
            raise ValueError("Sessão de inventário não encontrada.")
        return {"id": int(r[0]), "status": r[1] or "aberto", "data_inicio": r[2] or "", "data_fim": r[3] or "", "observacoes": r[4] or ""}

    # ------------------------------------------------------------------ contagem
    def registrar(self, sessao_id: Any, entrada: Any, somar: bool, loja_id: int) -> dict[str, Any]:
        """Registra um bipe (``codigo`` ou ``N*codigo``) em sessão aberta; produto restrito à loja."""
        from services.venda_service import parse_scan_input

        sessao = self.sessao_da_loja(sessao_id, loja_id)
        if sessao["status"] != "aberto":
            raise ValueError(f"Sessão #{sessao['id']} já está encerrada ({sessao['status']}). Inicie uma nova sessão para continuar contando.")
        texto = str(entrada or "").strip()
        if not texto:
            raise ValueError("Informe o código de barras ou nome do produto.")
        qtd, termo, _ = parse_scan_input(texto)
        agora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.db._lock:
            cur = self.db.conn.cursor()
            colunas = "id, nome, COALESCE(codigo_barras, ''), COALESCE(quantidade, 0), COALESCE(preco_compra, 0)"
            escopo = "(loja_id = ? OR loja_id IS NULL)"
            prod = cur.execute(f"SELECT {colunas} FROM produtos WHERE codigo_barras = ? AND {escopo} LIMIT 1", (termo, int(loja_id))).fetchone()
            if not prod:
                prod = cur.execute(f"SELECT {colunas} FROM produtos WHERE LOWER(nome) = LOWER(?) AND {escopo} LIMIT 1", (termo, int(loja_id))).fetchone()
            if not prod:
                raise ValueError(f"Produto não encontrado para '{termo}'.")
            pid, nome, ean, qtd_sis, custo = int(prod[0]), str(prod[1]), str(prod[2]), float(prod[3] or 0), float(prod[4] or 0)
            ex = cur.execute(
                "SELECT id, qtd_sistema, qtd_contada FROM inventario_itens WHERE inventario_id = ? AND produto_id = ?", (sessao["id"], pid)
            ).fetchone()
            try:
                if ex:
                    contada = round((float(ex[2]) + float(qtd)) if somar else float(qtd), 3)
                    cur.execute(
                        "UPDATE inventario_itens SET qtd_contada = ?, divergencia = ?, contado_em = ? WHERE id = ?",
                        (contada, round(contada - float(ex[1]), 3), agora, int(ex[0])),
                    )
                else:
                    contada = round(float(qtd), 3)
                    cur.execute(
                        "INSERT INTO inventario_itens (inventario_id, produto_id, codigo_barras, nome_produto, qtd_sistema, qtd_contada,"
                        " divergencia, custo_unitario, contado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (sessao["id"], pid, ean, nome, qtd_sis, contada, round(contada - qtd_sis, 3), custo, agora),
                    )
                self.db.conn.commit()
            except Exception:
                self.db.conn.rollback()
                raise
        return {"produto_id": pid, "nome_produto": nome, "codigo_barras": ean, "qtd_contada": _qtd(contada)}

    # ------------------------------------------------------------------ consulta
    def itens(self, sessao_id: Any, loja_id: int, revelado: bool) -> dict[str, Any]:
        """Itens da sessão. Em contagem cega (sessão aberta e não revelada) o saldo do sistema não sai do Python."""
        sessao = self.sessao_da_loja(sessao_id, loja_id)
        cego = sessao["status"] == "aberto" and not revelado
        with self.db._lock:
            linhas = self.db.conn.execute(
                "SELECT produto_id, codigo_barras, nome_produto, qtd_sistema, qtd_contada, divergencia, custo_unitario, contado_em"
                " FROM inventario_itens WHERE inventario_id = ? ORDER BY contado_em DESC, id DESC",
                (sessao["id"],),
            ).fetchall()
        itens: list[dict[str, Any]] = []
        impacto_total = Decimal("0")
        divergentes = 0
        for r in linhas:
            item: dict[str, Any] = {
                "produto_id": int(r[0]), "codigo_barras": r[1] or "", "nome_produto": r[2] or "",
                "qtd_contada": _qtd(r[4]), "contado_em": r[7] or "",
                "qtd_sistema": None, "divergencia": None, "impacto": None,
            }
            if not cego:
                div = _dec(r[5])
                impacto = (div * _dec(r[6])).quantize(_Q2, rounding=ROUND_HALF_UP)
                impacto_total += impacto
                divergentes += 1 if div != 0 else 0
                item.update(qtd_sistema=_qtd(r[3]), divergencia=_qtd(div), impacto=fmt_dec(impacto))
            itens.append(item)
        resumo = {"itens_contados": len(itens), "itens_divergentes": None if cego else divergentes, "impacto_total": None if cego else fmt_dec(impacto_total)}
        return {"sessao": sessao, "cego": cego, "itens": itens, "resumo": resumo}

    def registrar_revelacao(self, sessao_id: Any, loja_id: int, usuario_id: int) -> None:
        sessao = self.sessao_da_loja(sessao_id, loja_id)
        if sessao["status"] != "aberto":
            return
        self.db.registrar_alteracao(
            "Revelar Divergências Inventário", f"Sessão #{sessao['id']}: divergências reveladas ao operador.",
            usuario_id=usuario_id, entidade="inventario", entidade_id=str(sessao["id"]),
        )

    # ------------------------------------------------------------------ ajuste
    def aplicar(self, sessao_id: Any, loja_id: int, motivo: Any, supervisor_id: Any, usuario_id: int) -> dict[str, Any]:
        sessao = self.sessao_da_loja(sessao_id, loja_id)
        if sessao["status"] != "aberto":
            raise ValueError(f"Sessão #{sessao['id']} já foi finalizada ({sessao['status']}).")
        ok, res = self.db.aplicar_ajuste_inventario(sessao["id"], str(motivo or "").strip(), supervisor_id, usuario_id=usuario_id)
        if not ok:
            raise ValueError(str(res))
        n = int(res.get("itens_ajustados", 0))
        return {"itens_ajustados": n, "mensagem": f"Ajuste concluído com sucesso! {n} item(ns) atualizado(s) no estoque."}

    # ------------------------------------------------------------------ CSV
    def exportar_csv(self, sessao_id: Any, loja_id: int, revelado: bool, pasta: str) -> dict[str, Any]:
        dados = self.itens(sessao_id, loja_id, revelado)
        if dados["cego"]:
            raise ValueError("Clique em 'Revelar Divergências' antes de exportar o relatório completo.")
        if not dados["itens"]:
            raise ValueError("Nenhum item contado para exportar.")
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
        w.writerow(CABECALHO_CSV)
        for it in dados["itens"]:
            w.writerow([
                _celula_texto(it["codigo_barras"]), _celula_texto(it["nome_produto"]), it["qtd_sistema"], it["qtd_contada"],
                it["divergencia"], _brl(_dec(it["impacto"])),
            ])
        conteudo = buf.getvalue()
        base = f"inventario_{dados['sessao']['id']}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"

        def _escrever(caminho: str) -> None:
            with open(caminho, "w", encoding="utf-8-sig", newline="") as f:
                f.write(conteudo)

        nome = gravar_na_pasta(pasta, base, "csv", _escrever)
        return {"arquivo": nome, "mensagem": f"Relatório salvo na pasta escolhida: {nome}"}
