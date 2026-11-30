"""
Serviço de estoque — lógica de negócios para gestão de produtos, kits virtuais e reposição.

Contrato de serviço (F1b Lote 7):
- Python puro, sem dependências de UI (tkinter/customtkinter).
- Dependência injetada no construtor (db).
- Retorna dados de domínio e lança ValueError com a mensagem exibida pela UI.
- Dinheiro em Decimal (ROUND_HALF_UP, 2 casas); o banco continua gravando REAL.
"""
import logging
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

logger = logging.getLogger('EstokeAoCubo.services.estoque')

_CENTAVOS = Decimal("0.01")


def _parse_preco(valor) -> Decimal:
    """Converte texto/número em Decimal com 2 casas; aceita vírgula decimal."""
    try:
        d = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Preço inválido")
    if not d.is_finite() or d < 0:
        raise ValueError("Preço inválido")
    return d.quantize(_CENTAVOS, rounding=ROUND_HALF_UP)


class EstoqueService:
    """Lógica de negócios para gestão de estoque."""

    def __init__(self, db):
        self.db = db

    def produtos_abaixo_minimo(self):
        """Retorna produtos com estoque abaixo do mínimo configurado."""
        return self.db.produtos_abaixo_estoque_minimo()

    def produtos_vencendo(self, dias=7):
        """Retorna produtos com validade dentro dos próximos N dias."""
        return self.db.verificar_produtos_vencendo(dias_alerta=dias)

    def disponibilidade_kit(self, kit_id):
        """Calcula quantos kits podem ser montados com estoque atual."""
        return self.db.verificar_disponibilidade_kit(kit_id)

    def lista_reposicao(self):
        """Gera lista de produtos que precisam ser repostos.
        
        Returns:
            list[dict] com 'nome', 'estoque_atual', 'estoque_minimo', 'urgencia'
        """
        df = self.db.produtos_abaixo_estoque_minimo()
        resultado = []
        if df.empty:
            return resultado
        
        for _, row in df.iterrows():
            atual = int(row.get('quantidade', 0))
            minimo = int(row.get('estoque_minimo', 5))
            urgencia = 'critica' if atual == 0 else 'baixa'
            resultado.append({
                'nome': row.get('nome', ''),
                'estoque_atual': atual,
                'estoque_minimo': minimo,
                'repor': max(0, minimo - atual),
                'urgencia': urgencia,
            })
        
        # Ordenar: críticos primeiro
        resultado.sort(key=lambda x: (0 if x['urgencia'] == 'critica' else 1, x['nome']))
        return resultado

    # ==================== KITS VIRTUAIS ====================

    @staticmethod
    def parse_qtd_componente(valor) -> int:
        """Quantidade de um produto dentro do kit: inteiro > 0."""
        try:
            qtd = int(str(valor).strip())
        except (ValueError, TypeError):
            raise ValueError("Quantidade inválida.")
        if qtd <= 0:
            raise ValueError("Quantidade inválida.")
        return qtd

    def criar_kit(self, nome, preco, itens, loja_id=None) -> int:
        """Valida e cria um kit virtual (estoque calculado pelos componentes).

        itens: lista de dicts {'nome': str, 'quantidade': int} (componentes ligados por nome).
        Retorna o id do kit criado.
        """
        preco_d = _parse_preco(preco)
        nome_s = str(nome or "").strip()
        if not nome_s:
            raise ValueError("Defina um nome para o kit.")
        if not itens:
            raise ValueError("O kit precisa ter pelo menos um produto.")
        itens_ok = [
            {'nome': str(it['nome']), 'quantidade': self.parse_qtd_componente(it['quantidade'])}
            for it in itens
        ]
        return self.db.adicionar_kit(nome_s, 0, float(preco_d), 0, itens_ok, loja_id=loja_id)

    def listar_kits(self, loja_id=None):
        """Lista kits disponíveis para a loja (ou compartilhados com loja_id NULL)."""
        return self.db.listar_kits(loja_id=loja_id)

    # ==================== LISTA DE REPOSIÇÃO ====================

    def itens_reposicao(self) -> list:
        """Produtos vendáveis com quantidade <= estoque mínimo (> 0), maior falta primeiro."""
        df = self.db.gerar_lista_reposicao()
        if df is None or df.empty:
            return []
        itens = []
        for _, r in df.iterrows():
            categoria = r.get('categoria')
            itens.append({
                'id': int(r['id']),
                'nome': r['nome'],
                'quantidade': r['quantidade'],
                'estoque_minimo': r['estoque_minimo'],
                'qtd_repor': r['qtd_repor'],
                'categoria': categoria if isinstance(categoria, str) else "",
            })
        return itens

    @staticmethod
    def texto_reposicao_whatsapp(itens) -> str:
        """Texto da lista de reposição para colar no WhatsApp ('' se não há itens)."""
        if not itens:
            return ""
        linhas = ["📋 *Lista de Reposição*\n"]
        for r in itens:
            linhas.append(
                f"• {r['nome']}: repor {r['qtd_repor']}un (atual: {r['quantidade']}, mín: {r['estoque_minimo']})"
            )
        return "\n".join(linhas)

    # ==================== Frente A (SPA): kits e reposição por loja ====================

    def kits_da_loja(self, loja_id) -> list:
        """Kits da loja (ou compartilhados) com componentes e quantidade montável pelo estoque atual."""
        with self.db._lock:
            cur = self.db.conn.execute(
                "SELECT id, nome, preco_venda FROM kits WHERE loja_id = ? OR loja_id IS NULL ORDER BY nome COLLATE NOCASE",
                (int(loja_id),),
            )
            kits = cur.fetchall()
        saida = []
        for kid, nome, preco in kits:
            comps = self.db.get_kit_components(kid)
            saida.append({
                "id": int(kid), "nome": nome, "preco_venda": f"{Decimal(str(preco or 0)).quantize(_CENTAVOS)}",
                "componentes": comps, "disponivel": int(self.db.verificar_disponibilidade_kit(kid) or 0),
            })
        return saida

    def salvar_kit(self, nome, preco, itens, loja_id) -> dict:
        """Cria kit validando que cada componente existe na loja; devolve id, soma de custo e mensagem."""
        if not isinstance(itens, list):
            raise ValueError("O kit precisa ter pelo menos um produto.")
        with self.db._lock:
            for it in itens:
                achou = self.db.conn.execute(
                    "SELECT 1 FROM produtos WHERE nome = ? AND (loja_id = ? OR loja_id IS NULL)",
                    (str((it or {}).get("nome", "")), int(loja_id)),
                ).fetchone()
                if not achou:
                    raise ValueError(f"Produto '{(it or {}).get('nome', '')}' não encontrado.")
        kit_id = self.criar_kit(nome, preco, itens, loja_id=int(loja_id))
        return {"id": int(kit_id), "mensagem": "Kit criado com sucesso!\nEle aparecerá no PDV."}

    def reposicao_da_loja(self, loja_id) -> dict:
        """Produtos vendáveis com estoque <= mínimo (> 0) da loja, maior falta primeiro, mais o texto do WhatsApp."""
        with self.db._lock:
            cur = self.db.conn.execute(
                "SELECT id, nome, quantidade, estoque_minimo, COALESCE(categoria, ''), (estoque_minimo - quantidade) AS falta "
                "FROM produtos WHERE tipo_produto != 'insumo' AND quantidade <= estoque_minimo AND estoque_minimo > 0 "
                "AND (loja_id = ? OR loja_id IS NULL) ORDER BY falta DESC, nome COLLATE NOCASE",
                (int(loja_id),),
            )
            linhas = cur.fetchall()
        itens = [{"id": r[0], "nome": r[1], "quantidade": r[2], "estoque_minimo": r[3], "categoria": r[4], "qtd_repor": r[5]} for r in linhas]
        return {"itens": itens, "texto": self.texto_reposicao_whatsapp(itens)}


    # ==================== Fornecedores (fornecedores_manager) ====================

    def listar_fornecedores(self) -> list:
        """Fornecedores (cadastro global, sem loja) como dicts id/nome/contato/produto_fornecido."""
        from services.cadastro_service import CadastroService

        with self.db._lock:
            linhas = CadastroService(self.db).listar_fornecedores()
        return [
            {"id": int(r["id"]), "nome": r.get("nome") or "", "contato": r.get("contato") or "",
             "produto_fornecido": r.get("produto_fornecido") or ""}
            for r in linhas
        ]

    def adicionar_fornecedor(self, nome, contato, produto_fornecido) -> dict:
        """Cadastra fornecedor; como no legado, os três campos são obrigatórios."""
        from services.cadastro_service import CadastroService

        valores = [str(v or "").strip() for v in (nome, contato, produto_fornecido)]
        if not all(valores):
            raise ValueError("Preencha todos os campos.")
        with self.db._lock:
            CadastroService(self.db).adicionar_fornecedor(*valores)
        return {"mensagem": "Item adicionado!"}

    def remover_fornecedor(self, fornecedor_id) -> dict:
        from services.cadastro_service import CadastroService

        try:
            fid = int(str(fornecedor_id).strip())
        except (TypeError, ValueError):
            raise ValueError("Selecione um fornecedor.") from None
        with self.db._lock:
            if fid not in {r["id"] for r in self.listar_fornecedores()}:
                raise ValueError("Fornecedor não encontrado.")
            CadastroService(self.db).remover_fornecedor(fid)
        return {"mensagem": "Item removido!"}
