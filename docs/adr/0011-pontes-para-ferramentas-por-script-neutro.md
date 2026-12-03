# ADR 0011: Pontes para ferramentas por script neutro

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, em resposta à pergunta da sessão; a pergunta e as
  opções estão no log

## Contexto

A [ADR 0003](0003-instrucoes-no-agents-md-e-skills-em-pasta-neutra.md) pôs as instruções no
`AGENTS.md` e as skills em `.agents/skills/`. Nem toda ferramenta de IA lê esses dois lugares.
Algumas procuram um arquivo de instruções com outro nome, ou uma pasta de skills própria. Quem
adota o modelo com uma delas precisa de uma ligação. Se o modelo trouxesse os arquivos de cada
ferramenta, ele carregaria nomes de produtos, envelheceria a cada ferramenta nova e voltaria a
ter o mesmo texto em vários lugares.

## Opções consideradas

- **Não fazer nada.** Não há código a manter. Cada pessoa cria a ligação de um jeito, e quem
  copia o texto fica com uma cópia que diverge.
- **Trazer os arquivos das ferramentas mais usadas.** Funciona logo depois de clonar. Põe nomes
  de produtos no modelo e envelhece.
- **Um script neutro, que recebe os nomes de quem o roda.** O modelo não cita ferramenta
  nenhuma. Quem adota precisa rodar o script e saber os nomes. Escolhida.

## Decisão

O modelo não traz arquivo nem pasta de nenhuma ferramenta. O script
[`tools/pontes.py`](../../tools/pontes.py) cria as pontes na cópia de quem adota, com os nomes
que a pessoa informar.

- **Ponte das instruções:** um arquivo na raiz, com o nome que a ferramenta procura. Ele manda
  ler o `AGENTS.md` e diz que ele é a única fonte de instruções. O script marca o arquivo com um
  comentário e só substitui arquivo que tenha essa marca.
- **Ponte das skills:** um link simbólico relativo, da pasta que a ferramenta lê para
  `.agents/skills`. Onde o sistema não deixa criar o link, o script copia a pasta e grava dentro
  dela um arquivo `.ponte`. As verificações de formato ignoram toda pasta que tenha
  esse arquivo. As de proteção (`privacidade`, `segredos` e `termos`) leem a pasta como as outras.
- A ponte só aponta. Ela nunca traz regra.

## Consequências

- Ferramenta nova não pede mudança no modelo.
- Quem adota roda o script uma vez para cada ferramenta e precisa saber que arquivo e que pasta
  ela lê. A documentação da ferramenta diz.
- A cópia fica para trás quando uma skill muda. Ela se refaz rodando o comando de novo.
- As verificações não leem as skills duas vezes: elas pulam os links simbólicos e as cópias
  marcadas.

## Referências

- O guia de implementação citado na ADR 0003 descreve a pasta neutra e registra que algumas
  ferramentas leem também uma pasta própria.
- Como criar as pontes ao adotar o modelo: [adotar o modelo](../processo/adotar-o-modelo.md).
