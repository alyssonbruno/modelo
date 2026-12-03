<!--
Preencha a partir do log da sessão. Mantenha os títulos e apague os comentários.
O PR nasce em rascunho e sai do rascunho quando você encerra a sessão.
Quem revisa e mescla é a pessoa responsável, com commit de merge.
-->

## Objetivo

<!-- O que a sessão se propôs a fazer, em uma ou duas frases (seção "Objetivo" do log). -->

## O que foi feito

<!-- Lista das entregas, com os arquivos principais (seção "O que foi feito" do log). -->

## O que ficou de fora

<!--
O que era esperado e não entrou, e as pendências que seguem para o painel de estado.
Escreva "Nada." se for o caso.
-->

## Decisões

<!--
Uma linha por decisão: o que se decidiu, quem decidiu (a pessoa responsável ou o agente)
e a ADR, quando houver. As ADRs com status `Proposta` esperam o aceite da pessoa responsável.
-->

## Como verificar

<!-- Os comandos para quem revisa conferir, rodados da raiz. Ajuste a lista ao que mudou. -->

```bash
uv sync
uv run pytest
uv run python tools/verificar.py --base origin/main
```

**Verificado pela sessão**

<!-- O que a sessão conferiu, como e com que resultado (comando e contagem). -->

**Não verificado**

<!-- O que ficou sem conferir e por quê. É aqui que a revisão começa. -->

## Log da sessão

<!-- Link para o log: docs/sessoes/AAAA-MM-DD-NN-tema.md -->
