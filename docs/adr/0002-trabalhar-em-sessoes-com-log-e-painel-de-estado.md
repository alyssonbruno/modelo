# ADR 0002: Trabalhar em sessões com log e painel de estado

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, no prompt inicial da sessão, que pediu a estrutura de
  skills, ADRs e logs de sessão que ela já usa, a skill de uv e nada específico de uma
  ferramenta de IA

## Contexto

O agente começa cada sessão sem lembrar da anterior, e a conversa não fica no repositório. Ler
todo o histórico do git é caro, e ler só o último commit é pouco. Nos projetos anteriores do
autor do modelo, o diário por sessão com um painel funcionou, e três falhas apareceram. O painel
acumulou um parágrafo por sessão e virou histórico, grande demais para ser lido. As pendências,
guardadas em dois lugares, se duplicaram. E o pedido da pessoa ficava só resumido: a sessão
seguinte não sabia o que tinha sido pedido de fato.

## Opções consideradas

- **Só o histórico do git.** Não pede trabalho. Não diz o pedido, o que foi tentado nem o que
  falta.
- **Um diário único, que só cresce.** Simples. Fica grande, e duas sessões conflitam ao editá-lo.
- **A memória da ferramenta de IA.** Cômoda. Muda de ferramenta para ferramenta, não é
  versionada e ninguém a revisa.
- **Um log por sessão e um painel de estado com teto.** Separa a história do retrato de agora.
  Pede disciplina ao encerrar. Escolhida.

## Decisão

Todo trabalho que muda o repositório acontece numa sessão, identificada por `AAAA-MM-DD-NN`: a
data e o número da sessão no dia. O ID liga o log, o ramo, o rodapé dos commits e o PR.

- **Log de sessão** (`docs/sessoes/AAAA-MM-DD-NN-tema.md`): é o diário. Nasce do
  [`template.md`](../sessoes/template.md), é escrito durante a sessão e não se reescreve depois
  do merge. O erro achado depois entra no log da sessão que o achou.
- **Painel de estado** ([`ESTADO.md`](../sessoes/ESTADO.md)): é o retrato de agora. É reescrito
  ao fim de cada sessão e respeita o teto de `estado_max_linhas`.
- **Pedidos literais.** Cada pedido da pessoa responsável entra no log com as palavras dela e
  na ordem em que veio. Segredos e dados pessoais são trocados por uma marca de omissão.
- **Memória única.** O repositório é a única memória entre sessões. O que não foi gravado e
  enviado não existe para a sessão seguinte.
- **Pendências no painel.** O log registra as que a sessão deixou, e o painel carrega as que
  ainda valem.
- **Índice gerado.** A tabela de `docs/sessoes/README.md` vem de `tools/indices.py`.

## Consequências

- A sessão seguinte começa pelo painel, pelo último log e pelo índice das ADRs.
- Encerrar custa tempo: preencher o log e reescrever o painel. O encerramento recusa enquanto
  faltar algo.
- O painel perde a história de propósito. Quem quer a história lê os logs.
- O pedido literal fica à vista de quem lê o repositório. A pessoa responsável precisa saber
  disso ao escrever.

## Referências

- William Stafford Noble, [A Quick Guide to Organizing Computational Biology Projects](https://doi.org/10.1371/journal.pcbi.1000424),
  PLoS Computational Biology 5(7): e1000424, 2009, sob licença Creative Commons Attribution. Vem
  daqui o caderno em ordem cronológica, com o que se fez, o que se concluiu e o que fica para
  depois.
- Santiago Schnell, [Ten Simple Rules for a Computational Biologist's Laboratory Notebook](https://doi.org/10.1371/journal.pcbi.1004385),
  PLoS Computational Biology 11(9): e1004385, 2015, sob CC BY 4.0. Vêm daqui a data e o contexto
  em cada entrada, o sumário das entradas e a regra de nunca apagar uma entrada.
- O log por sessão com painel de estado é prática do autor do modelo
  ([CREDITOS.md](../../CREDITOS.md)). Como fazer: skill
  [`sessao`](../../.agents/skills/sessao/SKILL.md).
