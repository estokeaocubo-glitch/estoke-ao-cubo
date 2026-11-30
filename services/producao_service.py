"""
Serviço de produção — baixa manual de insumos, fichas técnicas (receitas) e produção diária.

Contrato de serviço (F1b Lote 7):
- Python puro, sem dependências de UI (tkinter/customtkinter).
- Dependência injetada no construtor (db).
- Retorna dados de domínio e lança ValueError com a mensagem exibida pela UI.
- Estoque negativo continua bloqueado (a checagem fica no banco, dentro do _lock).
"""
import logging

logger = logging.getLogger('EstokeAoCubo.services.producao')


def _parse_float_positivo(valor, mensagem):
    try:
        qtd = float(str(valor).strip().replace(",", "."))
    except (ValueError, TypeError):
        raise ValueError(mensagem)
    if not qtd > 0 or qtd == float("inf"):
        raise ValueError(mensagem)
    return qtd


def _parse_int_positivo(valor, mensagem):
    try:
        qtd = int(str(valor).strip())
    except (ValueError, TypeError):
        raise ValueError(mensagem)
    if qtd <= 0:
        raise ValueError(mensagem)
    return qtd


class ProducaoService:
    """Lógica de negócios de insumos, fichas técnicas e produção."""

    def __init__(self, db):
        self.db = db

    # ==================== BAIXA DE INSUMOS ====================

    def baixar_insumo(self, insumo_id, quantidade, motivo="", loja_id=None) -> str:
        """Dá baixa manual de um insumo. Retorna a mensagem de sucesso."""
        if insumo_id is None:
            raise ValueError("Selecione um insumo.")
        qtd = _parse_float_positivo(quantidade, "Quantidade inválida.")
        motivo_s = str(motivo or "").strip() or "Uso diário"
        ok, msg = self.db.registrar_baixa_insumo(insumo_id, qtd, motivo_s, loja_id=loja_id)
        if not ok:
            raise ValueError(msg)
        return msg

    def listar_baixas_insumos(self, dias=30, loja_id=None):
        return self.db.listar_baixas_insumos(dias=int(dias), loja_id=loja_id)

    # ==================== FICHAS TÉCNICAS ====================

    def criar_ficha(self, produto_id, nome, rendimento, itens, loja_id=None) -> int:
        """Cria ficha técnica. itens: [{'insumo_id': int|None, 'quantidade': texto/número}].

        Itens sem insumo ou com quantidade inválida/<= 0 são ignorados (como a tela fazia).
        Retorna o id da ficha.
        """
        if produto_id is None:
            raise ValueError("Selecione o produto final.")
        nome_s = str(nome or "").strip()
        if not nome_s:
            raise ValueError("Nome da ficha é obrigatório.")
        rend = _parse_int_positivo(rendimento, "Rendimento deve ser um número inteiro positivo.")

        itens_ok = []
        for it in itens or []:
            insumo_id = it.get('insumo_id')
            if insumo_id is None:
                continue
            try:
                qtd = _parse_float_positivo(it.get('quantidade'), "")
            except ValueError:
                continue
            itens_ok.append({'insumo_id': insumo_id, 'quantidade': qtd})
        if not itens_ok:
            raise ValueError("Adicione ao menos um insumo à ficha.")
        return self.db.adicionar_ficha_tecnica(produto_id, nome_s, rend, itens_ok, loja_id=loja_id)

    def listar_fichas_tecnicas(self, loja_id=None):
        return self.db.listar_fichas_tecnicas(loja_id=loja_id)

    def remover_ficha(self, ficha_id) -> None:
        if ficha_id is None:
            raise ValueError("Selecione uma ficha técnica.")
        self.db.remover_ficha_tecnica(ficha_id)

    # ==================== PRODUÇÃO ====================

    def produzir(self, ficha_id, quantidade, observacao="", loja_id=None) -> str:
        """Registra produção (baixa insumos, entra produto final). Retorna a mensagem de sucesso."""
        if ficha_id is None:
            raise ValueError("Selecione uma ficha técnica.")
        qtd = _parse_int_positivo(quantidade, "Quantidade inválida.")
        ok, msg = self.db.registrar_producao(ficha_id, qtd, str(observacao or "").strip(), loja_id=loja_id)
        if not ok:
            raise ValueError(msg)
        return msg

    def listar_producoes(self, dias=30, loja_id=None):
        return self.db.listar_producoes(dias=int(dias), loja_id=loja_id)


    # ==================== Frente A (SPA): insumos e produção por loja ====================

    @staticmethod
    def _id_ou_none(valor):
        if isinstance(valor, bool):
            return None
        try:
            return int(str(valor).strip())
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _registros(df) -> list:
        """DataFrame -> lista de dicts com tipos nativos (NULL vira None)."""
        if df is None or df.empty:
            return []
        return df.astype(object).where(df.notna(), None).to_dict("records")

    def _consulta(self, sql, params=()):
        with self.db._lock:
            return self.db.conn.execute(sql, params).fetchall()

    def _produto_da_loja(self, produto_id, loja_id, insumo: bool):
        """Id do produto/insumo visível na loja (ou compartilhado); None se não existir."""
        pid = self._id_ou_none(produto_id)
        if pid is None:
            return None
        op = "=" if insumo else "!="
        achou = self._consulta(
            f"SELECT id FROM produtos WHERE id = ? AND tipo_produto {op} 'insumo' AND (loja_id = ? OR loja_id IS NULL)",
            (pid, int(loja_id)),
        )
        return pid if achou else None

    def _ficha_da_loja(self, ficha_id, loja_id):
        fid = self._id_ou_none(ficha_id)
        if fid is None:
            return None
        achou = self._consulta("SELECT id FROM fichas_tecnicas WHERE id = ? AND (loja_id = ? OR loja_id IS NULL)", (fid, int(loja_id)))
        return fid if achou else None

    def insumos_da_loja(self, loja_id) -> list:
        linhas = self._consulta(
            "SELECT id, nome, quantidade, COALESCE(unidade_medida, 'un'), COALESCE(categoria, ''), estoque_minimo "
            "FROM produtos WHERE tipo_produto = 'insumo' AND (loja_id = ? OR loja_id IS NULL) ORDER BY nome COLLATE NOCASE",
            (int(loja_id),),
        )
        saida = []
        for i, nome, qtd, un, cat, minimo in linhas:
            minimo = 5 if minimo is None else minimo  # padrão do legado quando o mínimo não foi definido
            saida.append({"id": i, "nome": nome, "quantidade": qtd, "unidade_medida": un, "categoria": cat,
                          "estoque_minimo": minimo, "baixo": (qtd or 0) <= minimo})
        return saida

    def painel_insumos(self, loja_id) -> dict:
        """Aba Estoque, aba Baixa (histórico 30 dias) e aba Fichas, tudo da loja."""
        with self.db._lock:
            baixas = self._registros(self.db.listar_baixas_insumos(30, loja_id=int(loja_id)))
            fichas = self._registros(self.db.listar_fichas_tecnicas(loja_id=int(loja_id)))
            vendaveis = self._consulta(
                "SELECT id, nome FROM produtos WHERE tipo_produto != 'insumo' AND (loja_id = ? OR loja_id IS NULL) "
                "ORDER BY nome COLLATE NOCASE", (int(loja_id),))
            insumos = self.insumos_da_loja(loja_id)
        return {"insumos": insumos, "baixas": baixas, "fichas": fichas,
                "produtos_finais": [{"id": r[0], "nome": r[1]} for r in vendaveis]}

    def baixar_insumo_da_loja(self, insumo_id, quantidade, motivo, loja_id) -> dict:
        with self.db._lock:
            iid = self._produto_da_loja(insumo_id, loja_id, insumo=True)
            if iid is None and self._id_ou_none(insumo_id) is not None:
                raise ValueError("Insumo não encontrado.")
            return {"mensagem": self.baixar_insumo(iid, quantidade, motivo, loja_id=int(loja_id))}

    def itens_da_ficha(self, ficha_id, loja_id) -> dict:
        with self.db._lock:
            fid = self._ficha_da_loja(ficha_id, loja_id)
            if fid is None:
                raise ValueError("Ficha técnica não encontrada.")
            ficha = self._consulta("SELECT nome, rendimento FROM fichas_tecnicas WHERE id = ?", (fid,))[0]
            itens = self._registros(self.db.get_ficha_tecnica_itens(fid))
        return {"ficha": {"id": fid, "nome": ficha[0], "rendimento": ficha[1]}, "itens": itens}

    def criar_ficha_da_loja(self, dados, loja_id) -> dict:
        with self.db._lock:
            pid = self._produto_da_loja(dados.get("produto_id"), loja_id, insumo=False)
            if pid is None and self._id_ou_none(dados.get("produto_id")) is not None:
                raise ValueError("Produto não encontrado.")
            itens = []
            for it in dados.get("itens") or []:
                it = it if isinstance(it, dict) else {}
                iid = self._produto_da_loja(it.get("insumo_id"), loja_id, insumo=True)
                if iid is None and self._id_ou_none(it.get("insumo_id")) is not None:
                    raise ValueError("Insumo não encontrado.")
                itens.append({"insumo_id": iid, "quantidade": it.get("quantidade")})
            nome = str(dados.get("nome") or "").strip()
            ficha_id = self.criar_ficha(pid, nome, dados.get("rendimento"), itens, loja_id=int(loja_id))
        return {"id": int(ficha_id), "mensagem": f"Ficha '{nome}' criada!"}

    def remover_ficha_da_loja(self, ficha_id, loja_id) -> dict:
        with self.db._lock:
            fid = self._ficha_da_loja(ficha_id, loja_id)
            if fid is None:
                raise ValueError("Ficha técnica não encontrada.")
            self.remover_ficha(fid)
        return {"mensagem": "Ficha técnica removida!"}

    def painel_producao(self, loja_id) -> dict:
        with self.db._lock:
            return {
                "fichas": self._registros(self.db.listar_fichas_tecnicas(loja_id=int(loja_id))),
                "producoes": self._registros(self.db.listar_producoes(30, loja_id=int(loja_id))),
            }

    def produzir_da_loja(self, ficha_id, quantidade, observacao, loja_id) -> dict:
        with self.db._lock:
            fid = self._ficha_da_loja(ficha_id, loja_id)
            if fid is None and self._id_ou_none(ficha_id) is not None:
                raise ValueError("Ficha técnica não encontrada.")
            return {"mensagem": self.produzir(fid, quantidade, observacao, loja_id=int(loja_id))}
