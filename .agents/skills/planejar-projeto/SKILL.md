---
name: planejar-projeto
description: Planeja um projeto em oito etapas, da necessidade ao encerramento, com os critérios de aceitação escritos antes de executar e uma ficha que guarda o plano. Use quando um pedido chegar vago ou grande demais, quando for começar um projeto ou uma entrega nova, quando faltar dizer o que é estar pronto, ou quando pedirem um plano antes da execução.
license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.
---

# Planejar um projeto antes de executar

Um pedido vago recebe uma resposta fluente, que parece pronta e não serve. Este método define o
que se precisa e como conferir antes de pedir a execução, e deixa o projeto em condição de ser
retomado por outra sessão.

## Antes de começar

- **Quem decide o quê.** A pessoa responsável define a necessidade, decide os critérios, as
  fontes e o que aceita ou rejeita, e confere o resultado. O agente propõe, rascunha e aponta
  lacunas. Campo da ficha que é decisão o agente não preenche por conta própria: pergunta.
- **A ficha fica em `docs/projeto/ficha.md`**, criada no primeiro uso a partir de
  [`assets/ficha-do-projeto.md`](assets/ficha-do-projeto.md).
- **Tarefa que cabe numa sessão não precisa de ficha.** Escreva os critérios de aceitação no
  "Objetivo" do log e siga. A ficha serve ao projeto que atravessa várias sessões.
- **Só entra como insumo** o que é público, fictício ou autorizado pela pessoa responsável
  ([guard rails](../../../docs/processo/guard-rails.md)).

## As oito etapas

Cada etapa tem uma pergunta e um ponto de controle. Só se passa à etapa seguinte quando o ponto
de controle da anterior está cumprido.

| Etapa | Pergunta | Ponto de controle |
|---|---|---|
| 1. Necessidade | Que problema se quer resolver, para quem e por quê? | O problema está escrito como problema, sem a solução embutida. Nada foi executado ainda |
| 2. Entrega | O que será entregue, em que formato e com que limite? | Há uma entrega mínima e a lista do que fica fora do escopo |
| 3. Qualidade | Como se saberá que a entrega serve? | Os critérios de aceitação estão escritos, e cada um permite reprovar uma saída |
| 4. Insumos | Que fontes, dados e restrições entram? | Cada fonte tem endereço, versão ou data e finalidade. O que falta e o que não pode entrar estão anotados. O acesso foi conferido |
| 5. Plano | Que passos produzem a entrega, e quem decide cada um? | Cada passo tem entrada, saída, conferência e estado. As decisões da pessoa responsável estão marcadas |
| 6. Teste pequeno | O plano funciona numa parte representativa? | Uma saída foi comparada com os critérios e com a fonte original |
| 7. Execução e revisão | O que se aceita, se corrige ou se rejeita, e por quê? | O produto revisado existe, e cada decisão está registrada com o motivo |
| 8. Retomada e encerramento | Outra sessão consegue continuar? Quem recebe consegue usar? | O log diz o estado e a próxima ação. A versão final e as limitações estão registradas |

## Critérios de aceitação

- São escritos **antes** de executar, na etapa 3. Três costumam bastar.
- Cada critério permite aceitar ou reprovar uma saída. "Ficar claro e completo" não reprova
  nada. "Toda data do guia bate com a do plano" reprova.
- Um critério só muda por decisão da pessoa responsável, registrada. Critério mudado para a
  saída passar esconde uma reprovação.

## Passo a passo

1. **Escreva a necessidade** com as palavras da pessoa responsável. Se o pedido já é uma solução
   ("faça um guia"), pergunte que problema ela resolve.
2. **Crie a ficha:** copie o modelo para `docs/projeto/ficha.md` e acrescente `docs/projeto/` ao
   mapa do `AGENTS.md`.
3. **Proponha as etapas 2 a 5** como rascunho na ficha. Marque cada lacuna com "(perguntar)" e
   faça as perguntas juntas, com opções, a recomendada primeiro. Só o que a pessoa responsável
   respondeu sai do rascunho.
4. **Espere o sim** para os critérios e para o plano. Sem ele, nada se executa.
5. **Faça o teste pequeno** numa parte representativa. Compare a saída com os critérios e com a
   fonte, registre o problema e o ajuste na ficha e corrija o plano.
6. **Execute em entregas pequenas.** Confira cada uma com os critérios, um a um. Decisão
   estrutural vira ADR, o registro de decisão (skill [`adr`](../adr/SKILL.md)). Escolha menor
   vai para o log.
7. **Peça a revisão** em outra sessão (skill [`revisar`](../revisar/SKILL.md)).
8. **A cada sessão**, atualize o estado dos passos na ficha. O log e o painel de estado dizem a
   próxima ação (skill [`sessao`](../sessao/SKILL.md)).
9. **Encerre** preenchendo a última seção da ficha: a versão entregue, cada critério com o
   resultado, as limitações e como a inteligência artificial (IA) foi usada. A nota de uso de
   IA está na skill [`escrever-claro`](../escrever-claro/SKILL.md).
10. **Confira e registre.** Releia a ficha contra o log: tudo o que ela dá como feito está no
    log? Registre em "O que foi feito" o caminho da ficha e a etapa em que o projeto está.

## Como a ficha se liga ao repositório

A ficha não repete o que o repositório já guarda. Ela aponta.

| Parte do método | Onde mora neste repositório |
|---|---|
| Registro de decisões | As ADRs de `docs/adr/`, para as decisões estruturais, e a seção "Decisões e porquês" do log, para as menores. A ficha lista os números das ADRs |
| Diário de retomada | Os logs de `docs/sessoes/` e o painel de estado. A ficha não tem diário |
| Fontes | A tabela de `docs/fontes/README.md` (skill [`pesquisar-com-fontes`](../pesquisar-com-fontes/SKILL.md)). A ficha diz quais são insumo e quais são as restrições |
| Como a IA foi usada | A nota de uso de IA, escrita a partir dos logs |

## Armadilhas

| Sintoma | O que fazer |
|---|---|
| O agente recebeu "faça X" e começou a produzir | Pare. Preencha as etapas 1 a 3 e espere o sim |
| A saída parece pronta e não há como reprová-la | Faltam critérios, ou eles são vagos. Reescreva cada um até que ele consiga reprovar uma saída |
| A ficha veio toda preenchida pelo agente | Recomendação não é decisão. Devolva ao rascunho o que a pessoa responsável não respondeu |
| O critério mudou depois de a saída ficar pronta | Volte ao critério escrito. Se ele estava errado, a mudança é decisão da pessoa responsável, com registro |
| O teste pequeno foi pulado "para ganhar tempo" | Faça-o agora, numa parte. Erro de plano achado depois custa a execução inteira |
| A retomada cita atividade, fonte ou aprovação que o log não tem | Retire do resumo tudo o que não está registrado. Vale só o que está gravado no repositório |
| A ficha virou diário, com blocos datados | Tire os blocos: o histórico é dos logs. O que ainda não está em log entra no log desta sessão. A ficha guarda o plano e o estado atual |

## Créditos

O método das oito etapas e a ficha vêm do material de curso do autor do modelo. As ideias e as
ferramentas desta skill têm autores: veja o [CREDITOS.md](../../../CREDITOS.md).
