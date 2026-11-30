# Pedidos da Frente B para o integrador

Métodos novos em `database.py`, migrações ou mudanças em arquivos congelados. Um item por pedido: o quê, por quê, assinatura proposta e o stub usado enquanto isso.

## 1. [ATENDIDO pelo integrador] `tests/test_bridge_contrato.py`: matriz de métodos "protegidos" não comporta métodos de mixin
- **O quê:** `test_matriz_protegidos_sem_login_e_por_perfil` exige `set(chamadas) == {métodos @requer_permissao}`; qualquer método de `bridge/fachada_*.py` decorado com `@requer_permissao` quebra o teste (arquivo fora do manifesto).
- **Por quê:** o portão da Frente B inclui esse teste verde a cada tela.
- **Stub usado:** `bridge/fachada_financeiro.py` define `_exige(chave)`: reaproveita `requer_permissao(chave)` (mesma checagem RBAC e mesmo `PERMISSION_DENIED`) e só troca `_bridge_access` para `"autenticado"`, mantendo a chave em `_bridge_permissao`. Nenhum acesso foi afrouxado e `tests/frente_b` prova NOT_AUTHENTICATED/PERMISSION_DENIED de cada método.
- **Proposta:** o integrador estende a matriz (ou passa a iterar só `EstokeBridge.__dict__`) e troca `_exige(...)` por `requer_permissao(...)` direto (busca e troca simples).

## 2. [ATENDIDO pelo integrador] `web/dev/mock-bridge.js`: `get_sidebar_menu` do mock usa `acao = slugify(texto)`
- **O quê:** no preview, o item "SALDO" sai com `acao: "saldo"`, mas a SPA real recebe `saldo_dialog` (`BOTAO_ACAO_MAP`). As telas de sidebar registram pela ação real.
- **Stub usado:** `web/dev/mock/financeiro.js` embrulha `get_sidebar_menu` e troca a `acao` de SALDO/GASTOS/CONTAS PAGAR pela real.
- **Proposta:** `menuParaPerfil()` do mock-bridge usar a mesma tabela de `BOTAO_ACAO_MAP` (ou `acao` explícita por item) para todas as frentes.

## 3. [ATENDIDO na F8a] `database.py`: `contas_receber`, `clientes` e `historico` sem `loja_id`
- **Atendimento (F8a):** migração v13 criou `loja_id` em `contas_receber` (herdada da venda quando a descrição traz "Venda PDV #id"; senão loja padrão) e `historico` (loja padrão no legado), com índices. Filtros opcionais em `listar_fiados`, `total_fiado_pendente` e `listar_historico`; a tela RELATÓRIO (Fiados, Histórico e KPI) filtra pela loja da sessão e o aviso "Todas as lojas" saiu. `clientes` ficou GLOBAL por decisão L6.
- **O quê:** migração com `loja_id` em `contas_receber` (herdando da venda/cliente), `clientes` e `historico`, mais filtro opcional por loja em `listar_fiados`, `total_fiado_pendente` e `listar_historico`.
- **Por quê:** no RELATÓRIO as abas Fiados e Histórico (e o KPI "Fiados Pendentes") mostram dados de todas as lojas, como no legado; os demais números já são filtrados pela loja da sessão.
- **Stub usado:** `RelatorioTelaService` consulta essas tabelas sem filtro de loja e a tela avisa "Todas as lojas" no KPI de fiados.

## 4. `database.py`: consultas de relatório que ignoram `loja_id` e pacote do contador
- **O quê:** `lucro_por_periodo`, `ranking_produtos_vendidos`, `ranking_produtos_por_lucro`, `curva_abc`, `vendas_por_dia`, `comparativo_mensal`, `vendas_por_forma_pagamento`, `produtos_abaixo_estoque_minimo` e `exportar_pacote_contador(mes_ano, destino_zip_path)` não recebem `loja_id`.
- **Por quê:** o ZIP do contador mistura vendas, entradas, gastos e XMLs de todas as lojas (o operador de uma loja exporta dados das outras).
- **Assinatura proposta:** `exportar_pacote_contador(mes_ano=None, destino_zip_path=None, loja_id=None)` filtrando vendas/entradas/gastos/serviços por `(loja_id = ? OR loja_id IS NULL)`; idem `loja_id=None` nas demais.
- **Stub usado:** as consultas de números foram refeitas em SQL no `RelatorioTelaService` com a loja da sessão; o pacote ainda chama o `Database` sem filtro.

## 5. Envio da cobrança de fiado por WhatsApp
- **WhatsApp: adiado para depois do beta (decisão do Brian, 30/11).**
- **O quê:** método/serviço do integrador que enfileire na Outbox a mensagem gerada por `relatorio_fiado_cobranca` (texto + PIX), com metadata `{"origem": "cobranca_fiado"}`, como o legado fazia via `_enviar_whatsapp_resiliente`.
- **Stub usado:** a tela só gera e copia o texto e o PIX copia e cola (sem rede e sem enfileirar).

## 6. `web/dev/mock-bridge.js`: sem `pdv_cancelar_venda`
- **O quê:** o mock não define `pdv_cancelar_venda(transacao_id, motivo, grant_id)`, que a aba Vendas do RELATÓRIO usa para cancelar.
- **Stub usado:** `web/dev/mock/financeiro.js` define o método só quando o mock-bridge ainda não o tem. Quando o integrador adicionar o dele, o stub deixa de valer sozinho.
