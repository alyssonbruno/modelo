# Exceções das verificações

Cada verificação de [`tools/verificacoes/`](../verificacoes/) pode ter aqui um arquivo
`<nome-da-verificação>.txt` com os casos que ela deve deixar passar. A pasta só traz este README
e esses arquivos, sem subpastas: a verificação `excecoes` reprova qualquer outro arquivo.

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
