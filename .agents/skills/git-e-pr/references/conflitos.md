# Resolver um conflito de merge

Leia quando o `git merge` terminar com a palavra `CONFLICT`. Os exemplos supõem o merge do passo
5 da skill [`git-e-pr`](../SKILL.md): você está no ramo da sessão e trouxe `origin/main`. Nesse
merge, `--ours` é o lado do ramo da sessão e `--theirs` é o lado do ramo principal.

## Passo a passo

1. Liste os arquivos em conflito. São as linhas que começam com duas letras, como `UU`:

   ```bash
   git status --short
   ```

2. Para cada arquivo, veja o que o ramo principal mudou e o que esta sessão mudou:

   ```bash
   git log --oneline HEAD..origin/main -- docs/guia/glossario.md
   git log --oneline origin/main..HEAD -- docs/guia/glossario.md
   ```

   O primeiro comando lista os commits do ramo principal que mexeram no arquivo, e o segundo,
   os da sessão. `git show <commit>` mostra o que cada um quis fazer.
3. Edite o arquivo, guardando a intenção dos dois lados, e apague as três marcas do conflito
   (`<<<<<<<`, `=======` e `>>>>>>>`). Se as duas intenções não cabem juntas, pare e pergunte à
   pessoa responsável, com as duas opções e a consequência de cada uma.
4. Trate os arquivos da tabela abaixo do jeito que ela diz.
5. Rode os testes e as verificações:

   ```bash
   uv run pytest
   uv run python tools/verificar.py
   ```

6. Conclua o merge, com um `git add` para cada arquivo resolvido:

   ```bash
   git add docs/guia/glossario.md
   git diff --cached --check
   git commit --no-edit
   ```

   O segundo comando acusa a marca de conflito que ficou para trás (`leftover conflict marker`).
   Se ele acusar, volte ao passo 3 antes do commit.

7. Registre no log, em "Problemas e lições": os arquivos, o que cada lado queria e como ficou.

Para desistir e voltar ao estado de antes do merge, use `git merge --abort`.

## Arquivos que não se resolvem à mão

| Arquivo | Como resolver |
|---|---|
| A tabela de `docs/adr/README.md` ou de `docs/sessoes/README.md` | Fique com um dos lados e rode `uv run python tools/indices.py`, que regrava a tabela |
| `uv.lock` | Resolva antes o `pyproject.toml`. Depois rode `git checkout --theirs uv.lock` e `uv lock` (skill [`uv`](../../uv/SKILL.md)) |
| `requirements.txt` e `requirements-dev.txt` | Resolva antes o `uv.lock`. Depois rode `uv run python tools/requisitos.py` |
| O log de outra sessão | Fique com o lado do ramo principal: `git checkout --theirs <arquivo>`. O log de outra sessão não se reescreve |
| `docs/sessoes/ESTADO.md` | Junte o que os dois lados dizem que vale agora. Você vai reescrevê-lo ao encerrar |

Duas ADRs com o mesmo número não aparecem como conflito, porque são arquivos diferentes. Quem
acusa é a verificação `adrs`. O conserto está nas armadilhas da skill
[`adr`](../../adr/SKILL.md).

Dois logs com o mesmo ID também não aparecem como conflito. Quem acusa é a verificação
`sessoes`. O conserto está nas armadilhas da skill [`sessao`](../../sessao/SKILL.md).

## Armadilhas

- **Ficar com um lado sem ler o outro.** Sintoma: o trabalho de outra sessão some do arquivo
  depois do merge. Leia os commits dos dois lados (passo 2) antes de editar.
- **Marca de conflito esquecida.** Sintoma: um arquivo com `<<<<<<<` vai para o commit. O
  `git diff --cached --check` do passo 6 existe para pegar isso: não o pule.
- **Concluir sem rodar os testes.** Sintoma: cada lado passava sozinho, e a junção falha. Rode
  o passo 5 antes do passo 6.
