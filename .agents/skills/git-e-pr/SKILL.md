---
name: git-e-pr
description: Leva o trabalho da sessão ao repositório remoto com ramo próprio, commits pequenos no formato do repositório e um PR em rascunho mantido em dia. Use quando for criar o ramo, fazer um commit, escrever a mensagem de um commit, enviar o ramo, abrir ou atualizar o PR, trazer o ramo principal para o ramo da sessão ou resolver um conflito.
license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.
---

# Criar o ramo, fazer commits e manter o PR

O trabalho de uma sessão chega ao ramo principal por um único PR (pull request), que só a pessoa
responsável mescla. Esta skill mostra como manter o ramo, os commits e o PR para que o
repositório remoto mostre sempre o estado do trabalho e para que a sessão inteira se desfaça com
uma reversão. As regras de ramos e de PR estão na
[ADR 0004](../../../docs/adr/0004-um-ramo-por-sessao-e-so-o-ramo-principal-protegido.md). O
formato das mensagens de commit, que os ganchos conferem, está descrito na
[ADR 0005](../../../docs/adr/0005-commits-convencionais-com-rodape-de-sessao.md).

## Antes de começar

- O que o agente nunca faz no git, com o porquê de cada item, está nos
  [guard rails](../../../docs/processo/guard-rails.md). Leia antes do primeiro commit.
- Sem o uv ou sem terminal, siga [`docs/processo/contornos.md`](../../../docs/processo/contornos.md).
- Os ganchos do git conferem o ramo e a mensagem de cada commit. Onde foi ligada, a guarda de
  comandos avalia o comando antes de ele rodar. Se um deles barrar, leia o motivo e a
  alternativa que ele mostra. Não contorne.
- Os exemplos usam `main` como ramo principal e `origin` como remoto. Os ramos protegidos deste
  repositório são os de `ramos_protegidos`, no `pyproject.toml`.

## Passo a passo

1. **Parta do ramo principal atualizado.**

   ```bash
   git switch main
   git pull --ff-only origin main
   git fetch origin
   ```

   O `git fetch origin` traz os ramos das outras sessões, e o `abrir` olha esses ramos ao
   escolher o número da sessão. Depois abra a sessão (skill [`sessao`](../sessao/SKILL.md)), que
   cria o ramo. Se o `pull` recusar, o ramo principal local tem commits que o remoto não tem:
   pare e avise a pessoa responsável. Se o ambiente já pôs você num ramo próprio, fique nele,
   traga o ramo principal (passo 5), rode `git fetch origin` e abra a sessão com `--ramo-atual`.
2. **Faça commits pequenos, com os arquivos pelo nome.** Uma entrega por commit.

   ```bash
   git status --short
   git add tools/glossario.py tests/test_glossario.py
   git add docs/sessoes/2026-03-09-02-glossario-do-guia.md
   git diff --staged --stat
   uv run python tools/dados_sensiveis.py --preparados
   git commit -m "feat(glossario): cria o script que ordena os termos" -m "Sessao: 2026-03-09-02"
   ```

   O `--preparados` varre o que vai entrar no commit, antes dele (skill
   [`proteger-dados`](../proteger-dados/SKILL.md), passo 5). Com achado, indício ou arquivo não
   lido, não faça o commit: siga a skill.

   A primeira linha é `tipo(escopo): descrição`. O tipo é um dos de `tipos_de_commit`, no
   `pyproject.toml`, e o escopo é opcional. A descrição diz o que o commit faz, em português, no
   presente ("cria", "corrige", "registra"), sem ponto final, e cabe no teto de
   `commit_primeira_linha_max`, também no `pyproject.toml`. O rodapé `Sessao:` leva o ID da
   sessão e é obrigatório. A mensagem não leva a marca que desliga a integração contínua
   (`[skip ci]` e as variantes), e os prefixos `fixup!`, `squash!` e `amend!` não são aceitos. O
   envio confere de novo as mensagens dos commits novos: se recusar o último, ainda não enviado,
   corrija com `git commit --amend`.

   Com corpo, ou com o rodapé `ADR:` (o commit que cria ou aplica uma ADR), grave a mensagem num
   arquivo de `tmp/` e use `git commit -F tmp/mensagem.txt`. Os rodapés ficam juntos, no último
   parágrafo:

   ```text
   docs(adr): registra a decisão de manter o glossário em um arquivo único

   A busca e a conferência de termo repetido ficam num lugar só.

   Sessao: 2026-03-09-02
   ADR: 0031
   ```

   Outras primeiras linhas válidas:

   ```text
   fix(glossario): ordena os termos sem contar os acentos
   test(glossario): cobre o termo repetido
   docs(sessao): registra as decisões sobre o glossário
   chore: atualiza as dependências de desenvolvimento
   ```

3. **Envie o ramo cedo e a cada entrega.** No primeiro envio, dê o nome do ramo:

   ```bash
   git push -u origin sessao/2026-03-09-02-glossario-do-guia
   ```

   Nos seguintes, basta `git push`. O que não foi enviado não existe para a próxima sessão.
4. **Abra o PR em rascunho logo depois do primeiro envio.** Use a página do serviço de
   hospedagem do repositório, ou o cliente de linha de comando dele. O destino é o ramo
   principal, e o título é o do log: `Sessão 2026-03-09-02: Glossário do guia`. A descrição segue
   o [modelo de descrição de PR](../../../.github/pull_request_template.md) e sai do log:

   | Na descrição do PR | Vem do log |
   |---|---|
   | Objetivo | "Objetivo" |
   | O que foi feito | "O que foi feito" |
   | O que ficou de fora | "Em andamento" e "Pendências" |
   | Decisões | "Decisões e porquês", com quem decidiu e a ADR |
   | Como verificar | "Verificação": os comandos, o que foi verificado e o que não foi |
   | Log da sessão | O caminho do arquivo do log |

   Atualize a descrição a cada entrega. Escreva os caminhos por extenso: o link relativo do log
   não funciona na descrição. Ao encerrar a sessão, atualize a descrição pela última vez e tire
   o PR do rascunho. Se você não tem como abrir o PR, entregue o título e a descrição prontos à
   pessoa responsável e registre isso em "Pendências".
5. **Traga o ramo principal por merge a cada nova orientação** da pessoa responsável, antes de
   agir sobre ela:

   ```bash
   git fetch origin main
   git merge --no-edit origin/main
   ```

   O `--no-edit` aceita a mensagem que o git gera, sem abrir um editor. Os ganchos aceitam essa
   mensagem como está.
6. **No conflito, leia os dois lados antes de resolver.** Veja o que cada lado quis fazer e
   guarde as duas intenções. Se elas não cabem juntas, é uma decisão: pergunte à pessoa
   responsável. Quando o `git merge` acusar conflito, siga
   [`references/conflitos.md`](references/conflitos.md), que traz os comandos e os casos do
   índice, do `uv.lock` e do painel. Para desistir e voltar ao estado de antes do merge, use
   `git merge --abort`.
7. **Confira e registre.**

   ```bash
   git status --short
   git log --oneline origin/main..HEAD
   uv run python tools/verificar.py --so commits --base origin/main
   ```

   O primeiro comando não deve mostrar nada pendente. O segundo lista os commits da sessão. O
   terceiro confere as mensagens. Anote no log, em "Verificado", o que rodou e o resultado.

## Armadilhas

- **`git add -A` ou `git add .`** Sintoma: o commit leva arquivo que você não tocou (uma saída,
  um rascunho, um `.env`). Antes do commit, tire-o com `git restore --staged <arquivo>`. Depois
  do commit, faça outro que o remova com `git rm --cached <arquivo>`. Se era um segredo, pare e
  avise a pessoa responsável: o arquivo sai, mas o segredo continua no histórico e precisa ser
  trocado.
- **Rodapés em parágrafos separados.** Sintoma: `Sessao:` e `ADR:` passados cada um num `-m`. O
  gancho aceita, mas o git só trata como rodapé o último parágrafo, e a busca por rodapé deixa
  de achar o primeiro. Use o arquivo de mensagem do passo 2.
- **O gancho recusou a mensagem.** O commit não foi feito e nada se perdeu. Corrija a mensagem
  como o gancho mostra e repita o `git commit`.
- **Mensagem fora do formato num commit já enviado.** Sintoma: a verificação `commits` reprova
  no PR. Não reescreva o commit. Avise a pessoa responsável e peça a exceção, como dizem os
  guard rails.
- **Commit recusado no ramo principal.** Sintoma: você trabalhou sem abrir a sessão, ou está no
  ramo errado. Se a sessão existe, entre no ramo dela com `git switch <ramo>`: as alterações sem
  commit vão junto. Se não existe, guarde as alterações com `git stash -u`, abra a sessão e
  traga-as de volta com `git stash pop`.
- **Envio recusado porque o remoto tem commits que você não tem.** Sintoma: outra sessão enviou
  para o mesmo ramo. Traga-os com `git pull --no-rebase origin <ramo>` e, se houver conflito,
  siga o passo 6.
- **Vontade de arrumar o histórico.** Sintoma: você pensa em juntar, reordenar ou refazer
  commits já enviados. Os logs citam esses commits, e a sessão entra no ramo principal por um
  commit de merge. Conserte com um commit novo ou com `git revert <commit>`.
- **PR com o destino errado ou fora do rascunho.** Confira os dois logo depois de abrir.
- **Mensagem vaga.** Sintoma: "ajustes", "correções", "continua". Diga o que o commit muda.

## Créditos

As ideias e as ferramentas desta skill têm autores: veja o [CREDITOS.md](../../../CREDITOS.md).
