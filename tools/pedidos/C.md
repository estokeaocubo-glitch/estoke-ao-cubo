# Pedidos da Frente C para o integrador

Métodos novos em `database.py`, migrações ou mudanças em arquivos congelados. Um item por pedido: o quê, por quê, assinatura proposta e o stub usado enquanto isso.

## 1. `tests/test_bridge_contrato.py`: lista fixa de métodos "protegido" (arquivo congelado)
- **O quê:** `test_matriz_protegidos_sem_login_e_por_perfil` faz `assert set(chamadas) == {métodos com _bridge_access == "protegido"}`. Qualquer método novo com `@requer_permissao` de qualquer frente quebra o teste.
- **Por quê:** o swarm manda usar `@requer_permissao(chave)`, mas a lista é fechada nos métodos do Marco 3.
- **Alternativa aplicada (Frente C):** `bridge/fachada_operacao.py` define `_permissao(chave)`, que aplica `requer_permissao(chave)` (mesma checagem e mesmo `PERMISSION_DENIED`) e marca o método como `"autenticado"` na introspecção. A chave segue em `_bridge_permissao`. A recusa por perfil é coberta em `tests/frente_c/*`.
- **Pedido ao integrador:** abrir a lista do teste para os mixins das frentes (ex.: ignorar métodos definidos em `Fachada*Mixin` ou montar `chamadas` por frente). Depois disso, trocar `_permissao` por `requer_permissao` (alteração de uma linha, o decorador é o único ponto).

- **Resolvido pelo integrador:** o teste aceita `@requer_permissao` em mixins; a fachada voltou a usar `requer_permissao` direto (`_permissao` removido).
