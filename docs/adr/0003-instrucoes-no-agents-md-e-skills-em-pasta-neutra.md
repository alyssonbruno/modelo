# ADR 0003: Instruções no AGENTS.md e skills em pasta neutra

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, no prompt inicial da sessão, que pediu a estrutura de
  skills, ADRs e logs de sessão que ela já usa, a skill de uv e nada específico de uma
  ferramenta de IA

## Contexto

Cada ferramenta de IA procura as instruções num arquivo e os procedimentos numa pasta, e muitas
usam nomes próprios. Um repositório escrito para uma ferramenta prende a ela quem o copia, e os
alunos que vão receber este modelo usam ferramentas diferentes. Há um segundo problema. Nos
projetos anteriores do autor do modelo, o arquivo de instruções inchou: repetia as ADRs,
guardava detalhes de uma ferramenta e contava a história de incidentes. A mesma regra, escrita em
vários lugares, passou a divergir, e um deles ainda citava decisões revogadas.

## Opções consideradas

- **Arquivo e pasta de uma ferramenta.** Funciona nela sem ajuste. Prende o repositório a um
  fornecedor.
- **Um arquivo por ferramenta, com o mesmo texto.** Atende várias. As cópias divergem.
- **Um arquivo de instruções com tudo dentro.** É um lugar só. Todo o texto entra em toda
  sessão, até o que a tarefa não usa.
- **Um `AGENTS.md` que é índice e skills em pasta neutra.** O agente lê pouco no começo e abre o
  procedimento quando precisa. Ferramenta que não lê o formato pede ponte. Escolhida.

## Decisão

As instruções para agentes ficam num único [`AGENTS.md`](../../AGENTS.md), na raiz. Ele é
índice: diz onde ler e o que vale sempre. Cada regra mora por extenso num lugar só, que é uma
ADR, uma skill ou um documento de `docs/processo/`. A verificação `instrucoes` confere os tetos
de `instrucoes_max_bytes` e de `instrucoes_max_colunas` e confere que todo caminho citado existe.

Os procedimentos ficam em skills, uma pasta por skill em `.agents/skills/`. Cada uma tem um
`SKILL.md` no formato da especificação aberta de skills: cabeçalho com `name` e `description`,
corpo dentro do teto de `skill_max_linhas` e material longo em arquivos lidos sob demanda. A
verificação `skills` confere o formato, e a `instrucoes` confere que toda skill tem link no
`AGENTS.md`.

O repositório não traz arquivo nem pasta de nenhuma ferramenta
([ADR 0011](0011-pontes-para-ferramentas-por-script-neutro.md)).

## Consequências

- Ferramenta que lê o formato neutro trabalha sem ajuste. As outras pedem uma ponte.
- O teto obriga a escolher: regra nova vai para uma ADR, uma skill ou um documento, e o
  `AGENTS.md` ganha só o ponteiro.
- O teto é escolha deste modelo, para o arquivo continuar índice. O estudo citado abaixo não
  mediu vantagem em arquivo curto.
- Skill que o agente não abre não foi lida. Por isso o `AGENTS.md` lista todas, com a tarefa de
  cada uma.
- Skill é instrução que o agente segue. Skill de terceiros se lê antes de instalar.

## Referências

- [AGENTS.md](https://agents.md/), formato lançado em 2025 pela OpenAI com outros projetos e
  mantido hoje pela Agentic AI Foundation, da Linux Foundation, sob licença MIT. Vêm daqui o
  nome do arquivo, a raiz como lugar e o Markdown livre. O sítio não fala de tamanho.
- [Especificação Agent Skills](https://agentskills.io/specification), criada pela Anthropic em
  2025 e mantida pelo projeto Agent Skills na mesma fundação, sob Apache-2.0. Vêm daqui o
  `SKILL.md`, os campos do cabeçalho e os limites que a verificação `skills` confere.
- [How to add skills support to your agent](https://agentskills.io/client-implementation/adding-skills-support),
  guia do mesmo projeto, sob CC BY 4.0. Descreve `.agents/skills/` como a convenção para
  compartilhar skills entre ferramentas.
- Thibaud Gloaguen e outros, [Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?](https://arxiv.org/abs/2602.11988),
  arXiv:2602.11988, 2026, sob CC BY 4.0. Sustenta instruções específicas e necessárias, que não
  repitam o que já está em outro lugar. Não sustenta "curto é melhor": o estudo relata que o
  comprimento do arquivo não teve efeito significativo.
