<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:6379-6480

## Ações do usuário
1. Abrir o diálogo "Produção Diária" (janela modal 700x550, sempre no topo).
2. Selecionar uma "Ficha Técnica" em um ComboBox readonly (populado via `db.listar_fichas_tecnicas` filtrado pelo `loja_id` do usuário logado).
3. Visualizar automaticamente a lista de insumos necessários por lote (nome, quantidade, unidade, estoque atual) ao trocar a ficha selecionada.
4. Informar "Quantidade a Produzir" (campo texto livre, placeholder "Ex: 50").
5. Informar "Observação" opcional (campo texto livre).
6. Clicar no botão "PRODUZIR" para registrar a produção.
7. Visualizar "Histórico de Produções (últimos 30 dias)" em lista rolável (data, ficha, quantidade, produto, observação).
8. Fechar a janela (comportamento padrão de Toplevel).

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| Ficha Técnica | Seleção única (ComboBox readonly) | Sim | — |
| Quantidade a Produzir | Texto (numérico esperado) | Sim | "" (placeholder "Ex: 50") |
| Observação | Texto livre | Não | "" (placeholder "(opcional)") |

## Validações e mensagens (texto exato das mensagens)
- **Erro de valor (ValueError vindo do service):** Título "Erro", corpo = `str(e)` (exibido via `messagebox.showerror`).
- **Sucesso:** Título "Sucesso", corpo = mensagem retornada por `ProducaoService.produzir` (exibido via `messagebox.showinfo`).
- **Sem fichas cadastradas:** ComboBox exibe `"(nenhuma ficha cadastrada)"` e `_on_ficha_change` não encontra ID em `fichas_map`, logo não mostra insumos.
- **Histórico vazio:** Label "Nenhuma produção registrada.".

## Permissões
- Acesso restrito ao `loja_id` do `self.current_user` (linhas 6398, 6442, 6467). Se não houver usuário logado, `loja_id` é `None`.
- Não há verificação de roles/perfis explícita no trecho; assume-se que a abertura do dialog já foi autorizada.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
1. `self.db.listar_fichas_tecnicas(loja_id=loja_prod)` — carrega fichas para o ComboBox (linha 6399).
2. `self.db.get_ficha_tecnica_itens(fid)` — carrega insumos da ficha selecionada para exibição (linha 6419).
3. `ProducaoService(self.db).produzir(ficha_id, qtd_str, obs_str, loja_id=loja_id)` — registra a produção, desconta insumos, cria produto acabado (linha 6444-6445).
   - `ficha_id`: `fichas_map.get(sel)` (int ou None).
   - `qtd_str`: `e_qtd_prod.get()` (string).
   - `obs_str`: `e_obs_prod.get()` (string).
   - `loja_id`: `self.current_user.get("loja_id")`.
4. `self.db.listar_producoes(30, loja_id=loja_id)` — recarrega histórico após sucesso (linha 6468).
5. `self.refresh_dashboard()` — atualiza dashboard principal (linha 6452).

## Casos-limite
- Usuário sem `loja_id` (None): consultas recebem `loja_id=None`.
- Nenhuma ficha técnica cadastrada: ComboBox mostra apenas `"(nenhuma ficha cadastrada)"`; botão "PRODUZIR" tenta chamar service com `ficha_id=None`, gerando `ValueError` no service.
- Quantidade inválida (não numérica, vazia, negativa): validação delegada ao `ProducaoService.produzir` (lança `ValueError`).
- Ficha técnica sem itens: área de insumos fica vazia (linha 6427).
- Observação vazia: string vazia passada ao service.
- Falha de banco/regra no service: exceção `ValueError` capturada, mensagem mostrada, dialog permanece aberto, campos não limpam.
- Sucesso: campo quantidade limpo (`e_qtd_prod.delete(0, "end")`), histórico e dashboard recarregados.

## Afirmações verificáveis
- L6381 | `window = ctk.CTkToplevel(self)` | Cria janela modal filha da janela principal
- L6384 | `window.attributes("-topmost", True)` | Mantém a janela sempre acima das demais
- L6398 | `loja_prod = self.current_user.get("loja_id") if self.current_user else None` | Obtém loja do usuário logado para filtrar fichas
- L6399 | `df_fichas = self.db.listar_fichas_tecnicas(loja_id=loja_prod)` | Busca fichas técnicas no banco filtradas por loja
- L6409 | `combo_ficha = ctk.CTkComboBox(prod_card, values=fichas_names if fichas_names else ["(nenhuma ficha cadastrada)"], state="readonly")` | ComboBox readonly com fallback quando não há fichas
- L6419 | `df_itens = self.db.get_ficha_tecnica_itens(fid)` | Carrega itens da ficha selecionada para mostrar insumos
- L6444 | `msg = ProducaoService(self.db).produzir(` | Chama service de produção com parâmetros coletados na tela
- L6468 | `df_prod = self.db.listar_producoes(30, loja_id=loja_id)` | Recarrega histórico dos últimos 30 dias após registrar produção
