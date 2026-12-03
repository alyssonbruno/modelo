# ADR 0008: PDF com pypdf e reportlab

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, em resposta à pergunta da sessão sobre gerar PDF (a
  pergunta e as opções estão no log); a biblioteca de leitura é escolha do agente

## Contexto

Quem trabalha com agentes lê PDF de terceiros, como artigos e normas, e entrega documentos em
PDF. O modelo precisa das duas coisas com o que o `uv sync` instala, igual em Linux, macOS e
Windows, sem programa externo. Vale também a condição da pessoa responsável de não ter licença
GPL, cujo alcance a [ADR 0007](0007-so-dependencias-de-licenca-permissiva.md) propõe. Essa
condição tira da mesa várias bibliotecas conhecidas.

## Opções consideradas

- **Ler com pypdf.** Python puro: texto por página, metadados e páginas. Não entrega tabela como
  tabela. Escolhida.
- **Ler com pdfplumber.** Extrai tabelas e texto com posição. Traz mais dependências. Opcional.
- **Ler com biblioteca ligada a um motor externo, sob AGPL.** Recusada pela licença.
- **Ler PDF digitalizado com reconhecimento de caracteres.** Exige programa externo, instalado
  de um jeito em cada sistema. Fica fora do modelo.
- **Gerar com reportlab, markdown-it-py e um conversor próprio.** Sem programa externo. O
  conversor cobre só o que foi escrito para cobrir. Escolhida.
- **Gerar com biblioteca de licença GPL, AGPL ou LGPL, ou que depende de uma.** Recusada pela
  licença.
- **Gerar com conversor que chama um programa externo.** Recusada: a instalação muda de sistema
  para sistema, e os programas externos conferidos têm licença LGPL.
- **Gerar com compilador de tipografia.** Tem tipografia melhor e hifenização em português. Não
  lê Markdown, e pediria outro conversor. Recusada como caminho principal.
- **Gerar por impressão de navegador.** Exige um navegador instalado, que é programa externo.
  Recusada.

## Decisão

- **Ler:** pypdf, pelo script da skill [`ler-pdf`](../../.agents/skills/ler-pdf/SKILL.md). O
  pdfplumber entra só para tabelas, num grupo opcional de dependências. Com ele vem o pypdfium2,
  que a skill usa para mostrar uma página como imagem.
- **Gerar:** reportlab e markdown-it-py, pelo conversor da skill
  [`gerar-pdf`](../../.agents/skills/gerar-pdf/SKILL.md). O Markdown é a fonte. O PDF é
  derivado e não se versiona.
- As versões moram no [`pyproject.toml`](../../pyproject.toml) e no `uv.lock`.

## Consequências

- O conversor é código deste repositório, com testes. O que ele não sabe converter gera aviso.
- A tipografia é simples, sem hifenização.
- PDF digitalizado não é lido: o leitor avisa que a página não tem texto.
- Texto em colunas e tabela sem borda podem sair embaralhados na leitura.
- O pacote instalado do reportlab traz um arquivo de fonte sob GPL, que o modelo não usa, e o
  pypdfium2 embute bibliotecas com licenças próprias. As duas ressalvas estão na ADR 0007.

## Referências

- Bibliotecas escolhidas: pypdf (BSD-3-Clause), pdfplumber (MIT), reportlab (BSD-3-Clause) e
  markdown-it-py (MIT). Os endereços estão no [CREDITOS.md](../../CREDITOS.md).
- Opções recusadas, com a licença conferida em 2026-12-02: PyMuPDF (AGPL-3.0 ou comercial), borb
  (AGPL-3.0-or-later ou comercial), markdown-pdf (AGPL-3.0-only), fpdf2 (LGPL-3.0-only),
  xhtml2pdf (exige o svglib, LGPL-3.0-or-later), weasyprint (exige o Pyphen e o Pango), pdfkit
  (exige o wkhtmltopdf, LGPL-3.0) e typst (Apache-2.0, não lê Markdown).
