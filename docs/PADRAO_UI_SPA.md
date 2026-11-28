# Padrão Visual e Interativo da SPA — Estoke ao Cubo v2.0

Todas as frentes do Marco 3 (parte 2) e do Marco 4 devem seguir estritamente este documento.

## 1. Paleta e temas
- Usar exclusivamente as variáveis de `web/styles/tokens.css`:
  - **Claro:** canvas `#F0F0F5`, sólido `#FFFFFF`, texto `#001D39` / `#4A607A`, acento CTA `#0A4174`.
  - **Escuro (`[data-theme="dark"]`):** canvas `#12151C`, sólido `#1B202C`, texto `#F1F5F9` / `#94A3B8`, acento CTA `#5DADE2` / `#7BBDE8`.
- Toda tela nova deve funcionar em ambos os temas, com contraste WCAG AA >= 4.5:1, foco visível (`outline: 2px solid var(--focus-ring)`), navegação por teclado e atributos `aria-*`.

## 2. Barra superior (`.topbar`)
- **Apenas 2 variantes visuais:**
  1. **Primária (`.tb-btn-primary`):** exclusiva para o botão **VENDER**, usando `--cta`, `--cta-hover` e `--text-on-accent`.
  2. **Secundária (`.tb-btn-secondary`):** demais ações rápidas (`ADICIONAR`, `SERVIÇO`, `LISTA`, `RELATÓRIO`, `DRE`), usando `--solid`, `--border`, `--text` e hover `--hover-bg`.
  - **Proibido** variar tons de azul por botão.
- **Estado ativo:** `aria-current="page"` com destaque visual consistente (borda/anel `--accent` na primária; fundo `--active-bg` e texto `--accent` na secundária).
- **Estado bloqueado:** `aria-disabled="true"` com opacidade `0.5`, cursor `not-allowed` e ícone SVG de cadeado (`.tb-lock`), idêntico ao padrão dos itens bloqueados da sidebar.
- **Botão de tela cheia:** ícone SVG inline (`fullscreen` / `fullscreen-exit`) em `.tb-btn-icon`, **sem o texto `"F11"`**, com `aria-label="Tela cheia (F11)"` e `title="Tela cheia (F11)"`.

## 3. Cabeçalho de página (`.page-head`)
- **Esquerda:** ícone SVG inline da mesma família visual (`stroke="currentColor"`, `stroke-width="1.75"`, `22×22`) ao lado de `<h1>` em caixa normal e **sem emoji** (`.page-title-row`), seguido de subtítulo de 1 linha (`.page-sub`).
- Quando o título depender do nicho do negócio, usar o título amigável em caixa normal vindo do catálogo (`NichoService` / configuração), ex.: `Ajustes e Costuras`.
- **Direita:** abas acessíveis (`.tabs` com `role="tablist"` e navegação por setas) ou ações contextuais, quando houver.

## 4. Rodapé da sidebar
- Exibir o nome amigável do nicho do catálogo (`NichoService`), ex.: `Loja de Roupas` — **nunca** o código técnico (`loja_roupa`).

## 5. Campos monetários
- Sempre com `tabular-nums` e `inputmode="decimal"`, formatados em texto decimal (`"123.45"`) na comunicação com a bridge.
- Placeholder `"0,00"` em cinza (`--text-2`).
- **Nunca pré-preenchido** quando o campo exigir conferência ou digitação consciente pelo operador (ex.: fechamento cego de caixa em dinheiro, PIX e cartão).

## 6. Atalhos globais vs. escopo PDV
- `F11` é reservado globalmente para alternar tela cheia.
- No PDV (`#/t/vender`), a reimpressão do último cupom usa **`Shift+F11`** (além do botão explícito na barra de ferramentas), evitando conflito com `F11`.
- Sempre exibir na tela do PDV a legenda resumida dos atalhos ativos (`F2`..`F12`, `Shift+F6`, `Shift+F11`, `ESC`).

## 7. Harness DEV (`web/dev/preview.html`)
- Os seletores de controle (`perfil`, `tema`, `nicho`, `modo_erro` e parâmetros de simulação) devem refletir exatamente o estado real aplicado na sessão de preview.
- **`web/dev/mock-bridge.js` deve aplicar as mesmas validações de entrada da ponte real** (valores decimais como string, obrigatórios, limites, restrições de caixa/cliente e grants de supervisor). Mock que aceita o que a ponte recusa invalida o smoke.
- Excluído do bundle de produção em `EstokeAoCubo.spec`.
