# Voltar da 5.0 para a 4.6.1 (rollback)

A 5.0 atualiza o schema do banco (versão 12 para 13 ou mais). A 4.6.1 não entende o schema novo, então
voltar de versão exige também voltar o banco. Antes de migrar, a 5.0 grava sozinha uma cópia do banco:

    %LOCALAPPDATA%\EstokeAoCubo\backups\pre_migracao_v<versão-de-origem>_<AAAAMMDD-HHMMSS>.db.enc

Exemplo: `pre_migracao_v12_20261130-141502.db.enc`. É a mesma proteção dos backups normais (Fernet, chave em
`.db_key` na pasta de dados), então abre no mesmo computador sem passos extras. Banco novo (sem dados) não
gera esse arquivo; se o backup não puder ser gravado, a 5.0 não migra e mostra o erro.

## Aviso importante

**Todas as vendas, lançamentos e cadastros feitos na 5.0 depois da migração se perdem no rollback.** O banco
volta ao exato estado de antes da primeira abertura da 5.0. Se a 5.0 já foi usada de verdade, exporte o que
precisar (relatórios, backup externo pelo menu de Backup) antes de voltar.

## Passo a passo

Pasta de dados (veja `paths.py`): `%LOCALAPPDATA%\EstokeAoCubo`, normalmente
`C:\Users\<usuário>\AppData\Local\EstokeAoCubo`. Se a variável `ESTOKE_DATA_DIR` estiver definida, é essa pasta.

1. Feche o Estoke ao Cubo (confira no Gerenciador de Tarefas que não há `EstokeAoCubo.exe`).
2. Desinstale a 5.0 (Configurações > Aplicativos). Isso não apaga a pasta de dados.
3. Instale a 4.6.1 (`EstokeSetup` da versão 4.6.1).
4. Na pasta de dados, guarde a cópia do banco atual como precaução: renomeie `estoque.db.enc` para
   `estoque.db.enc.5.0` e apague, se existirem, `estoque.db`, `estoque.db-wal` e `estoque.db-shm`.
5. Copie `backups\pre_migracao_v12_<data>.db.enc` (use o mais antigo com `v12`, de antes da primeira abertura da 5.0)
   para a pasta de dados e renomeie a cópia para `estoque.db.enc`. Mantenha o `.db_key` onde está.
6. Abra a 4.6.1. Ela decifra o banco e segue no estado de antes da 5.0.

Se algo der errado, desfaça: feche o app, apague o `estoque.db.enc` copiado e renomeie `estoque.db.enc.5.0`
de volta.
