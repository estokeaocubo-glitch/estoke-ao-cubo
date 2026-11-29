# Specs de paridade das telas legadas (Marco 4)

Uma spec por tela, em `tools/specs/<frente>/<tela>.md`, gerada pelo `gemini-2.5-pro` (via FCC) só
com o trecho de `main.py`/`views/` da própria tela. Cada spec termina com "Afirmações verificáveis":
citações literais com número de linha, conferidas automaticamente contra o código enviado. Citação
que não bateu está marcada **(não verificado)**; trate o ponto correspondente como suspeito e confira
no código antes de implementar.

Totais: 33 telas (A 15, B 8, C 10); 361 afirmações literais confirmadas; 9 não verificadas.
O cabeçalho de cada arquivo traz a contagem da própria tela.

Ordem sugerida por frente (D7): telas de uso diário primeiro; `imagens_lote`, `qr_produto` (A) e
`chat_ia` (C) por último.
