# Modelo de repositório para trabalhar com agentes de IA

Este repositório é um molde. Ele traz pronta a estrutura para um agente de IA trabalhar com
você num projeto de código ou de texto: instruções curtas, procedimentos escritos, decisões
registradas, logs de sessão, testes e guard rails (as proteções contra acidente).

Ele serve a quem vai começar um repositório novo e a quem estuda como organizar esse trabalho.
Nada aqui depende de uma ferramenta de IA específica. As instruções e as skills (procedimentos
escritos, um por pasta) seguem formatos abertos, e um script cria a ponte para a ferramenta que
você usa.

## O que ele resolve

O agente não se lembra da sessão anterior. O que não foi gravado no repositório se perde. O
modelo responde com quatro peças:

- **Instruções num lugar só.** O [`AGENTS.md`](AGENTS.md) é a porta de entrada do agente. Ele é
  curto e aponta onde cada regra mora.
- **Procedimentos escritos.** Cada skill ensina uma tarefa passo a passo.
- **Memória no repositório.** Cada decisão estrutural vira uma ADR (registro de decisão). Cada
  sessão deixa um log e atualiza o painel de estado.
- **Proteções em camadas.** Os ganchos do git (programas que o git roda antes de cada commit e
  de cada envio), as verificações, os testes e a regra do ramo principal param o erro antes que
  ele chegue ao ramo principal.

## O que vem dentro

As instruções do agente ([`AGENTS.md`](AGENTS.md)), as skills (`.agents/skills/`), as ADRs
(`docs/adr/`), os logs de sessão e o painel de estado (`docs/sessoes/`), os documentos de
processo (`docs/processo/`), as ferramentas e as verificações (`tools/`), os testes (`tests/`),
a integração contínua (`.github/`), as dependências (`pyproject.toml`, `uv.lock` e os
`requirements*.txt`, para quem não tem o uv), os créditos e as licenças. O mapa completo das
pastas está no fim do [`AGENTS.md`](AGENTS.md).

A integração contínua repete os testes e as verificações ligadas numa máquina limpa do serviço de
hospedagem, a cada PR.

As skills cobrem o processo de trabalho, o ambiente Python, a leitura e a geração de PDF, a
proteção de dados pessoais, sensíveis e sigilosos, a pesquisa e a escrita. A tabela completa
está no [`AGENTS.md`](AGENTS.md).

## Requisitos

- **git**, para o histórico, os ramos e os ganchos.
- **uv**, para o ambiente Python. Ele instala a versão do Python que o repositório pede e as
  dependências travadas no `uv.lock`. A skill `uv` diz
  [como instalar](.agents/skills/uv/references/comandos.md).

Sem o uv ou sem terminal, siga [`docs/processo/contornos.md`](docs/processo/contornos.md).

## Primeiros passos

Rode da raiz do repositório:

```bash
uv sync                             # cria o ambiente em .venv, com as versões do uv.lock
uv run python tools/ganchos.py instalar   # liga os ganchos do git nesta cópia
uv run pytest                       # roda os testes
uv run python tools/verificar.py    # roda as verificações ligadas (vêm desligadas)
```

Os dois últimos comandos devem terminar sem reprovação. As verificações vêm desligadas: quais
ligar se decide na primeira sessão, como diz o guia de adoção. Se a sua ferramenta de IA não lê o
`AGENTS.md` ou a pasta `.agents/skills/`, crie as pontes com `tools/pontes.py`, como mostra o
[guia de adoção](docs/processo/adotar-o-modelo.md).

## Como é uma sessão

Todo trabalho acontece em sessões, cada uma com começo, objetivo e fim. O agente lê o
[painel de estado](docs/sessoes/ESTADO.md), abre a sessão (`tools/sessao.py abrir`), que cria o
ramo e o log, entrega aos poucos, com commit e log a cada entrega, e encerra com
`tools/sessao.py encerrar`, que confere o que falta. O que cabe a você decidir chega como
pergunta, com opções. Você revisa o PR e mescla: o agente nunca mescla.

O passo a passo está na skill [`sessao`](.agents/skills/sessao/SKILL.md). As regras estão na
[ADR 0002](docs/adr/0002-trabalhar-em-sessoes-com-log-e-painel-de-estado.md) e na
[ADR 0004](docs/adr/0004-um-ramo-por-sessao-e-so-o-ramo-principal-protegido.md). O que o agente
pode e o que não pode fazer está em [`docs/processo/guard-rails.md`](docs/processo/guard-rails.md).

## Como adotar

Para usar o modelo num repositório seu, siga
[`docs/processo/adotar-o-modelo.md`](docs/processo/adotar-o-modelo.md). A adoção é a primeira
sessão do repositório novo. O guia diz como criá-lo, o que fica do modelo e o que essa sessão
muda.

## Créditos e licença

- As ideias e os formatos usados aqui têm autores. Eles estão no [`CREDITOS.md`](CREDITOS.md),
  que também diz como citar este modelo.
- O código está sob a licença MIT ([`LICENSE`](LICENSE)). Os textos estão sob a licença
  CC BY 4.0 ([`LICENSE-TEXTOS.md`](LICENSE-TEXTOS.md)). O porquê das duas está na
  [ADR 0010](docs/adr/0010-licencas-do-modelo-mit-e-cc-by.md).

## Como este modelo foi feito

Os arquivos foram escritos por agentes de IA, em sessões de trabalho como as descritas acima. O
autor fez os pedidos, definiu as condições, decidiu o que os agentes perguntaram e revisa cada
sessão antes de mesclar. Ele responde pelo resultado. O que cada sessão conferiu e o que deixou
sem conferir está no log dela, em [`docs/sessoes/`](docs/sessoes/README.md).
