<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 9 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:7560-7695 (open_mesas_manager) · main.py:7697-7704 (_abrir_comanda_mesa)

## Ações do usuário
- Visualizar mapa de mesas agrupadas por área com status colorido (Livre/Ocupada/Reservada)
- Criar novas mesas informando quantidade, capacidade (lugares) e área
- Atualizar a lista de mesas automaticamente após criação/remoção
- Abrir comanda para mesa com status "livre" (botão "Abrir")
- Visualizar comanda de mesa com status "ocupada" (botão "Ver")
- Remover mesa (qualquer status) mediante confirmação
- Fechar a janela de gestão

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| qtd | integer | Sim | 1 (fallback se inválido) |
| cap | integer | Sim | 4 (fallback se inválido) |
| area | string (enum) | Sim | "Salão" |
| loja_id | integer (contexto) | Sim | current_user.loja_id |

## Validações e mensagens (texto exato das mensagens)
- **Erro conversão quantidade**: `ValueError` silencioso → assume `qtd = 1` (linha 7598)
- **Erro conversão capacidade**: `ValueError` silencioso → assume `cap = 4` (linha 7602)
- **Erro service criar_mesas**: `messagebox.showerror("Erro", str(err))` (linha 7610)
- **Sucesso criação**: `messagebox.showinfo("Sucesso", f"{criadas} mesa(s) criada(s).")` (linha 7607)
- **Confirmação remoção**: `messagebox.askyesno("Confirmar", "Remover esta mesa?")` (linha 7687)
- **Lista vazia**: "Nenhuma mesa cadastrada.\nUse o botão '+ Criar' acima." (linha 7632-7633)

## Permissões
- Requer `self.current_user` com `loja_id` definido (linhas 7604, 7629, 7700)
- Janela `-topmost` True (linha 7668) — comportamento de UI, não permissão funcional

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
| Ação | Serviço / Método | Argumentos |
|------|------------------|------------|
| Listar mesas | `RestauranteService.listar_mesas` | `loja_id` |
| Criar mesas | `RestauranteService.criar_mesas` | `qtd`, `cap`, `area`, `loja_id` |
| Remover mesa | `RestauranteService.remover_mesa` | `mid` (mesa['id']) |
| Abrir comanda | `RestauranteService.abrir_comanda` | `mesa_id`, `tipo_atendimento="mesa"`, `loja_id` |

## Casos-limite
- `e_qtd` ou `e_cap` vazios/não numéricos → fallback silencioso (1 e 4)
- `mesa.get('area')` None → default "Salão" (linha 7639)
- Status desconhecido no mapeamento de cores → cor `#888` (linha 7655)
- Lista de mesas vazia → exibe label informativo e retorna (linha 7631-7634)
- `self.current_user` None → `loja_id` None passado ao service (linhas 7604, 7629, 7700)
- `_del_mesa` captura `mid` por default argument no closure (linha 7686)
- `_refresh` destrói todos os widgets do scrollable frame antes de reconstruir (linha 7627-7628)
- `self._refresh_mesas` exposto como atributo da instância (linha 7694)

## Afirmações verificáveis
- `L7565` | `window = ctk.CTkToplevel(self)` | Janela é Toplevel modal-like com parent self
- `L7568` | `window.attributes("-topmost", True)` | Janela fica sempre no topo
- `L7583` | `e_qtd = ctk.CTkEntry(add_f, width=50, placeholder_text="5")` | Campo quantidade com placeholder 5
- `L7589` | `combo_area = ctk.CTkComboBox(add_f, values=["Salão", "Varanda", "Área Externa", "VIP", "Balcão"],` | Áreas fixas no combo readonly
- `L7591` | `combo_area.set("Salão")` | Área default Salão
- `L7606` | `criadas = rest_svc.criar_mesas(qtd, cap, area, loja_id=loja_id)` | Service cria mesas com parâmetros coletados
- `L7630` | `mesas = rest_svc.listar_mesas(loja_id=loja_id)` | Lista mesas filtradas por loja
- `L7687` | `if messagebox.askyesno("Confirmar", "Remover esta mesa?", parent=window):` | Confirmação antes de remover
- `L7701` | `comanda_id = RestauranteService(self.db).abrir_comanda(mesa_id=mesa['id'], tipo_atendimento="mesa", loja_id=loja_id)` | Abre comanda tipo mesa ao clicar Abrir
