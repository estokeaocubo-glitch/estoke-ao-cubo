# -*- coding: utf-8 -*-
"""
Serviço de produtos (Frente A, Marco 4): listagem, cadastro, edição, remoção, reposição de estoque,
calculadora de margem/preço e tarefas do estabelecimento (aba Tarefas da LISTA).

Contrato: Python puro, ``db`` injetado, SQL sob ``db._lock``, sem estado em ``self`` entre chamadas.
Dinheiro entra/sai em ``Decimal`` (2 casas); o banco continua gravando REAL.
"""
from __future__ import annotations

import datetime
import logging
import os
import shutil
from decimal import Decimal, InvalidOperation
from typing import Any

from services.pdv_calculo import fmt_dec, parse_decimal

logger = logging.getLogger("EstokeAoCubo.services.produto")

LIMITE_TRIAL_PRODUTOS = 10
MSG_TRIAL = "Limite do modo trial atingido (10 produtos). Ative a licença para cadastrar mais."
MSG_NUMERICOS = "Verifique os campos numéricos."
UNIDADES_MEDIDA = ("un", "kg", "g", "L", "mL")  # padrão (padaria/açougue), como no legado
# Unidades por nicho (espelha ``open_add_product_dialog`` do legado).
UNIDADES_POR_NICHO: dict[str, tuple[str, ...]] = {
    "casa_construcao": ("un", "m", "kg", "g", "L", "mL", "barra", "rolo", "pacote", "saco"),
    "pet_shop_agro": ("un", "kg", "g", "saco (15kg)", "saco (20kg)", "frasco", "dose", "pacote"),
    "farmacia_suplementos": ("un", "cx", "frasco", "blister", "pote", "g", "kg", "dose"),
}
TIPOS_PRODUTO = ("produto", "insumo")
PRIORIDADES = ("Baixa", "Média", "Alta")
STATUS_TAREFA = ("Pendente", "Em Progresso", "Concluído")
EXTENSOES_IMAGEM = (".png", ".jpg", ".jpeg", ".webp")
LIMITE_IMAGENS_LOTE = 500
TAMANHO_MAX_IMAGEM = 10 * 1024 * 1024  # 10 MB por imagem no lote
LIMITE_MINIATURAS = 500
_CACHE_MINIATURAS: dict[tuple[str, float], str] = {}

# Campos extras do cadastro por nicho (espelha as seções condicionais do diálogo legado).
CAMPOS_NICHO: dict[str, tuple[str, ...]] = {
    "padaria_acougue": ("unidade", "tipo_produto"),
    "artesanato": ("tipo_produto", "sob_encomenda"),
    "casa_construcao": ("unidade",),
    "pet_shop_agro": ("unidade",),
    "farmacia_suplementos": ("unidade",),
    "loja_roupa": ("tamanhos_pmgg", "variacoes"),
    "moda_customizacao": ("tamanhos_pmgg", "variacoes"),
}

_COLUNAS_LISTA = (
    "id, nome, quantidade, preco, preco_compra, categoria, subcategoria, codigo_barras, estoque_minimo, "
    "imagem, lote_serie, tipo_produto, unidade_medida, horas_trabalho, valor_hora, margem_lucro, tamanho"
)


def _int(valor: Any, minimo: int = 0) -> int:
    """Inteiro >= minimo; float/booleano/lixo viram ValueError (mensagem genérica de numéricos)."""
    if isinstance(valor, (bool, float)):
        raise ValueError(MSG_NUMERICOS)
    try:
        n = int(str(valor).strip())
    except (TypeError, ValueError):
        raise ValueError(MSG_NUMERICOS) from None
    if n < minimo:
        raise ValueError(MSG_NUMERICOS)
    return n


def _dinheiro(valor: Any, campo: str) -> Decimal:
    """Texto decimal (aceita vírgula); vazio vira 0; recusa float e negativo."""
    try:
        return parse_decimal(valor, campo, permitir_zero=True)
    except ValueError:
        raise ValueError(MSG_NUMERICOS) from None


def _pct_para_fracao(valor: Any, padrao: str) -> float:
    bruto = padrao if valor in (None, "") else valor
    if isinstance(bruto, (bool, float)):
        raise ValueError(MSG_NUMERICOS)
    try:
        d = Decimal(str(bruto).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        raise ValueError(MSG_NUMERICOS) from None
    if not d.is_finite() or d < 0 or d >= 1000:
        raise ValueError(MSG_NUMERICOS)
    return float(d / Decimal(100))


def _texto(valor: Any) -> str:
    return str(valor if valor is not None else "").strip()


def _vazio_para_none(valor: Any) -> str | None:
    t = _texto(valor)
    return None if t in ("", "(nenhuma)", "(nenhum)") else t


class ProdutoService:
    """Regras de produtos e tarefas do estabelecimento."""

    def __init__(self, db: Any) -> None:
        self.db = db

    # ------------------------------------------------------------------ infra
    def _linhas(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        with self.db._lock:
            cur = self.db.conn.execute(sql, params)
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    @staticmethod
    def _formatar(linha: dict[str, Any]) -> dict[str, Any]:
        for campo in ("preco", "preco_compra", "valor_hora"):
            if campo in linha:
                linha[campo] = fmt_dec(linha[campo])
        return linha

    def _produto_da_loja(self, produto_id: Any, loja_id: int) -> dict[str, Any]:
        if produto_id is None or isinstance(produto_id, bool):
            raise ValueError("Selecione um produto.")
        try:
            pid = int(produto_id)
        except (TypeError, ValueError):
            raise ValueError("Selecione um produto.") from None
        linhas = self._linhas(
            "SELECT * FROM produtos WHERE id = ? AND (loja_id = ? OR loja_id IS NULL)", (pid, int(loja_id))
        )
        if not linhas:
            raise ValueError("Produto não encontrado.")
        return linhas[0]

    def _checar_trial(self, novos: int = 1) -> None:
        if self.db.is_trial_mode() and self.db.contar_produtos() + novos > LIMITE_TRIAL_PRODUTOS:
            raise ValueError(MSG_TRIAL)

    # --------------------------------------------------------------- consultas
    def opcoes_cadastro(self, nicho: str | None) -> dict[str, Any]:
        """Listas e campos condicionais para montar o formulário de cadastro."""
        from services.cadastro_service import CadastroService

        cad = CadastroService(self.db)
        return {
            "nicho": nicho or "variados",
            "categorias": cad.listar_categorias("produto"),
            "unidades": list(UNIDADES_POR_NICHO.get(nicho or "", UNIDADES_MEDIDA)),
            "tipos_produto": list(TIPOS_PRODUTO),
            "campos_extras": list(CAMPOS_NICHO.get(nicho or "variados", ())),
            "estoque_minimo_padrao": 5,
        }

    def subcategorias(self, categoria: str) -> dict[str, Any]:
        from services.cadastro_service import CadastroService

        return {"subcategorias": CadastroService(self.db).listar_subcategorias(_texto(categoria), "produto")}

    def sub_opcoes(self, categoria: str, subcategoria: str) -> dict[str, Any]:
        from services.cadastro_service import CadastroService

        cad = CadastroService(self.db)
        cat, sub = _texto(categoria), _texto(subcategoria)
        if not cat or not sub:
            return {"tamanhos": [], "sub_subcategorias": []}
        return {
            "tamanhos": cad.listar_tamanhos(cat, sub, "produto"),
            "sub_subcategorias": cad.listar_sub_subcategorias(cat, sub, "produto"),
        }

    def listar(self, loja_id: int, categoria: str = "", subcategoria: str = "", busca: str = "", limite: int = 500) -> dict[str, Any]:
        """Produtos da loja (ou compartilhados) com filtros; ``total`` ignora o limite."""
        where = "(loja_id = ? OR loja_id IS NULL)"
        params: list[Any] = [int(loja_id)]
        if _texto(categoria) and _texto(categoria) != "Todas":
            where += " AND categoria = ?"
            params.append(_texto(categoria))
        if _texto(subcategoria) and _texto(subcategoria) != "Todas":
            where += " AND subcategoria = ?"
            params.append(_texto(subcategoria))
        termo = _texto(busca).lower()
        if termo:
            where += " AND (LOWER(nome) LIKE ? OR LOWER(COALESCE(codigo_barras, '')) LIKE ? OR LOWER(COALESCE(categoria, '')) LIKE ?)"
            params.extend([f"%{termo}%"] * 3)
        total = self._linhas(f"SELECT COUNT(*) AS n FROM produtos WHERE {where}", tuple(params))[0]["n"]
        lim = max(1, min(int(limite or 500), 2000))
        itens = self._linhas(
            f"SELECT {_COLUNAS_LISTA} FROM produtos WHERE {where} ORDER BY nome COLLATE NOCASE LIMIT ?",
            tuple(params + [lim]),
        )
        return {"itens": [self._formatar(i) for i in itens], "total": int(total)}

    def obter(self, produto_id: Any, loja_id: int) -> dict[str, Any]:
        linha = self._produto_da_loja(produto_id, loja_id)
        saida = {k: linha.get(k) for k in _COLUNAS_LISTA.replace(" ", "").split(",")}
        return self._formatar(saida)

    # ----------------------------------------------------------------- escrita
    def copiar_imagem(self, caminho: str, nome_produto: str) -> str:
        """Copia a imagem escolhida para ``product_images`` e devolve só o nome do arquivo."""
        ext = os.path.splitext(caminho)[1].lower()
        if ext not in EXTENSOES_IMAGEM:
            raise ValueError("Imagem inválida. Use PNG, JPG ou WEBP.")
        from paths import get_app_data_path

        pasta = get_app_data_path("product_images")
        seguro = "".join(c for c in nome_produto if c.isalnum()).strip() or "produto"
        nome = f"prod_{seguro}_{datetime.datetime.now().strftime('%Y%m%d%H%M%S%f')}{ext}"
        shutil.copy2(caminho, os.path.join(pasta, nome))
        return nome

    def miniaturas(self, ids: Any, loja_id: int) -> dict[str, Any]:
        """Miniaturas (PNG até 80x80, como data URL) dos produtos da loja; o JS nunca vê caminho de arquivo.

        Só lê arquivos de ``product_images`` pelo nome-base gravado no produto; falha em uma imagem não derruba as outras.
        """
        if not isinstance(ids, (list, tuple)):
            raise ValueError("Parâmetro 'ids' inválido.")
        pks: list[int] = []
        for i in ids[:LIMITE_MINIATURAS]:
            if isinstance(i, bool):
                continue
            try:
                pks.append(int(i))
            except (TypeError, ValueError):
                continue
        if not pks:
            return {"miniaturas": {}}
        marcas = ",".join("?" * len(pks))
        linhas = self._linhas(
            f"SELECT id, imagem FROM produtos WHERE id IN ({marcas}) AND (loja_id = ? OR loja_id IS NULL)"
            " AND COALESCE(imagem, '') != ''", tuple(pks) + (int(loja_id),),
        )
        from paths import get_app_data_path

        pasta = get_app_data_path("product_images")
        saida: dict[str, str] = {}
        for ln in linhas:
            nome = os.path.basename(str(ln["imagem"]))  # nunca sai da pasta de imagens
            url = self._miniatura(os.path.join(pasta, nome))
            if url:
                saida[str(ln["id"])] = url
        return {"miniaturas": saida}

    @staticmethod
    def _miniatura(caminho: str) -> str:
        if os.path.splitext(caminho)[1].lower() not in EXTENSOES_IMAGEM:
            return ""
        try:
            chave = (caminho, os.path.getmtime(caminho))
            if chave in _CACHE_MINIATURAS:
                return _CACHE_MINIATURAS[chave]
            import base64
            import io

            from PIL import Image

            with Image.open(caminho) as img:
                img = img.convert("RGBA")
                img.thumbnail((80, 80))
                buf = io.BytesIO()
                img.save(buf, format="PNG", optimize=True)
            url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception as exc:  # arquivo ausente/corrompido: a tela mostra o ícone padrão
            logger.info("Miniatura indisponível para %s: %s", os.path.basename(caminho), exc)
            return ""
        if len(_CACHE_MINIATURAS) >= 500:
            _CACHE_MINIATURAS.clear()
        _CACHE_MINIATURAS[chave] = url
        return url

    def criar(self, dados: dict[str, Any], loja_id: int, caminho_imagem: str | None = None) -> dict[str, Any]:
        """Cadastra produto (e variações de sapato/calça). Validações com as mensagens do legado."""
        self._checar_trial()
        nome = _texto(dados.get("nome"))
        if not nome:
            raise ValueError("Nome é obrigatório")
        categoria = _texto(dados.get("categoria"))
        if not categoria:
            raise ValueError("Categoria é obrigatória.")
        qtd = _int(dados.get("quantidade"))
        preco = _dinheiro(dados.get("preco_venda"), "preco_venda")
        custo = _dinheiro(dados.get("preco_compra"), "preco_compra")
        minimo = _int(dados.get("estoque_minimo", 5) if dados.get("estoque_minimo") not in (None, "") else 5)
        horas = float(_dinheiro(dados.get("horas_trabalho"), "horas_trabalho"))
        v_hora = float(_dinheiro(dados.get("valor_hora"), "valor_hora"))
        margem = _pct_para_fracao(dados.get("margem_pct"), "20")
        risco = _pct_para_fracao(dados.get("risco_pct"), "10")
        tipo = _texto(dados.get("tipo_produto")) or "produto"
        if tipo not in TIPOS_PRODUTO:
            raise ValueError(MSG_NUMERICOS)
        unidade = _texto(dados.get("unidade_medida")) or None
        preco_peso = float(_dinheiro(dados.get("preco_por_peso"), "preco_por_peso"))
        tamanhos = {k: _int(dados.get(f"estoque_{k}") or 0) for k in ("p", "m", "g", "gg")}
        variacoes = []
        for v in dados.get("variacoes") or []:
            tam, qv = _texto(v.get("tamanho")), _int(v.get("quantidade") or 0)
            if tam and qv > 0:
                prefixo = "Nº" if _texto(v.get("tipo")) == "sapato" else "Tam"
                variacoes.append((f"{nome} - {prefixo} {tam}", qv))
        self._checar_trial(1 + len(variacoes))
        imagem = self.copiar_imagem(caminho_imagem, nome) if caminho_imagem else ""
        base = dict(
            categoria=categoria, preco=float(preco), custo=float(custo), imagem=imagem, horas=horas, v_hora=v_hora,
            margem=margem, risco=risco, barras=_texto(dados.get("codigo_barras")) or None,
            lote=_texto(dados.get("lote_serie")), minimo=minimo, loja=int(loja_id),
        )
        with self.db._lock:
            cur = self.db.conn.cursor()
            try:
                cur.execute(
                    "INSERT INTO produtos (nome, quantidade, preco, categoria, quantidade_inicial, horas_trabalho, valor_hora,"
                    " margem_lucro, fator_risco, fator_raridade, preco_compra, imagem, codigo_barras, lote_serie, loja_id,"
                    " estoque_minimo, subcategoria, tamanho, sub_subcategoria, unidade_medida, preco_por_peso, tipo_produto,"
                    " sob_encomenda, estoque_p, estoque_m, estoque_g, estoque_gg)"
                    " VALUES (?,?,?,?,?,?,?,?,?,1.0,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (nome, qtd, base["preco"], categoria, qtd, horas, v_hora, margem, risco, base["custo"], imagem,
                     base["barras"], base["lote"], base["loja"], minimo, _vazio_para_none(dados.get("subcategoria")),
                     _vazio_para_none(dados.get("tamanho")), _vazio_para_none(dados.get("sub_subcategoria")), unidade,
                     preco_peso, tipo, 1 if dados.get("sob_encomenda") in (True, "Sim", 1, "1") else 0,
                     tamanhos["p"], tamanhos["m"], tamanhos["g"], tamanhos["gg"]),
                )
                produto_id = int(cur.lastrowid)
                for nome_var, qv in variacoes:
                    cur.execute(
                        "INSERT INTO produtos (nome, quantidade, preco, categoria, quantidade_inicial, horas_trabalho, valor_hora,"
                        " margem_lucro, fator_risco, fator_raridade, preco_compra, imagem, codigo_barras, lote_serie, loja_id,"
                        " estoque_minimo) VALUES (?,?,?,?,?,?,?,?,?,1.0,?,?,?,?,?,?)",
                        (nome_var, qv, base["preco"], categoria, qv, horas, v_hora, margem, risco, base["custo"], imagem,
                         base["barras"], base["lote"], base["loja"], minimo),
                    )
                self.db.conn.commit()
            except Exception:
                self.db.conn.rollback()
                raise
        self.db.registrar_alteracao("Adicionar Produto", f"Produto '{nome}' adicionado. Qtd: {qtd}, Preço: {preco}")
        return {"id": produto_id, "variacoes": len(variacoes), "mensagem": "Produto cadastrado com sucesso!"}

    def adicionar_estoque(self, produto_id: Any, quantidade: Any, loja_id: int) -> dict[str, Any]:
        linha = self._produto_da_loja(produto_id, loja_id)
        try:
            qtd = _int(quantidade, 1)
        except ValueError:
            raise ValueError("Informe uma quantidade válida.") from None
        if not self.db.reabastecer_produto(int(linha["id"]), qtd):
            raise ValueError("Produto não encontrado.")
        novo = int(linha.get("quantidade") or 0) + qtd
        return {"mensagem": f"+{qtd} unidades adicionadas a '{linha['nome']}'!\nNovo estoque: {novo}", "quantidade": novo}

    def atualizar(self, produto_id: Any, dados: dict[str, Any], loja_id: int, caminho_imagem: str | None = None) -> dict[str, Any]:
        antigo = self._produto_da_loja(produto_id, loja_id)
        try:
            nome = _texto(dados.get("nome"))
            if not nome:
                raise ValueError("Valores inválidos.")
            qtd = _int(dados.get("quantidade"))
            preco = _dinheiro(dados.get("preco_venda"), "preco_venda")
            custo = _dinheiro(dados.get("preco_compra"), "preco_compra")
            horas = float(_dinheiro(dados.get("horas_trabalho"), "horas_trabalho"))
            v_hora = float(_dinheiro(dados.get("valor_hora"), "valor_hora"))
            margem = _pct_para_fracao(dados.get("margem_pct"), str(float(antigo.get("margem_lucro") or 0.2) * 100))
        except ValueError:
            raise ValueError("Valores inválidos.") from None
        categoria = _texto(dados.get("categoria")) or _texto(antigo.get("categoria"))
        imagem = self.copiar_imagem(caminho_imagem, nome) if caminho_imagem else antigo.get("imagem")
        old_qtd, old_custo, old_preco = int(antigo.get("quantidade") or 0), float(antigo.get("preco_compra") or 0), float(antigo.get("preco") or 0)
        with self.db._lock:
            cur = self.db.conn.cursor()
            try:
                inicial = max(int(antigo.get("quantidade_inicial") or 0), qtd) if qtd > old_qtd else antigo.get("quantidade_inicial")
                cur.execute(
                    "UPDATE produtos SET nome=?, quantidade=?, quantidade_inicial=?, preco=?, categoria=?, preco_compra=?,"
                    " horas_trabalho=?, valor_hora=?, margem_lucro=?, imagem=?, codigo_barras=?, lote_serie=? WHERE id=?",
                    (nome, qtd, inicial, float(preco), categoria, float(custo), horas, v_hora, margem, imagem,
                     _texto(dados.get("codigo_barras")) or None, _texto(dados.get("lote_serie")), int(antigo["id"])),
                )
                self.db.conn.commit()
            except Exception:
                self.db.conn.rollback()
                raise
        mudancas = []
        if abs(float(custo) - old_custo) > 0.01:
            mudancas.append(f"Custo: R$ {old_custo:.2f} → R$ {float(custo):.2f}")
        if abs(float(preco) - old_preco) > 0.01:
            mudancas.append(f"Preço venda: R$ {old_preco:.2f} → R$ {float(preco):.2f}")
        if qtd != old_qtd:
            mudancas.append(f"Estoque: {old_qtd} → {qtd}")
        self.db.registrar_alteracao(
            "Editar Produto", f"Produto ID {antigo['id']} atualizado para '{nome}'", entidade="produtos",
            entidade_id=str(antigo["id"]), antes={"nome": antigo["nome"], "quantidade": old_qtd, "preco": old_preco},
            depois={"nome": nome, "quantidade": qtd, "preco": float(preco)},
        )
        if mudancas:
            self.db.registrar_alteracao("Editar Produto (Financeiro)", f"'{nome}': {'; '.join(mudancas)}")
        if qtd > old_qtd and custo > 0:
            add = qtd - old_qtd
            self.db.adicionar_gasto(
                datetime.date.today().isoformat(), float(add * custo), "Reposição de Estoque",
                f"Reposição: +{add}x {nome} (R$ {float(custo):.2f}/un)", loja_id=int(loja_id),
            )
        return {"mensagem": "Produto atualizado!"}

    def remover(self, produto_id: Any, loja_id: int) -> dict[str, Any]:
        linha = self._produto_da_loja(produto_id, loja_id)
        self.db.remover_produto(int(linha["id"]))
        return {"mensagem": "Item removido!"}

    # -------------------------------------------------------------- calculadora
    def calcular_margem(self, custo: Any, preco: Any, quantidade: Any = 0) -> dict[str, Any]:
        """Lucro ao vivo do cadastro/edição (mesmas frases do legado)."""
        from services.precificacao_service import PrecificacaoService

        c, p = parse_decimal(custo, "custo"), parse_decimal(preco, "preco")
        if c <= 0:
            if p > 0:
                return {"texto": f"Lucro unitário: R$ {p:.2f} (sem custo informado)", "sem_custo": True}
            return {"texto": "", "sem_custo": True}
        r = PrecificacaoService().calcular_margem(float(c), float(p))
        qtd = _int(quantidade or 0)
        lucro = Decimal(str(r["lucro"])).quantize(Decimal("0.01"))
        total = (lucro * qtd).quantize(Decimal("0.01"))
        margem = f"{r['margem_pct']:.1f}"
        markup = f"{r['markup_pct']:.1f}"
        return {
            "texto": f"Lucro unit: R$ {lucro} ({margem}%)  |  Markup: {markup}%  |  Total estoque: R$ {total}", "sem_custo": False,
            "lucro": str(lucro), "margem_pct": margem, "markup_pct": markup,
        }

    def sugerir_preco(self, custo_material: Any, horas: Any, valor_hora: Any, margem_pct: Any, risco_pct: Any = 0) -> dict[str, Any]:
        from services.precificacao_service import PrecificacaoService

        try:
            r = PrecificacaoService().sugerir_preco(
                float(parse_decimal(custo_material, "custo")), float(parse_decimal(horas, "horas")),
                float(parse_decimal(valor_hora, "valor_hora")), _pct_para_fracao(margem_pct, "20"),
                _pct_para_fracao(risco_pct, "0"), 1.0,
            )
        except ValueError:
            raise ValueError("Verifique se todos os campos numéricos estão preenchidos corretamente.") from None
        return {"preco_sugerido": fmt_dec(r.get("preco_sugerido")), "custo_base": fmt_dec(r.get("custo_base")), "detalhes": str(r.get("detalhes") or "")}

    # ------------------------------------------------------------------ tarefas
    def listar_tarefas(self, loja_id: int, status: str = "", busca: str = "") -> dict[str, Any]:
        where, params = "loja_id = ?", [int(loja_id)]
        if _texto(status) and _texto(status) != "Todos":
            where += " AND status = ?"
            params.append(_texto(status))
        termo = _texto(busca).lower()
        if termo:
            where += " AND (LOWER(tarefa) LIKE ? OR LOWER(area_local) LIKE ?)"
            params.extend([f"%{termo}%"] * 2)
        itens = self._linhas(
            f"SELECT id, area_local, tarefa, prioridade, status FROM estabelecimento WHERE {where} ORDER BY"
            " CASE prioridade WHEN 'Alta' THEN 1 WHEN 'Média' THEN 2 WHEN 'Baixa' THEN 3 ELSE 4 END, id", tuple(params),
        )
        return {"itens": itens, "total": len(itens)}

    def _tarefa_da_loja(self, tarefa_id: Any, loja_id: int) -> int:
        try:
            tid = int(tarefa_id)
        except (TypeError, ValueError):
            raise ValueError("Selecione uma tarefa.") from None
        if not self._linhas("SELECT id FROM estabelecimento WHERE id = ? AND loja_id = ?", (tid, int(loja_id))):
            raise ValueError("Tarefa não encontrada.")
        return tid

    def atualizar_tarefa(self, tarefa_id: Any, dados: dict[str, Any], loja_id: int) -> dict[str, Any]:
        from services.cadastro_service import CadastroService

        tid = self._tarefa_da_loja(tarefa_id, loja_id)
        prioridade, status = _texto(dados.get("prioridade")) or "Média", _texto(dados.get("status")) or "Pendente"
        if prioridade not in PRIORIDADES or status not in STATUS_TAREFA:
            raise ValueError("Prioridade ou status inválido.")
        CadastroService(self.db).atualizar_tarefa_estabelecimento(
            tid, dados.get("area_local"), dados.get("tarefa"), prioridade, status
        )
        return {"mensagem": "Tarefa atualizada!"}

    def remover_tarefa(self, tarefa_id: Any, loja_id: int) -> dict[str, Any]:
        from services.cadastro_service import CadastroService

        CadastroService(self.db).remover_tarefa_estabelecimento(self._tarefa_da_loja(tarefa_id, loja_id))
        return {"mensagem": "Item removido!"}


    # ==================== Categorias (categorias_manager) ====================

    NIVEIS_CATEGORIA = ("categoria", "subcategoria", "sub_subcategoria", "tamanho")

    @staticmethod
    def _tipo_categoria(tipo: Any) -> str:
        t = _texto(tipo) or "produto"
        if t not in ("produto", "gasto"):
            raise ValueError("Tipo de categoria inválido.")
        return t

    def arvore_categorias(self, tipo: Any = "produto") -> dict[str, Any]:
        """Categoria -> subcategorias -> (sub-subcategorias, tamanhos), do tipo 'produto' ou 'gasto'."""
        from services.cadastro_service import CadastroService

        t = self._tipo_categoria(tipo)
        cad = CadastroService(self.db)
        with self.db._lock:
            categorias = []
            for cat in cad.listar_categorias(t):
                subs = [
                    {
                        "nome": sub,
                        "sub_subcategorias": cad.listar_sub_subcategorias(cat, sub, t),
                        "tamanhos": cad.listar_tamanhos(cat, sub, t),
                    }
                    for sub in cad.listar_subcategorias(cat, t)
                ]
                categorias.append({"nome": cat, "subcategorias": subs})
        return {"tipo": t, "categorias": categorias}

    def salvar_categoria(self, tipo: Any, nivel: Any, categoria: Any, subcategoria: Any, nome: Any) -> dict[str, Any]:
        """Adiciona um item em um nível da árvore; duplicidade vira ValueError com a mensagem do legado."""
        from services.cadastro_service import CadastroService

        t, cat, sub = self._tipo_categoria(tipo), _texto(categoria), _texto(subcategoria)
        if nivel not in self.NIVEIS_CATEGORIA:
            raise ValueError("Nível de categoria inválido.")
        cad = CadastroService(self.db)
        with self.db._lock:
            if nivel == "categoria":
                n = _texto(nome)
                if not cad.adicionar_categoria(n, t):
                    raise ValueError(f"Categoria '{n}' já existe.")
                return {"mensagem": f"Categoria '{n}' adicionada!"}
            self._existe_categoria(cad, t, cat, sub if nivel != "subcategoria" else "")
            if nivel == "subcategoria":
                if not cad.adicionar_subcategoria(cat, nome, t):
                    raise ValueError("Subcategoria já existe.")
                return {"mensagem": f"Subcategoria '{_texto(nome)}' adicionada!"}
            if nivel == "sub_subcategoria":
                if not cad.adicionar_sub_subcategoria(cat, sub, nome, t):
                    raise ValueError("Sub-subcategoria já existe.")
                return {"mensagem": f"Sub-subcategoria '{_texto(nome)}' adicionada!"}
            tam = _texto(nome).upper()  # o legado gravava tamanhos em maiúsculas
            cad.adicionar_tamanho(cat, sub, tam, t)  # duplicado é ignorado em silêncio (como no legado)
            return {"mensagem": f"Tamanho '{tam}' adicionado!"}

    def remover_categoria(self, tipo: Any, nivel: Any, categoria: Any, subcategoria: Any, nome: Any) -> dict[str, Any]:
        """Remove um item (categoria remove em cascata); item inexistente vira ValueError."""
        from services.cadastro_service import CadastroService

        t, cat, sub, n = self._tipo_categoria(tipo), _texto(categoria), _texto(subcategoria), _texto(nome)
        if nivel not in self.NIVEIS_CATEGORIA:
            raise ValueError("Nível de categoria inválido.")
        cad = CadastroService(self.db)
        if nivel == "categoria":
            cat = n  # no nível raiz o item removido é a própria categoria
        with self.db._lock:
            self._existe_categoria(cad, t, cat, sub if nivel in ("sub_subcategoria", "tamanho") else "")
            if nivel == "subcategoria":
                if n not in cad.listar_subcategorias(cat, t):
                    raise ValueError("Subcategoria não encontrada.")
                cad.remover_subcategoria(cat, n, t)
            elif nivel == "sub_subcategoria":
                cad.remover_sub_subcategoria(cat, sub, n, t)
            elif nivel == "tamanho":
                cad.remover_tamanho(cat, sub, n, t)
            else:
                cad.remover_categoria(cat, t)
        return {"mensagem": "Item removido!"}

    @staticmethod
    def _existe_categoria(cad: Any, tipo: str, categoria: str, subcategoria: str) -> None:
        if categoria not in cad.listar_categorias(tipo):
            raise ValueError("Categoria não encontrada.")
        if subcategoria and subcategoria not in cad.listar_subcategorias(categoria, tipo):
            raise ValueError("Subcategoria não encontrada.")

    # ------------------------------------------------- imagens em lote (importador legado)
    @staticmethod
    def _assinatura_ok(caminho: str, ext: str) -> bool:
        """Confere o cabeçalho do arquivo (não basta a extensão) para PNG/JPEG/WEBP."""
        try:
            with open(caminho, "rb") as f:
                cab = f.read(12)
        except OSError:
            return False
        if ext == ".png":
            return cab.startswith(b"\x89PNG\r\n\x1a\n")
        if ext in (".jpg", ".jpeg"):
            return cab.startswith(b"\xff\xd8\xff")
        return cab[:4] == b"RIFF" and cab[8:12] == b"WEBP"

    def _casar_imagens(self, pasta: str, loja_id: int) -> list[dict[str, Any]]:
        """Lê a pasta e associa cada imagem a um produto da loja (código de barras > nome exato > nome parcial)."""
        if not pasta or not os.path.isdir(pasta):
            raise ValueError("Pasta inválida. Escolha a pasta de novo.")
        produtos = self._linhas(
            "SELECT id, nome, COALESCE(codigo_barras, '') AS codigo_barras, COALESCE(imagem, '') AS imagem FROM produtos"
            " WHERE (loja_id = ? OR loja_id IS NULL) ORDER BY id",
            (int(loja_id),),
        )
        if not produtos:
            raise ValueError("Não há produtos cadastrados no sistema para associar.")
        try:
            with os.scandir(pasta) as it:
                achados = sorted(
                    (e for e in it if e.is_file(follow_symlinks=False) and e.name.lower().endswith(EXTENSOES_IMAGEM)),
                    key=lambda e: e.name.casefold(),
                )
        except OSError:
            raise ValueError("Não foi possível ler a pasta escolhida.") from None
        if len(achados) > LIMITE_IMAGENS_LOTE:
            raise ValueError(f"A pasta tem mais de {LIMITE_IMAGENS_LOTE} imagens. Separe em lotes menores.")
        itens: list[dict[str, Any]] = []
        for e in achados:
            ext = os.path.splitext(e.name)[1].lower()
            item = {"arquivo": e.name, "produto_id": None, "produto_nome": "", "tipo_match": "", "status": "Não Correspondido", "motivo": "", "caminho": e.path}
            try:
                tamanho = e.stat(follow_symlinks=False).st_size
            except OSError:
                tamanho = -1
            if tamanho < 0 or tamanho > TAMANHO_MAX_IMAGEM:
                itens.append({**item, "status": "Ignorado", "motivo": "Arquivo maior que 10 MB."})
                continue
            if not self._assinatura_ok(e.path, ext):
                itens.append({**item, "status": "Ignorado", "motivo": "O arquivo não é uma imagem válida."})
                continue
            nome = os.path.splitext(e.name)[0].strip()
            tipo = ""
            alvo = next((p for p in produtos if p["codigo_barras"].strip() == nome), None)
            if alvo is not None:
                tipo = "Código de Barras"
            else:
                alvo = next((p for p in produtos if (p["nome"] or "").strip().lower() == nome.lower()), None)
                if alvo is not None:
                    tipo = "Nome Exato"
                elif nome:
                    alvo = next((p for p in produtos if nome.lower() in (p["nome"] or "").lower()), None)
                    tipo = "Nome Parcial" if alvo is not None else ""
            if alvo is not None:
                item.update(produto_id=int(alvo["id"]), produto_nome=alvo["nome"] or "", tipo_match=tipo,
                            status="Substituir Imagem" if alvo["imagem"] else "Associar")
            itens.append(item)
        return itens

    def imagens_lote_analisar(self, pasta: str, loja_id: int) -> dict[str, Any]:
        """Prévia da associação; não grava nada. Devolve só nomes de arquivo (nunca caminho)."""
        itens = self._casar_imagens(pasta, loja_id)
        saida = [{k: v for k, v in i.items() if k != "caminho"} for i in itens]
        return {
            "itens": saida, "total": len(saida), "correspondidos": sum(1 for i in saida if i["produto_id"]),
            "mensagem": "" if saida else "Nenhuma imagem válida encontrada nesta pasta.",
        }

    def imagens_lote_confirmar(self, pasta: str, loja_id: int, usuario_id: int | None = None) -> dict[str, Any]:
        """Copia as imagens casadas para ``product_images`` e atualiza ``produtos.imagem`` numa transação."""
        casados = [i for i in self._casar_imagens(pasta, loja_id) if i["produto_id"]]
        if not casados:
            raise ValueError("Nenhuma imagem correspondida a produtos.")
        por_produto: dict[int, dict[str, Any]] = {}
        for i in casados:  # duas imagens para o mesmo produto: vale a última (ordem do nome), como no legado
            por_produto[i["produto_id"]] = i
        from paths import get_app_data_path

        pasta_imgs = get_app_data_path("product_images")
        copiados: list[str] = []
        try:
            novos: list[tuple[str, int]] = []
            for pid, i in por_produto.items():
                nome = self.copiar_imagem(i["caminho"], i["produto_nome"] or "produto")
                copiados.append(nome)
                novos.append((nome, pid))
            with self.db._lock:
                try:
                    self.db.conn.executemany("UPDATE produtos SET imagem = ? WHERE id = ?", novos)
                    self.db.conn.commit()
                except Exception:
                    self.db.conn.rollback()
                    raise
        except Exception as exc:
            for nome in copiados:  # desfaz as cópias para não deixar arquivo órfão
                try:
                    os.remove(os.path.join(pasta_imgs, nome))
                except OSError:
                    pass
            logger.warning("Falha ao importar imagens em lote: %s", exc)
            raise ValueError("Erro ao importar imagens. Nada foi alterado.") from None
        n = len(por_produto)
        self.db.registrar_alteracao("Importar Imagens Lote", f"{n} imagens associadas aos produtos", usuario_id=usuario_id)
        return {"associadas": n, "mensagem": f"{n} imagens associadas aos produtos com sucesso!"}
