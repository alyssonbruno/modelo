# Conferir uma fonte: três perguntas

Leia este arquivo antes de mudar uma fonte de `localizada` para `conferida` e sempre que uma
fonte não abrir ou os dados dela não baterem. A fonte só é `conferida` quando passa pelas três
perguntas, nesta ordem.

## 1. Existe?

- Abra o endereço. Se a obra tem identificador persistente (o código que leva sempre à mesma
  obra, ainda que o endereço mude), use-o para chegar a ela.
- Busque o título exato, entre aspas, num catálogo ou numa base da área.
- Compare autor, ano, título e veículo com o documento real. O resultado da busca pode trazer
  esses dados errados.

Falha de acesso não prova que a obra não existe. Diga no log da sessão o que aconteceu, com a
palavra certa. Na tabela de fontes, a coluna Situação só aceita `localizada`, `conferida`,
`indisponível` e `descartada`. A última coluna abaixo diz qual delas fica:

| O que aconteceu | Quando usar | O que se pode concluir | Situação na tabela de fontes |
|---|---|---|---|
| indisponível | O endereço não abriu, pediu senha ou devolveu página de erro | Nada sobre a obra. Tente outro caminho ou peça o arquivo | `indisponível`, com o que foi tentado |
| não encontrada | A busca pelo título exato não achou nada | Ainda nada. Confira se a busca rodou de fato e repita em outro lugar | Continua `localizada` |
| dados divergentes | A obra existe, mas autor, ano, título ou veículo não batem | A referência está errada. Corrija pela obra | A mesma de antes. Corrija os dados da linha pela obra |
| comprovadamente fictícia | Buscas em mais de um lugar mostram que a obra ou o veículo não existem | Só aqui se conclui que a referência foi inventada | `descartada`, com o motivo |

## 2. Diz isso mesmo?

- Abra o texto e ache o trecho que sustenta a afirmação. Anote a página do arquivo.
- Leia o parágrafo inteiro e o anterior. A obra pode citar a ideia para discordar dela, ou tratar
  do assunto só de passagem.
- **Número:** ache a tabela ou a frase de origem e confira a unidade, o período e o universo.
- **Norma:** ache o dispositivo (artigo, parágrafo, inciso) e confira se a redação é a vigente.
  Trecho tachado ou marcado como revogado não vale como regra atual.
- **Citação literal:** compare letra por letra com a página, inclusive a pontuação.

Busca por significado e resumo automático acham o parágrafo, mas podem devolver o trecho cortado
ou reescrito. Servem para localizar. A letra se confere na página.

## 3. Vale como fonte para esta pergunta?

- **O tipo de fonte responde à pergunta?** A norma responde "o que a regra diz". A notícia
  responde "o que foi anunciado". Nenhuma das duas substitui o dado medido quando a pergunta
  pede dados.
- **É a fonte primária?** Quando o texto vai mandar fazer algo, confira na fonte que criou a
  regra ou o dado. Não confie em quem a comenta.
- **Está atualizada?** Veja a data e procure correção, retratação ou versão mais nova.
- **Que limites a própria fonte declara?** O método, o tamanho da amostra e as ressalvas dos
  autores entram na nota do documento.
- Selo de revisão e identificador persistente dizem que a obra existe e foi publicada. Eles não
  garantem que a conclusão dela está certa.

## O que conta como conferida

| Tipo de fonte | Conta | Não conta |
|---|---|---|
| Artigo, livro ou relatório | Leitura da íntegra ou das páginas usadas, com as páginas registradas | Resumo, trecho de busca, resposta de ferramenta |
| Norma | O dispositivo lido no texto oficial | Notícia sobre a norma, memória de quem escreve |
| Número ou dado | A tabela ou a base de origem aberta e lida | O número repetido por terceiros |
| Página da web | A página aberta e lida, com a data da consulta | O título e o trecho do resultado de busca |
| Áudio ou vídeo | Ouvido ou assistido, ou a transcrição lida (diga qual dos dois) | O título e a descrição |
| Licença da fonte | A licença lida na própria fonte | A licença presumida. Escreva "não conferida" |

## Quando a conferência falha

- A fonte não passa na pergunta 1 ou na 2: a frase que dependia dela sai do texto, ou fica com
  `[localizado]` e vira pendência no log.
- A fonte passa na 1 e na 2 e falha na 3: ela pode ficar na tabela como `descartada`, com o
  motivo, e o texto procura outra.
- Não foi possível confirmar um fato: a pendência do log diz "não afirmar" esse fato, com o que
  faltou conferir.
