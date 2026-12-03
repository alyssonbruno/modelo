---
name: uv
description: Mantém o ambiente Python do repositório com o uv, da instalação do que está travado à troca de uma dependência com o uv.lock em dia. Use quando for preparar ou atualizar o ambiente, rodar um comando ou os testes, incluir, remover ou atualizar uma dependência, conferir o uv.lock, instalar o próprio uv, iniciar um projeto Python novo, ou quando um comando do uv falhar.
license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.
---

# Manter o ambiente Python com o uv

O uv instala o Python, cria o ambiente virtual do projeto (a pasta `.venv`), instala as
dependências e roda os comandos dentro dele. O `pyproject.toml` diz o que o projeto aceita, e o
`uv.lock` diz as versões exatas que todos usam. Esta skill existe porque esses arquivos mudam
juntos, e quase todo erro com o uv vem de mudar um deles sem o outro.

## Antes de começar

- O uv é o caminho padrão deste repositório. A decisão está na
  [ADR 0006](../../../docs/adr/0006-ambiente-python-gerenciado-pelo-uv.md).
- Sem o uv ou sem terminal, siga [`docs/processo/contornos.md`](../../../docs/processo/contornos.md).
- Rode os comandos da raiz do repositório.
- Confira a versão com `uv --version`. O mínimo que o repositório aceita está em
  `required-version`, no [`pyproject.toml`](../../../pyproject.toml). Com um uv mais antigo, todo
  comando falha com `Required uv version ... does not match the running version`.
- Dependência nova é código de terceiros que passa a rodar na máquina. A regra de licença está na
  [ADR 0007](../../../docs/adr/0007-so-dependencias-de-licenca-permissiva.md).

O que entra no git e quem escreve cada arquivo:

| Arquivo | O que guarda | Quem escreve |
|---|---|---|
| `pyproject.toml` | as dependências e a faixa de versões aceita | `uv add` e `uv remove`; os comentários, você |
| `uv.lock` | as versões exatas, iguais para todos | só o uv |
| `.python-version` | a versão do Python do ambiente | `uv python pin` |
| `requirements.txt` e `requirements-dev.txt` | cópia do `uv.lock` para quem não tem o uv | uma ferramenta, a partir do `uv.lock` |

A pasta `.venv` não entra no git: o `uv sync` a recria. O `uv.lock` e os dois arquivos de
requisitos não se editam à mão. O comando que gera os arquivos de requisitos está em
[`contornos.md`](../../../docs/processo/contornos.md).

Leia [`references/comandos.md`](references/comandos.md) quando a tarefa for instalar ou atualizar
o uv, iniciar um projeto novo, trocar a versão do Python, criar um grupo de dependências,
escrever um script com dependências próprias, rodar uma ferramenta avulsa, atualizar as versões
travadas, exportar o `uv.lock`, limpar o cache ou entender uma mensagem de erro.

## Passo a passo

### Preparar o ambiente

1. Instale o que está travado:

   ```bash
   uv sync
   ```

   Resultado: o `.venv` com as dependências e o grupo `dev`, nas versões do `uv.lock`. O
   `uv sync` deixa o ambiente igual ao `uv.lock`: instala o que falta e desinstala o que sobra.

2. Para extrair tabelas de PDF, some o grupo opcional `tabelas`:

   ```bash
   uv sync --group tabelas
   ```

   O grupo sai no próximo `uv sync` sem `--group`. Repita o comando quando precisar dele.

3. Onde ninguém está olhando (integração contínua, script), instale com `uv sync --locked`. Com
   `--locked`, o uv falha se o `uv.lock` não corresponde ao `pyproject.toml`. Sem ele, o uv
   reescreve o `uv.lock` e segue. É assim que o fluxo
   [`verificar.yml`](../../../.github/workflows/verificar.yml) instala.

### Rodar um comando

4. Use `uv run`, sem ativar o ambiente:

   ```bash
   uv run pytest
   uv run ruff check .
   uv run python tools/verificar.py
   ```

   Antes de rodar, o `uv run` confere o `uv.lock` e o ambiente e atualiza o que estiver atrasado. As
   opções do uv vêm antes do comando: `uv run --locked pytest`.

### Mudar uma dependência

5. Pergunte antes de incluir uma dependência. Diga à pessoa responsável o pacote, para que serve
   e a licença que ele declara, e espere o sim.

6. Mude com o uv. Ele atualiza o `pyproject.toml`, o `uv.lock` e o `.venv` de uma vez:

   ```bash
   uv add "pacote>=1,<2"              # dependência de uso
   uv add --dev pacote                # só para desenvolver e testar (grupo dev)
   uv add --group tabelas pacote      # grupo opcional
   uv remove pacote                   # com --dev ou --group, tira do grupo
   uv lock --upgrade-package pacote   # versão mais nova, dentro da faixa aceita
   ```

   O `uv lock --upgrade-package` muda só o `uv.lock`: rode `uv sync` em seguida.

7. Abra o `pyproject.toml` e acerte os comentários. Cada dependência tem, na linha de cima, um
   comentário que diz para que ela serve. Versão fixa (`==`) e teto (`<`) dizem também o motivo.
   O `uv add` grava a linha sem comentário, e o `uv remove` deixa o comentário da linha que saiu.

8. Se você mudou uma faixa ou um grupo direto no `pyproject.toml`, trave de novo com `uv lock`.

### Conferir e registrar

9. Regrave os dois arquivos de requisitos, para que acompanhem o `uv.lock` novo. O comando está em
   [`contornos.md`](../../../docs/processo/contornos.md), na parte sobre o que não se faz sem o
   uv.

10. Confira o `uv.lock`, os arquivos gerados, as licenças e os testes:

    ```bash
    uv lock --check
    uv run python tools/verificar.py --so requisitos,licencas
    uv run pytest
    ```

    O `uv lock --check` sai com código 0 quando o `uv.lock` está em dia. As duas verificações
    mostram o conserto quando reprovam.

11. Faça um commit com os arquivos que mudaram juntos (`pyproject.toml`, `uv.lock` e os dois
    arquivos de requisitos) e registre no log da sessão: em "O que foi feito", a dependência e o
    motivo; em "Decisões e porquês", a pergunta e a resposta; em "Verificação", os comandos do
    passo 10 e o resultado de cada um.

## Armadilhas

- **Opção do uv depois do comando.** `uv run pytest --locked` entrega `--locked` ao pytest.
  Sintoma: o programa reclama de uma opção que não conhece, ou a opção não faz efeito. Escreva
  `uv run --locked pytest`.
- **`uv pip install` dentro do projeto.** O pacote entra no `.venv`, mas não no `pyproject.toml`
  nem no `uv.lock`. Sintoma: `ModuleNotFoundError` depois do próximo `uv sync`, ou na máquina de
  outra pessoa. Use `uv add`.
- **`uvx` para o que precisa do projeto.** O `uvx` roda a ferramenta num ambiente à parte, sem as
  dependências do projeto. Sintoma: `uvx pytest` falha com `ModuleNotFoundError` num pacote que
  está instalado. Use `uv run pytest`.
- **`pyproject.toml` editado à mão sem `uv lock`.** Sintoma na integração contínua:
  `The lockfile at uv.lock needs to be updated, but --locked was provided`. Sintoma na sua
  máquina: o `uv run` reescreve o `uv.lock` calado, e ele aparece no `git status`. Rode `uv lock`,
  leia o diff e faça o commit dos dois arquivos juntos.
- **Versão fixa sem comentário.** Sintoma: ninguém sabe se pode atualizar, ou o comentário de uma
  dependência removida passa a parecer da linha de baixo. Refaça o passo 7.
- **Grupo opcional que some.** O `uv sync` e o `uv remove` desinstalam os grupos opcionais.
  Sintoma: `ModuleNotFoundError: No module named 'pdfplumber'`. Rode `uv sync --group tabelas`
  de novo. Para ver o que um sync faria, sem fazer: `uv sync --check`.
- **Linha `revision` do `uv.lock` que muda junto.** Versões diferentes do uv podem gravar o
  `uv.lock` com outro número em `revision`. Sintoma: o diff do `uv.lock` traz essa linha trocada,
  além da mudança que você pediu. Rode `uv lock --check`: se passar, o `uv.lock` está certo, e a
  linha fica como o uv gravou. Anote no log a versão do uv (`uv --version`).
- **`--frozen` no lugar de `--locked`.** O `--frozen` usa o `uv.lock` como está e não o confere
  com o `pyproject.toml`: um `uv.lock` atrasado passa. Para conferir, use `--locked`.

## Créditos

As ideias e as ferramentas desta skill têm autores: veja o [CREDITOS.md](../../../CREDITOS.md).
