# O formato de uma skill

Leia quando a verificação `skills` reprovar, ou quando a skill precisar de algo que o
[modelo](../assets/modelo-de-skill.md) não traz: um script, um arquivo de apoio, outro campo no
cabeçalho.

## A pasta

```text
.agents/skills/<nome>/
  SKILL.md        obrigatório: o cabeçalho e as instruções
  references/     opcional: texto de consulta, lido só quando o SKILL.md manda
  assets/         opcional: modelos e arquivos prontos para copiar
  scripts/        opcional: código que a skill roda
```

O nome da pasta tem de 1 a 64 caracteres, só com minúsculas, números e hífens. Não começa nem
termina com hífen e não tem dois hífens seguidos. Ele é igual ao campo `name`.

## O cabeçalho

O arquivo começa com um cabeçalho YAML entre duas linhas `---`:

```yaml
---
name: <nome>
description: <O que a skill faz>. Use quando <gatilhos>.
license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.
---
```

| Campo | Regra |
|---|---|
| `name` | Obrigatório. Igual ao nome da pasta |
| `description` | Obrigatório. De 1 a 1024 caracteres, com uma frase do que a skill faz e uma frase "Use quando" com os gatilhos |
| `license` | A [ADR 0010](../../../../docs/adr/0010-licencas-do-modelo-mit-e-cc-by.md) pede o campo em toda skill deste repositório, com o valor do exemplo acima. No formato aberto ele é opcional, e a verificação `skills` não cobra a presença dele |

Este repositório usa só esses três campos. O formato aberto tem outros, também opcionais
(`compatibility`, `metadata` e `allowed-tools`). A verificação os aceita, mas eles costumam
prender a skill a uma ferramenta, e a
[ADR 0003](../../../../docs/adr/0003-instrucoes-no-agents-md-e-skills-em-pasta-neutra.md) pede
skills neutras. Qualquer outro campo reprova.

Cuidados com o YAML, num valor sem aspas:

- dois-pontos seguidos de espaço quebram o cabeçalho;
- o sinal `#` depois de um espaço começa um comentário, e o resto da linha some;
- o valor não começa com aspas, colchete, chave, asterisco, `&`, `!`, `%`, `@` nem crase.

Se a frase precisar de um desses, ponha o valor inteiro entre aspas duplas.

## O corpo

O corpo segue as seções do modelo, nesta ordem: o título, no infinitivo; um parágrafo sobre o que
a skill resolve; "Antes de começar"; "Passo a passo"; "Armadilhas"; "Créditos". Uma skill pode
ter subseções dentro do passo a passo quando cobre mais de uma operação.

O teto de linhas do corpo é o `skill_max_linhas`, no `pyproject.toml`. Mire entre 60 e 150
linhas. O que passar disso é material de consulta e vai para `references/`.

## Os arquivos de apoio

- **`references/`**: um assunto por arquivo. O `SKILL.md` aponta cada arquivo com link e diz
  quando lê-lo. Um arquivo de apoio não manda ler outro para ser entendido.
- **`assets/`**: modelos e arquivos prontos. Se o modelo traz links que só valem no lugar de
  destino, ponha-o dentro de um bloco de código, como faz o modelo de skill. A verificação
  `links` não olha dentro de bloco de código.
- **`scripts/`**: Python, só com a biblioteca padrão e as dependências do `pyproject.toml`. O
  script abre com um texto que diz o uso, o que ele faz e, se altera algo, como desfazer. Ele
  roda em Linux, macOS e Windows, lê e grava em UTF-8 e, diante de um erro, diz o que fazer. O
  comando no `SKILL.md` parte da raiz:
  `uv run python .agents/skills/<nome>/scripts/<script>.py`. Escreva o teste dele em `tests/`,
  importando o script com `carregar_script`, de `tests/conftest.py`, como faz `tests/test_pdf.py`.

## Os links

Todo link para arquivo do repositório é relativo. Do `SKILL.md` até a raiz são três níveis
(`../../../`). De um arquivo em `references/` ou em `assets/`, são quatro. Caminho absoluto e
`file://` reprovam. Um bloco de código que contém outro usa `~~~` por fora e crases por dentro.

## O que a verificação `skills` reprova

| A verificação acusa | Conserto |
|---|---|
| Falta o `SKILL.md` | Crie o arquivo, ou apague a pasta vazia |
| Cabeçalho ausente ou inválido | Confira as duas linhas `---` e os cuidados com o YAML |
| `name` diferente da pasta, ou fora da regra | Iguale os dois, dentro da regra do nome |
| `description` vazia, longa demais ou sem "Use quando" | Reescreva com as duas frases |
| Campo que o formato não conhece | Tire o campo |
| Corpo acima do teto | Passe o material de consulta para `references/` |
| Link para arquivo que não existe | Corrija o caminho, ou crie o arquivo |

## Antes de entregar

- [ ] O nome da pasta e o campo `name` são iguais.
- [ ] A `description` diz o que a skill faz e traz "Use quando" com os gatilhos.
- [ ] O cabeçalho traz o campo `license`, com o valor do exemplo.
- [ ] Não sobrou nenhum trecho entre `<` e `>` do modelo.
- [ ] Cada arquivo de apoio é citado no `SKILL.md`, com a hora de ler.
- [ ] A skill está na tabela do [`AGENTS.md`](../../../../AGENTS.md).
- [ ] `uv run python tools/verificar.py --so skills,links,instrucoes` passa.
- [ ] A skill foi seguida do zero numa tarefa real, ou o log diz que isso não foi feito.
