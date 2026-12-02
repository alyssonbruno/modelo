# Estado do projeto

**Última atualização:** 2026-12-02, na sessão [2026-12-02-01 (fundação do modelo)](2026-12-02-01-fundacao-do-modelo.md)

Este painel é o retrato de agora. O que cada sessão fez está nos [logs](README.md).

## Resumo

O repositório é um modelo para trabalhar com agentes de IA: instruções num `AGENTS.md` enxuto,
skills, registros de decisão (ADRs), logs de sessão, testes da própria estrutura e guard rails.
A primeira sessão criou tudo isso. Ela ainda está aberta, e o conjunto está em montagem.

## O que funciona

- O núcleo das ferramentas: a biblioteca comum, o executor de verificações, a geração dos
  índices, as ferramentas de sessão e de ADR e as pontes.
- Os contornos para trabalhar sem o uv e sem terminal
  ([`docs/processo/contornos.md`](../processo/contornos.md)).
- Os testes rodam e passam no Linux.

## O que está quebrado ou não foi testado

- A integração contínua está vermelha enquanto faltam partes do modelo.
- Nada rodou ainda em Windows nem em macOS fora da integração contínua.

## Pendências

- [ ] (agente) Concluir a montagem, revisar o conjunto e encerrar a sessão.
- [ ] (responsável) (perguntar) Aceitar ou recusar as ADRs que nasceram como `Proposta`.

## Decisões

As decisões estão no [índice das ADRs](../adr/README.md). Só as de status `Aceita` valem.
Esperam aceite da pessoa responsável: as ADRs 0005, 0007, 0009 e 0012.
