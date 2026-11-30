# Pedidos da Frente C para o integrador

Métodos novos em `database.py`, migrações ou mudanças em arquivos congelados. Um item por pedido: o quê, por quê, assinatura proposta e o stub usado enquanto isso.

## 1. `tests/test_bridge_contrato.py`: lista fixa de métodos "protegido" (arquivo congelado)
- **O quê:** `test_matriz_protegidos_sem_login_e_por_perfil` faz `assert set(chamadas) == {métodos com _bridge_access == "protegido"}`. Qualquer método novo com `@requer_permissao` de qualquer frente quebra o teste.
- **Por quê:** o swarm manda usar `@requer_permissao(chave)`, mas a lista é fechada nos métodos do Marco 3.
- **Alternativa aplicada (Frente C):** `bridge/fachada_operacao.py` define `_permissao(chave)`, que aplica `requer_permissao(chave)` (mesma checagem e mesmo `PERMISSION_DENIED`) e marca o método como `"autenticado"` na introspecção. A chave segue em `_bridge_permissao`. A recusa por perfil é coberta em `tests/frente_c/*`.
- **Pedido ao integrador:** abrir a lista do teste para os mixins das frentes (ex.: ignorar métodos definidos em `Fachada*Mixin` ou montar `chamadas` por frente). Depois disso, trocar `_permissao` por `requer_permissao` (alteração de uma linha, o decorador é o único ponto).

- **Resolvido pelo integrador:** o teste aceita `@requer_permissao` em mixins; a fachada voltou a usar `requer_permissao` direto (`_permissao` removido).

## 2. [ATENDIDO na F8a] Reinício do app depois de restaurar backup (main.py / app_desktop.py, congelados)
- **Atendimento (F8a):** `reinicio.py` encerra em ordem (jobs, workers, monitor, `db.close`), libera o lock de instância única, relança com `subprocess.Popen` (congelado: só `sys.executable`) e fecha a janela. `config_backup_restaurar` agenda o reinício só no app real (`bridge._habilitar_reinicio` em `app_desktop`), mantém a confirmação dupla e devolve `reiniciando: true`; a SPA mostra "Reiniciando…".
- **O quê:** o legado fecha o app após `db.restaurar_backup` (`_on_closing(confirmar=False)`). A ponte NÃO fecha a janela: `config_backup_restaurar` devolve `{mensagem, reabrir: true}` e emite `config_changed {dominio: "backup", acao: "restaurado"}`. A tela mostra o aviso "feche e abra o Estoke novamente".
- **Pedido ao integrador:** ligar o encerramento/reinício controlado do app ao evento `config_changed` (dominio `backup`) ou ao retorno `reabrir`.
- **Stub:** só o aviso na tela.

## 3. Restaurar backup de arquivo externo: tipo de seletor "backup" (bridge/arquivos_bridge.py, congelado)
- **O quê:** `TIPOS_ARQUIVO` não tem filtro para `.db.enc`/`.db`. Hoje a Config restaura apenas backups da lista interna (por nome validado contra `db.listar_backups()`, nunca por caminho).
- **Pedido:** adicionar `"backup": "Backup do Estoke (*.enc;*.db)"`; a Frente C passa a aceitar `resolver(id, "arquivo")` em `config_backup_restaurar`.

## 4. Aba "API Mobile" da Config adiada (QR de pareamento)
- **O quê:** o legado gera QR com `api_server.criar_sessao_pareamento(user, ip_local)` (instância do app, `main.py`) e o payload contém token de sessão. A ponte não tem acesso ao `api_server` e o token não pode voltar ao JS.
- **Pedido:** expor `EstokeBridge._api_server` (ou método do app) e definir se a ponte devolve só a imagem do QR (PNG em data URL, sem o payload em texto).
- **Stub:** aba não existe na SPA.

## 5. Menu real sem item para Lojas e Usuários (services/nicho_service.py, fora do manifesto)
- **O quê:** no legado a tela abre pela CONFIG; na SPA a Config tem a aba "Lojas e Usuários". A ação `lojas_usuarios_dialog` está registrada (o mock do preview adiciona o item "LOJAS E USUÁRIOS" ao menu para o smoke).
- **Pedido:** se quiserem item próprio no menu, mapear `"LOJAS E USUÁRIOS" -> "lojas_usuarios_dialog"` em `BOTAO_ACAO_MAP` com permissão `ver_config`.

## 6. Menu não reflete o novo tipo de negócio sem recarregar
- **O quê:** `config_nicho_salvar` grava `set_business_type` e emite `config_changed {dominio: "nicho"}`; o shell (`web/js/pages/shell.js`, congelado) não escuta esse evento.
- **Pedido:** recarregar bootstrap/menu ao receber `config_changed` com `dominio == "nicho"`.

## 7. TEF na comanda
- **TEF na comanda: adiado para depois do beta.**
- **O quê:** fechar comanda com cartão pela maquininha (TEF/Point) dentro da tela de comandas, hoje fora do escopo (a comanda fecha pelo PDV).
