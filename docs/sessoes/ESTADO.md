# Estado do projeto

**Última atualização:** 2026-12-03, na sessão [2026-12-03-01 (ajustes da integração contínua)](2026-12-03-01-ajustes-da-integracao.md)

Este painel é o retrato de agora. O que cada sessão fez está nos [logs](README.md).

## Resumo

O repositório é um modelo para trabalhar com agentes de IA: instruções num `AGENTS.md` enxuto,
skills, registros de decisão (ADRs), logs de sessão, testes da própria estrutura e guard rails.
A primeira sessão criou tudo isso e passou por uma revisão independente em oito dimensões. O
conjunto está pronto para o primeiro merge.

## O que funciona

- As ferramentas de processo: abrir e encerrar a sessão, criar, aceitar e revogar ADRs, gerar
  os índices e criar as pontes para outras ferramentas. Todas rodam só com a biblioteca padrão
  do Python.
- Dezessete verificações do repositório, entre elas `formato` (as conferências básicas de
  arquivo) e `historico` (o dado protegido que um commit do ramo gravou, mesmo já apagado).
- Os ganchos do git próprios, instalados por `tools/ganchos.py instalar`, sem rede e sem pacote.
- A guarda de comandos, para ligar ao gancho de pré-execução da ferramenta do agente.
- O varredor de dados protegidos, que vê credencial com e sem aspas, CPF, cartão e e-mail, e
  diz o que não leu. O que ele não vê está no texto de abertura de `tools/dados_sensiveis.py`.
- As doze skills, com os scripts de PDF.
- Os contornos para trabalhar sem o uv e sem terminal
  ([`docs/processo/contornos.md`](../processo/contornos.md)).
- A integração contínua em Linux, macOS e Windows, mais um trabalho sem o uv. Os cinco trabalhos
  passaram no PR da fundação.

## O que está quebrado ou não foi testado

- As ferramentas e os testes não rodaram em Windows nem em macOS fora da integração contínua.
  Os ganchos próprios e a ponte copiada foram exercitados de ponta a ponta só no Linux.
- A regra de proteção do ramo principal no servidor ainda não foi ligada.
- O varredor não vê nome próprio, imagem nem contexto, e erra para os dois lados.

## Pendências

- [ ] (responsável) Ligar a proteção do ramo principal no servidor, como diz
  [`proteger-o-ramo-principal.md`](../processo/proteger-o-ramo-principal.md), e anotar a data
  no log da sessão seguinte.
- [ ] (responsável) Revisar e mesclar o PR das sessões 2026-12-02-01 e 2026-12-03-01.

## Decisões

As decisões estão no [índice das ADRs](../adr/README.md). Só as de status `Aceita` valem. Hoje
as treze estão aceitas.
