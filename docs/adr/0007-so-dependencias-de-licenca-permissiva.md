# ADR 0007: Só dependências de licença permissiva

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, que aceitou a proposta do agente, com as quatro ressalvas, em resposta à pergunta da sessão; a pergunta e a resposta estão no log

## Contexto

Este modelo vai ser copiado para repositórios novos, de qualquer finalidade, e entregue a
alunos. Quem copia herda as licenças de tudo o que o modelo instala. No prompt inicial, a pessoa
responsável pôs como condição um modelo sem licença GPL. Faltava dizer o alcance: quais
licenças, o que conta como dependência e o que fazer com os casos de fronteira. A conferência das
licenças, feita nesta sessão, achou seis casos. O uv e o ruff são binários que embutem alguns
componentes sob MPL-2.0, um deles com a LGPL como segunda opção. O pacote instalado do reportlab
traz um arquivo de fonte sob GPL. O pypdfium2, do grupo opcional `tabelas`, embute bibliotecas
com licenças próprias. O git, de que todo o modelo depende, tem licença GPL, e o bash, em que
roda a integração contínua, também. E o gerenciador de ganchos usado no começo da sessão
instalava um pacote que trazia dentro uma biblioteca sob LGPL.

## Opções consideradas

- **Aceitar qualquer licença de código aberto.** Dá mais bibliotecas à escolha. Quem copia herda
  condições que não escolheu.
- **Proibir também a MPL-2.0, até dentro de binários.** A regra fica mais simples de dizer.
  Reprova o próprio uv.
- **Proibir GPL, AGPL e LGPL no que o modelo instala, com as ressalvas escritas.** Cumpre a
  condição e mantém as ferramentas. Pede conferência à mão dos casos de fronteira. Escolhida.

## Decisão

O modelo não instala nem manda instalar dependência ou programa externo com licença GPL, AGPL ou
LGPL. A regra vale para as dependências do [`pyproject.toml`](../../pyproject.toml), diretas e
indiretas, para os ganchos e para os programas que as ferramentas e as skills chamam.

- A verificação `licencas` lê a licença declarada por cada pacote instalado no ambiente e
  reprova as três famílias. Licença não declarada gera aviso.
- Uma exceção fica em `tools/excecoes/licencas.txt`, com o motivo.
- Quem propõe uma dependência nova confere antes a licença dela e das indiretas.

Quatro ressalvas ficam registradas:

1. Tolera-se MPL-2.0 dentro de binários de ferramentas. O próprio uv embute componentes assim.
   Um deles oferece a escolha entre a LGPL e a MPL-2.0, e aqui conta a MPL-2.0.
2. O pacote instalado do reportlab traz um arquivo de fonte sob GPL. O modelo não usa esse
   arquivo, e ele não entra no repositório.
3. O pypdfium2 vem com o pdfplumber, no grupo opcional `tabelas`. Ele embute o PDFium e as
   bibliotecas dele, e parte das compilações pode ligar com uma biblioteca de licença GPL com
   exceção de runtime. Ler e gerar PDF funcionam sem esse grupo.
4. O git e o bash ficam fora da regra. O git é a base do versionamento, e o bash é o shell em
   que roda a integração contínua. Quem adota o modelo já os tem, e as ferramentas os chamam
   como programas separados.

O sexto caso não virou ressalva. A pessoa responsável decidiu tirar o gerenciador de ganchos, e
os ganchos do git passaram a ser próprios, escritos só com a biblioteca padrão do Python
([`tools/ganchos.py`](../../tools/ganchos.py)).

## Consequências

- Ficam de fora bibliotecas e programas conhecidos. A
  [ADR 0008](0008-pdf-com-pypdf-e-reportlab.md) mostra o custo disso para PDF.
- A verificação vê só a licença declarada dos pacotes do ambiente Python. Ela não abre binários
  nem lê os arquivos de dentro dos pacotes: as ressalvas 1, 2 e 3 e o caso do gerenciador de
  ganchos vieram de conferência à mão.
- Programa externo não passa pela verificação. Confere-se à mão quando ele entra.
- A pessoa responsável aceitou as quatro ressalvas junto com a regra.

## Referências

- As licenças conferidas, os componentes sob MPL-2.0 e a data da conferência estão no
  [CREDITOS.md](../../CREDITOS.md), na seção "Programas e bibliotecas".
- A verificação é [`tools/verificacoes/licencas.py`](../../tools/verificacoes/licencas.py).
