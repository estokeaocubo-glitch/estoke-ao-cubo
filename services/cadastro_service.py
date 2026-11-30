"""
Serviço de Cadastros Base (clientes, fornecedores, categorias, vendedores,
tarefas do estabelecimento, lojas e usuários).

Contrato de serviço (F1b Lote 8A):
- Python puro, sem dependências de UI (tkinter/customtkinter).
- Dependência injetada no construtor (db).
- Retorna dados de domínio e lança ValueError com a mensagem exibida pela UI.
- Hash de senha continua no Database; nunca registra senha em logs ou exceções.
"""
from __future__ import annotations

import logging
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

logger = logging.getLogger("EstokeAoCubo.services.cadastro")

_CENTAVOS = Decimal("0.01")
# Peso hierárquico dos perfis (nível de módulo: o service não guarda estado em self)
_PESO_PERFIL = {"admin": 3, "gerente": 2, "vendedor": 1, "caixa": 1}


_HORARIO_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _validar_horario(valor: Any, padrao: str) -> str:
    """Horário HH:MM (vazio vira o padrão); levanta ValueError com a mensagem da tela."""
    texto = str(valor or "").strip() or padrao
    if not _HORARIO_RE.match(texto):
        raise ValueError("Horário inválido. Use HH:MM (ex.: 08:00).")
    return texto


def _df_to_records(df: Any) -> list[dict[str, Any]]:
    """Converte DataFrame (ou lista) para list[dict] preservando vazio como []."""
    if df is None:
        return []
    if isinstance(df, list):
        return list(df)
    if getattr(df, "empty", False):
        return []
    return df.to_dict(orient="records")


def _parse_decimal_opcional(valor: Any, padrao: Decimal = Decimal("0.00")) -> Decimal:
    """Converte entrada numérica/texto (vírgula ou ponto) para Decimal com 2 casas."""
    if valor in (None, ""):
        return padrao
    try:
        d = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError, AttributeError):
        return padrao
    if not d.is_finite():
        return padrao
    return d.quantize(_CENTAVOS, rounding=ROUND_HALF_UP)


class CadastroService:
    """Centraliza CRUD e consultas de cadastros administrativos e comerciais."""

    def __init__(self, db: Any):
        self.db = db

    # ------------------------------------------------------------------
    # Clientes e Fidelidade
    # ------------------------------------------------------------------

    def listar_clientes(self) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_clientes())

    def adicionar_cliente(
        self,
        nome: str,
        contato: str = "",
        observacoes: str = "",
        cpf_cnpj: str = "",
    ) -> int:
        nome_limpo = str(nome or "").strip()
        if not nome_limpo:
            raise ValueError("Nome é obrigatório.")
        return int(
            self.db.adicionar_cliente(
                nome_limpo,
                str(contato or "").strip(),
                str(observacoes or "").strip(),
                cpf_cnpj=str(cpf_cnpj or "").strip(),
            )
        )

    def atualizar_cliente(
        self,
        cliente_id: int,
        nome: str,
        contato: str = "",
        observacoes: str = "",
        cpf_cnpj: str = "",
    ) -> None:
        nome_limpo = str(nome or "").strip()
        if not nome_limpo:
            raise ValueError("Nome é obrigatório.")
        self.db.atualizar_cliente(
            int(cliente_id),
            nome_limpo,
            str(contato or "").strip(),
            str(observacoes or "").strip(),
            cpf_cnpj=str(cpf_cnpj or "").strip(),
        )

    def remover_cliente(self, cliente_id: int) -> None:
        self.db.remover_cliente(int(cliente_id))

    def vendas_por_cliente(self, cliente_nome: str) -> list[dict[str, Any]]:
        nome_limpo = str(cliente_nome or "").strip()
        if not nome_limpo:
            return []
        return _df_to_records(self.db.vendas_por_cliente(nome_limpo))

    def listar_fidelidade_clientes(self) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_fidelidade_clientes())

    def obter_cliente(self, cliente_id: int) -> dict[str, Any]:
        """Devolve o cliente pelo id ou levanta ValueError se não existir."""
        try:
            cid = int(cliente_id)
        except (TypeError, ValueError):
            raise ValueError("Cliente inválido.") from None
        for row in self.listar_clientes():
            if int(row.get("id") or 0) == cid:
                return row
        raise ValueError("Cliente não encontrado.")

    def historico_cliente(self, cliente_id: int) -> dict[str, Any]:
        """Compras do cliente (por nome, como no legado) com total gasto em Decimal."""
        cliente = self.obter_cliente(cliente_id)
        vendas = self.vendas_por_cliente(str(cliente.get("nome") or ""))
        total = Decimal("0.00")
        for v in vendas:
            total += _parse_decimal_opcional(v.get("valor_total"))
        return {"cliente": cliente, "vendas": vendas, "total_gasto": total, "num_compras": len(vendas)}

    def get_pontos_cliente(self, cliente_id: int) -> dict[str, Any]:
        pontos, total_acumulado = self.db.get_pontos_cliente(int(cliente_id))
        return {"pontos": int(pontos or 0), "total_acumulado": float(total_acumulado or 0.0)}

    def usar_pontos_fidelidade(self, cliente_id: int, pontos: int) -> tuple[bool, Any]:
        return self.db.usar_pontos_fidelidade(int(cliente_id), int(pontos))

    # ------------------------------------------------------------------
    # Fornecedores
    # ------------------------------------------------------------------

    def listar_fornecedores(self) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_fornecedores())

    def adicionar_fornecedor(
        self,
        nome: str,
        contato: str = "",
        produto_fornecido: str = "",
    ) -> None:
        nome_limpo = str(nome or "").strip()
        if not nome_limpo:
            raise ValueError("Nome do fornecedor é obrigatório.")
        self.db.adicionar_fornecedor(
            nome_limpo,
            str(contato or "").strip(),
            str(produto_fornecido or "").strip(),
        )

    def remover_fornecedor(self, fornecedor_id: int) -> None:
        self.db.remover_fornecedor(int(fornecedor_id))

    # ------------------------------------------------------------------
    # Categorias, Subcategorias, Tamanhos e Sub-subcategorias
    # ------------------------------------------------------------------

    def listar_categorias(self, tipo: str = "produto") -> list[str]:
        return list(self.db.listar_categorias(tipo=tipo) or [])

    def adicionar_categoria(self, nome: str, tipo: str = "produto") -> bool:
        nome_limpo = str(nome or "").strip()
        if not nome_limpo:
            raise ValueError("Digite um nome para a categoria.")
        return bool(self.db.adicionar_categoria(nome_limpo, tipo=tipo))

    def remover_categoria(self, nome: str, tipo: str = "produto") -> None:
        self.db.remover_categoria(str(nome or "").strip(), tipo=tipo)

    def listar_subcategorias(self, categoria_nome: str, tipo: str = "produto") -> list[str]:
        return list(self.db.listar_subcategorias(categoria_nome, tipo=tipo) or [])

    def adicionar_subcategoria(self, categoria_nome: str, subcategoria_nome: str, tipo: str = "produto") -> bool:
        sub_limpa = str(subcategoria_nome or "").strip()
        if not sub_limpa:
            raise ValueError("Informe o nome da subcategoria.")
        return bool(self.db.adicionar_subcategoria(categoria_nome, sub_limpa, tipo=tipo))

    def remover_subcategoria(self, categoria_nome: str, subcategoria_nome: str, tipo: str = "produto") -> None:
        self.db.remover_subcategoria(categoria_nome, subcategoria_nome, tipo=tipo)

    def listar_tamanhos(self, categoria_nome: str, subcategoria_nome: str, tipo: str = "produto") -> list[str]:
        return list(self.db.listar_tamanhos(categoria_nome, subcategoria_nome, tipo=tipo) or [])

    def adicionar_tamanho(self, categoria_nome: str, subcategoria_nome: str, tamanho_nome: str, tipo: str = "produto") -> bool:
        tam_limpo = str(tamanho_nome or "").strip()
        if not tam_limpo:
            raise ValueError("Informe o tamanho.")
        return bool(self.db.adicionar_tamanho(categoria_nome, subcategoria_nome, tam_limpo, tipo=tipo))

    def remover_tamanho(self, categoria_nome: str, subcategoria_nome: str, tamanho_nome: str, tipo: str = "produto") -> None:
        self.db.remover_tamanho(categoria_nome, subcategoria_nome, tamanho_nome, tipo=tipo)

    def listar_sub_subcategorias(self, categoria_nome: str, subcategoria_nome: str, tipo: str = "produto") -> list[str]:
        return list(self.db.listar_sub_subcategorias(categoria_nome, subcategoria_nome, tipo=tipo) or [])

    def adicionar_sub_subcategoria(self, categoria_nome: str, subcategoria_nome: str, sub_sub_nome: str, tipo: str = "produto") -> bool:
        ss_limpa = str(sub_sub_nome or "").strip()
        if not ss_limpa:
            raise ValueError("Informe a sub-subcategoria.")
        return bool(self.db.adicionar_sub_subcategoria(categoria_nome, subcategoria_nome, ss_limpa, tipo=tipo))

    def remover_sub_subcategoria(self, categoria_nome: str, subcategoria_nome: str, sub_sub_nome: str, tipo: str = "produto") -> None:
        self.db.remover_sub_subcategoria(categoria_nome, subcategoria_nome, sub_sub_nome, tipo=tipo)

    # ------------------------------------------------------------------
    # Vendedores / Funcionários
    # ------------------------------------------------------------------

    def listar_vendedores(self, apenas_ativos: bool = True, loja_id: int | None = None) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_vendedores(apenas_ativos=apenas_ativos, loja_id=loja_id))

    def adicionar_vendedor(
        self,
        nome: str,
        horario_inicio: str = "08:00",
        horario_fim: str = "18:00",
        comissao: Any = 0.0,
        loja_id: int | None = None,
    ) -> None:
        nome_limpo = str(nome or "").strip()
        if not nome_limpo:
            raise ValueError("Informe o nome.")
        com_dec = _parse_decimal_opcional(comissao, padrao=Decimal("0.00"))
        if com_dec < Decimal("0.00"):
            com_dec = Decimal("0.00")
        self.db.adicionar_vendedor(
            nome_limpo,
            _validar_horario(horario_inicio, "08:00"),
            _validar_horario(horario_fim, "18:00"),
            float(com_dec),
            loja_id=loja_id,
        )

    def atualizar_vendedor(
        self,
        vendedor_id: int,
        nome: str,
        horario_inicio: str,
        horario_fim: str,
        comissao: Any,
    ) -> None:
        nome_limpo = str(nome or "").strip()
        if not nome_limpo:
            raise ValueError("Informe o nome.")
        com_dec = _parse_decimal_opcional(comissao, padrao=Decimal("0.00"))
        self.db.atualizar_vendedor(
            int(vendedor_id),
            nome_limpo,
            _validar_horario(horario_inicio, "08:00"),
            _validar_horario(horario_fim, "18:00"),
            float(com_dec),
        )

    def remover_vendedor(self, vendedor_id: int) -> None:
        self.db.remover_vendedor(int(vendedor_id))

    def vendedor_no_turno(self, loja_id: int | None = None) -> str:
        return str(self.db.vendedor_no_turno(loja_id=loja_id) or "")

    def vendas_por_vendedor(self, dias: int = 30, loja_id: int | None = None) -> list[dict[str, Any]]:
        """Resumo por vendedor; com ``loja_id`` só entram vendas daquela loja (SQL aqui: database.py não filtra loja)."""
        if loja_id is None:
            return _df_to_records(self.db.vendas_por_vendedor(dias=int(dias)))
        import datetime as _dt

        limite = (_dt.datetime.now() - _dt.timedelta(days=int(dias))).isoformat()
        cur = self.db.conn.execute(
            """SELECT vendedor, COUNT(DISTINCT COALESCE(NULLIF(transacao_id, ''), 'id:' || id)) AS num_vendas,
                      SUM(valor_total - desconto) AS total_vendido, SUM(lucro) AS total_lucro
               FROM vendas WHERE vendedor != '' AND vendedor IS NOT NULL AND loja_id = ?
               AND data_venda >= ? AND status = 'Concluída'
               GROUP BY vendedor ORDER BY total_vendido DESC""",
            (int(loja_id), limite),
        )
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, linha)) for linha in cur.fetchall()]

    def desempenho_vendedores(self, dias: int = 30, loja_id: int | None = None) -> list[dict[str, Any]]:
        """Vendas por vendedor nos últimos ``dias`` com a comissão calculada (Decimal, 2 casas).

        Com ``loja_id`` as vendas e a comissão vêm só da loja; a venda guarda apenas o nome do vendedor,
        então o mapa é montado a partir dos cadastros da própria loja, ordenados por id (o mais antigo vence
        em nome repetido), sem misturar com vendedores homônimos de outras lojas.
        """
        comissao_por_nome: dict[str, Decimal] = {}
        cadastros = sorted(
            self.listar_vendedores(apenas_ativos=False, loja_id=loja_id), key=lambda v: int(v.get("id") or 0)
        )
        for v in cadastros:
            comissao_por_nome.setdefault(str(v.get("nome") or ""), _parse_decimal_opcional(v.get("comissao")))
        saida: list[dict[str, Any]] = []
        for r in self.vendas_por_vendedor(dias, loja_id=loja_id):
            total = _parse_decimal_opcional(r.get("total_vendido"))
            pct = comissao_por_nome.get(str(r.get("vendedor") or ""), Decimal("0.00"))
            saida.append(
                {
                    "vendedor": str(r.get("vendedor") or ""),
                    "num_vendas": int(r.get("num_vendas") or 0),
                    "total_vendido": total,
                    "total_lucro": _parse_decimal_opcional(r.get("total_lucro")),
                    "comissao_pct": pct,
                    "comissao_valor": (total * pct / Decimal("100")).quantize(_CENTAVOS, rounding=ROUND_HALF_UP),
                }
            )
        return saida

    # ------------------------------------------------------------------
    # Estabelecimento (Tarefas Operacionais)
    # ------------------------------------------------------------------

    def listar_tarefas_estabelecimento(self, loja_id: int | None = None) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_tarefas_estabelecimento(loja_id=loja_id))

    def adicionar_tarefa_estabelecimento(
        self,
        area_local: str,
        tarefa: str,
        prioridade: str = "Média",
        status: str = "Pendente",
        loja_id: int | None = None,
    ) -> None:
        area_limpa = str(area_local or "").strip()
        tarefa_limpa = str(tarefa or "").strip()
        if not area_limpa or not tarefa_limpa:
            raise ValueError("Preencha Área/Local e Tarefa.")
        self.db.adicionar_tarefa_estabelecimento(
            area_limpa,
            tarefa_limpa,
            prioridade=str(prioridade or "Média").strip(),
            status=str(status or "Pendente").strip(),
            loja_id=loja_id,
        )

    def atualizar_status_estabelecimento(self, tarefa_id: int, novo_status: str) -> None:
        self.db.atualizar_status_estabelecimento(int(tarefa_id), str(novo_status).strip())

    def atualizar_tarefa_estabelecimento(
        self,
        tarefa_id: int,
        area_local: str,
        tarefa: str,
        prioridade: str,
        status: str,
    ) -> None:
        area_limpa = str(area_local or "").strip()
        tarefa_limpa = str(tarefa or "").strip()
        if not area_limpa or not tarefa_limpa:
            raise ValueError("Preencha Área e Tarefa.")
        self.db.atualizar_tarefa_estabelecimento(
            int(tarefa_id),
            area_limpa,
            tarefa_limpa,
            str(prioridade or "Média").strip(),
            str(status or "Pendente").strip(),
        )

    def remover_tarefa_estabelecimento(self, tarefa_id: int) -> None:
        self.db.remover_tarefa_estabelecimento(int(tarefa_id))

    STATUS_TAREFA = ("Pendente", "Em Progresso", "Concluído")

    def tarefa_da_loja(self, tarefa_id: Any, loja_id: int | None) -> dict[str, Any]:
        """Tarefa da loja informada ou ValueError (impede mexer em tarefa de outra loja)."""
        try:
            tid = int(tarefa_id)
        except (TypeError, ValueError):
            raise ValueError("Tarefa inválida.") from None
        for t in self.listar_tarefas_estabelecimento(loja_id=loja_id):
            if int(t["id"]) == tid:
                return t
        raise ValueError("Tarefa não encontrada.")

    def avancar_status_tarefa(self, tarefa_id: Any, loja_id: int | None) -> str:
        """Pendente -> Em Progresso -> Concluído -> Pendente (ciclo do legado)."""
        t = self.tarefa_da_loja(tarefa_id, loja_id)
        atual = str(t.get("status") or "")
        i = self.STATUS_TAREFA.index(atual) if atual in self.STATUS_TAREFA else len(self.STATUS_TAREFA) - 1
        novo = self.STATUS_TAREFA[(i + 1) % len(self.STATUS_TAREFA)]
        self.atualizar_status_estabelecimento(int(t["id"]), novo)
        return novo

    def remover_tarefa_da_loja(self, tarefa_id: Any, loja_id: int | None) -> int:
        t = self.tarefa_da_loja(tarefa_id, loja_id)
        self.remover_tarefa_estabelecimento(int(t["id"]))
        return int(t["id"])

    def criar_tarefas_estoque_baixo(self, loja_id: int | None = None) -> int:
        return int(self.db.criar_tarefas_estoque_baixo(loja_id=loja_id) or 0)

    # ------------------------------------------------------------------
    # Lojas / Filiais
    # ------------------------------------------------------------------

    def listar_lojas(self) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_lojas())

    def adicionar_loja(
        self,
        nome: str,
        endereco: str = "",
        telefone: str = "",
        cnpj: str = "",
    ) -> int:
        nome_limpo = str(nome or "").strip()
        if not nome_limpo:
            raise ValueError("Nome obrigatório.")
        return int(
            self.db.adicionar_loja(
                nome_limpo,
                str(endereco or "").strip(),
                str(telefone or "").strip(),
                str(cnpj or "").strip(),
            )
        )

    def atualizar_loja(
        self,
        loja_id: int,
        nome: str,
        endereco: str = "",
        telefone: str = "",
        cnpj: str = "",
    ) -> None:
        nome_limpo = str(nome or "").strip()
        if not nome_limpo:
            raise ValueError("Nome obrigatório.")
        self.db.atualizar_loja(
            int(loja_id),
            nome_limpo,
            str(endereco or "").strip(),
            str(telefone or "").strip(),
            str(cnpj or "").strip(),
        )

    def remover_loja(self, loja_id: int) -> None:
        self.db.remover_loja(int(loja_id))

    # ------------------------------------------------------------------
    # Usuários (hash de senha permanece em db; nunca logar senha)
    # ------------------------------------------------------------------

    def _perfis_permitidos(self) -> set[str]:
        perfis = getattr(self.db, "PERFIS_PERMISSOES", None)
        if perfis:
            return {str(k).strip().lower() for k in perfis.keys()}
        return {"admin", "gerente", "vendedor", "caixa"}

    def _validar_perfil(self, perfil: Any) -> str:
        perfil_limpo = str(perfil or "").strip().lower()
        permitidos = self._perfis_permitidos()
        if perfil_limpo not in permitidos:
            raise ValueError(
                f"Perfil inválido: '{perfil}'. Permitidos: {', '.join(sorted(permitidos))}."
            )
        return perfil_limpo

    def _obter_usuario(self, user_id: int) -> dict[str, Any] | None:
        uid = int(user_id)
        for row in self.listar_usuarios():
            if int(row.get("id") or 0) == uid:
                return row
        return None

    def _contar_admins_ativos(self) -> int:
        return sum(
            1
            for row in self.listar_usuarios()
            if str(row.get("perfil") or "").strip().lower() == "admin" and int(row.get("ativo") or 0) == 1
        )

    def listar_usuarios(self) -> list[dict[str, Any]]:
        return _df_to_records(self.db.listar_usuarios())

    def adicionar_usuario(
        self,
        nome: str,
        login: str,
        senha: str,
        perfil: str = "vendedor",
        loja_id: int | None = None,
    ) -> tuple[bool, str]:
        nome_limpo = str(nome or "").strip()
        login_limpo = str(login or "").strip()
        senha_val = str(senha or "").strip()
        if not nome_limpo or not login_limpo or not senha_val:
            raise ValueError("Preencha todos os campos.")
        if len(senha_val) < 4:
            raise ValueError("Senha deve ter 4+ caracteres.")
        perfil_ok = self._validar_perfil(perfil or "vendedor")
        return self.db.adicionar_usuario(
            nome_limpo,
            login_limpo,
            senha_val,
            perfil=perfil_ok,
            loja_id=loja_id,
        )

    def atualizar_usuario(
        self,
        user_id: int,
        nome: str,
        perfil: str,
        ativo: int | bool,
        loja_id: int | None = None,
        operador_id: int | None = None,
    ) -> None:
        nome_limpo = str(nome or "").strip()
        if not nome_limpo:
            raise ValueError("Nome é obrigatório.")
        perfil_ok = self._validar_perfil(perfil)
        uid = int(user_id)
        alvo = self._obter_usuario(uid)
        ativo_flag = bool(ativo)

        if operador_id is not None and uid == int(operador_id):
            if not ativo_flag:
                raise PermissionError("Você não pode desativar o próprio usuário.")
            if alvo:
                perfil_atual = str(alvo.get("perfil") or "").strip().lower()
                if _PESO_PERFIL.get(perfil_ok, 0) < _PESO_PERFIL.get(perfil_atual, 0):
                    raise PermissionError("Você não pode rebaixar o próprio perfil.")

        if alvo:
            eh_admin_ativo = (
                str(alvo.get("perfil") or "").strip().lower() == "admin"
                and int(alvo.get("ativo") or 0) == 1
            )
            if eh_admin_ativo and (not ativo_flag or perfil_ok != "admin"):
                if self._contar_admins_ativos() <= 1:
                    raise PermissionError("Não é possível remover ou rebaixar o último administrador ativo.")

        self.db.atualizar_usuario(
            uid,
            nome_limpo,
            perfil_ok,
            1 if ativo_flag else 0,
            loja_id=loja_id,
        )

    def alterar_senha_usuario(self, user_id: int, nova_senha: str) -> None:
        senha_val = str(nova_senha or "").strip()
        if len(senha_val) < 4:
            raise ValueError("Senha deve ter 4+ caracteres.")
        self.db.alterar_senha_usuario(int(user_id), senha_val)

    def remover_usuario(self, user_id: int, operador_id: int | None = None) -> None:
        uid = int(user_id)
        if operador_id is not None and uid == int(operador_id):
            raise PermissionError("Você não pode remover o próprio usuário.")
        alvo = self._obter_usuario(uid)
        if alvo:
            eh_admin_ativo = (
                str(alvo.get("perfil") or "").strip().lower() == "admin"
                and int(alvo.get("ativo") or 0) == 1
            )
            if eh_admin_ativo and self._contar_admins_ativos() <= 1:
                raise PermissionError("Não é possível remover o último administrador ativo.")
        self.db.remover_usuario(uid)

    # ------------------------------------------------------------------
    # Tela SPA "Lojas e Usuários" (ponte do sistema): regras extras sobre o legado
    # ------------------------------------------------------------------

    @staticmethod
    def _proteger_admin(operador_perfil: Any, perfil_alvo: Any) -> None:
        """Só administrador mexe em usuário administrador (evita escalada de privilégio por gerente)."""
        if str(perfil_alvo or "").strip().lower() == "admin" and str(operador_perfil or "").strip().lower() != "admin":
            raise PermissionError("Apenas administradores podem gerenciar usuários administradores.")

    def criar_usuario_da_tela(self, nome: Any, login: Any, senha: Any, perfil: Any, loja_id: int | None, operador_perfil: Any) -> str:
        """Cria o usuário; devolve a mensagem do legado ou levanta ValueError com o motivo da recusa."""
        perfil_ok = self._validar_perfil(perfil or "vendedor")
        self._proteger_admin(operador_perfil, perfil_ok)
        if loja_id is not None and int(loja_id) not in {int(l["id"]) for l in self.listar_lojas()}:
            raise ValueError("Loja não encontrada ou inativa.")
        ok, msg = self.adicionar_usuario(nome, login, senha, perfil_ok, loja_id)
        if not ok:
            raise ValueError(msg)
        return msg

    def desativar_usuario_da_tela(self, user_id: Any, operador_id: int, operador_perfil: Any) -> None:
        alvo = self._obter_usuario(int(user_id))
        if alvo is None:
            raise ValueError("Usuário não encontrado.")
        self._proteger_admin(operador_perfil, alvo.get("perfil"))
        self.remover_usuario(int(user_id), operador_id=operador_id)

    def redefinir_senha_usuario(self, user_id: Any, nova_senha: Any, operador_perfil: Any) -> None:
        """Troca de senha com a mesma política de senha forte da criação (o legado só exigia 4 caracteres)."""
        from services.security import validate_password_strength

        alvo = self._obter_usuario(int(user_id))
        if alvo is None:
            raise ValueError("Usuário não encontrado.")
        self._proteger_admin(operador_perfil, alvo.get("perfil"))
        senha = str(nova_senha or "")
        if not senha.strip():
            raise ValueError("Informe a nova senha.")
        forte, msg = validate_password_strength(senha)
        if not forte:
            raise ValueError(msg)
        self.db.alterar_senha_usuario(int(user_id), senha)

    def desativar_loja_da_tela(self, loja_id: Any, loja_da_sessao: Any) -> None:
        """Desativa a loja, mas nunca a única ativa nem a que a sessão está usando."""
        lojas = self.listar_lojas()
        lid = int(loja_id)
        if lid not in {int(l["id"]) for l in lojas}:
            raise ValueError("Loja não encontrada.")
        if len(lojas) <= 1:
            raise ValueError("Não é possível desativar a única loja ativa.")
        if loja_da_sessao is not None and lid == int(loja_da_sessao):
            raise ValueError("Esta é a loja ativa da sessão. Troque de loja antes de desativá-la.")
        self.remover_loja(lid)
