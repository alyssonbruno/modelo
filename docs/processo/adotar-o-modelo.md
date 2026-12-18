# Adotar o modelo num repositório novo

Este guia leva você, a pessoa responsável, da cópia do modelo até o merge da primeira sessão do
seu repositório. A adoção é essa primeira sessão. Só o commit inicial vai direto no ramo
principal. Todo o resto entra por um ramo e um PR (pull request), como qualquer trabalho.

Os comandos rodam da raiz do repositório.

## 1. Crie o repositório a partir do modelo

O commit inicial é a cópia do modelo, sem nenhuma mudança. Há dois caminhos:

- **Pelo serviço de hospedagem.** Se ele cria um repositório a partir de um modelo, use essa
  opção e clone o repositório novo.
- **À mão.** Crie um repositório vazio no serviço de hospedagem. Depois clone o modelo, apague
  a pasta `.git` da cópia, que guarda o histórico do modelo, e envie:

  ```bash
  git clone <endereço do modelo> meu-projeto
  cd meu-projeto
  rm -rf .git
  git init --initial-branch=main
  git add -A
  git commit -m "chore: commit inicial"
  git remote add origin <endereço do seu repositório>
  git push -u origin main
  ```

  O `rm -rf .git` vale no Linux, no macOS e no Git Bash. No PowerShell, o comando é
  `Remove-Item -Recurse -Force .git`. Antes do envio, `git log --oneline` deve mostrar um commit
  só.

Faça esse commit e esse envio antes do passo 2. Com os ganchos do git ligados, toda mensagem de
commit precisa do rodapé de sessão, e o envio direto ao ramo principal é recusado.

Tudo o que veio do modelo fica, inclusive os registros dele:

- **Os logs de sessão do modelo ficam.** Registro não se apaga, e log herdado não se edita. O
  índice de sessões mostra as sessões do modelo e, depois, as suas.
- **As ADRs do modelo ficam.** São as regras que o seu repositório herda. Cada uma aponta o log
  da sessão em que nasceu, e é nele que estão a pergunta e as opções.
- **O painel de estado fica como veio.** Ele descreve o modelo, e a primeira sessão o reescreve
  ao encerrar, como toda sessão faz.

## 2. Prepare o ambiente

```bash
uv sync
uv run python tools/ganchos.py instalar
uv run pytest
uv run python tools/verificar.py
```

Os dois primeiros comandos criam o ambiente e ligam os ganchos do git. Os testes devem terminar
sem reprovação: é o sinal de que a cópia chegou inteira. As verificações vêm desligadas, e o
último comando só diz isso. Quais ligar, você decide na primeira sessão (passo 5). Sem o uv ou sem terminal, siga
[`contornos.md`](contornos.md).

## 3. Proteja o ramo principal

Configure a regra no servidor, como diz
[`proteger-o-ramo-principal.md`](proteger-o-ramo-principal.md). Ela é a proteção que vale mesmo
quando as outras falham. Daqui em diante, nada entra direto no ramo principal, e quem mescla é
você.

O envio do commit inicial, no passo 1, já dispara a integração contínua no ramo principal.
Espere ela terminar antes de exigir o resultado `Portão`. Se ele ainda não aparecer na lista do
seu serviço, ligue os outros itens agora e volte ao item 4 da tabela depois de abrir o PR da
primeira sessão.

## 4. Abra a primeira sessão e crie as pontes

Abra a sessão você mesmo, antes de chamar o agente:

```bash
uv run python tools/sessao.py abrir adocao --titulo "Adoção do modelo"
```

O comando cria o ramo e o log da sessão. Ele exige o repositório sem alterações pendentes, e por
isso vem antes das pontes.

As instruções ficam no `AGENTS.md` e as skills em `.agents/skills/`. Se a sua ferramenta lê esses
dois lugares, não crie ponte nenhuma. Se ela procura outro nome de arquivo ou outra pasta, veja
na documentação dela quais são e crie as pontes com esses nomes:

```bash
uv run python tools/pontes.py --instrucoes ferramenta.md
uv run python tools/pontes.py --skills .ferramenta/skills
```

- O primeiro comando cria um arquivo de duas linhas que manda ler o `AGENTS.md`. Para a
  ferramenta com sintaxe própria de inclusão, acrescente `--conteudo "texto"`.
- O segundo cria um link simbólico para a pasta das skills. Onde o sistema não cria links,
  acrescente `--copiar`. A cópia não acompanha a origem: rode o mesmo comando de novo depois de
  mudar uma skill. O link entra no commit como link. No clone feito onde o sistema não cria links
  (o Windows, sem o modo de desenvolvedor), ele chega como um arquivo de texto, e a ferramenta
  não acha as skills. Se alguém vai trabalhar num sistema assim, crie a ponte com `--copiar`
  desde o começo.

Com as pontes, o agente já lê o `AGENTS.md` e as skills. Elas ficam sem commit por enquanto e
entram no primeiro commit da sessão. O modelo não traz nenhuma ponte, pelo motivo que está na
[ADR 0011](../adr/0011-pontes-para-ferramentas-por-script-neutro.md).

Com a sessão aberta, faça também o que cria arquivo no repositório:

- **A guarda de comandos.** Se a sua ferramenta tem gancho de pré-execução, ligue a guarda, como
  diz a seção 8 de [`guard-rails.md`](guard-rails.md).
- **O fluxo de integração contínua.** O que vem em `.github/workflows/` segue o formato de um
  serviço de hospedagem. Em outro serviço, escreva o fluxo equivalente, com os mesmos passos, e
  exija o resultado dele na regra do servidor depois que ele rodar no PR.

Esses arquivos entram no primeiro commit da sessão, junto com as pontes.

## 5. Faça a adoção pela sessão

Abra a ferramenta no repositório. O agente lê o [`AGENTS.md`](../../AGENTS.md), encontra a sessão
aberta e segue a skill [`sessao`](../../.agents/skills/sessao/SKILL.md). Peça a ele que comece
pelo cabeçalho do log, pelo envio do ramo e pelo PR em rascunho, que são os passos 5 e 6 da
skill. Depois peça:

- **Verificações.** O agente pergunta quais ligar, como diz a seção
  [Ligar as verificações](#ligar-as-verificações). Ele faz essa pergunta mesmo que você não
  peça.
- **Licença.** No `LICENSE` e no `LICENSE-TEXTOS.md`, acrescentar a sua linha de copyright e
  manter a do autor do modelo. A licença MIT pede que o aviso original acompanhe as cópias do
  código, e a CC BY 4.0 pede o crédito ao autor dos textos. Sem outra decisão sua, o que você
  escrever no repositório sai sob essas duas licenças.
- **README.** Reescrever o `README.md` para o seu projeto, com a linha de crédito ao modelo. O
  exemplo está no [`LICENSE-TEXTOS.md`](../../LICENSE-TEXTOS.md). O `CREDITOS.md` fica como está.
- **Nome do projeto (opcional).** Trocar `name` e `description` de `[project]`, no
  `pyproject.toml`, e rodar `uv lock` e `uv run python tools/requisitos.py`. A tabela
  `[tool.modelo]` mantém o nome: as ferramentas leem os valores dela.
- **Pastas do produto.** Criar as pastas e registrá-las no mapa, como diz a seção seguinte.
- **Termos vetados.** Pôr em `tools/termos-vetados.txt` os nomes que nunca podem aparecer no
  repositório. Quem dita a lista é você.
- **ADRs herdadas.** Leia o [índice](../adr/README.md) e diga ao agente quais valem no seu
  repositório. As que servem ficam como estão. A que não serve é substituída por uma ADR nova,
  pela skill [`adr`](../../.agents/skills/adr/SKILL.md), e nunca editada. A sua resposta entra no
  log, com as suas palavras.

O que cada licença pede de quem copia está na
[ADR 0010](../adr/0010-licencas-do-modelo-mit-e-cc-by.md). Para dar outra licença ao seu
projeto, peça uma ADR que substitua essa.

## 6. Encerre a sessão e peça o merge

O agente reescreve o painel de estado, que passa a descrever o seu projeto, roda
`uv run python tools/sessao.py encerrar` e envia o ramo. Você revisa o PR e mescla.

## Ligar as verificações

As verificações de [`tools/verificacoes/`](../../tools/verificacoes/) vêm desligadas: só rodam as
que estão na lista `verificacoes_ligadas`, em `[tool.modelo]` do `pyproject.toml`, e o modelo
traz a lista vazia. A mesma lista vale para `tools/verificar.py`, para os ganchos do git, para o
`encerrar` da sessão e para a integração contínua. Os ganchos continuam recusando, com qualquer
lista, o commit no ramo protegido e a mensagem de commit fora do formato.

Na primeira sessão, o agente:

1. Roda `uv run python tools/verificar.py --todas --base origin/main`, para ver o que cada
   verificação acharia hoje, e `--lista`, para a descrição de cada uma.
2. Pergunta quais ligar, numa pergunta de várias respostas, com os grupos abaixo, o que cada
   um protege e o que achou no passo 1. A recomendação é ligar todas. Se você preferir ir aos
   poucos, comece pela proteção de dados: ela é o mecanismo da
   [ADR 0013](../adr/0013-barrar-dado-protegido-antes-do-servico-de-ia-e-do-git.md).
3. Registra a pergunta, as opções e a sua resposta no log, com as suas palavras.
4. Põe na lista os nomes que você escolheu, num commit só dessa mudança, e roda
   `uv run python tools/verificar.py`. O que reprovar, ele conserta ou propõe como exceção, com
   o motivo (seção 7 dos [guard rails](guard-rails.md)).

| Grupo | Verificações | O que protege |
|---|---|---|
| Proteção de dados | `segredos`, `privacidade`, `historico`, `termos` | Credencial, identificador pessoal e termo vetado no repositório, inclusive num commit já apagado |
| Registros | `adrs`, `adr_imutavel`, `sessoes`, `indices`, `commits` | O formato das ADRs e dos logs, a ADR aceita que não muda, os índices em dia e a mensagem dos commits do PR |
| Estrutura e textos | `estrutura`, `instrucoes`, `skills`, `links`, `excecoes`, `formato` | Os arquivos que o modelo promete, o teto do `AGENTS.md`, o formato das skills, os links e o formato básico dos arquivos |
| Dependências | `licencas`, `requisitos` | Pacote de licença não permissiva e arquivos de requisitos atrasados em relação ao `uv.lock` |

Depois da primeira sessão, ligar ou desligar uma verificação é mudar o valor da lista, sem ADR
nova. Como a lista faz parte dos guard rails, o agente só a muda quando você pede.

## Acrescentar as pastas do produto

Crie na raiz as pastas do que você vai produzir (por exemplo, `src/`, `aulas/` ou `dados/`) e
acrescente uma linha para cada uma no mapa do `AGENTS.md`. O agente usa o mapa para saber onde
procurar. O git não guarda pasta vazia: ponha em cada pasta nova um `README.md` de uma ou duas
linhas, que diga o que fica nela, e inclua-o no commit.

O `AGENTS.md` tem um teto de tamanho, o `instrucoes_max_bytes` do `pyproject.toml`, que a
verificação `instrucoes` confere. Por isso as regras do produto vão para uma skill, uma ADR ou
um documento de `docs/`, e o `AGENTS.md` só aponta. Dependências novas entram pela skill
[`uv`](../../.agents/skills/uv/SKILL.md), e os testes do produto ficam em `tests/`.

## Desligar o que não serve

Fora as verificações, que vêm desligadas, o modelo vem com tudo ligado. Tirar uma peça é
decisão estrutural: peça ao agente uma ADR que diga o que sai e por quê. Se ela desmente uma ADR
aceita, ela a substitui por inteiro, como manda a [ADR 0001](../adr/0001-registrar-decisoes-com-adrs.md). Depois do seu aceite:

- **Uma skill.** O agente apaga a pasta dela em `.agents/skills/`, a linha dela na tabela do
  `AGENTS.md` e os testes dela em `tests/` (por exemplo, `tests/test_pdf.py`). Depois busca o
  nome dela no repositório (`git grep -n <nome>`) e tira os links que sobraram nas outras skills
  e nos documentos, como o `CREDITOS.md`. Se só ela usava uma dependência, a dependência sai
  pela skill `uv`.
- **Uma verificação.** Para não rodá-la, basta tirá-la de `verificacoes_ligadas`. Para tirá-la
  do repositório, o agente apaga o módulo dela em `tools/verificacoes/`, o arquivo de
  exceções em `tools/excecoes/` e os testes dela. Depois busca o nome dela no repositório e tira
  as citações que sobraram, como a lista do fluxo de integração contínua.

A ADR e o log herdados que citam a peça não se editam. Para cada link deles que ficou sem alvo,
a verificação `links` mostra a chave da exceção, e você autoriza uma linha em
`tools/excecoes/links.txt`, com o motivo.

Em seguida, os testes e as verificações rodam de novo.

Mudar um valor é mais simples. Os tetos, os ramos protegidos e os tipos de commit moram em
`[tool.modelo]`, no `pyproject.toml`, e mudam sem ADR nova. Ao mudar `ramos_protegidos`, mude
também o `branches:` do fluxo de integração contínua e a regra do servidor. Ao tirar um tipo de
`tipos_de_commit`, confira o `prefix` de `.github/dependabot.yml`. Depois, rode os testes.
