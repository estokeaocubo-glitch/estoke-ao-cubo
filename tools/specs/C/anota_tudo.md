<!-- Spec gerada por gemini-2.5-pro via FCC e conferida no código: 7 afirmações literais confirmadas, 1 não verificadas. -->
## Origem (arquivo:linhas)
main.py:4783-5064

## Ações do usuário
- Abrir a janela "Anota Tudo" (modal topmost, centralizada, 950x700).
- Preencher formulário à esquerda: Título (obrigatório), Categoria/Tag (opcional, default "Geral"), Descrição (obrigatória).
- Clicar em **Adicionar** para criar nova anotação.
- Clicar em **Limpar** para resetar formulário (limpa campos e estado de edição).
- Pesquisar anotações por texto (título ou descrição) no campo de busca (filtro instantâneo ao digitar).
- Filtrar anotações por categoria via ComboBox (valores carregados dinamicamente do banco).
- Visualizar lista de anotações à direita em cards com: título, tag de categoria colorida, data (dd/mm/yyyy), descrição.
- Clicar em **✏️ Editar** no card: carrega dados no formulário, muda botões para "Salvar Alterações" / "Cancelar", entra em modo edição com controle de concorrência (OCC).
- Clicar em **Salvar Alterações** no modo edição: tenta atualizar com versão lida; em conflito de concorrência exibe erro e cancela.
- Clicar em **✕ Excluir** no card: pede confirmação, remove via service, recarrega lista; se a anotação excluída estava sendo editada, reseta o formulário.
- Fechar a janela (comportamento padrão do CTkToplevel).

## Campos (nome, tipo, obrigatório, padrão)
| Nome | Tipo | Obrigatório | Padrão |
|------|------|-------------|--------|
| titulo | string | Sim | — |
| categoria | string | Não | "Geral" |
| descricao | string | Sim | — |
| usuario_id | integer | Sim (injetado) | `self.current_user["id"]` ou `1` |
| data_registro | date (ISO string) | Sim (gerado) | `datetime.date.today().isoformat()` |
| sonho_id | integer | Apenas edição | — |
| version | integer | Apenas edição | — |

## Validações e mensagens (texto exato das mensagens)
- **Título curto**: "O título deve ter pelo menos 3 caracteres." (title: "Erro de Validação")
- **Descrição curta**: "A descrição deve possuir pelo menos 10 caracteres." (title: "Erro de Validação")
- **Concorrência (edição)**: "Erro de Concorrência: A anotação foi alterada por outro usuário enquanto você a visualizava.\nPor favor, recarregue e tente novamente." (title: "Concorrência Detectada")
- **Erro genérico gravação**: "Falha ao salvar: {e}" (title: "Erro de Gravação")
- **Erro genérico criação/atualização**: "Erro: {ex}" (title: "Erro")
- **Confirmação exclusão**: "Deseja realmente excluir a anotação '{anot['titulo']}'?" (title: "Confirmar Exclusão")
- **Erro ao deletar**: "Não foi possível excluir: {e}" (title: "Erro ao Deletar")
- **Sucesso criação**: "Anotação criada!" (title: "Sucesso")
- **Sucesso atualização**: "Anotação atualizada!" (title: "Sucesso")
- **Sucesso exclusão**: "Anotação excluída!" (title: "Sucesso")
- **Lista vazia (filtro)**: "Nenhuma anotação encontrada." (label no scroll)

## Permissões
- A janela só é aberta se houver `self.current_user` (fallback `id=1`).
- `usuario_id` é passado em todas as chamadas de service (`adicionar_sonho`, `editar_sonho`, `remover_sonho`).
- O service `sonhos_service` é responsável por impor ownership/permissão (não há verificação local além de passar o ID).

## Efeitos no banco (qual método de db/service é chamado e com quais argumentos)
| Operação | Service / Método | Argumentos |
|----------|------------------|------------|
| Listar | `self.sonhos_service.listar_sonhos()` | (nenhum) → retorna lista de dicts com chaves: `id`, `titulo`, `descricao`, `categoria`, `data_registro`, `version` |
| Criar | `self.sonhos_service.adicionar_sonho(dados)` | `dados = {"usuario_id": int, "titulo": str, "descricao": str, "categoria": str, "data_registro": str (ISO)}` |
| Atualizar (OCC) | `self.sonhos_service.editar_sonho(sonho_id, dados_input, versao_lida, usuario_requisitor_id)` | `sonho_id=int`, `dados_input=dict` (mesmo schema de criação), `versao_lida=int`, `usuario_requisitor_id=int`; levanta `DreamConcurrencyError` se versão divergir |
| Excluir | `self.sonhos_service.remover_sonho(anot_id, usuario_id)` | `anot_id=int`, `usuario_id=int` |

## Casos-limite
- Usuário não logado (`self.current_user` None) → `usuario_id = 1` (fallback hardcoded).
- Categoria vazia no salvamento → default "Geral".
- Edição concorrente: `DreamConcurrencyError` capturado, mensagem exibida, formulário **não** resetado, lista **não** recarregada (usuário deve recarregar manualmente).
- Exclusão de anotação que está sendo editada: `resetar_formulario()` chamado antes de recarregar lista.
- Filtro de categorias no ComboBox: populado dinamicamente com categorias distintas do cache carregado (`listar_sonhos`); inclui "Todas as Categorias".
- Busca case-insensitive em título e descrição.
- Data de registro armazenada como ISO (`YYYY-MM-DD`), exibida como `DD/MM/YYYY`.
- Tags de categoria com cores fixas por palavra-chave (financeiro/gasto/saldo = verde; estoque/produtos/kits = laranja; clientes/fidelidade/vendedores = roxo; demais = azul).
- Janela `-topmost` True; centralização via `update_idletasks` + geometria calculada.

## Afirmações verificáveis
- L4785 | `window = ctk.CTkToplevel(self)` | prova que a janela é um Toplevel filho da instância principal
- L4813 | `usuario_id = self.current_user["id"] if self.current_user else 1` | prova o fallback de usuário para id 1 quando não logado
- L4861 | `if not titulo or len(titulo) < 3:` | prova validação mínima de 3 caracteres no título
- L4864 | `if not descricao or len(descricao) < 10:` | prova validação mínima de 10 caracteres na descrição
- L4881 | `self.sonhos_service.editar_sonho(` | prova chamada de edição com assinatura OCC (sonho_id, dados_input, versao_lida, usuario_requisitor_id)
- L4901 | `self.sonhos_service.adicionar_sonho(dados)` | prova chamada de criação passando dicionário com usuário, título, descrição, categoria, data
- L4946 | `anotacoes_cache = self.sonhos_service.listar_sonhos()` | prova carregamento inicial da lista via service sem parâmetros  **(não verificado: trecho não encontrado nessa linha)**
- L5027 | `self.sonhos_service.remover_sonho(anot["id"], usuario_id)` | prova exclusão exigindo id da anotação e id do usuário logado
