# Estado do projeto

**Última atualização:** 2026-12-17, na sessão [2026-12-17-01 (revisão do modelo)](2026-12-17-01-revisao-do-modelo.md)

Este painel é o retrato de agora. O que cada sessão fez está nos [logs](README.md).

## Resumo

O repositório é um modelo para trabalhar com agentes de IA: instruções num `AGENTS.md` enxuto,
skills, registros de decisão (ADRs), logs de sessão, testes da própria estrutura e guard rails.
As verificações do repositório vêm desligadas: a primeira sessão de um repositório criado a
partir do modelo pergunta quais ligar
([ADR 0014](../adr/0014-verificacoes-ligadas-por-lista-vazia-no-modelo.md)).

## O que funciona

- As ferramentas de processo: abrir e encerrar a sessão, criar, aceitar e revogar ADRs, gerar
  os índices e criar as pontes para outras ferramentas. Todas rodam só com a biblioteca padrão
  do Python.
- Dezessete verificações do repositório, que rodam só se estiverem em `verificacoes_ligadas`, no
  `pyproject.toml`. Aqui a lista está vazia. Com `--todas`, as dezessete passam.
- Os ganchos do git próprios, instalados pelo `abrir` da sessão ou por `tools/ganchos.py
  instalar`, sem rede e sem pacote.
- A guarda de comandos, para ligar ao gancho de pré-execução da ferramenta do agente.
- O varredor de dados protegidos, que vê credencial com e sem aspas, CPF, cartão e e-mail, e
  diz o que não leu. O que ele não vê está no texto de abertura de `tools/dados_sensiveis.py`.
- As doze skills, com os scripts de PDF.
- Os contornos para trabalhar sem o uv e sem terminal
  ([`docs/processo/contornos.md`](../processo/contornos.md)).
- A integração contínua em Linux, macOS e Windows, mais um trabalho sem o uv. O teste do fluxo
  aceita qualquer hash fixo do `actions/checkout`.

## O que está quebrado ou não foi testado

- Com a lista vazia, nem os ganchos nem a integração contínua conferem a estrutura do próprio
  modelo. Quem muda o modelo roda `uv run python tools/verificar.py --todas --base origin/main`
  e anota o resultado no log.
- As ferramentas e os testes não rodaram em Windows nem em macOS fora da integração contínua.
- A regra de proteção do ramo principal no servidor ainda não foi ligada.
- O varredor não vê nome próprio, imagem nem contexto, e erra para os dois lados.
- O guia de adoção, com a pergunta das verificações, não foi seguido de ponta a ponta num
  repositório novo.

## Pendências

- [ ] (responsável) Ligar a proteção do ramo principal no servidor, como diz
  [`proteger-o-ramo-principal.md`](../processo/proteger-o-ramo-principal.md), e anotar a data
  no log da sessão seguinte.
- [ ] (responsável) Revisar e mesclar o PR da sessão 2026-12-17-01.
- [ ] (responsável) Decidir, quando quiser, os cortes maiores que a sessão 2026-12-17-01
  levantou e deixou de fora: encolher a guarda de comandos, encolher o varredor de dados, levar
  `termos` ao motor do varredor, tirar o teste da skill `uv` e tirar as conferências repetidas.
  A lista está no log da sessão.

## Decisões

As decisões estão no [índice das ADRs](../adr/README.md). Só as de status `Aceita` valem. Hoje
as catorze estão aceitas.
