# Comandos do uv além do dia a dia

Este arquivo completa o [`SKILL.md`](../SKILL.md) da skill `uv`. O dia a dia está lá. Aqui fica o
que se usa de vez em quando, nesta ordem: instalar e atualizar o uv, iniciar um projeto novo,
versão do Python, grupos de dependências, scripts com as dependências no próprio arquivo,
ferramentas avulsas, atualizar as versões travadas, as opções `--locked`, `--frozen` e
`--no-sync`, exportar o `uv.lock`, cache e mensagens de erro.

O uv muda rápido. Na dúvida, veja a versão e peça a ajuda do próprio comando, que mostra o que a
sua versão aceita:

```bash
uv --version
uv sync --help
```

## Instalar e atualizar o uv

Instalar um programa tem efeito fora do repositório. O agente mostra o comando e espera o sim da
pessoa responsável, como pedem os [guard rails](../../../../docs/processo/guard-rails.md).

Escolha a primeira forma que servir na sua máquina:

1. **Pelo gerenciador de pacotes do sistema**, se ele oferecer o uv. A
   [página de instalação da documentação do uv](https://docs.astral.sh/uv/getting-started/installation/)
   lista os gerenciadores e os comandos.
2. **Pelo índice de pacotes do Python**, com uma ferramenta que você já tem:

   ```bash
   pipx install uv
   ```

   Sem o `pipx`, use `python -m pip install uv` dentro de um ambiente virtual.
3. **Pelo instalador autônomo**, que é um script. Baixe-o para um arquivo:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh -o instalar-uv.sh
   ```

   Leia o arquivo. Só depois execute:

   ```bash
   sh instalar-uv.sh
   ```

   Esses dois comandos são para Linux e macOS. No Windows, a página de instalação traz o comando
   para esse sistema e mostra como ler o script antes.

A página oficial também mostra uma forma de uma linha, que liga o download direto ao shell. Não
a use: ela executa um script que ninguém leu, e a guarda de comandos deste repositório a bloqueia.

Para atualizar, use o mesmo meio da instalação. O uv que veio do instalador autônomo atualiza a
si mesmo:

```bash
uv self update
```

Nos outros casos, esse comando recusa e diz para atualizar pelo gerenciador usado. Com o `pip`, o
comando é `python -m pip install --upgrade uv`.

O campo `required-version`, em `[tool.uv]` do `pyproject.toml`, fixa o mínimo que o repositório
aceita. Não escreva em texto nenhum qual é a versão "atual" do uv: ela muda, e `uv --version`
responde.

## Iniciar um projeto novo

Este repositório já está iniciado, e o `uv init` não se usa nele. Na raiz, ele recusa porque o
`pyproject.toml` existe. Numa subpasta, ele cria o projeto e altera o `pyproject.toml` da raiz,
onde inclui a subpasta em `[tool.uv.workspace]`. Para um projeto independente numa subpasta, use
`--no-workspace`.

Há dois tipos de projeto:

| | Projeto plano | Projeto empacotado |
|---|---|---|
| Serve para | scripts, ferramentas e documentos, como este repositório | biblioteca ou programa que outros instalam |
| Opção do `uv init` | `--no-package` | `--package` |
| Arquivos criados | `main.py` na raiz | `src/<nome>/__init__.py` |
| `pyproject.toml` | sem `[build-system]` | com `[build-system]` e `[project.scripts]` |
| O que vai para o `.venv` | só as dependências | as dependências e o próprio projeto |

O padrão do `uv init` mudou entre versões do uv: as mais antigas criam o projeto plano, e as mais
novas, o empacotado. Diga sempre qual você quer, e o resultado não depende da versão:

```bash
uv init --no-package nome-do-projeto
uv init --package nome-do-projeto
```

Confira o que saiu: liste os arquivos e procure `[build-system]` no `pyproject.toml`.

- Fora de um repositório git, o `uv init` cria um repositório e um `.gitignore`. Para não criar,
  acrescente `--vcs none`.
- No projeto empacotado, o `uv init` grava em `authors` o nome e o e-mail da configuração do git.
  Para não gravar dado pessoal, acrescente `--author-from none`.
- Para criar só o `pyproject.toml`, use `uv init --bare`.
- A chave `package = false`, em `[tool.uv]`, diz o mesmo que `--no-package` de forma explícita:
  o uv gerencia o ambiente e não instala o projeto. Este repositório a usa.
- Em projeto plano, o `uv run pytest` não acha os módulos da raiz e falha com
  `ModuleNotFoundError`. Há duas saídas: `pythonpath = ["."]` em `[tool.pytest.ini_options]`,
  que é a deste repositório, ou `uv run python -m pytest`.

## Versão do Python

Dois lugares falam de versão. O `requires-python`, no `pyproject.toml`, diz a faixa que o projeto
aceita. O arquivo `.python-version` escolhe, dentro dela, a versão do ambiente.

```bash
uv python list --only-installed    # os que a máquina já tem
uv python pin 3.13                 # grava o .python-version
uv python install 3.13             # baixa um Python gerenciado pelo uv
```

- O `uv python pin` recusa versão fora de `requires-python`.
- O uv usa um Python da máquina que atenda ao pedido. Se não houver, ele baixa um sozinho.
- Quais versões o uv sabe baixar depende da versão do uv.
- Escreva um número no `.python-version` (por exemplo, `3.13`): outras ferramentas leem o mesmo
  arquivo.
- `uv run --python 3.12 comando`, dentro do projeto, apaga o `.venv` e o recria com essa versão.
  O próximo `uv run` sem a opção o recria de novo, com a versão do `.python-version`. Os grupos
  opcionais se perdem nas duas vezes.

## Grupos de dependências

Um grupo junta dependências que não são de uso: as de desenvolvimento e as opcionais. Os grupos
ficam na tabela `[dependency-groups]` do `pyproject.toml`:

```toml
[dependency-groups]
dev = ["pacote-de-teste>=1"]
graficos = ["pacote-de-graficos>=2"]
```

O grupo `dev` entra em todo `uv sync` e em todo `uv run`. Os outros entram só quando pedidos.

```bash
uv add --group graficos pacote     # cria o grupo, se preciso, e inclui o pacote
uv remove --group graficos pacote
uv sync --group graficos           # o padrão e mais este grupo
uv sync --all-groups               # todos os grupos
uv sync --no-dev                   # só as dependências de uso
uv sync --only-group graficos      # só o grupo, sem as dependências de uso
```

- `--dev` é o mesmo que `--group dev`.
- Para um grupo entrar sempre, liste-o em `default-groups`, em `[tool.uv]`.
- O `uv.lock` trava todos os grupos juntos. Dois grupos que pedem versões incompatíveis do mesmo
  pacote fazem o `uv lock` falhar.

## Scripts com as dependências no próprio arquivo

Um script solto pode declarar as dependências num bloco de comentário no topo. O `uv run` lê o
bloco e roda o script num ambiente temporário, só com o que ele declara:

```python
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "markdown-it-py>=3,<5",
# ]
# ///
from markdown_it import MarkdownIt

print(MarkdownIt().render("Um **teste**."))
```

```bash
uv init --script exemplo.py --python 3.13    # cria o arquivo já com o bloco
uv add --script exemplo.py "markdown-it-py>=3,<5"
uv remove --script exemplo.py markdown-it-py
uv run exemplo.py
uv lock --script exemplo.py                  # grava exemplo.py.lock ao lado
```

- Com o bloco, o script ignora as dependências do projeto, mesmo dentro dele.
- Declare `dependencies` sempre, mesmo vazio (`dependencies = []`): o formato pede o campo.
- Se o script fica no repositório e o resultado precisa se repetir, grave o `.lock` dele junto.
- Sem o bloco, o `uv run` usa o ambiente que encontrar: o do projeto, um `.venv` da pasta ou o
  Python do sistema. O script pode funcionar numa máquina por acaso e falhar em outra.
- Para somar um pacote a uma única execução, sem declarar nada: `uv run --with pacote exemplo.py`.
- No Linux e no macOS, a primeira linha `#!/usr/bin/env -S uv run --script` deixa o arquivo
  executável direto, depois de um `chmod +x`.

Os scripts das skills deste repositório usam as dependências do `pyproject.toml`, e não o bloco.
O bloco serve para o script que precisa rodar sozinho, fora de um projeto.

## Ferramentas avulsas

O `uvx` roda uma ferramenta de linha de comando sem instalá-la no projeto. É o mesmo que
`uv tool run`.

```bash
uvx ruff@0.17.6 --version                         # versão exata
uvx --from markdown-it-py markdown-it --version   # comando com nome diferente do pacote
uv tool install ruff                              # instala de vez, fora do projeto
uv tool list
uv tool upgrade --all
```

- O `uvx` roda num ambiente à parte. Serve para a ferramenta que só lê arquivos. Para a que
  importa o código ou as dependências do projeto, como o pytest, use `uv run`.
- Sem versão, o `uvx` pega a mais nova na primeira vez e depois repete a que ficou no cache.
  Quando o resultado precisa se repetir, escreva a versão (`nome@versão`).
- As ferramentas que este repositório usa (ruff, pytest, pre-commit) estão no grupo `dev`. Rode-as
  com `uv run`, que usa a versão travada. O `uvx ruff` pode trazer outra versão, e outra versão
  pode formatar de outro jeito.
- O `uvx nome` baixa e executa o pacote que tiver esse nome no índice. Um nome parecido pode ser
  de outro projeto. Confira o nome antes de rodar.

## Atualizar as versões travadas

Versão nova de um pacote não desatualiza o `uv.lock`: o `uv lock --check` continua passando. O
`uv.lock` só muda quando você pede.

```bash
uv tree --outdated --depth 1       # mostra quem tem versão mais nova
uv lock --upgrade-package pacote   # sobe um pacote
uv lock --upgrade                  # sobe todos
uv sync                            # leva o ambiente ao uv.lock novo
```

A atualização respeita a faixa do `pyproject.toml`: um pacote fixo com `==` não sobe. Para subir
além da faixa, mude a faixa com `uv add "pacote>=2,<3"` e acerte o comentário. Suba um pacote por
commit quando der, e rode os testes a cada um.

## As opções `--locked`, `--frozen` e `--no-sync`

Valem para `uv sync`, `uv run` e os outros comandos que leem o `uv.lock`. O `uv sync` não tem
`--no-sync`.

| Opção | O que o uv faz | Quando usar |
|---|---|---|
| nenhuma | trava de novo, se preciso, e sincroniza o ambiente | no dia a dia |
| `--locked` | falha se o `uv.lock` precisa mudar | integração contínua e scripts |
| `--frozen` | usa o `uv.lock` como está, sem conferir com o `pyproject.toml` | instalar sem tocar no `uv.lock` |
| `--no-sync` | não mexe no ambiente nem no `uv.lock` | rodar sem instalar nada |

Para conferir sem mudar nada: `uv lock --check` diz se o `uv.lock` está em dia, e `uv sync --check`
diz o que um sync instalaria e desinstalaria.

## Exportar o `uv.lock`

O `uv export` escreve o conteúdo do `uv.lock` em outro formato, para ferramentas que não o leem.
Sem `--output-file`, ele imprime na tela:

```bash
uv export --frozen --no-hashes --no-dev --no-emit-project --format requirements-txt
uv export --frozen --format pylock.toml
```

| Opção | Efeito |
|---|---|
| `--format` | `requirements-txt` ou `pylock.toml` |
| `--output-file arquivo` | grava no arquivo |
| `--no-dev`, `--group nome`, `--all-groups` | escolhem os grupos |
| `--no-hashes` | tira de cada linha os resumos criptográficos dos arquivos |
| `--no-emit-project` | não lista o próprio projeto |
| `--frozen` ou `--locked` | sem uma das duas, o `uv export` trava de novo antes |

Neste repositório, não rode o `uv export` para gravar os arquivos de requisitos. Uma ferramenta
faz isso com as opções certas, e a verificação `requisitos` confere o resultado. O comando está
em [`contornos.md`](../../../../docs/processo/contornos.md). O `uv.lock` continua sendo a fonte.

## Cache

O uv guarda num cache o que baixa e o reaproveita em todos os projetos da máquina.

```bash
uv cache dir             # onde ele fica
uv cache prune           # tira o que não é mais usado
uv cache clean pacote    # tira um pacote
uv cache clean           # esvazia tudo
```

- Depois de uma limpeza, o uv baixa de novo o que precisar.
- Não apague nem edite arquivos do cache à mão. Use os comandos acima.
- Se um pacote parece corrompido ou desatualizado, `uv sync --refresh` confere de novo com o
  índice.
- A opção `--cache-dir` e a variável `UV_CACHE_DIR` trocam o lugar do cache.

## Mensagens de erro

O uv escreve em inglês. A tabela liga o trecho que aparece ao que fazer. Os trechos estão sem as
crases que o uv põe em volta dos nomes.

| Trecho da mensagem | O que aconteceu | O que fazer |
|---|---|---|
| `Required uv version ... does not match the running version` | o uv é mais antigo que `required-version` | atualize o uv |
| `The lockfile at uv.lock needs to be updated` | o `pyproject.toml` mudou e o `uv.lock` ficou para trás | `uv lock`, leia o diff e faça o commit dos dois |
| `No solution found when resolving dependencies` | nenhuma versão atende a todas as faixas pedidas | leia a explicação que vem logo abaixo e afrouxe uma faixa |
| `Group ... is not defined in the project's dependency-groups table` | o grupo pedido não existe | veja os nomes em `[dependency-groups]` |
| `is incompatible with the project requires-python value` | a versão do Python pedida está fora da faixa do projeto | escolha uma versão dentro de `requires-python` |
| `Self-update is only available for uv binaries installed via the standalone installation scripts` | o uv não veio do instalador autônomo | atualize pelo meio usado na instalação |
| `does not match the project environment path` | há outro ambiente virtual ativado | desative-o; o uv já usa o `.venv` do projeto |
| `ModuleNotFoundError`, depois de um `uv sync` | o pacote veio por `uv pip install` ou é de um grupo opcional | `uv add`, ou `uv sync --group nome` |

## Créditos

As ideias e as ferramentas desta skill têm autores: veja o
[CREDITOS.md](../../../../CREDITOS.md).
