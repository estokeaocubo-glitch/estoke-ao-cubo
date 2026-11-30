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
