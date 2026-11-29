<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
- main.py:8441-8444
- views/compras_view.py:19-268

## Ações do usuário
- Abrir a tela "Sugestão Inteligente de Compras (Giro 30/60/90d)" via `open_sugestao_compras_dialog`.
- Selecionar janela de análise: "30 dias", "60 dias" ou "90 dias" (SegmentedButton).
- Alterar **Cobertura (dias)**: campo numérico (padrão 15, mínimo 1).
- Alterar **Lead Time (dias)**: campo numérico (padrão 7, mínimo 1).
- Clicar em **Recalcular** (ou alterar a janela) para disparar cálculo assíncrono.
- Clicar em **Exportar PDF** → escolher caminho → gerar relatório em background.
- Clicar em **Enviar Pedido WhatsApp (Fornecedor)** → agrupar itens por fornecedor → enfileirar mensagens no Outbox (se houver telefone) ou copiar prévia para área de transferência (se sem telefone).

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| Janela (dias) | Enum ("30 dias", "60 dias", "90 dias") | Sim (UI) | "30 dias" |
| Cobertura (dias) | Inteiro ≥ 1 | Sim (UI) | 15 |
| Lead Time (dias) | Inteiro ≥ 1 | Sim (UI) | 7 |

## Validações e mensagens (texto exato das mensagens)
- **Entrada inválida Cobertura/Lead**: fallback silencioso para padrão (15 / 7) e mínimo 1 (código `_ler_parametros` linhas 129-136).
- **Exportar PDF sem itens**: `messagebox.showinfo("Lista Vazia", "Não há itens com necessidade de compra no momento.", parent=self)` (linha 192).
- **PDF gerado com sucesso**: `messagebox.showinfo("PDF Gerado", f"Relatório de compras salvo em:\n{res}", parent=self)` (linha 217).
- **Erro ao gerar PDF**: `messagebox.showerror("Erro", f"Falha ao gerar PDF: {res}", parent=self)` (linha 219).
- **Enviar WhatsApp sem itens**: `messagebox.showinfo("Lista Vazia", "Não há itens para enviar pedido.", parent=self)` (linha 227).
- **Pedidos enfileirados**: `messagebox.showinfo("Pedidos na Fila Outbox", f"{enfileirados} pedido(s) colocado(s) na fila Outbox para envio via WhatsApp!", parent=self)` (linhas 252-256).
- **Fornecedores sem telefone**: `messagebox.showinfo("Fornecedores Sem Telefone", f"{len(sem_tel)} grupo(s) sem telefone cadastrado foram copiados para a área de transferência.\n\n{preview_txt[:700]}", parent=self)` (linhas 264-267).

## Permissões
- Não há verificações de permissão explícitas no trecho fornecido. A tela herda de `BaseDialog` e exige instância `app` com `db` e `outbox_service` opcional.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. `compras_service.calcular_sugestao_compras(janela_dias=int, dias_cobertura=int, lead_time_padrao=int, apenas_necessarios=True)` → `list[dict]` (linhas 145-150).
2. `compras_service.exportar_pdf_compras(sugestoes_atuais=list[dict], path=str, janela_dias=int, dias_cobertura=int)` → `tuple[bool, str]` (linhas 206-211).
3. `compras_service.agrupar_por_fornecedor(sugestoes_atuais=list[dict])` → `list[dict]` (linha 230).
4. `compras_service.formatar_pedido_whatsapp(grupo=dict)` → `str` (linha 237).
5. `outbox_service.enfileirar("whatsapp", {"telefone": str, "mensagem": str, "metadata": {"origem": "sugestao_compras", "fornecedor": str}})` (linhas 239-246).

## Casos-limite
- Janela de análise vazia/nula → default "30 dias" via `or "30 dias"` (linha 127).
- Cobertura/Lead não numéricos ou vazios → fallback 15/7 e `max(1, valor)` (linhas 129-136).
- Thread finaliza após janela destruída → `if not self.winfo_exists(): return` (linhas 153-154, 213-215).
- Lista de sugestões vazia → tree vazio, resumo "0 produto(s) ...", botões Exportar/Enviar bloqueados com info.
- `outbox_service` ausente no `app` → `getattr(self.app, "outbox_service", None)` retorna `None`; fornecedores vão para lista `sem_tel` (linhas 231, 238).
- Prévia de mensagens sem telefone limitada a 3 grupos e 700 caracteres no `messagebox` (linhas 258, 266).
- Cópia para clipboard pode falhar silenciosamente (`try/except` vazio, linhas 259-263).

## Afirmações verificáveis
- L26 | `super().__init__(app, title="Sugestão Inteligente de Compras (Giro 30/60/90d)", geometry="1020x640", topmost=True)` | Prova título, geometria e janela topmost da dialog
- L47 | `values=["30 dias", "60 dias", "90 dias"],` | Prova opções fixas do seletor de janela de análise
- L50 | `self.seg_janela.set("30 dias")` | Prova valor padrão inicial do seletor de janela
- L55 | `self.entry_cobertura.insert(0, "15")` | Prova valor padrão do campo Cobertura (dias)
- L60 | `self.entry_lead.insert(0, "7")` | Prova valor padrão do campo Lead Time (dias)
- L145 | `itens = self.compras_service.calcular_sugestao_compras(` | Prova chamada do service com parâmetros de giro e cobertura
- L192 | `messagebox.showinfo("Lista Vazia", "Não há itens com necessidade de compra no momento.", parent=self)` | Prova mensagem exata ao exportar PDF sem itens
- L239 | `outbox.enfileirar(` | Prova enfileiramento de mensagem WhatsApp no Outbox service
