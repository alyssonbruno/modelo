# ADR 0004: Um ramo por sessão e só o ramo principal protegido

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, em resposta à pergunta da sessão; a pergunta e as
  opções estão no log

## Contexto

O agente trabalha com a credencial da pessoa responsável, e o serviço de hospedagem do
repositório não distingue um do outro. Sem um ponto de controle, o que o agente escreve chega ao
ramo principal sem revisão. Os projetos anteriores do autor do modelo usam dois ramos de vida
longa, um de integração e um de entrega, porque têm uma esteira de testes pesada, que não pode
travar cada sessão. Deles vêm também duas lições. Um ramo de sessão que nasceu de uma base
atrasada leu um estado velho. E um ramo de base foi apagado pela opção de apagar o ramo depois
do merge. Um modelo para repositórios novos e para alunos pede o mínimo que mantenha a revisão.

## Opções consideradas

- **Commits direto no ramo principal.** Não tem cerimônia. Não tem revisão nem ponto único para
  desfazer.
- **Dois ramos protegidos, um de integração e um de entrega.** Separa a esteira pesada do
  trabalho das sessões. Dobra os PRs e as regras, sem uso num repositório novo.
- **Só o ramo principal protegido, com um ramo por sessão.** Mantém a revisão com uma regra só.
  Um teste lento passa a atrasar todo PR. Escolhida.

## Decisão

1. São protegidos só os ramos de `ramos_protegidos`. O modelo nasce com um: o ramo principal.
2. Cada sessão trabalha num ramo próprio, criado do ramo principal atualizado. O nome leva o
   prefixo de `prefixo_do_ramo_de_sessao` e o ID da sessão. Onde o ambiente impõe o nome do
   ramo, a sessão fica nele (opção `--ramo-atual`), e o log registra o nome. A mudança pedida num
   PR depois de a sessão encerrar também fica no ramo do PR: a sessão seguinte abre nele, com
   `--ramo-atual`, e o PR passa a levar os dois logs.
3. O ramo é enviado cedo, e o PR nasce em rascunho. O trabalho fica salvo e visível desde o
   começo.
4. Só a pessoa responsável mescla, com commit de merge. O agente não mescla, não faz commit em
   ramo protegido e não envia para ele.
5. O histórico nunca é reescrito. Desfazer é um commit de reversão, e trazer o ramo principal
   para o ramo da sessão é um merge.
6. Um ramo de integração só entra por uma ADR nova, que substitua esta, se o repositório ganhar
   uma esteira de testes pesada.

## Consequências

- A sessão inteira se desfaz com um `git revert -m 1` do commit de merge.
- Os identificadores de commit citados nos logs continuam valendo, porque nada é reescrito.
- A regra do servidor é a fronteira, e a pessoa responsável precisa configurá-la uma vez:
  [proteger o ramo principal](../processo/proteger-o-ramo-principal.md). Os ganchos e a guarda
  de comandos só evitam o acidente ([guard rails](../processo/guard-rails.md)).
- Quem adota o modelo precisa de um serviço de hospedagem que tenha PR e regra de proteção.

## Referências

- Scott Chacon, [GitHub Flow](https://scottchacon.com/2011/08/31/github-flow/), 2011, sem
  licença informada. Usa-se só a ideia: ramo criado do principal, envio frequente, PR e merge
  depois da revisão de outra pessoa.
- Paul Hammant e colaboradores, [trunkbaseddevelopment.com](https://trunkbaseddevelopment.com/),
  2017 a 2020, com direitos reservados. Usa-se só a ideia: um ramo principal e ramos de vida
  curta, de uma pessoa, para a revisão e a integração contínua.
- Como fazer: skill [`git-e-pr`](../../.agents/skills/git-e-pr/SKILL.md).
