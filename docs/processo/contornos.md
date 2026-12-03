# Trabalhar sem o uv ou sem terminal

O caminho padrão deste repositório usa o terminal e o uv. Este documento é o contorno para
quando um dos dois falta. Use o degrau mais alto que o seu ambiente permitir, e registre no log
da sessão qual foi.

| Você tem | Degrau | O que muda |
|---|---|---|
| Terminal e uv | 1. Caminho padrão | Nada. Siga as skills |
| Terminal e Python, sem o uv | 2. Python puro e `pip` | Troca-se `uv run python` por `python` |
| Só leitura e escrita de arquivos, ou só a conversa | 3. À mão | A mão faz o que o script faria, e a integração contínua confere |

Para saber onde você está, rode `uv --version` e `python --version` (em alguns sistemas o
comando é `python3` ou `py`). As ferramentas pedem a versão do Python de `requires-python`, no
`pyproject.toml`, ou mais nova.

Vale em todos os degraus: o formato dos arquivos é o mesmo, e o log diz a verdade. Nunca escreva
que um comando rodou se ele não rodou. O que ficou sem conferência entra em "Não verificado", com
o motivo.

## Degrau 2: terminal sem o uv

### As ferramentas de processo rodam com o Python puro

Elas usam só a biblioteca padrão. Não é preciso instalar nada:

```bash
python tools/sessao.py abrir <tema>
python tools/sessao.py situacao
python tools/adr.py nova "Título da decisão"
python tools/indices.py
python tools/verificar.py
python tools/dados_sensiveis.py <arquivo>
python tools/ganchos.py instalar
python tools/sessao.py encerrar --rapido
```

Os ganchos do git são do próprio repositório e não pedem rede nem pacote. Sem o ruff instalado,
o gancho avisa e pula essa conferência. Se o git usa uma pasta de ganchos fora do clone
(`core.hooksPath`, em geral global), o instalador para e mostra o que fazer.

O `--rapido` pula os testes e o ruff, que precisam de instalação. Sem eles, escreva em "Não
verificado" que os testes não rodaram.

### O resto se instala com o `pip`

Os arquivos `requirements.txt` (uso) e `requirements-dev.txt` (uso, testes e opcionais) trazem as
mesmas versões do `uv.lock`.

```bash
python -m venv .venv
```

Ative o ambiente: `source .venv/bin/activate` no Linux e no macOS. No Windows, o comando muda
com o terminal: `.venv\Scripts\activate.bat` no Prompt de Comando, `.venv\Scripts\Activate.ps1`
no PowerShell e `source .venv/Scripts/activate` no Git Bash. Se o PowerShell recusar o script,
por causa da política de execução, não ative o ambiente: nos comandos abaixo, escreva
`.venv\Scripts\python` no lugar de `python`. Depois:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check .
python -m ruff format --check .
python tools/verificar.py
```

Com isso, `python tools/sessao.py encerrar` roda completo, e os ganchos do git funcionam: eles
não dependem do uv. Para usar só as skills de PDF, basta `requirements.txt`.

### O que não se faz sem o uv

Mudar dependências. O `pyproject.toml`, o `uv.lock` e os dois arquivos de requisitos mudam
juntos, e quem os mantém iguais é o uv. Sem ele, não edite nenhum dos quatro: registre a mudança
em "Pendências", para uma sessão que tenha o uv.

Se o `pip` funciona, em geral você consegue instalar o próprio uv sem permissão de administrador:
rode `python -m pip install uv` dentro do ambiente virtual. Isso devolve você ao degrau 1.

Quem tem o uv regrava os arquivos de requisitos depois de mudar uma dependência:

```bash
uv run python tools/requisitos.py
```

A verificação `requisitos` reprova quando eles ficam diferentes do `uv.lock`.

## Degrau 3: sem terminal

É o caso do agente que só lê e grava arquivos, ou da pessoa que edita pela página do serviço de
hospedagem. Nada é executado no seu lado, então:

- **Quem confere é a integração contínua.** Ela roda os testes e as verificações a cada envio.
  Leia o resultado e corrija o que ela reprovar.
- **Os guard rails automáticos não existem aqui.** Não há ganchos, guarda de comandos nem
  varredor de dados. Valem a regra escrita de [`guard-rails.md`](guard-rails.md), a regra do
  servidor e a revisão da pessoa responsável.
- **Arquivo que veio de fora não se abre sem conferência.** Sem o varredor, peça à pessoa
  responsável que confira antes se ele traz dado pessoal, sensível ou sigiloso (skill
  [`proteger-dados`](../../.agents/skills/proteger-dados/SKILL.md)).
- **Quem só conversa entrega o arquivo inteiro.** Se você não grava arquivos, escreva cada um
  completo, com o caminho, para a pessoa gravar, e diga isso no log.

### Abrir a sessão à mão

1. **ID.** A data de hoje e o próximo número do dia, no formato `AAAA-MM-DD-NN`. Olhe os nomes de
   `docs/sessoes/` e os ramos que já existem.
2. **Ramo.** `<prefixo><ID>-<tema>`, criado a partir do ramo principal. O prefixo é o de
   `prefixo_do_ramo_de_sessao`, no `pyproject.toml`. O tema usa minúsculas, números e hífens,
   sem acento. Se o ambiente não cria ramos, peça à pessoa responsável. Nunca
   grave no ramo principal.
3. **Log.** Copie `docs/sessoes/template.md` para `docs/sessoes/<ID>-<tema>.md` e troque:

   | No modelo | Ponha |
   |---|---|
   | `{{ID}}` | o ID da sessão, nos dois lugares |
   | `{{TITULO}}` | o título, em poucas palavras |
   | `{{DATA}}` | a data, `AAAA-MM-DD` |
   | `{{RAMO}}` | o nome do ramo |
   | `{{COMMIT_BASE}}` | os 12 primeiros caracteres do último commit do ramo principal, ou `desconhecido` |
   | `{{LOG_ANTERIOR}}` | `[<ID anterior> (<tema>)](<arquivo>.md)`, ou `nenhum (primeira sessão)` |

4. **Índice.** Em `docs/sessoes/README.md`, entre as linhas `<!-- indice:inicio -->` e
   `<!-- indice:fim -->`, deixe uma linha em branco, a tabela e outra linha em branco. A tabela tem
   uma linha por log, em ordem de ID. Se ali ainda houver a frase "Nenhuma sessão registrada.",
   troque-a pela tabela:

   ```markdown
   | Sessão | Tema | Situação |
   |--------|------|----------|
   | [<ID>](<ID>-<tema>.md) | <Título> | aberta |
   ```

5. **Commit.** A mensagem tem três partes: a linha `docs(sessao): abre a sessão <ID> (<tema>)`,
   uma linha em branco e o rodapé `Sessao: <ID>`. Todo commit da sessão leva esse rodapé.

Daí em diante, siga a skill [`sessao`](../../.agents/skills/sessao/SKILL.md): o registro no log é
igual em qualquer degrau.

### Criar a ponte de instruções à mão

Se a sua ferramenta procura outro nome de arquivo de instruções, grave, com esse nome, na raiz,
um arquivo com estas duas linhas, como as que `tools/pontes.py` grava:

```markdown
<!-- ponte: gerado por tools/pontes.py; as instruções estão no AGENTS.md -->
Leia e siga o arquivo [AGENTS.md](AGENTS.md) deste repositório. Ele é a única fonte de instruções.
```

A ponte das skills é um link ou uma cópia de pasta, e pede terminal: registre-a em "Pendências".

### Registrar uma ADR à mão

1. **Número e nome.** O próximo número de `docs/adr/`, com quatro dígitos, e o título em
   minúsculas, sem acento, com hífens, dentro do teto de `adr_slug_max`: `NNNN-titulo.md`.
2. **Arquivo.** Copie `docs/adr/template.md` e troque `NNNN`, `Título da decisão`, `AAAA-MM-DD` e
   `SESSAO`, este pelo link `[<ID>](../sessoes/<arquivo do log>.md)`. Preencha as seções e apague
   os comentários.
3. **Índice.** Em `docs/adr/README.md`, entre os mesmos dois marcadores, uma linha por ADR, em
   ordem de número:

   ```markdown
   | Nº | Decisão | Status | Data |
   |----|---------|--------|------|
   | NNNN | [Título](NNNN-titulo.md) | Proposta | AAAA-MM-DD |
   ```

4. **Aceitar ou revogar.** Troque o status no arquivo e na linha do índice. No arquivo, a
   revogada fica `Revogada pela [ADR MMMM](MMMM-titulo.md)`. No índice, fica
   `Revogada pela [MMMM](MMMM-titulo.md)`. As regras estão na skill
   [`adr`](../../.agents/skills/adr/SKILL.md).

### Encerrar a sessão à mão

Confira cada item. É o que `tools/sessao.py encerrar` conferiria.

- [ ] O log não tem mais nenhum `<!-- preencher`.
- [ ] "Em andamento" diz só "Nada."
- [ ] "Não verificado" diz que os testes e as verificações não rodaram nesta sessão, e por quê.
- [ ] O `ESTADO.md` foi reescrito, e a linha `**Última atualização:**` cita o ID da sessão.
- [ ] O log diz `- **Situação:** encerrada`, e a linha dele no índice também.
- [ ] O commit `chore(sessao): encerra a sessão <ID>` leva o rodapé `Sessao: <ID>`.
- [ ] O ramo foi enviado, e o resultado da integração contínua foi lido.

Quem mescla é a pessoa responsável.

### Se também não houver integração contínua

Então ninguém rodou nada, e o log precisa dizer isso com todas as letras. Antes de pedir o merge,
confira à mão o que as verificações confeririam:

- os links relativos que você escreveu apontam para arquivos que existem;
- cada skill nova tem `name` igual ao nome da pasta e `description` com "Use quando";
- as ADRs seguem a numeração sem buracos, e só usam os três status;
- nenhum e-mail, documento pessoal, senha ou chave entrou em arquivo algum;
- as mensagens de commit seguem o formato da skill
  [`git-e-pr`](../../.agents/skills/git-e-pr/SKILL.md).

Peça à pessoa responsável que rode as verificações num ambiente com terminal antes de mesclar.

### O que não dá para fazer sem terminal

- Rodar os testes, o ruff e as verificações.
- Gerar ou ler PDF pelos scripts das skills. Se o seu ambiente lê PDF por outro meio, diga no log
  qual foi, e trate o que leu com as mesmas regras da skill
  [`ler-pdf`](../../.agents/skills/ler-pdf/SKILL.md).
- Mudar dependências.

Registre cada um desses itens em "Pendências", para uma sessão com terminal.

## Por que este contorno existe

A decisão e as opções recusadas estão na
[ADR 0012](../adr/0012-contornos-para-trabalhar-sem-o-uv-e-sem-terminal.md).
