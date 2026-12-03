---
name: escrever-claro
description: Escreve ou reescreve um texto em linguagem simples, tira os clichês de texto gerado, põe cada endereço dentro do link e fecha o trabalho com uma nota fiel de uso de IA. Use quando for escrever, reescrever, resumir, simplificar ou encurtar um texto que outra pessoa vai ler, como documento, relatório, guia, mensagem, descrição de PR ou log de sessão.
license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.
---

# Escrever em linguagem simples

Quem lê precisa achar a informação, entender na primeira leitura e saber o que fazer. O texto
gerado tende ao contrário: frases longas, enfeite e as mesmas muletas em todo parágrafo. Esta
skill reúne as técnicas de linguagem simples e a lista do que cortar.

As técnicas seguem o art. 5º da
[Lei nº 15.263, de 14 de novembro de 2025](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15263.htm),
que institui a Política Nacional de Linguagem Simples. A lei obriga a administração pública nos
textos dirigidos ao cidadão. Este repositório adota as técnicas por escolha e acrescenta duas
que não estão no artigo: uma ideia por frase e um nome para cada conceito.

## Antes de começar

- Escreva em uma frase **quem vai ler e o que essa pessoa fará depois de ler**. Essa frase decide
  o que entra, o que sai e o que vem primeiro.
- **Simplificar não muda o conteúdo.** Ressalva, condição, número e prazo ficam.
- **Texto citado não se simplifica.** Lei, norma e citação literal entram como estão na fonte.
- Reescrever o texto de outra pessoa é revisão: siga também a skill
  [`revisar`](../revisar/SKILL.md).

## Técnicas

| Técnica | Evite | Prefira |
|---|---|---|
| Frase curta, com uma ideia | "O relatório, que foi pedido em março e cobre três áreas, será entregue quando a revisão, ainda em curso, terminar." | "O relatório cobre três áreas. Ele sai quando a revisão terminar." |
| Ordem direta: sujeito, verbo, complemento | "Foi pela equipe aprovado o plano." | "A equipe aprovou o plano." |
| Voz ativa | "A decisão será tomada pela coordenação." | "A coordenação decide." |
| Uma ideia por parágrafo | Prazo, custo e risco no mesmo parágrafo | Um parágrafo para cada assunto, com o assunto na primeira frase |
| Palavra comum | "Proceder à utilização do referido instrumento." | "Usar a ferramenta." |
| Palavra estrangeira só a de uso corrente | "Fazer o follow-up do feedback." | "Acompanhar as respostas." |
| Verbo no lugar de substantivo | "Fazer a verificação dos dados." | "Verificar os dados." |
| Nome completo antes da sigla | "O PR foi aberto.", na primeira menção | "O pull request (PR) foi aberto." Depois, só "PR" |
| Termo técnico explicado na primeira vez | "Rode o lint." | "Rode o lint, o programa que aponta erros de estilo no código." |
| O mais importante primeiro | Três parágrafos de histórico antes do pedido | O pedido ou a conclusão na primeira frase, e o contexto depois |
| Lista, tabela e título quando ajudam | Cinco passos num parágrafo corrido | Passos em lista numerada, comparação em tabela, título que diz o assunto |
| Sem palavra sobrando nem vaga | "Em breve faremos alguns ajustes necessários." | "Até sexta, corrigimos os dois links quebrados." |
| Sem frase encaixada no meio de outra | "O prazo, salvo se houver recurso, que suspende a contagem, é de dez dias." | "O prazo é de dez dias. O recurso suspende a contagem." |
| Um conceito, um nome | "Log", "ata" e "diário" para a mesma coisa | O mesmo termo do começo ao fim |

## Clichês de texto gerado

| Clichê | Evite | Prefira |
|---|---|---|
| "X, não Y" como muleta | "O painel é um retrato, não um diário." | "O painel mostra só o estado atual." |
| Travessão para encaixar aposto | "O painel — reescrito a cada sessão — mostra as pendências." | "O painel mostra as pendências. Ele é reescrito a cada sessão." |
| Anúncio do que vai ser dito | "É importante notar que o prazo mudou." | "O prazo mudou." |
| Ênfase vazia | "Uma solução robusta, abrangente e extremamente eficiente." | "A solução passou nos 40 testes e roda em três sistemas." |
| Trio por hábito | "De forma rápida, simples e segura." | Só o que você consegue mostrar: "em dois comandos" |
| Pergunta retórica | "Mas por que isso importa? Porque o prazo é curto." | "Isso importa porque o prazo é curto." |
| "Não é só X, é Y" | "Não se trata apenas de um arquivo, mas de uma filosofia." | "O arquivo guarda as decisões." |
| Metáfora de enfeite | "Vamos mergulhar no universo dos testes." | "Os testes ficam em `tests/`." |
| Conectivo de enchimento | "Além disso", "Nesse sentido" ou "Dito isso" abrindo cada parágrafo | Comece pelo assunto do parágrafo |
| Fecho que repete ou se oferece | "Em resumo, vimos que o prazo mudou. Espero ter ajudado!" | Termine quando a informação acabar |
| Elogio ao pedido | "Ótima pergunta!" | Comece pela resposta |
| Destaque demais | Negrito em toda frase, título para cada parágrafo, tópicos soltos | Destaque só o termo que o leitor vai procurar |
| Cautela empilhada | "Isso pode, possivelmente, em alguns casos, indicar um erro." | "Isso indica um erro no cálculo. Não conferi a tabela 2." |

## O endereço fica no link

O texto do link diz para onde ele leva. O endereço não aparece escrito no texto, nem solto entre
os sinais de menor e maior. A norma se cita pelo dispositivo, pelo título com a data e pelo
endereço oficial dentro do link, como no começo desta skill.

```markdown
Evite:   Leia o guia em https://example.org/guia.
Evite:   Para ler o guia, [clique aqui](https://example.org/guia).
Prefira: Leia o [Guia de exemplo, edição de 2026](https://example.org/guia).
```

## Nota de uso de IA

Um trabalho feito com apoio de inteligência artificial (IA) termina com uma nota curta e fiel.
Ela diz o que a ferramenta fez, o que a pessoa conferiu e como conferiu. As perguntas que vêm
antes da nota e o modelo estão em [`assets/nota-de-uso-de-ia.md`](assets/nota-de-uso-de-ia.md).
Leia esse arquivo antes de escrever a nota.

- Só entra o que o log da sessão sustenta.
- Frase automática que não é verdade fica de fora, como "todas as fontes foram lidas na íntegra".
- O agente rascunha a nota, e a pessoa que responde pelo trabalho confirma cada frase.

## Passo a passo

1. **Escreva a frase do leitor:** quem vai ler e o que fará depois.
2. **Ponha o essencial primeiro.** A resposta, o pedido ou a conclusão abrem o texto.
3. **Escreva o rascunho** com as técnicas da primeira tabela.
4. **Passe a lista de clichês.** Os de forma fixa se acham por busca no arquivo do texto:

   ```bash
   git grep -n -i --untracked -e "—" -e "importante notar" -e "vale ressaltar" -- docs/texto.md
   ```

   Nenhuma linha na saída quer dizer que esses não estão no texto. Os outros se acham relendo.
5. **Releia como o leitor.** Cada frase tem uma ideia? Cada sigla tem o nome completo na primeira
   vez? Cada número tem unidade e data? As ressalvas e os números do original continuam lá? Se
   houver alguém do público à mão, peça que leia e diga o que entendeu.
6. **Confira os links.** O endereço está dentro do link, e o texto do link diz o destino. Para os
   links entre arquivos do repositório:

   ```bash
   uv run python tools/verificar.py --so links
   ```

7. **Escreva a nota de uso de IA** ao fim de um trabalho que será entregue, como documento,
   relatório ou guia. Log de sessão, descrição de pull request (PR) e mensagem não levam nota.
8. **Registre no log da sessão** o que foi escrito e, em "Verificação", o que você conferiu
   (releitura, links, conteúdo preservado) e o que não conferiu.

## Armadilhas

| Sintoma | O que fazer |
|---|---|
| O texto ficou curto e perdeu um "salvo", um prazo ou um número | Compare com o original, item por item, e devolva o que saiu |
| O termo técnico exato virou um sinônimo vago | Volte ao termo e explique-o na primeira vez |
| O travessão saiu e entrou um parêntese longo no lugar | O problema é o aposto. Faça duas frases |
| Tudo virou lista de tópicos | Raciocínio com "porque" e "então" pede parágrafo. A lista serve a itens paralelos |
| A nota de uso de IA serviria a qualquer trabalho | Ela está genérica. Refaça com o log aberto: o que foi feito, por quem e como foi conferido |
| A lei ou a citação foi "melhorada" | Texto citado entra como está na fonte. Explique-o na frase seguinte |
| O mesmo conceito aparece com três nomes | Escolha um nome, o que o repositório já usa, e fique nele |

## Créditos

As ideias e as ferramentas desta skill têm autores: veja o [CREDITOS.md](../../../CREDITOS.md).
