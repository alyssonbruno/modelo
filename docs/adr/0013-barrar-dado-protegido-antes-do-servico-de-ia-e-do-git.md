# ADR 0013: Barrar dado protegido antes do serviço de IA e do git

- **Status:** Aceita
- **Data:** 2026-12-03
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável pediu a skill e a recusa durante a sessão (o pedido está no log, em "Pedidos"); o desenho com varredor local e dois níveis é proposta do agente, que ela aceitou em resposta à pergunta da sessão; a resposta está no log

## Contexto

Este modelo será usado em trabalhos que lidam com dados de pessoas: turmas, pesquisas,
processos, atendimentos. Há dois pontos de que o dado não volta. Um agente de IA envia ao serviço
que o hospeda tudo o que lê, e o git guarda o que recebe em todas as cópias do repositório.

Chamamos de dado protegido, aqui, quatro coisas: a credencial (senha, chave, token), o dado
pessoal, o dado pessoal sensível e a informação sigilosa por lei, por contrato ou por decisão. A
lei de proteção de dados define dado pessoal como a informação relacionada a pessoa natural
identificada ou identificável, e trata como sensível o dado de certas categorias, entre elas a
saúde, "quando vinculado a uma pessoa natural".

As verificações que já existiam olhavam só os arquivos do repositório. Nada cobria o momento
anterior, em que a pessoa entrega um arquivo à sessão e o agente o abre.

## Opções consideradas

- **Só a regra escrita.** Confia no julgamento do agente. Para julgar, ele teria de ler o
  conteúdo, e ler já é enviar ao serviço de IA.
- **Um serviço externo ou um modelo de IA que detecte dados sensíveis.** Detecta melhor, mas
  envia o dado para descobrir se ele pode ser enviado, e cria dependência e custo.
- **Proibir a leitura de todo arquivo entregue sem autorização expressa.** É o mais seguro e
  torna o trabalho inviável: a pessoa passaria a autorizar tudo sem olhar.
- **Um varredor local, antes da leitura.** Nada sai da máquina. Enxerga só padrões e termos: não
  vê nome próprio, contexto nem imagem. Escolhida.

## Decisão

O agente recusa enviar dado protegido a um serviço de IA ou ao git. A regra por extenso está em
[`docs/processo/guard-rails.md`](../processo/guard-rails.md), e o passo a passo, na skill
[`proteger-dados`](../../.agents/skills/proteger-dados/SKILL.md).

O mecanismo é o varredor `tools/dados_sensiveis.py`:

- Ele roda antes de o agente ler um arquivo que veio de fora, antes de mandar texto a uma
  ferramenta externa e antes do commit. Responde com a categoria, o arquivo e a linha, e nunca
  com o valor encontrado.
- Há dois níveis. O **achado** é o padrão que se confere: credencial e identificador pessoal. O
  **indício** é o termo que pede julgamento de uma pessoa, como uma palavra de saúde ou uma
  marca de sigilo. O termo sensível vira achado quando o mesmo arquivo identifica uma pessoa.
- O que o varredor não consegue ler conta como não verificado, e o que não foi verificado não
  se envia sem a pessoa conferir.
- Com qualquer resultado diferente de "nada encontrado", o agente não abre nem envia o conteúdo:
  diz à pessoa o que o varredor viu e oferece as saídas.
- Os ganchos do git e a integração contínua reprovam o nível achado nos arquivos do
  repositório, pelas verificações `privacidade` e `segredos`, que usam o mesmo motor. Os
  indícios ficam fora delas, porque os próprios documentos falam desses temas.
- Os termos moram em `tools/termos-sensiveis.txt`, e as exceções, com motivo, em
  `tools/excecoes/`.

A recusa vale até a pessoa responsável responder. Ela pode dizer que o dado é fictício, que o
apontamento é engano ou que autoriza o uso, e a resposta vai para o log da sessão. O agente não
decide se há base legal para tratar um dado: quem decide é ela. O valor de uma credencial não se
lê nem com autorização.

## Consequências

- Passa a existir uma barreira antes dos dois pontos sem volta, e ela funciona sem rede.
- O varredor erra para os dois lados. Acusa texto que só fala de um tema, e deixa passar nome
  próprio, imagem e texto livre. Ele ajuda a leitura da pessoa e não a substitui.
- Passar no varredor não prova que o tratamento do dado é lícito. Quem responde por isso
  continua sendo a pessoa ou a organização que decide o que fazer com o dado.
- Sem terminal, o varredor não roda. Vale o que
  [`docs/processo/contornos.md`](../processo/contornos.md) diz: o agente não abre o arquivo e
  pede à pessoa que o confira.
- Há uma lista de termos para manter, e as exceções pedem o sim da pessoa responsável.

## Referências

- [Lei nº 13.709, de 14 de agosto de 2018](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/L13709compilado.htm)
  (Lei Geral de Proteção de Dados Pessoais), art. 5º, incisos I e II, de onde vêm as duas
  definições citadas no contexto. Texto compilado, conferido em 3 de dezembro de 2026.
- [ADR 0009](0009-guard-rails-em-camadas.md): as camadas de proteção, de que esta é uma parte.
- [ADR 0012](0012-contornos-para-trabalhar-sem-o-uv-e-sem-terminal.md): o que vale sem terminal.
