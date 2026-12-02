# ADR 0007: Só dependências de licença permissiva

- **Status:** Proposta
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** o agente, como proposta à espera do aceite da pessoa responsável

## Contexto

Este modelo vai ser copiado para repositórios novos, de qualquer finalidade, e entregue a
alunos. Quem copia herda as licenças de tudo o que o modelo instala. No prompt inicial, a pessoa
responsável pôs como condição um modelo sem licença GPL. Faltava dizer o alcance: quais
licenças, o que conta como dependência e o que fazer com os casos de fronteira. A conferência das
licenças, feita nesta sessão, achou três casos. O uv e o ruff são binários que embutem alguns
componentes sob MPL-2.0. O pacote instalado do reportlab traz um arquivo de fonte sob GPL. E o
git, de que todo o modelo depende, tem licença GPL.

## Opções consideradas

- **Aceitar qualquer licença de código aberto.** Dá mais bibliotecas à escolha. Quem copia herda
  condições que não escolheu.
- **Proibir também a MPL-2.0, até dentro de binários.** A regra fica mais simples de dizer.
  Reprova o próprio uv.
- **Proibir GPL, AGPL e LGPL no que o modelo instala, com as ressalvas escritas.** Cumpre a
  condição e mantém as ferramentas. Pede conferência à mão dos casos de fronteira. Proposta.

## Decisão

O modelo não instala nem manda instalar dependência ou programa externo com licença GPL, AGPL ou
LGPL. A regra vale para as dependências do [`pyproject.toml`](../../pyproject.toml), diretas e
indiretas, para os ganchos e para os programas que as ferramentas e as skills chamam.

- A verificação `licencas` lê a licença declarada por cada pacote instalado no ambiente e
  reprova as três famílias. Licença não declarada gera aviso.
- Uma exceção fica em `tools/excecoes/licencas.txt`, com o motivo.
- Quem propõe uma dependência nova confere antes a licença dela e das indiretas.

Três ressalvas ficam registradas:

1. Tolera-se MPL-2.0 dentro de binários de ferramentas. O próprio uv embute componentes assim.
2. O pacote instalado do reportlab traz um arquivo de fonte sob GPL. O modelo não usa esse
   arquivo, e ele não entra no repositório.
3. O git fica fora da regra. Ele é a base do versionamento, quem adota o modelo já o tem, e as
   ferramentas o chamam como programa separado.

## Consequências

- Ficam de fora bibliotecas e programas conhecidos. A
  [ADR 0008](0008-pdf-com-pypdf-e-reportlab.md) mostra o custo disso para PDF.
- A verificação vê só a licença declarada dos pacotes do ambiente Python. Ela não abre binários
  nem lê os arquivos de dentro dos pacotes: as ressalvas 1 e 2 vieram de conferência à mão.
- Programa externo não passa pela verificação. Confere-se à mão quando ele entra.
- Ao aceitar esta ADR, a pessoa responsável decide se as três ressalvas ficam.

## Referências

- As licenças conferidas, os componentes sob MPL-2.0 e a data da conferência estão no
  [CREDITOS.md](../../CREDITOS.md), na seção "Programas e bibliotecas".
- A verificação é [`tools/verificacoes/licencas.py`](../../tools/verificacoes/licencas.py).
