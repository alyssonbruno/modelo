# ADR 0010: Licenças do modelo: MIT e CC BY

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, em resposta à pergunta da sessão; a pergunta e as
  opções estão no log

## Contexto

Este modelo é público e existe para ser copiado: pelo autor, nos repositórios novos dele, e por
alunos. Sem licença declarada, quem copia não sabe o que pode fazer. O repositório tem dois
tipos de material. O código são as ferramentas, as verificações, os scripts das skills e os
testes. Os textos são as instruções, as skills, as ADRs, os documentos e os modelos. O prompt
inicial pediu crédito aos autores das ideias usadas aqui. A licença decide se quem copia o
modelo mantém, por sua vez, o crédito dele.

## Opções consideradas

- **Sem exigir crédito, com MIT-0 no código e CC0 1.0 nos textos.** A CC0 dedica a obra ao
  domínio público, e quem copia não tem obrigação nenhuma. O crédito se perde na primeira cópia.
- **Licença com aviso por arquivo, a Apache-2.0.** Concede também licença de patentes. Exige
  entregar cópia da licença e marcar cada arquivo modificado, e quem adota um modelo modifica
  quase todos.
- **Uma licença de software para tudo.** É um arquivo só. Para textos, o costume é uma licença
  feita para eles.
- **MIT no código e CC BY 4.0 nos textos.** Cada material fica com a licença do seu tipo, e as
  duas pedem só o crédito. Quem copia precisa saber o que é código e o que é texto. Escolhida.

## Decisão

- **Código** sob a licença MIT, no arquivo [`LICENSE`](../../LICENSE). Quem copia mantém o aviso
  de copyright e o texto da permissão nas cópias e nas partes substanciais.
- **Textos** sob a licença CC BY 4.0, descrita em [`LICENSE-TEXTOS.md`](../../LICENSE-TEXTOS.md).
  São textos os arquivos `.md` e os modelos. Quem compartilha um texto, mesmo modificado, dá
  crédito ao autor, indica a licença com o link e diz se modificou.
- O aviso de copyright vai em nome do autor do modelo, como está no `LICENSE`.
- Cada skill declara as duas licenças no campo `license` do cabeçalho.
- Texto de terceiros não entra por cópia. O modelo usa as ideias com palavras próprias e dá o
  crédito no [`CREDITOS.md`](../../CREDITOS.md).

## Consequências

- Quem adota o modelo acrescenta o próprio nome ao `LICENSE` do repositório novo e mantém a
  linha do autor do modelo. O passo a passo está em
  [adotar o modelo](../processo/adotar-o-modelo.md).
- Texto de fonte com licença do tipo "compartilha igual" não pode ser copiado nem traduzido para
  dentro do modelo: isso obrigaria os textos a mudar de licença.
- São dois arquivos de licença para manter e explicar.

## Referências

- [Licença MIT](https://spdx.org/licenses/MIT.html), no registro da SPDX.
- [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/legalcode), texto legal, da Creative
  Commons.
- Opções recusadas: [MIT-0](https://spdx.org/licenses/MIT-0.html),
  [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/legalcode) e
  [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0).
