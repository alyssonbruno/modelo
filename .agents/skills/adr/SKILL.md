---
name: adr
description: Registra uma decisão estrutural em uma ADR (registro de decisão) e conduz o aceite, a substituição e a revogação com a ferramenta do repositório. Use quando uma decisão for cara de desfazer ou mudar tecnologia, formato, estrutura ou processo, quando a pessoa responsável aceitar ou mudar uma decisão já registrada, ou quando for preciso saber qual ADR vale hoje.
license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.
---

# Registrar, aceitar e substituir uma ADR

Uma ADR (registro de decisão) guarda uma decisão estrutural com o contexto, as opções e as
consequências. Quem chega depois descobre por ela por que o repositório é como é e o que vale
hoje. Esta skill é o passo a passo com a ferramenta `tools/adr.py`. As regras (os três status, a
substituição por inteiro, a ADR aceita que não se edita) estão na
[ADR 0001](../../../docs/adr/0001-registrar-decisoes-com-adrs.md).

## Antes de começar

- Leia a ADR 0001 uma vez. Esta skill não repete as regras dela.
- Sem o uv ou sem terminal, siga [`docs/processo/contornos.md`](../../../docs/processo/contornos.md).
- Tenha a sessão aberta (skill [`sessao`](../sessao/SKILL.md)): a ADR nova nasce com o link do
  log.
- Quem decide é a pessoa responsável. O agente propõe, pergunta e registra a resposta.
- Veja se a decisão é estrutural. Na dúvida, pergunte à pessoa responsável.
  - **Vira ADR** a decisão que é cara de desfazer, ou que alguém questionaria ao ler o
    repositório. Exemplos: trocar uma tecnologia ou uma dependência, mudar o formato dos dados, a
    estrutura de pastas, o processo de trabalho ou a licença.
  - **Fica só no log**, em "Decisões e porquês": a escolha de quem implementa (nomes,
    organização do código), o que se desfaz com um commit e o valor de um parâmetro, que mora no
    `pyproject.toml` ou num arquivo de dados.

## Passo a passo

1. Veja o que já vale sobre o assunto:

   ```bash
   uv run python tools/adr.py lista --vigentes
   ```

   Se a decisão nova desmente alguma frase de uma ADR `Aceita`, ela é uma substituição. Siga
   também o passo 5.
2. Crie a ADR. O título afirma a decisão e vira o nome do arquivo:

   ```bash
   uv run python tools/adr.py nova "Manter o glossário em um arquivo único"
   ```

   O comando escolhe o número, cria o arquivo a partir do modelo com o status `Proposta`, põe o
   link do log da sessão aberta, refaz o índice e imprime o caminho. Não escolha o número nem
   copie o modelo à mão. Os exemplos a seguir supõem que a ADR recebeu o número 0031.
3. Preencha todos os campos marcados e apague o comentário de instruções. Uma decisão por ADR.
   - **Quem decidiu:** a pessoa responsável, com a indicação de onde está a resposta dela no log,
     ou o agente, como proposta à espera de aceite.
   - **Contexto:** o problema e as forças, para quem não participou da conversa.
   - **Opções consideradas:** as alternativas de verdade, com prós e contras. Inclua "não fazer
     nada" quando couber.
   - **Decisão:** uma frase clara e, depois, a justificativa. Diga o mecanismo e onde mora cada
     valor. O valor de hoje (número, versão, limite) fica fora da ADR.
   - **Consequências:** todas, inclusive as ruins e o que passa a ser obrigatório.
   - **Referências:** autores e fontes, com link, e as ADRs e os logs ligados, ou "Nenhuma."
4. Peça o aceite. Mostre à pessoa responsável a frase da decisão e as consequências e pergunte
   se ela aceita. Registre a resposta no log, com as palavras dela. Só depois do sim:

   ```bash
   uv run python tools/adr.py aceitar 31
   ```

   Sem ela na conversa, a ADR fica `Proposta`, e a pergunta vai para "Pendências" com a marca
   "(perguntar)". Uma `Proposta` ainda não vale: o que depende dela espera.

   Se ela recusar, registre a resposta do mesmo jeito e não rode `aceitar`. A `Proposta`
   recusada não se apaga nem se revoga: `revogar` só vale para uma `Aceita`. Ela se reescreve.
   Troque o título da primeira linha, o campo "Quem decidiu", a Decisão e as Consequências pelo
   que ela decidiu, ou escreva na Decisão que nada muda. A proposta recusada fica em "Opções
   consideradas", com o motivo da recusa. O nome do arquivo pode ficar como está, e os links
   continuam valendo. Depois peça o aceite do texto novo.
5. Substitua por inteiro, quando a nova muda uma `Aceita` (no exemplo, a 0024). Logo abaixo do
   cabeçalho da nova, diga quais ela substitui, com o texto "ADR" e o número de quatro dígitos:

   ```markdown
   Substitui por inteiro a ADR 0024. O que dela continua valendo está repetido na Decisão.
   ```

   Na Decisão, repita com as suas palavras tudo o que continua valendo da antiga. Depois que a
   nova for aceita (passo 4), revogue a antiga:

   ```bash
   uv run python tools/adr.py revogar 24 --pela 31
   ```

   O comando troca só a linha de status da antiga e recusa se a nova não a cita. Não mexa no
   resto do arquivo da antiga. Se a antiga já tinha revogado outras, o comando aponta essas
   também para a nova: quem revoga precisa estar `Aceita`, e a cadeia não fica presa numa ADR
   que deixou de valer.
6. Atualize quem cita a decisão antiga. Procure as citações:

   ```bash
   git grep -n "ADR 0024"
   ```

   Instruções, skills, documentos e comentários de código passam a citar a ADR que vale. As
   outras ADRs e os logs não mudam: são o histórico.
7. Confira. O segundo comando compara com o ramo principal e acusa a ADR aceita que foi editada:

   ```bash
   uv run python tools/verificar.py --so adrs,indices,links
   uv run python tools/verificar.py --so adr_imutavel --base origin/main
   ```

8. Faça o commit com o rodapé `ADR:` (skill [`git-e-pr`](../git-e-pr/SKILL.md), passo 2) e
   registre no log: a ADR em "O que foi feito" e, em "Decisões e porquês", quem decidiu e com
   que palavras.

## Armadilhas

- **Editar uma ADR `Aceita`.** Sintoma: a verificação `adr_imutavel` reprova no PR. Desfaça a
  edição e crie uma ADR nova que a substitua (passo 5). A ADR criada nesta sessão é exceção:
  enquanto o PR da sessão está aberto, ela ainda é rascunho e pode ser reescrita. A ADR revogada
  também não muda, nem na linha de status: para a decisão voltar a valer, crie uma ADR nova.
- **Trocar o status à mão.** Sintoma: o índice e o arquivo dizem coisas diferentes, ou a linha
  ganha uma nota ("Aceita em parte"). Use `aceitar` e `revogar`, que também refazem o índice.
- **Aceitar por conta própria.** Sintoma: `aceitar` sem resposta registrada no log. Só a pessoa
  responsável aceita. Deixe `Proposta` e pergunte.
- **Trabalhar em cima de uma `Proposta`.** Sintoma: código ou texto que já segue a decisão antes
  do sim. Se a resposta for outra, o trabalho se perde. Siga com o que não depende dela.
- **Valor dentro da ADR.** Sintoma: número, versão ou limite no texto. Mudar o valor passaria a
  pedir uma ADR nova. Escreva o mecanismo e o campo em que o valor mora.
- **Duas decisões numa ADR.** Sintoma: a seção "Decisão" junta duas escolhas que podem mudar em
  separado. Substituir uma das duas obriga a repetir a outra. Separe em duas ADRs.
- **"O resto segue a ADR antiga."** Sintoma: a ADR nova remete à que ela revoga. A revogada não
  vale mais nada: repita na nova o que continua valendo.
- **Citar ADR revogada como se valesse.** Sintoma: instrução ou comentário que aponta para uma
  ADR com status `Revogada pela`. Rode `lista --vigentes` e cite a que vale.
- **Número repetido depois de trazer o ramo principal.** Sintoma: a verificação `adrs` acusa
  duas ADRs com o mesmo número, porque outra sessão criou a dela antes. A desta sessão ainda é
  rascunho: renomeie o arquivo dela para o próximo número livre com `git mv` e acerte a primeira
  linha. Acerte também quem a cita: o log da sessão, a linha de status da ADR que ela revogou e
  o texto das outras ADRs desta sessão (procure com `git grep -n "ADR NNNN" -- docs`). Depois
  rode `uv run python tools/indices.py`.

## Créditos

As ideias e as ferramentas desta skill têm autores: veja o [CREDITOS.md](../../../CREDITOS.md).
