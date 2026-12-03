---
name: gerar-pdf
description: Gera um PDF A4 a partir de um arquivo Markdown, com a fonte embutida, o número da página e os metadados, e confere o resultado lendo o PDF de volta. Use quando for entregar, exportar, imprimir ou enviar em PDF um texto escrito em Markdown, ou quando um PDF gerado sair com caractere trocado, link que não funciona, tabela espremida ou conteúdo faltando.
license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.
---

# Gerar um PDF a partir de Markdown

O Markdown é a fonte, e o PDF é derivado dele: para mudar o PDF, muda-se o Markdown e gera-se de
novo. O script [`scripts/gerar_pdf.py`](scripts/gerar_pdf.py) faz a conversão sem programa
externo. Um conversor só converte o que foi escrito para converter. Por isso, o que este não
cobre vira aviso na tela, e esta skill diz como conferir o resultado antes de entregar.

## Antes de começar

- Rode os comandos da raiz do repositório. O script usa o reportlab e o markdown-it-py, que o
  `uv sync` instala. A escolha está na
  [ADR 0008](../../../docs/adr/0008-pdf-com-pypdf-e-reportlab.md).
- Sem o uv ou sem terminal, siga [`docs/processo/contornos.md`](../../../docs/processo/contornos.md).
- **PDF gerado não se versiona.** Ele sai em `saida/`, pasta que o git ignora. O repositório
  guarda o Markdown.
- **Enviar ou publicar o PDF tem efeito fora do repositório.** Mostre o arquivo e espere o sim da
  pessoa responsável, como pedem os [guard rails](../../../docs/processo/guard-rails.md).
- O conversor embute as imagens locais que o Markdown aponta. Se o Markdown veio de terceiros,
  leia-o antes de converter.

O que o conversor faz com cada parte do Markdown:

| Converte | Não converte, e avisa |
|---|---|
| títulos de todos os níveis (do quarto em diante, com o mesmo tamanho de letra) | HTML (sai como texto literal; só `<br>` vira quebra de linha) |
| parágrafo, negrito, itálico, código em linha, quebra de linha | link relativo ou para âncora (sai o texto, sem o endereço) |
| link `http`, `https` e `mailto` | imagem remota, ausente ou que não seja PNG nem JPEG |
| listas com e sem número, também aninhadas | imagem dentro de título ou de célula de tabela |
| citação | caractere que a fonte não tem (sai um quadrado) |
| bloco de código (a linha longa quebra, com uma seta) | cabeçalho YAML do começo do arquivo (fica de fora) |
| tabela, com o alinhamento das colunas | texto riscado, nota de rodapé e lista de tarefas (saem como estão escritos) |
| linha horizontal e imagem local | |

Fórmula entre cifrões também sai como está escrita, e sem aviso. Não há sumário, hifenização nem
realce de código. O arquivo [`assets/exemplo.md`](assets/exemplo.md) usa tudo o que o conversor
cobre: gere o PDF dele quando quiser ver como cada parte sai.

## Passo a passo

1. **Prepare o Markdown.** O primeiro título de nível 1 vira o título do PDF. O caminho de cada
   imagem vale a partir da pasta do arquivo Markdown.

2. **Gere e confira** com um comando só:

   ```bash
   uv run python .agents/skills/gerar-pdf/scripts/gerar_pdf.py docs/relatorio.md --conferir
   ```

   Resultado esperado, sem nenhuma linha de aviso:

   ```text
   gerado: saida/relatorio.pdf (3 página(s), 81234 bytes)
   título: Relatório de exemplo
   fontes: texto: a que acompanha o reportlab (embutida); código: Courier (padrão do PDF, não embutida)
   conferido: 3 página(s) e 7 título(s) no texto lido de volta
   ```

   O comando sai com código 1 se a conferência falhar e com 2 se nada foi gerado. `--saida` muda
   o arquivo de destino. `--titulo` e `--autor` preenchem os metadados. O autor só entra se a
   pessoa responsável disser que nome usar: o script não inventa um.

3. **Trate cada aviso.** Os avisos saem na saída de erros, com a linha do Markdown. Corrija o
   Markdown e gere de novo, ou registre no log o aviso que ficou e por quê. PDF com aviso que
   ninguém leu não se entrega.

4. **Troque a fonte só se um aviso pedir.** Para um caractere que a fonte não tem, a primeira
   saída é trocá-lo no Markdown. A segunda é `--fonte CAMINHO/Fonte.ttf`, com um arquivo
   TrueType que a pessoa responsável indicar, de licença que deixe embutir. O negrito, o itálico
   e a fonte do código vêm dos arquivos que estiverem ao lado dele: `Fonte-Bold.ttf`,
   `Fonte-Italic.ttf` ou `Fonte-Oblique.ttf`, `Fonte-BoldItalic.ttf` e `FonteMono.ttf`.

5. **Leia de volta e olhe.** O `--conferir` garante só o número de páginas e a presença dos
   títulos. Confira o resto com a skill [`ler-pdf`](../ler-pdf/SKILL.md):

   ```bash
   uv run python .agents/skills/ler-pdf/scripts/ler_pdf.py saida/relatorio.pdf
   ```

   Compare com o Markdown: o número de páginas é plausível, a última seção está lá, as tabelas
   têm todas as linhas. Depois veja as páginas como imagem, pelo passo 6 da skill `ler-pdf`, ou
   peça à pessoa responsável que abra o PDF. Margem estourada, tabela espremida e imagem errada
   só aparecem a quem olha.

6. **Registre no log da sessão.** Em "O que foi feito": o Markdown de origem, o PDF gerado e o
   número de páginas. Em "Verificação": em "Verificado", o resultado do `--conferir` e o que
   você olhou; em "Não verificado", as páginas que ninguém viu e os avisos que ficaram.

## Armadilhas

- **Corrigir o PDF em vez do Markdown.** Sintoma: a correção some na próxima geração. O PDF é
  derivado: corrija o Markdown e gere de novo.
- **Quadrado no lugar de um caractere.** Sintoma: o aviso `a fonte do texto não cobre`, comum
  com setas, letras gregas, símbolos e emojis. Siga o passo 4.
- **Link que perdeu o endereço.** Um link para outro arquivo do repositório não leva a lugar
  nenhum num PDF. Sintoma: o aviso `o link para ... só funciona dentro do repositório`. Se quem
  lê precisa do endereço, use o endereço completo, com `https://`.
- **Tabela espremida.** Sintoma: o aviso `não cabe folgada na página` e palavras partidas no
  meio. Divida a tabela, encurte os textos ou transforme-a em lista. Com colunas demais para a
  largura da página, o script não gera nada e diz quantas colunas cabem.
- **Código com letra diferente em outro leitor.** A fonte do código é a monoespaçada padrão do
  PDF, que cada leitor desenha com a que tiver. O texto é o mesmo, e o desenho pode mudar. Dentro
  de bloco de código, caractere fora do alfabeto latino sai como quadrado: use `--fonte` com um
  arquivo `FonteMono.ttf` ao lado.
- **Aninhamento fundo demais.** Sintoma: o erro `aninha listas ou citações fundo demais`, e
  nenhum PDF. O analisador de Markdown descartaria o resto do documento sem avisar, e o script
  prefere parar. Reduza os níveis.
- **`--conferir` passou e a página está errada.** Ele não vê aparência. Faça o passo 5.
- **PDF no git.** Sintoma: um `.pdf` no `git status`. Gere em `saida/` e não o adicione.

## Créditos

As ideias e as ferramentas desta skill têm autores: veja o [CREDITOS.md](../../../CREDITOS.md).
