# Exceções das verificações

Cada verificação de [`tools/verificacoes/`](../verificacoes/) pode ter aqui um arquivo
`<nome-da-verificação>.txt` com os casos que ela deve deixar passar. O arquivo só existe quando
há exceção: quem grava a primeira linha o cria. A pasta só traz este README e esses arquivos, sem
subpastas: a verificação `excecoes` reprova qualquer outro arquivo.

## Formato

```text
# linhas que começam com "#" são comentário
chave | motivo
```

- Uma exceção por linha. A **chave** é o que a verificação informa no achado.
- O **motivo** é obrigatório. Linha sem motivo não vale e é acusada pela verificação
  `excecoes`: exceção sem motivo é exceção que ninguém ousa apagar depois.
- Só entra o falso positivo ou o caso que a pessoa responsável aceitou. Exceção não serve para
  calar uma regra por comodidade.

## Quem escreve

A pessoa responsável pelo repositório. O agente propõe a linha na conversa, com o motivo, e só a
grava depois do sim (ver [guard rails](../../docs/processo/guard-rails.md)).

## A chave de cada verificação

A mensagem do achado traz a chave pronta para copiar. Em toda verificação, a exceção não serve
para calar a regra por comodidade. Os caminhos partem da raiz do repositório, com "/".

### `adr_imutavel`

- **Chave:** o nome do arquivo da ADR (`0007-titulo-da-decisao.md`).
- **Serve para:** corrigir o caminho de um link numa ADR aceita, quando o arquivo apontado mudou
  de nome. A linha sai assim que o PR da correção for mesclado: enquanto existe, qualquer
  mudança no arquivo passa, e a verificação avisa a exceção sem uso.
- **Não serve para:** mudar o texto de uma decisão aceita. Para isso, uma ADR nova a substitui
  ([ADR 0001](../../docs/adr/0001-registrar-decisoes-com-adrs.md)).

### `commits`

- **Chave:** o começo do hash do commit, com 7 caracteres ou mais (`git log --oneline`).
- **Serve para:** o commit já enviado com a mensagem fora do formato. O histórico não se
  reescreve.
- **Não serve para:** o commit ainda não enviado, que se corrige.

### `estrutura`

- **Chave:** o caminho do arquivo ou da pasta que a verificação cobra.
- **Serve para:** o repositório que dispensou de propósito um arquivo que o modelo promete. O
  motivo aponta a decisão (a ADR ou o log).
- **Não serve para:** o arquivo que sumiu por engano.

### `formato`

- **Chave:** o caminho do arquivo. A exceção dispensa todas as regras da verificação para ele.
- **Serve para:** a cópia fiel de outra fonte, o arquivo gerado por programa que não se
  configura, ou o arquivo maior que o teto por motivo que a pessoa responsável aceitou.
- **Não serve para:** fugir do conserto. Espaço no fim da linha e falta da quebra final se
  consertam no arquivo.

### `historico`

- **Chave:** `hash:arquivo`, com o começo do hash do commit (7 caracteres ou mais).
- **Serve para:** o commit já enviado com dado pessoal ou segredo, depois que a pessoa
  responsável tratou o caso (trocou a credencial na origem, avisou quem precisava saber). O
  motivo diz o que foi feito. Depois do merge a linha sobra, a verificação avisa, e ela se
  apaga. As exceções de `privacidade` e de `segredos` valem também aqui.
- **Não serve para:** calar o achado antes de tratar o caso. A exceção não tira o dado do
  histórico. Nunca copie o valor para cá: a chave é o lugar.

### `instrucoes`

- **Chave:** o caminho citado entre crases no `AGENTS.md`, como está escrito lá.
- **Serve para:** o caminho que ainda não existe por bom motivo (nasce no primeiro uso) e o
  trecho entre crases que parece caminho e não é.
- **Não serve para:** o arquivo que mudou de nome ou foi apagado (corrija a menção), o tamanho
  do `AGENTS.md` nem a skill sem link.

### `licencas`

- **Chave:** o nome da distribuição instalada. Maiúsculas, "-", "_" e "." não contam. Vale para
  qualquer versão.
- **Serve para:** a distribuição sem licença nos metadados, com metadados errados ou com escolha
  de licença, depois de conferida na fonte. O motivo diz qual licença vale e onde foi conferida.
- **Não serve para:** aceitar GPL, AGPL ou LGPL. Mudar essa regra pede ADR nova.

### `links` (e os links dos `SKILL.md`, na `skills`)

- **Chave:** `arquivo:alvo`, com o alvo igual ao que está entre os parênteses do link.
- **Serve para:** o modelo cujo link só vale no lugar para onde é copiado, o link para arquivo
  que só nasce no primeiro uso, e o link de um registro que não se edita (ADR, log encerrado)
  para um arquivo que saiu por decisão registrada.
- **Não serve para:** o link quebrado num arquivo que se pode editar: corrija o link.

### `privacidade`

O varredor `tools/dados_sensiveis.py` segue as mesmas exceções.

- **Chave:** `arquivo:trecho`, com o e-mail, o CPF ou o número de cartão igual ao do arquivo (a
  verificação não mostra o trecho: quem escreve é quem conhece o dado); ou só `arquivo`, para o
  arquivo que o varredor não leu e que a pessoa responsável conferiu à mão.
- **Serve para:** o falso positivo, o endereço público que a pessoa responsável decidiu manter e
  o arquivo não lido que ela conferiu.
- **Não serve para:** pôr dado pessoal de verdade no repositório. Trocar o dado por um exemplo
  fictício vem antes de pedir a exceção.

### `segredos`

O varredor `tools/dados_sensiveis.py` segue as mesmas exceções.

- **Chave:** `arquivo:linha`, como o achado mostra. Se a linha muda de lugar, a exceção deixa de
  valer, de propósito. Para um `.env` que a pessoa responsável decidiu versionar, só o caminho.
- **Serve para:** o valor com cara de segredo que não dá acesso a nada.
- **Não serve para:** manter segredo de verdade. Segredo que entrou num commit enviado está
  vazado: troque-o na origem. Nunca copie o valor para cá.

### `termos`

- **Chave:** `arquivo:termo`, com o termo como está em `tools/termos-vetados.txt`. Vale para o
  conteúdo e o caminho do arquivo.
- **Serve para:** o arquivo que precisa citar o nome por obrigação, como um crédito ou uma
  licença.
- **Não serve para:** liberar o termo no repositório todo. Se o termo deixou de ser vetado,
  apague-o da lista.
