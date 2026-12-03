# Aviso de recusa: modelo

É o que o agente escreve à pessoa responsável quando recusa abrir, enviar ou gravar um conteúdo.
O aviso serve para ela decidir depressa: diz o que foi apontado, o que o agente deixou de fazer e
quais são as saídas.

## Regras do aviso

- Diga a categoria, o arquivo e a linha. Nunca o valor, nem um pedaço dele, nem com máscara.
- Copie as linhas da saída do varredor. Elas já vêm sem o valor.
- Diga o que você não fez: não abri, não enviei, não incluí no commit.
- Ofereça as saídas do [quadro de saídas](quadro-de-saidas.md) que servem ao caso, a recomendada
  primeiro e cada uma com a consequência.
- Não afirme que há violação da lei, nem que não há. Você relata o que o varredor apontou, e quem
  avalia é a pessoa responsável.
- Diga que o varredor erra para os dois lados: o apontamento pode ser engano, e pode haver mais
  do que ele apontou.

## Modelo

Troque cada trecho entre colchetes pelo que aconteceu e apague as linhas que não se aplicam.

```text
Não abri [arquivo]. O varredor apontou conteúdo que pode ser protegido, e, para mim, ler o
arquivo já é enviá-lo ao serviço de IA.

O que ele apontou, sem o valor:
- [arquivo]:[linha]  [nível]  [categoria]: [tipo]
- [arquivo]  não lido  [motivo]

O varredor reconhece formatos e termos. Ele pode ter se enganado, e pode haver mais do que ele
apontou.

Como podemos seguir. A escolha é sua:
1. [saída recomendada] Consequência: [o que muda no trabalho].
2. [outra saída] Consequência: [o que muda no trabalho].
3. Se o dado é fictício ou o apontamento é engano, diga, e eu registro a sua resposta no log.

Enquanto você não responde, sigo só com o que não depende desse arquivo.
```

## Variações

Troque a primeira frase do modelo conforme o caso.

| Situação | Primeira frase |
|---|---|
| Texto que ia para ferramenta externa, busca, API ou outro agente | "Não enviei o texto a [destino]. O varredor apontou nele conteúdo que pode ser protegido." |
| Commit preparado | "Não fiz o commit e tirei [arquivo] da preparação. O varredor apontou nele conteúdo que pode ser protegido." |
| Arquivo que o varredor não leu | "Não abri [arquivo]. O varredor não lê esse formato, e eu não envio o que não foi verificado. Você pode conferir o conteúdo ou me entregar uma versão em texto?" |
| Sem terminal | "Não abri [arquivo]. Aqui não consigo rodar o varredor. Você pode conferir se ele traz senha, dado de pessoa ou conteúdo sigiloso?" |
| Credencial | Acrescente ao fim: "Se essa credencial é de verdade e já passou por outro lugar, trate-a como exposta e troque-a." |

## Quando o dado já entrou

Use este texto se o dado já está na conversa, num arquivo do repositório ou num commit.

```text
Parei o trabalho. Conteúdo da categoria [categoria] entrou em [lugar: esta conversa, o arquivo,
o commit <identificador>]. Não vou repetir, resumir nem usar esse conteúdo.

O que eu não fiz: [não fiz outro commit, não enviei o ramo, não reescrevi o histórico].

O que cabe a você decidir:
1. [Se for credencial] Trocar a credencial. Apagar o texto não desfaz a exposição.
2. O que fazer com o histórico. Eu não o reescrevo por conta própria.
3. Se o caso pede aviso a mais alguém.

Vou registrar o incidente no log da sessão, sem o dado.
```
