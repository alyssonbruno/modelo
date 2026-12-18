---
name: sessao
description: Conduz o ciclo de uma sessão de trabalho, do começo ao fim, com o log de sessão e o painel de estado em dia. Use quando for começar um trabalho que muda arquivos, retomar uma sessão aberta, registrar no log um pedido, uma decisão, uma entrega ou uma verificação, ou encerrar a sessão e entregá-la para revisão.
license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.
---

# Abrir, registrar e encerrar uma sessão

O agente não leva memória de uma sessão para a outra. A sessão seguinte só sabe o que esta gravou
e enviou: o log de sessão, que é o diário do que foi pedido, feito e decidido, e o painel de
estado (`ESTADO.md`), que é o retrato de onde o projeto está. Esta skill é o passo a passo do
ciclo. As regras e o porquê delas estão na
[ADR 0002](../../../docs/adr/0002-trabalhar-em-sessoes-com-log-e-painel-de-estado.md).

## Antes de começar

- Abra sessão para todo trabalho que muda arquivos. Para só responder a uma pergunta, não abra.
- Sem o uv ou sem terminal, siga [`docs/processo/contornos.md`](../../../docs/processo/contornos.md).
- Escreva o log durante a sessão, a cada pedido e a cada entrega. Log escrito de memória no fim
  perde pedidos e ganha detalhes que não aconteceram.
- O log fica no repositório, à vista de quem o lê. Segredos e dados pessoais não entram nele:
  veja os [guard rails](../../../docs/processo/guard-rails.md).
- Leia [`references/secoes-do-log.md`](references/secoes-do-log.md) antes de preencher o seu
  primeiro log. Ele diz o que cada seção leva e em que formato.
- Abra [`references/exemplo-de-log.md`](references/exemplo-de-log.md) quando tiver dúvida de
  formato ou de tom. É um log preenchido, com dados fictícios.

## Passo a passo

### Abrir

1. Veja se já existe uma sessão aberta:

   ```bash
   uv run python tools/sessao.py situacao
   ```

   Se existir e for a deste trabalho, é uma retomada. Não abra outra: leia o log dela inteiro,
   confira com `git log --oneline` e `git status --short` o que de fato foi gravado, anote a
   retomada em "Contexto herdado" e continue do passo 7. Se for de outro trabalho, pergunte à
   pessoa responsável se você a retoma ou a encerra antes.

   Se o log ainda está como veio do modelo, porque a pessoa responsável abriu a sessão para
   você, não é retomada: leia o que o passo 2 manda e continue do passo 5.

   Se não existir e o pedido for mudar o trabalho de um PR ainda sem merge, siga o passo 17.
2. Parta do ramo principal atualizado:

   ```bash
   git switch main
   git pull --ff-only origin main
   git fetch origin
   ```

   O `fetch` traz os ramos das outras sessões, que o `abrir` olha ao escolher o número. Se o
   `pull` recusar, o ramo principal local tem commits que o remoto não tem: pare e avise a pessoa
   responsável. Se o ambiente já pôs você num ramo próprio, fique nele e traga o ramo principal
   (skill [`git-e-pr`](../git-e-pr/SKILL.md), passo 5). Depois leia, nesta ordem: o [`ESTADO.md`](../../../docs/sessoes/ESTADO.md), o log mais recente do
   [índice das sessões](../../../docs/sessoes/README.md) e o
   [índice das ADRs](../../../docs/adr/README.md), em que só as de status `Aceita` valem.
3. Faça à pessoa responsável as perguntas que o log anterior e o painel marcaram "(perguntar)".
   Faça isso antes de trabalhar: a resposta pode mudar o que você faria. Na primeira sessão de
   um repositório criado a partir do modelo, pergunte também quais verificações ligar
   ([`adotar-o-modelo.md`](../../../docs/processo/adotar-o-modelo.md#ligar-as-verificações)).
4. Abra a sessão. O tema usa minúsculas, números e hífens:

   ```bash
   uv run python tools/sessao.py abrir glossario-do-guia --titulo "Glossário do guia"
   ```

   O comando só roda se `git status --short` não mostrar nada. Ele cria o ramo da sessão e o log
   a partir do modelo, refaz o índice, instala os ganchos do git, faz o commit de abertura e
   imprime o caminho do log. Se o ambiente impõe o nome do ramo, acrescente `--ramo-atual`. Os
   ganchos são do próprio repositório e não pedem rede. Se a abertura falhar e for desfeita, os
   ganchos que ela instalou saem junto.
5. Preencha logo "Participantes", "Pedidos" (com o pedido que abriu a sessão), "Objetivo" e
   "Contexto herdado".
6. Envie o ramo e abra o PR (pull request) em rascunho: skill `git-e-pr`, passos 3 e 4.

### Durante

7. **Pedidos.** Cada pedido da pessoa responsável entra em "Pedidos" assim que chega, com as
   palavras dela e na ordem de chegada. Não resuma e não corrija o texto.

   ```markdown
   1. > Monte um glossário com os termos técnicos do guia. […] Um termo por linha.
   2. > A lista de [omitido: nome de aluno] está em tmp/. Pode aproveitar.
   ```

   Corte um trecho longo com `[…]`. Troque segredo e dado pessoal por `[omitido: motivo]`. Antes
   de agir sobre um pedido novo, traga o ramo principal (skill `git-e-pr`, passo 5).
8. **Decisões.** O que cabe à pessoa responsável vira pergunta na conversa, com as opções, a
   recomendada primeiro e a consequência de cada uma. Junte as perguntas no começo da tarefa,
   para esperar uma vez só. O que depende da resposta espera, e você segue com o resto. Registre
   em "Decisões e porquês" a pergunta, as opções e a resposta com as palavras dela. A escolha que
   é sua (nomes, organização dos arquivos) entra marcada "(escolha do agente)", com o porquê.
   Decisão estrutural pede ADR: skill [`adr`](../adr/SKILL.md).
9. **Entregas.** A cada entrega pequena: atualize "O que foi feito" e "Em andamento", faça o
   commit da entrega com o log junto e envie o ramo (skill `git-e-pr`, passos 2 e 3).
10. **Verificação.** Ao conferir algo, anote na hora em "Verificado" o comando e o resultado, com
    a contagem. O que você não conferiu vai para "Não verificado", com o motivo.
11. **Problemas.** Erro, bloqueio ou surpresa entra em "Problemas e lições" quando acontece, com
    o contorno usado.

### Encerrar

12. Faça o commit do que ainda estiver pendente, fora o log e o painel. Depois rode os testes e
    as verificações e anote o resultado em "Verificado":

    ```bash
    uv run ruff check .
    uv run ruff format --check .
    uv run pytest
    uv run python tools/verificar.py
    ```

13. Complete o log. Nenhuma seção fica com o comentário de preencher que veio do modelo. "Em
    andamento" diz só "Nada.", e seção sem conteúdo diz "Nenhum." ou "Nenhuma.". Leve para
    "Pendências" o que ficou combinado só na conversa.
14. Reescreva o `ESTADO.md` como retrato de agora, mantendo os títulos que ele já tem:
    - na linha `**Última atualização:**`, a data e o link do log desta sessão;
    - o que funciona, só com o que foi verificado, e o que está quebrado ou sem teste;
    - as pendências abertas, cada uma com o responsável: saem as resolvidas, ficam as que
      continuam e entram as desta sessão, inclusive as "(perguntar)";
    - as decisões por ponteiro para o índice das ADRs, citando só as `Proposta` à espera de
      aceite;
    - nenhum relato do que a sessão fez: isso é do log.

    O painel tem teto de tamanho, o `estado_max_linhas` do `pyproject.toml`. Se passar, apague o
    que deixou de ser verdade e aponte para o log ou para um documento.
15. Veja o que falta e encerre:

    ```bash
    uv run python tools/sessao.py situacao
    uv run python tools/sessao.py encerrar
    ```

    O `encerrar` confere o log, o painel, os arquivos sem commit, as verificações e os testes, e
    lista todas as falhas de uma vez. Se houver falha, ele não grava nada: conserte e rode de
    novo. Quando passa, marca o log como encerrado, refaz os índices e faz o commit de
    encerramento, só com o log, o painel e os índices.
16. Envie o ramo, atualize a descrição do PR e tire-o do rascunho (skill `git-e-pr`, passo 4).
    Avise a pessoa responsável. Quem mescla é ela.

### Depois de encerrar

17. **Mudança pedida antes do merge.** A pessoa responsável ou a revisão pode pedir mudança com
    a sessão já encerrada. O log encerrado fica como está: não troque a `Situação` dele. Não
    parta do ramo principal, que ainda não tem o trabalho do PR. Entre no ramo do PR com
    `git switch <ramo>`, traga o ramo principal (skill `git-e-pr`, passo 5) e abra nele a sessão
    seguinte:

    ```bash
    uv run python tools/sessao.py abrir ajustes-do-glossario --ramo-atual
    ```

    Siga do passo 5 ao 16, com o ID novo nos commits. O PR é o mesmo: no passo 6, só envie o
    ramo, e acrescente o log novo à descrição do PR.

## Armadilhas

- **Escrever "verificado" sem ter conferido.** Sintoma: "os testes passam" sem comando nem
  contagem, ou com base numa rodada anterior à última alteração. Rode de novo e anote o comando
  e o resultado. O que não rodou vai para "Não verificado".
- **Inventar histórico na retomada.** Sintoma: numa conversa nova, ou com o contexto resumido,
  você escreve no log o que acha que fez. Reconstrua só do que está gravado: o log, os commits
  do ramo e o `git status`. O que não der para confirmar, pergunte à pessoa responsável ou
  registre como não confirmado.
- **Deixar pendência só na conversa.** Sintoma: "isso fica para depois" sem linha em
  "Pendências". A próxima sessão não lê a conversa. Escreva a pendência na hora, com o
  responsável, e leve-a ao painel ao encerrar.
- **Painel que vira histórico.** Sintoma: o `ESTADO.md` cresce a cada sessão, com parágrafos
  datados e itens já resolvidos. Reescreva em vez de acrescentar. A verificação `sessoes`
  reprova o painel acima do teto.
- **Resumir o pedido.** Sintoma: "Pedidos" diz "a pessoa pediu um glossário". Copie o texto dela.
- **Deixar as perguntas "(perguntar)" para o fim.** Sintoma: a resposta chega depois do trabalho
  e obriga a refazê-lo. Elas são o passo 3.
- **Contornar o `encerrar`.** Sintoma: trocar a `Situação` à mão, ou usar `--rapido` para fugir
  de um teste que falha. O `--rapido` pula o ruff e os testes e serve só onde eles não rodam.
  Nesse caso, diga em "Não verificado" que não rodaram.
- **Painel que não bate com o repositório.** Sintoma: o painel diz que falta algo que já existe.
  Corrija o painel e registre o achado em "Problemas e lições".
- **O ruff acusa um arquivo Markdown.** Sintoma: o `ruff format --check .` pede para reformatar
  um `.md`. Ele confere também os blocos de código `python` dos arquivos Markdown. Rode
  `uv run ruff format <arquivo.md>`, confira a mudança com `git diff` e faça o commit. O exemplo
  que deve ficar fora do estilo leva a linguagem `text`.
- **ID repetido depois de trazer o ramo principal.** Sintoma: a verificação `sessoes` acusa o
  mesmo ID em dois logs, porque outra sessão abriu a dela no mesmo dia, em outro clone. O log da
  outra sessão não muda. Dê ao desta o próximo número livre do dia: renomeie o arquivo com
  `git mv`, acerte a primeira linha e a linha do rodapé e rode `uv run python tools/indices.py`.
  Acerte também quem cita o log, como as ADRs desta sessão e o título do PR. O ramo e os commits
  já feitos ficam com o número antigo: registre a troca em "Problemas e lições" e use o ID novo
  nos commits seguintes.
- **Reescrever o log de uma sessão já mesclada.** O log guarda o que aconteceu na sessão e não se
  reescreve depois do merge. O erro achado depois se registra no log da sessão que o achou.

## Créditos

As ideias e as ferramentas desta skill têm autores: veja o [CREDITOS.md](../../../CREDITOS.md).
