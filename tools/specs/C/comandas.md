<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 8 afirmações literais confirmadas, 0 não verificadas. -->
## Origem (arquivo:linhas)
main.py:7717-7816

## Ações do usuário
- Abrir o diálogo principal de comandas (janela modal 900x650, always-on-top).
- Clicar nos botões de nova comanda: "🪑 Balcão", "🛵 Delivery" ou "📦 Retirada" → invoca `_nova_comanda_sem_mesa(tipo_lower, window, _refresh)`.
- Alternar entre as abas "Abertas" e "Histórico".
- Na aba "Abertas": visualizar lista de cards com dados da comanda (tipo, nº, mesa, cliente, abertura, garçom, total).
- Clicar em "Editar" num card → abre editor da comanda (`_open_comanda_editor`) e agenda refresh após 300 ms.
- Clicar em "Fechar" num card → abre diálogo de fechamento (`_fechar_comanda_dialog`) e agenda refresh após 500 ms.
- Na aba "Histórico": visualizar lista de últimos 30 registros (id, mesa/tipo, data, cliente, total, status colorido).

## Campos (nome, tipo, obrigatório, padrão)
| nome | tipo | obrigatório | padrão |
|------|------|-------------|--------|
| tipo_atendimento (botão nova comanda) | string (enum: "balcao", "delivery", "retirada") | sim | — |
| comanda_id (ações editar/fechar) | integer | sim | — |
| loja_id (filtro de listagem) | integer | não (depende de current_user) | None |
| limite_historico | integer | sim (fixo no código) | 30 |

## Validações e mensagens (texto exato das mensagens)
- "Nenhuma comanda aberta." — exibida quando `listar_comandas_abertas` retorna lista vazia.
- "Nenhum registro." — exibida quando `listar_comandas_historico` retorna lista vazia.
- Formatação de mesa: só mostra " — Mesa N" se `mesa_numero` não for nulo e não for NaN.
- Formatação de data/hora: `str(c['data_abertura'])[:16].replace('T', ' ')` (corta em "YYYY-MM-DD HH:MM").
- Total formatado com duas casas decimais: `R$ {c['total']:.2f}`.

## Permissões
- O diálogo filtra comandas pelo `loja_id` do usuário logado (`self.current_user.get("loja_id")`).
- Se `self.current_user` for None, `loja_id` passa como None para os serviços (sem filtro de loja).
- Não há verificação de roles/perfis além da posse de `current_user`.

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
- `RestauranteService.listar_comandas_abertas(loja_id=loja_id)` — chamado no `_refresh` da aba Abertas.
- `RestauranteService.listar_comandas_historico(30, loja_id=loja_hist)` — chamado uma vez ao montar a aba Histórico.
- `self._nova_comanda_sem_mesa(tipo_lower, window, _refresh)` — chamado ao clicar nos botões de nova comanda (método interno, não mostrado no trecho).
- `self._open_comanda_editor(comanda_id)` — chamado ao clicar "Editar" (método interno).
- `self._fechar_comanda_dialog(comanda_id)` — chamado ao clicar "Fechar" (método interno).

## Casos-limite
- `current_user` ausente → `loja_id = None` (listagem global).
- `mesa_numero` nulo ou NaN → suprime trecho "Mesa N" no card.
- Lista de comandas abertas vazia → mostra label "Nenhuma comanda aberta.".
- Lista de histórico vazia → mostra label "Nenhum registro.".
- `data_abertura` pode vir em formato ISO com 'T'; código assume string e fatia primeiros 16 caracteres.
- Refresh assíncrono via `window.after` com tempos diferentes (300 ms para editar, 500 ms para fechar).

## Afirmações verificáveis
- L7722 | `window = ctk.CTkToplevel(self)` | prova que o diálogo é uma janela de nível superior (modal) filha da janela principal
- L7757 | `for w in scroll_abertas.winfo_children():` | prova que o refresh destrói todos os widgets filhos antes de reconstruir a lista
- L7760 | `abertas = rest_svc.listar_comandas_abertas(loja_id=loja_id)` | prova que a listagem de comandas abertas usa o service com filtro de loja
- L7775 | `mesa_txt = f" — Mesa {int(mesa_num)}" if (mesa_num is not None and not pd.isna(mesa_num)) else ""` | prova que o número da mesa só aparece quando existe e não é NaN
- L7789 | `command=lambda cid=c['id']: [self._open_comanda_editor(cid), window.after(300, _refresh)]` | prova que o botão Editar abre o editor e agenda refresh após 300 ms
- L7793 | `command=lambda cid=c['id']: [self._fechar_comanda_dialog(cid), window.after(500, _refresh)]` | prova que o botão Fechar abre o diálogo de fechamento e agenda refresh após 500 ms
- L7802 | `hist = rest_svc.listar_comandas_historico(30, loja_id=loja_hist)` | prova que o histórico busca os últimos 30 registros filtrados por loja
- L7809 | `status_cor = "#28a745" if c['status'] == 'fechada' else ("#FFD93D" if c['status'] == 'aberta' else "#FF6B6B")` | prova que a cor do badge de status varia conforme valor do campo status
