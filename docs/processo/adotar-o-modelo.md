# Adotar o modelo num repositório novo

Este guia leva você da cópia do modelo até a primeira sessão de trabalho no seu repositório. Os
passos 1 a 7 cabem a você, a pessoa responsável, e acontecem uma vez só. A ordem importa: o
commit de preparação vai direto no ramo principal, e por isso vem antes de ligar as proteções.

Os comandos rodam da raiz do repositório. Sem o uv ou sem terminal, siga
[`contornos.md`](contornos.md).

## 1. Crie o repositório a partir do modelo

Comece sem o histórico do modelo: ele conta como o modelo foi feito, e o seu projeto tem outra
história.

```bash
git clone <endereço do modelo> meu-projeto
cd meu-projeto
```

Apague a pasta `.git` da cópia e crie um repositório novo no lugar:

```bash
git init --initial-branch=main
```

Se o serviço de hospedagem do repositório cria um repositório a partir de um modelo, use essa
opção: ela também entrega uma cópia sem o histórico. Nesse caso, clone o repositório novo e siga
do passo 2.

## 2. Acerte a licença e os créditos

- **`LICENSE`.** Ponha o seu nome e o ano como titular do que você vai criar, numa linha de
  copyright nova. Mantenha a linha do autor do modelo e o texto da licença: a licença MIT pede
  que o aviso original acompanhe as cópias do código.
- **`LICENSE-TEXTOS.md`.** Ele continua valendo para os textos que vieram do modelo. Se os seus
  textos tiverem outra licença, diga isso nele.
- **`CREDITOS.md`.** Mantenha. Ele credita os autores das ideias que o seu repositório passa a
  usar e diz como citar o modelo. Acrescente a linha de crédito do modelo: o exemplo está no
  [`LICENSE-TEXTOS.md`](../../LICENSE-TEXTOS.md).

O que cada licença pede de quem copia está na
[ADR 0010](../adr/0010-licencas-do-modelo-mit-e-cc-by.md). Para dar outra licença ao seu
projeto, peça na primeira sessão uma ADR que substitua essa.

## 3. Tire o que é do modelo e mantenha as regras

| Arquivo ou pasta | O que fazer | Por quê |
|---|---|---|
| Logs de `docs/sessoes/` (os arquivos `AAAA-MM-DD-NN-tema.md`) | Apague | Contam a história do modelo |
| `docs/sessoes/ESTADO.md` | Zere (passo 4) | O painel retrata o seu projeto |
| `README.md` | Reescreva para o seu projeto | O texto atual apresenta o modelo |
| `name` e `description` de `[project]`, no `pyproject.toml` | Troque | Descrevem o modelo |
| `tools/termos-vetados.txt` | Preencha, se houver nomes que nunca podem aparecer | A lista nasce vazia |
| ADRs de `docs/adr/` | Mantenha todas | São as regras que o repositório adota |
| `AGENTS.md`, `.agents/skills/`, `tools/`, `tests/`, `docs/processo/`, `.github/`, `.pre-commit-config.yaml` | Mantenha | São o modelo em funcionamento |

Em `docs/sessoes/`, ficam o `README.md` e o `template.md`. A tabela `[tool.modelo]` do
`pyproject.toml` também fica com esse nome: as ferramentas leem os valores dela.

Dois acertos decorrem dessa limpeza:

- **Links para o log apagado.** Cada ADR aponta, na linha `Sessão`, o log da sessão do modelo que
  a criou. Tire o link e deixe o texto:

  ```markdown
  - **Sessão:** AAAA-MM-DD-NN, no repositório do modelo
  ```

  É a única edição que as ADRs recebem na adoção. Para achar todos os links que sobraram, rode
  `uv run python tools/verificar.py --so links`.
- **Nome do projeto.** Depois de trocar o `name`, rode `uv lock` e
  `uv run python tools/requisitos.py`, para o `uv.lock` e os arquivos de requisitos
  acompanharem.

## 4. Zere o painel de estado

No `docs/sessoes/ESTADO.md`, mantenha o título e os títulos das seções. Troque o conteúdo de cada
seção por "Nada ainda." e deixe a linha de atualização assim:

```markdown
**Última atualização:** nenhuma sessão ainda (repositório criado a partir do modelo)
```

Depois refaça os índices, para a tabela de sessões voltar a ficar vazia:

```bash
uv run python tools/indices.py
```

## 5. Crie as pontes para a ferramenta em uso

As instruções ficam no `AGENTS.md` e as skills em `.agents/skills/`. Se a sua ferramenta lê esses
dois lugares, pule este passo. Se ela procura outro nome de arquivo ou outra pasta, veja na
documentação dela quais são e crie as pontes com esses nomes:

```bash
uv run python tools/pontes.py --instrucoes ferramenta.md
uv run python tools/pontes.py --skills .ferramenta/skills
```

- O primeiro comando cria um arquivo de duas linhas que manda ler o `AGENTS.md`. Para a
  ferramenta com sintaxe própria de inclusão, acrescente `--conteudo "texto"`.
- O segundo cria um link simbólico para a pasta das skills. Onde o sistema não cria links,
  acrescente `--copiar`. A cópia não acompanha a origem: rode o mesmo comando de novo depois de
  mudar uma skill.

As pontes são do seu repositório: entram no primeiro commit. O modelo não traz nenhuma, pelo
motivo que está na [ADR 0011](../adr/0011-pontes-para-ferramentas-por-script-neutro.md). Rode
`uv run python tools/pontes.py --help` para ver as opções.

## 6. Confira, faça o primeiro commit e envie

```bash
uv sync
uv run pytest
uv run python tools/verificar.py
```

Se algo reprovar por causa do que você tirou, a mensagem diz o arquivo e o conserto. Com tudo
passando, crie o repositório vazio no serviço de hospedagem e envie:

```bash
git add -A
git commit -m "chore: commit inicial a partir do modelo"
git remote add origin <endereço do seu repositório>
git push -u origin main
```

Este é o único commit que vai direto no ramo principal e sem o rodapé de sessão: ele é anterior
à primeira sessão. Por isso os ganchos do git só são ligados no passo 7. Se você partiu da opção
de modelo do serviço de hospedagem, o repositório já tem um commit, e este é o segundo.

## 7. Proteja o ramo principal e ligue os ganchos

1. Configure a regra no servidor, como diz
   [`proteger-o-ramo-principal.md`](proteger-o-ramo-principal.md). Ela é a proteção que vale
   mesmo quando as outras falham.
2. Ligue os ganchos do git na sua cópia:

   ```bash
   uv run pre-commit install
   ```

3. Se a sua ferramenta tem gancho de pré-execução, ligue a guarda de comandos, como diz
   [`guard-rails.md`](guard-rails.md).

O fluxo de integração contínua que vem em `.github/workflows/` segue o formato de um serviço de
hospedagem. Em outro serviço, escreva o fluxo equivalente, com os mesmos passos.

Daqui em diante, nada entra direto no ramo principal: toda mudança chega pelo PR (pull request)
de uma sessão, e quem mescla é você.

## 8. Faça a primeira sessão

Abra a ferramenta no repositório e peça ao agente que comece pelo
[`AGENTS.md`](../../AGENTS.md). Ele abre a sessão como manda a skill
[`sessao`](../../.agents/skills/sessao/SKILL.md). Nessa primeira sessão, peça três coisas:

1. **Confirmar ou substituir as ADRs de fundação.** Elas foram decididas para o modelo, e agora
   quem decide é você. Leia o [índice](../adr/README.md) e diga ao agente quais valem no seu
   repositório. A sua resposta entra no log, com as suas palavras. As que estiverem `Proposta`
   ainda não valem e esperam o seu aceite. A que não servir é substituída por uma ADR nova. O
   procedimento está na skill [`adr`](../../.agents/skills/adr/SKILL.md).
2. **Preencher o painel de estado** com o objetivo do projeto e as primeiras pendências.
3. **Registrar as pastas do produto**, como diz a seção seguinte.

## Acrescentar as pastas do produto

Crie na raiz as pastas do que você vai produzir (por exemplo, `src/`, `aulas/` ou `dados/`) e
acrescente uma linha para cada uma no mapa do `AGENTS.md`. O agente usa o mapa para saber onde
procurar.

O `AGENTS.md` tem um teto de tamanho, o `instrucoes_max_bytes` do `pyproject.toml`, que a
verificação `instrucoes` confere. Por isso as regras do produto vão para uma skill, uma ADR ou
um documento de `docs/`, e o `AGENTS.md` só aponta. Dependências novas entram pela skill
[`uv`](../../.agents/skills/uv/SKILL.md), e os testes do produto ficam em `tests/`.

## Desligar o que não serve

O modelo vem com tudo ligado. Tirar uma peça é decisão estrutural: peça ao agente uma ADR que
diga o que sai e por quê. Se ela desmente uma ADR aceita, ela a substitui por inteiro, como
manda a [ADR 0001](../adr/0001-registrar-decisoes-com-adrs.md). Depois do seu aceite:

- **Uma skill.** O agente apaga a pasta dela em `.agents/skills/` e a linha dela na tabela do
  `AGENTS.md`. Se só ela usava uma dependência, a dependência sai pela skill `uv`.
- **Uma verificação.** O agente apaga o módulo dela em `tools/verificacoes/`, o arquivo de
  exceções em `tools/excecoes/` e os testes dela. Depois busca o nome dela no repositório e tira
  as citações que sobraram, como a lista do fluxo de integração contínua.

Em seguida, os testes e as verificações rodam de novo.

Mudar um valor é mais simples. Os tetos, os ramos protegidos e os tipos de commit moram em
`[tool.modelo]`, no `pyproject.toml`, e mudam sem ADR nova.
