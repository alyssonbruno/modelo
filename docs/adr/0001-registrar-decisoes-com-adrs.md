# ADR 0001: Registrar decisões com ADRs

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, no prompt inicial da sessão, que pediu a estrutura de
  skills, ADRs e logs de sessão que ela já usa, a skill de uv e nada específico de uma
  ferramenta de IA

## Contexto

O agente não leva memória de uma sessão para a outra. Sem registro, a discussão recomeça, ou uma
escolha pensada é desfeita por quem não sabia dela. Nos projetos anteriores do autor do modelo, o
registro existia e falhou de três jeitos. ADRs "válidas em parte" obrigavam a cruzar várias para
saber a regra. Uma ADR que juntava muitas decisões era reescrita inteira a cada ajuste. E números
dentro do texto pediam ADR nova a cada mudança de valor.

## Opções consideradas

- **Não registrar.** Não custa nada hoje. A sessão seguinte não sabe o porquê de nada.
- **Um documento único, editado a cada mudança.** Fácil de achar. Perde o histórico e cresce.
- **Um registro por decisão, com emendas parciais.** Guarda o histórico. Para saber o que vale,
  é preciso ler vários registros.
- **Um registro por decisão, com três status e substituição por inteiro.** Lê-se um arquivo e
  sabe-se o que vale. Pede registros pequenos, para a substituição custar pouco. Escolhida.

## Decisão

Cada decisão estrutural fica num arquivo de `docs/adr/`, no formato do
[`template.md`](template.md). É estrutural a decisão cara de desfazer, ou que alguém
questionaria ao ler o repositório. As regras:

1. **Uma decisão por arquivo.** O nome é `NNNN-titulo.md`, com numeração sem buracos e o título
   dentro do teto de `adr_slug_max`.
2. **Três status**, sem nenhuma nota na linha: `Proposta` ainda não vale; `Aceita` vale por
   inteiro; `Revogada pela [ADR NNNN](arquivo.md)` não vale nada.
3. **Substituição por inteiro.** A ADR nova que desmente qualquer frase de uma aceita a
   substitui por inteiro: diz quais substitui e repete tudo o que continua valendo. Aceita a
   nova, a antiga passa a revogada.
4. **ADR aceita não se edita**, salvo a linha de status. A verificação `adr_imutavel` confere.
   Enquanto o PR da sessão está aberto, a ADR ainda é rascunho e pode ser reescrita.
5. **A `Proposta` se aceita por pergunta** à pessoa responsável, e a resposta vai para o log.
6. **Valores ficam fora.** A ADR diz o mecanismo e onde mora o valor, que é um campo de
   `[tool.modelo]` no [`pyproject.toml`](../../pyproject.toml).
7. **O índice é gerado** por [`tools/indices.py`](../../tools/indices.py).

## Consequências

- Para saber o que vale hoje, basta ler as ADRs de status `Aceita`.
- Substituir custa mais que emendar, porque a ADR nova repete o que continua valendo.
- As revogadas ficam na pasta e no índice, como história, com o link de quem as revogou.
- A verificação `adr_imutavel` precisa de uma base de comparação: roda no PR, pela integração
  contínua. A correção de um link para arquivo renomeado pede exceção registrada, com o motivo.

## Referências

- Michael Nygard, [Documenting Architecture Decisions](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions),
  2011, sob CC0 1.0. Vêm daqui o arquivo curto e numerado por decisão, as seções de contexto,
  decisão, status e consequências, e a regra de não apagar a decisão substituída. O sítio
  [adr.github.io](https://adr.github.io/) diz que esse artigo popularizou o formato.
- Oliver Kopp, Anita Armbruster e Olaf Zimmermann,
  [Markdown Architectural Decision Records (MADR)](https://adr.github.io/madr/), sob MIT ou
  CC0 1.0. Vem daqui a seção "Opções consideradas", com prós e contras.
- Os três status com substituição por inteiro são prática do autor do modelo
  ([CREDITOS.md](../../CREDITOS.md)). Como fazer: skill [`adr`](../../.agents/skills/adr/SKILL.md).
