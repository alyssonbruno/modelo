"""Testes das skills ler-pdf e gerar-pdf.

Os testes geram PDF de verdade em pasta temporária, leem de volta e conferem.
Nada é gravado no repositório, e nenhum teste usa a rede.
"""

from __future__ import annotations

import dataclasses
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("pypdf", reason="as skills de PDF usam o pypdf")
pytest.importorskip("reportlab", reason="a skill gerar-pdf usa o reportlab")
pytest.importorskip("markdown_it", reason="a skill gerar-pdf usa o markdown-it-py")

from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from tests.conftest import RAIZ, carregar_script, escrever

SKILL_LER = RAIZ / ".agents/skills/ler-pdf"
SKILL_GERAR = RAIZ / ".agents/skills/gerar-pdf"

ler_pdf = carregar_script(SKILL_LER / "scripts/ler_pdf.py")
gerar_pdf = carregar_script(SKILL_GERAR / "scripts/gerar_pdf.py")

ACENTOS = "ação, coração, órgão, ÀÁÂÃÉÊÍÓÔÕÚÜÇ, 1ª e 2º, “aspas curvas”"
LINHA_LONGA = (
    "uv run python tools/verificar.py " + "--opcao-de-exemplo valor " * 12 + "fim-da-linha"
)
PALAVRA_LONGA = "palavra_sem_espaco_" * 12 + "fim_da_palavra"

MARKDOWN = f"""\
# Relatório de avaliação

Texto com acentos: {ACENTOS}.
Um **negrito**, um *itálico*, um `código em linha` e um [link](https://example.org/).

## Lista de itens

- primeiro item
- segundo item, com sublista:
  1. subitem numerado
  2. outro subitem
- terceiro item
  - sublista sem número

> Citação recuada, com **destaque**.

## Tabela de notas

| Disciplina | Situação | Média |
|---|:---:|---:|
| Estrutura de Dados | Aprovação | 8,5 |
| Otimização | Conclusão | 9,25 |

## Bloco de código

```text
{LINHA_LONGA}
{PALAVRA_LONGA}
```

---

Parágrafo final.
"""


def pdf_de_paginas(caminho: Path, textos: list[str | None], **opcoes) -> Path:
    """PDF simples, uma página por item. None faz uma página só com desenho, sem texto."""
    tela = canvas.Canvas(str(caminho), pagesize=A4, **opcoes)
    for texto in textos:
        if texto is None:
            tela.rect(100, 500, 200, 100, fill=1)
        else:
            tela.drawString(72, 720, texto)
        tela.showPage()
    tela.save()
    return caminho


def gerar_de(pasta: Path, markdown: str, nome: str = "doc", **opcoes):
    entrada = escrever(pasta, f"{nome}.md", markdown)
    return gerar_pdf.gerar(entrada, pasta / f"{nome}.pdf", **opcoes)


def sem_espacos(texto: str) -> str:
    return "".join(texto.split())


@pytest.fixture(scope="module")
def gerado(tmp_path_factory):
    """O PDF do Markdown de teste, gerado uma vez para os testes que só leem."""
    pasta = tmp_path_factory.mktemp("pdf")
    return gerar_de(pasta, MARKDOWN, titulo=None, autor="Pessoa de Teste")


# --------------------------------------------------------------------------
# gerar-pdf
# --------------------------------------------------------------------------


def test_gera_e_le_de_volta_com_acentos_tabela_e_lista(gerado):
    lido = ler_pdf.extrair(gerado.saida)

    assert gerado.avisos == ()
    assert lido.total_de_paginas == gerado.paginas >= 1
    texto = sem_espacos(lido.texto)  # a quebra de linha do PDF não é a do Markdown
    esperados = [
        ACENTOS,
        "Um negrito, um itálico, um código em linha e um link.",
        "• primeiro item",
        "1. subitem numerado",
        "– sublista sem número",
        "Citação recuada, com destaque.",
        "Disciplina Situação Média",
        "Estrutura de Dados Aprovação 8,5",
        "Otimização Conclusão 9,25",
        "Parágrafo final.",
    ]
    for trecho in esperados:
        assert sem_espacos(trecho) in texto, trecho
    assert lido.texto.rstrip().endswith(str(gerado.paginas)), "o número da página fecha a página"
    assert gerar_pdf.conferir(gerado) == []


def test_metadados_idioma_e_tamanho_da_pagina(gerado):
    lido = ler_pdf.extrair(gerado.saida, paginas=[])
    leitor = PdfReader(gerado.saida)

    assert lido.metadados["Título"] == "Relatório de avaliação"
    assert lido.metadados["Autor"] == "Pessoa de Teste"
    assert "Assunto" not in lido.metadados
    assert leitor.trailer["/Root"]["/Lang"] == "pt-BR"
    largura, altura = (float(v) for v in leitor.pages[0].mediabox[2:])
    assert (round(largura), round(altura)) == (round(A4[0]), round(A4[1]))


def test_titulo_dos_metadados_vem_da_opcao_do_primeiro_h1_ou_do_nome(tmp_path):
    com_opcao = gerar_de(tmp_path, "# Do arquivo\n", nome="opcao", titulo="Da opção")
    assert ler_pdf.extrair(com_opcao.saida, paginas=[]).metadados["Título"] == "Da opção"
    assert gerar_de(tmp_path, "## Antes\n\n# Principal\n", nome="ordem").titulo == "Principal"
    assert gerar_de(tmp_path, "## Só seção\n", nome="sem-h1").titulo == "sem-h1"
    assert "Autor" not in ler_pdf.extrair(com_opcao.saida, paginas=[]).metadados


def test_fonte_do_texto_fica_embutida(gerado):
    fontes = {}
    for pagina in PdfReader(gerado.saida).pages:
        for referencia in pagina["/Resources"]["/Font"].values():
            fonte = referencia.get_object()
            descritor = fonte.get("/FontDescriptor")
            embutida = descritor is not None and "/FontFile2" in descritor.get_object()
            fontes[str(fonte["/BaseFont"])] = embutida

    nao_embutidas = sorted(nome for nome, embutida in fontes.items() if not embutida)
    assert nao_embutidas == ["/Courier"], fontes
    assert sum(fontes.values()) >= 3, "normal, negrito e itálico embutidos"
    assert "não embutida" in gerado.fontes


def test_linha_longa_de_codigo_quebra_sem_perder_texto(gerado):
    lido = ler_pdf.extrair(gerado.saida)
    texto = sem_espacos(lido.texto)
    assert sem_espacos(LINHA_LONGA) in texto
    assert PALAVRA_LONGA in texto

    margem_direita = gerar_pdf.LARGURA_DA_PAGINA - gerar_pdf.MARGEM
    linhas_de_codigo = []

    def visitar(trecho, matriz, matriz_do_texto, fonte, tamanho):
        if fonte and fonte.get("/BaseFont") == "/Courier" and trecho.strip():
            inicio = matriz[4] + matriz_do_texto[4]
            fim = inicio + len(trecho.rstrip("\n")) * 0.6 * tamanho  # largura fixa da fonte
            linhas_de_codigo.append((inicio, fim))

    for pagina in PdfReader(gerado.saida).pages:
        pagina.extract_text(visitor_text=visitar)

    assert len(linhas_de_codigo) > 3, "as duas linhas longas viraram várias"
    assert all(inicio >= gerar_pdf.MARGEM - 0.01 for inicio, _ in linhas_de_codigo)
    assert all(fim <= margem_direita + 0.5 for _, fim in linhas_de_codigo), linhas_de_codigo


def test_quebrar_linha_de_codigo_cabe_e_preserva_o_texto():
    largura = 200.0
    for linha in (LINHA_LONGA, PALAVRA_LONGA, "curta", ""):
        pedacos = gerar_pdf.quebrar_linha_de_codigo(linha, "Courier", 9, largura)
        assert "".join(pedacos) == linha
        for indice, pedaco in enumerate(pedacos):
            limite = largura - (gerar_pdf.RECUO_DA_CONTINUACAO if indice else 0)
            assert gerar_pdf.pdfmetrics.stringWidth(pedaco, "Courier", 9) <= limite + 0.01
    # Em 60 pontos cabem 11 caracteres: com um espaço perto do fim, a quebra é na palavra.
    assert gerar_pdf.quebrar_linha_de_codigo("aaaa bbbb cccc", "Courier", 9, 60) == [
        "aaaa bbbb ",
        "cccc",
    ]
    assert gerar_pdf.quebrar_linha_de_codigo("a" * 15, "Courier", 9, 60) == ["a" * 11, "a" * 4]


def test_nada_passa_das_margens(gerado):
    pdfplumber = pytest.importorskip("pdfplumber", reason="grupo opcional de tabelas")
    with pdfplumber.open(gerado.saida) as pdf:
        caracteres = [c for pagina in pdf.pages for c in pagina.chars]
    assert caracteres
    assert min(c["x0"] for c in caracteres) >= gerar_pdf.MARGEM - 0.5
    assert max(c["x1"] for c in caracteres) <= gerar_pdf.LARGURA_DA_PAGINA - gerar_pdf.MARGEM + 0.5


def test_imagem_local_entra_no_pdf(tmp_path):
    imagens = pytest.importorskip("PIL.Image", reason="o reportlab lê imagens com o Pillow")
    pasta = tmp_path / "figuras com espaço"
    pasta.mkdir()
    imagens.new("RGB", (1600, 400), (30, 90, 160)).save(pasta / "gráfico.png")

    resultado = gerar_de(
        tmp_path,
        "# Figura\n\nAntes ![Gráfico](<figuras com espaço/gráfico.png>) depois.\n",
    )

    assert resultado.avisos == ()
    pagina = PdfReader(resultado.saida).pages[0]
    assert len(pagina.images) == 1
    texto = ler_pdf.extrair(resultado.saida).texto
    assert "Antes" in texto and "depois." in texto


def test_o_que_nao_converte_gera_aviso_com_a_linha(tmp_path):
    escrever(tmp_path, "falsa.png", "isto não é uma imagem\n")
    markdown = (
        "# Avisos\n\n"  # linha 1
        "Um [link relativo](../outro.md) e uma [âncora](#secao).\n\n"  # linha 3
        "![remota](https://example.org/figura.png)\n\n"  # linha 5
        "![ausente](nao-existe.png)\n\n"  # linha 7
        "![falsa](falsa.png)\n\n"  # linha 9
        "Texto com <span>HTML</span> em linha.\n\n"  # linha 11
        '<div align="center">bloco de HTML</div>\n\n'  # linha 13
        "<!-- comentário: não aparece e não gera aviso -->\n\n"
        "| coluna |\n|---|\n| ![na célula](falsa.png) |\n"  # linha 17
    )
    resultado = gerar_de(tmp_path, markdown)

    esperados = [
        ("linha 3", "../outro.md"),
        ("linha 3", "#secao"),
        ("linha 5", "não é um arquivo local"),
        ("linha 7", "não foi achada"),
        ("linha 9", "não é uma imagem"),
        ("linha 11", "HTML em linha"),
        ("linha 13", "bloco de HTML"),
        ("linha 17", "célula de tabela"),
    ]
    for linha, trecho in esperados:
        assert any(a.startswith(linha) and trecho in a for a in resultado.avisos), (linha, trecho)
    assert not any("comentário" in aviso for aviso in resultado.avisos)

    texto = ler_pdf.extrair(resultado.saida).texto
    for trecho in ("link relativo", "[imagem não incluída: remota]", "<span>HTML</span>"):
        assert trecho in texto, "o que não converte continua no PDF, como texto"
    assert "comentário" not in texto


def test_sintaxe_fora_do_markdown_basico_avisa_uma_vez(tmp_path):
    markdown = (
        "# Extras\n\n"
        "Um ~~riscado~~ e outro ~~riscado~~, com nota[^1].\n\n"  # linha 3
        "- [ ] tarefa aberta\n- [x] tarefa feita\n\n"  # linha 5
        "Preço: R$ 10 e US$ 5, sem aviso.\n"
    )
    resultado = gerar_de(tmp_path, markdown)

    assert [aviso.split(":")[0] for aviso in resultado.avisos] == ["linha 3", "linha 3", "linha 5"]
    for trecho in ("texto riscado", "nota de rodapé", "lista de tarefas"):
        assert sum(trecho in aviso for aviso in resultado.avisos) == 1, trecho
    texto = ler_pdf.extrair(resultado.saida).texto
    assert "~~riscado~~" in texto and "[ ] tarefa aberta" in texto


def test_caractere_que_a_fonte_nao_cobre_gera_aviso(tmp_path):
    markdown = "# Símbolos\n\nSeta → e marca ✓, com ação.\n\n```text\npasta ─ arquivo\n```\n"
    resultado = gerar_de(tmp_path, markdown)

    do_texto = [a for a in resultado.avisos if a.startswith("a fonte do texto não cobre")]
    do_codigo = [a for a in resultado.avisos if a.startswith("a fonte do código não cobre")]
    assert len(do_texto) == 1 and len(do_codigo) == 1
    assert "→ (U+2192)" in do_texto[0] and "✓ (U+2713)" in do_texto[0]
    assert "2 caractere(s)" in do_texto[0], "os acentos do português estão cobertos"
    assert "─ (U+2500)" in do_codigo[0]
    assert "--fonte" in do_texto[0]


def test_conferir_acusa_titulo_que_nao_voltou(tmp_path):
    resultado = gerar_de(tmp_path, "# Entrada → saída\n\nTexto.\n")
    problemas = gerar_pdf.conferir(resultado)
    assert len(problemas) == 1 and "Entrada → saída" in problemas[0]

    entrada = tmp_path / "doc.md"
    assert gerar_pdf.main([str(entrada), "--conferir"], raiz=tmp_path) == 1


def test_conferir_acusa_numero_de_paginas_diferente(tmp_path):
    resultado = gerar_de(tmp_path, "# Título\n\nTexto.\n")
    assert gerar_pdf.conferir(resultado) == []
    errado = dataclasses.replace(resultado, paginas=resultado.paginas + 1)
    problemas = gerar_pdf.conferir(errado)
    assert len(problemas) == 1 and "o gerador contou" in problemas[0]


def test_marcacao_fica_bem_aninhada_e_tem_rede_de_protecao(tmp_path):
    marcacao = gerar_pdf._Marcacao()
    marcacao.abrir("<b>", "</b>")
    marcacao.texto("antes & ")
    marcacao.abrir("<i>", "</i>")
    marcacao.bloco("IMAGEM")
    marcacao.texto("depois")
    marcacao.fechar()
    marcacao.fechar()
    assert marcacao.fim() == ["<b>antes &amp; <i></i></b>", "IMAGEM", "<b><i>depois</i></b>"]

    fontes, _ = gerar_pdf.preparar_fontes()
    conversor = gerar_pdf.Conversor(fontes, tmp_path)
    estilo = conversor._estilos["corpo"]
    paragrafo = conversor._paragrafo("<b><i>mal aninhado</b></i>", estilo)
    assert paragrafo.getPlainText() == "mal aninhado"
    assert len(conversor.avisos) == 1 and "recusou a marcação" in conversor.avisos[0]

    resultado = gerar_de(tmp_path, "# T\n\n**negrito *e itálico* juntos** e a < b & c > d.\n")
    assert resultado.avisos == ()
    assert "negrito e itálico juntos e a < b & c > d." in ler_pdf.extrair(resultado.saida).texto


def test_aninhamento_fundo_demais_e_erro_e_nao_grava(tmp_path):
    fundo = "".join("  " * nivel + f"- nível {nivel}\n" for nivel in range(12))
    with pytest.raises(gerar_pdf.ErroDeUso, match="fundo demais"):
        gerar_de(tmp_path, "# Lista\n\n" + fundo + "\nTexto depois da lista.\n")
    assert not (tmp_path / "doc.pdf").exists()

    raso = "".join("  " * nivel + f"- nível {nivel}\n" for nivel in range(8))
    resultado = gerar_de(tmp_path, "# Lista\n\n" + raso + "\nTexto depois da lista.\n", nome="raso")
    texto = ler_pdf.extrair(resultado.saida).texto
    assert "nível 7" in texto and "Texto depois da lista." in texto


def test_lista_numerada_respeita_o_inicio_e_alarga_a_calha(tmp_path):
    itens = "".join(f"{numero}. item {numero}\n" for numero in range(98, 103))
    resultado = gerar_de(tmp_path, "# Passos\n\n" + itens)
    texto = ler_pdf.extrair(resultado.saida).texto
    assert "98. item 98" in texto and "102. item 102" in texto


def test_cabecalho_yaml_fica_de_fora_com_aviso(tmp_path):
    markdown = "---\ntitle: Não entra\nauthor: Pessoa de Teste\n---\n\n# Corpo\n\n[x](a.md)\n"
    resultado = gerar_de(tmp_path, markdown)
    assert any("cabeçalho YAML" in aviso and "4 linhas" in aviso for aviso in resultado.avisos)
    assert any(aviso.startswith("linha 8:") for aviso in resultado.avisos), resultado.avisos
    assert "Não entra" not in ler_pdf.extrair(resultado.saida).texto

    texto, linhas = gerar_pdf.sem_cabecalho_yaml("---\n\nTexto entre duas linhas.\n\n---\n")
    assert linhas == 0 and "Texto entre duas linhas." in texto, "linha horizontal não é cabeçalho"


def test_documento_longo_passa_de_uma_pagina_e_repete_o_cabecalho_da_tabela(tmp_path):
    linhas = "".join(f"| {n} | descrição da linha {n} |\n" for n in range(1, 121))
    resultado = gerar_de(tmp_path, "# Longo\n\n| Nº | Descrição |\n|---:|---|\n" + linhas)
    lido = ler_pdf.extrair(resultado.saida)

    assert lido.total_de_paginas == resultado.paginas >= 3
    assert all("Nº Descrição" in pagina.texto for pagina in lido.paginas)
    assert "descrição da linha 120" in lido.paginas[-1].texto
    assert [pagina.texto.split()[-1] for pagina in lido.paginas] == [
        str(numero) for numero in range(1, resultado.paginas + 1)
    ]


def test_fonte_indicada_e_irmas_ao_lado(tmp_path):
    fontes_do_reportlab = Path(gerar_pdf.reportlab.__file__).parent / "fonts"
    shutil.copy(fontes_do_reportlab / "Vera.ttf", tmp_path / "Outra-Regular.ttf")
    shutil.copy(fontes_do_reportlab / "VeraBd.ttf", tmp_path / "Outra-Bold.ttf")

    resultado = gerar_de(
        tmp_path, "# Título\n\nTexto **forte** e *leve*.\n", fonte=tmp_path / "Outra-Regular.ttf"
    )
    assert "Outra-Regular.ttf (embutida)" in resultado.fontes
    assert len(resultado.avisos) == 1
    assert "itálico" in resultado.avisos[0] and "Outra-Italic.ttf" in resultado.avisos[0]
    assert gerar_pdf.conferir(resultado) == []

    escrever(tmp_path, "falsa.ttf", "não é fonte\n")
    with pytest.raises(gerar_pdf.ErroDeUso, match="não conseguiu ler a fonte"):
        gerar_de(tmp_path, "# T\n", nome="outro", fonte=tmp_path / "falsa.ttf")
    with pytest.raises(gerar_pdf.ErroDeUso, match="não existe"):
        gerar_de(tmp_path, "# T\n", nome="outro", fonte=tmp_path / "ausente.ttf")


def test_fonte_do_codigo_vem_da_irma_mono(tmp_path):
    fontes_do_reportlab = Path(gerar_pdf.reportlab.__file__).parent / "fonts"
    shutil.copy(fontes_do_reportlab / "VeraIt.ttf", tmp_path / "Texto.ttf")
    shutil.copy(fontes_do_reportlab / "VeraBI.ttf", tmp_path / "TextoMono.ttf")

    markdown = "# Título\n\n```text\nlinha de código → seta\n```\n"
    resultado = gerar_de(tmp_path, markdown, fonte=tmp_path / "Texto.ttf")

    assert "código: TextoMono.ttf (embutida)" in resultado.fontes
    assert any(a.startswith("a fonte do código não cobre") for a in resultado.avisos)
    nomes = {
        str(referencia.get_object()["/BaseFont"])
        for referencia in PdfReader(resultado.saida).pages[0]["/Resources"]["/Font"].values()
    }
    assert "/Courier" not in nomes and len(nomes) == 2, nomes
    assert "linha de código" in ler_pdf.extrair(resultado.saida).texto


def test_main_grava_em_saida_e_confere(tmp_path, capsys):
    escrever(tmp_path, "textos/relatorio.md", MARKDOWN)

    codigo = gerar_pdf.main(["textos/relatorio.md", "--conferir", "--autor", "A"], raiz=tmp_path)
    saida = capsys.readouterr()

    assert codigo == 0, saida.err
    assert (tmp_path / "saida" / "relatorio.pdf").read_bytes().startswith(b"%PDF-")
    assert "gerado: saida/relatorio.pdf (" in saida.out
    assert "título: Relatório de avaliação" in saida.out
    assert "conferido: " in saida.out and "4 título(s)" in saida.out
    assert saida.err == ""


def gerar_com_prazo(pasta: Path, markdown: str, prazo: float = 30.0):
    """Roda o gerador num processo à parte e falha se ele passar do prazo, em segundos.

    Num processo à parte porque uma expressão regular presa não se interrompe por dentro.
    """
    entrada = escrever(pasta, "prazo.md", markdown)
    try:
        return subprocess.run(
            [sys.executable, str(SKILL_GERAR / "scripts/gerar_pdf.py"), str(entrada)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=pasta,
            timeout=prazo,
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"o gerador passou de {prazo:.0f} s: o custo cresce mais que o tamanho")


def test_comentarios_em_sequencia_nao_prendem_o_gerador(tmp_path):
    # Antes, cada comentário a mais triplicava o tempo da linha que não era só comentário.
    processo = gerar_com_prazo(tmp_path, "# T\n\n" + "<!-- nota --> " * 200 + "texto\n")
    assert processo.returncode == 0, processo.stderr
    assert "bloco de HTML não é convertido" in processo.stderr

    # O caso vizinho: a linha só de comentários continua sumindo, sem aviso.
    resultado = gerar_de(tmp_path, "# T\n\n" + "<!-- nota --> " * 200 + "\n\nTexto.\n")
    assert resultado.avisos == ()
    assert "nota" not in ler_pdf.extrair(resultado.saida).texto
    for linha, so_comentario in [
        ("<!-- a -->", True),
        ("  <!-- a -->  <!-- b -->\n", True),
        ("<!-- várias\nlinhas -->\n", True),
        ("<!-- a --->", True),
        ("<!-- a --> x", False),
        ("<!-- a", False),
        ("x <!-- a -->", False),
    ]:
        assert bool(gerar_pdf._RE_COMENTARIOS.match(linha)) is so_comentario, linha


def test_colchetes_em_sequencia_nao_prendem_o_aviso_de_nota(tmp_path):
    # Antes, a busca da nota de rodapé recomeçava em cada "[^" e lia até o fim do texto.
    processo = gerar_com_prazo(tmp_path, "# T\n\n" + "[^" * 100_000 + "\n\nNota[^1].\n")
    assert processo.returncode == 0, processo.stderr
    assert processo.stderr.count("nota de rodapé") == 1, processo.stderr

    # O caso vizinho: a nota de verdade continua avisada, e o colchete solto, não.
    resultado = gerar_de(tmp_path, "# T\n\nUma nota[^nota-1] e um [^ solto] e um [^a[^b.\n")
    assert [aviso for aviso in resultado.avisos if "nota de rodapé" in aviso] != []
    solto = gerar_de(tmp_path, "# T\n\nUm [^ solto] e um [^a[^b.\n", nome="solto")
    assert solto.avisos == ()


def test_paragrafo_enorme_nao_prende_o_gerador(tmp_path):
    # Antes, cada página voltava a quebrar as linhas do resto do parágrafo: 1 MB num
    # parágrafo só passava de um minuto, e 1,6 MB levava 8 minutos.
    processo = gerar_com_prazo(tmp_path, "# T\n\n" + "palavra " * 131_072 + "\n\nFim.\n")
    assert processo.returncode == 0, processo.stderr
    lido = ler_pdf.extrair(tmp_path / "saida/prazo.pdf")
    assert sem_espacos(lido.texto).count("palavra") == 131_072
    assert lido.paginas[-1].texto.split()[-2] == "Fim."


def test_paragrafo_em_fatias_sai_igual_ao_inteiro(tmp_path, monkeypatch):
    # O caso vizinho: as fatias não mudam a página. Parágrafo com marcação, em lista,
    # em citação e com subitem, para passar pelos estilos e pelos recuos. As quebras duras
    # (dois espaços ou barra no fim da linha) não podem virar linha em branco na fatia.
    markdown = (
        "# Fatias\n\n"
        + "".join(f"linha {numero:04d} com quebra dura  \n" for numero in range(1500))
        + "\n"
        + "".join(f"linha {numero:04d} com barra\\\n" for numero in range(1500))
        + "fim da barra\n\n"
        + "".join(f"linha {numero:04d} e uma em branco\\\n\\\n" for numero in range(1500))
        + "fim das em branco\n\n- item curto\n- "
        + "palavra **negrito** e *itálico* com [link](https://example.org/) " * 600
        + "\n\n> "
        + "citação **longa** " * 2500
        + "\n\n1. "
        + "item numerado " * 2000
        + "\n   - "
        + "sub " * 6000
        + "\n\nFim.\n"
    )
    em_fatias = gerar_de(tmp_path, markdown, nome="fatias")
    monkeypatch.setattr(gerar_pdf, "CARACTERES_PARA_FATIAR", 10**12)
    inteiro = gerar_de(tmp_path, markdown, nome="inteiro")

    paginas = [pagina.texto for pagina in ler_pdf.extrair(em_fatias.saida).paginas]
    assert paginas == [pagina.texto for pagina in ler_pdf.extrair(inteiro.saida).paginas]
    assert len(paginas) > 10 and em_fatias.avisos == ()


@pytest.mark.parametrize("fim_de_linha", ["  \n", "\\\n"])
def test_virada_de_pagina_na_quebra_dura_nao_deixa_linha_em_branco(tmp_path, fim_de_linha):
    # O reportlab passava a quebra que fecha a última linha da página para a página
    # seguinte: uma linha em branco no alto dela e uma linha de espaço sobrando no pé.
    fontes, _ = gerar_pdf.preparar_fontes()
    markdown = "".join(f"linha {numero:02d}{fim_de_linha}" for numero in range(30)) + "fim\n"
    (paragrafo,) = gerar_pdf.Conversor(fontes, tmp_path).converter(markdown)
    entrelinha = paragrafo.style.leading
    cima, baixo = paragrafo.splitOn(None, gerar_pdf.LARGURA_UTIL, 10 * entrelinha)
    assert cima.wrap(gerar_pdf.LARGURA_UTIL, gerar_pdf.ALTURA_UTIL)[1] == 10 * entrelinha
    assert baixo.wrap(gerar_pdf.LARGURA_UTIL, gerar_pdf.ALTURA_UTIL)[1] == 21 * entrelinha
    assert baixo.blPara.lines[0].words[0].text.startswith("linha 10")

    # O caso vizinho: a linha em branco que o texto pede continua no lugar dela.
    markdown = "".join(f"linha {numero:02d}\\\n\\\n" for numero in range(30)) + "fim\n"
    (paragrafo,) = gerar_pdf.Conversor(fontes, tmp_path).converter(markdown)
    cima, baixo = paragrafo.splitOn(None, gerar_pdf.LARGURA_UTIL, 9 * entrelinha)
    assert cima.wrap(gerar_pdf.LARGURA_UTIL, gerar_pdf.ALTURA_UTIL)[1] == 9 * entrelinha
    assert baixo.wrap(gerar_pdf.LARGURA_UTIL, gerar_pdf.ALTURA_UTIL)[1] == 52 * entrelinha
    assert not baixo.blPara.lines[0].words[0].text  # a linha em branco depois de "linha 04"


def test_titulo_maior_que_a_pagina_no_fim_nao_prende_o_gerador(tmp_path):
    # O título fica com o que vem depois. No fim do documento, o reportlab tentava
    # sem parar juntar o título maior que a página com o nada que vinha depois dele.
    processo = gerar_com_prazo(tmp_path, "# Título " + "comprido " * 1500, prazo=20)
    assert processo.returncode == 0, processo.stderr

    # O caso vizinho: o título que não é o último continua preso ao parágrafo seguinte.
    fontes, _ = gerar_pdf.preparar_fontes()
    elementos = gerar_pdf.Conversor(fontes, tmp_path).converter("# Um\n\nTexto.\n\n## Dois\n")
    assert [elemento.getKeepWithNext() for elemento in elementos] == [1, 0, 0]


@pytest.mark.parametrize(
    "markdown",
    [
        "Texto.\n\n- # " + "médio " * 200 + "\n",
        "Texto.\n\n- # " + "médio " * 200 + "\n\n  texto do item\n",
        "Texto.\n\n- # " + "comprido " * 1500 + "\n\nTexto depois.\n",
    ],
    ids=["no-fim", "com-texto-no-item", "no-meio"],
)
def test_titulo_maior_que_a_pagina_num_item_de_lista_nao_prende_o_gerador(tmp_path, markdown):
    # Depois de juntar o título com o que vem depois, o reportlab o solta gravando
    # `keepWithNext` no próprio elemento. O recuo da lista não lia esse valor, e o
    # reportlab juntava de novo, sem parar, o marcador, o título e o que vinha depois.
    processo = gerar_com_prazo(tmp_path, markdown, prazo=20)
    assert processo.returncode == 0, processo.stderr


def test_recuo_segue_o_keep_with_next_do_conteudo_e_o_proprio():
    # O caso vizinho: sem valor próprio, o recuo segue o estilo do conteúdo.
    fontes, _ = gerar_pdf.preparar_fontes()
    elementos = gerar_pdf.Conversor(fontes, Path(".")).converter("- # Um\n\n  Texto.\n")
    marcador, titulo, texto = elementos[:3]
    assert isinstance(titulo, gerar_pdf.Recuado) and titulo.conteudo.text == "Um"
    assert [elemento.getKeepWithNext() for elemento in (marcador, titulo, texto)] == [1, 1, 0]
    titulo.__dict__["keepWithNext"] = 0  # o que o reportlab faz ao soltar o elemento
    assert titulo.getKeepWithNext() == 0


def tabela_de(colunas: int) -> str:
    cabecalho = "| " + " | ".join(f"c{numero}" for numero in range(colunas)) + " |\n"
    return cabecalho + "|" + "---|" * colunas + "\n| " + " | ".join(["x"] * colunas) + " |\n"


def test_tabela_larga_demais_e_erro_de_uso_e_nao_grava(tmp_path, capsys):
    escrever(tmp_path, "larga.md", "# Larga\n\nAntes.\n\n" + tabela_de(60))
    assert gerar_pdf.main(["larga.md", "--saida", "larga.pdf"], raiz=tmp_path) == 2
    erro = capsys.readouterr().err
    assert "linha 5" in erro and "60 colunas" in erro and "divida a tabela" in erro, erro
    assert "Traceback" not in erro
    assert not (tmp_path / "larga.pdf").exists()

    # O caso vizinho: a tabela larga que ainda cabe sai, com o aviso das palavras partidas.
    escrever(tmp_path, "cabe.md", "# Cabe\n\n" + tabela_de(50))
    assert gerar_pdf.main(["cabe.md", "--saida", "cabe.pdf"], raiz=tmp_path) == 0
    assert "palavras partidas" in capsys.readouterr().err
    assert (tmp_path / "cabe.pdf").exists()


def test_erros_de_uso_do_gerador(tmp_path, capsys):
    entrada = escrever(tmp_path, "doc.md", "# Título\n\nTexto.\n")
    notas = escrever(tmp_path, "notas.pdf", "anotações que não são um PDF\n")
    escrever(tmp_path, "vazio.md", "\n<!-- só um comentário -->\n")
    (tmp_path / "latin1.md").write_bytes("# Título com acentuação\n".encode("latin-1"))

    casos = [
        (["ausente.md"], "não existe", "ausente.md"),
        (["doc.md", "--saida", "sub/doc.txt"], "terminar em .pdf", "sub/doc.txt"),
        (["doc.md", "--saida", "notas.pdf"], "não é um PDF", "notas.pdf"),
        (["vazio.md"], "não tem conteúdo", "vazio.md"),
        (["latin1.md"], "não está em UTF-8", "latin1.md"),
        (["doc.md", "--fonte", "fontes/ausente.ttf"], "não existe", "fontes/ausente.ttf"),
    ]
    for argumentos, trecho, citado in casos:
        assert gerar_pdf.main(argumentos, raiz=tmp_path) == 2, argumentos
        erro = capsys.readouterr().err
        assert trecho in erro, argumentos
        # O caminho sai com barra normal em qualquer sistema.
        assert (tmp_path / citado).as_posix() in erro and "\\" not in erro, erro
    assert notas.read_text(encoding="utf-8") == "anotações que não são um PDF\n"
    assert not (tmp_path / "saida").exists()

    mesmo = escrever(tmp_path, "mesmo.pdf", "# Markdown com nome de PDF\n")
    with pytest.raises(gerar_pdf.ErroDeUso, match="próprio arquivo de entrada"):
        gerar_pdf.gerar(mesmo, mesmo)
    assert entrada.read_text(encoding="utf-8") == "# Título\n\nTexto.\n"


def test_o_exemplo_da_skill_gera_sem_avisos(tmp_path):
    resultado = gerar_pdf.gerar(SKILL_GERAR / "assets/exemplo.md", tmp_path / "exemplo.pdf")
    assert resultado.avisos == ()
    assert gerar_pdf.conferir(resultado) == []
    assert len(PdfReader(resultado.saida).pages[-1].images) == 1


def test_o_gerador_acha_o_leitor_pela_pasta_vizinha():
    modulo = gerar_pdf._carregar_ler_pdf()
    assert Path(modulo.__file__).resolve() == (SKILL_LER / "scripts/ler_pdf.py").resolve()


# --------------------------------------------------------------------------
# ler-pdf
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("conteudo", "trecho"),
    [
        (b"isto e so um texto\n", "não começa por %PDF-"),
        (b"<!DOCTYPE html>\n<html><body>Erro 404</body></html>\n", "página da web"),
        (b"", "está vazio"),
        (
            b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"a" * 64 + b"\nsize 9\n",
            "git lfs pull",
        ),
        (b"%PDF-1.7\n" + b"lixo sem estrutura " * 20, "não conseguiu abrir"),
    ],
)
def test_arquivo_que_nao_e_pdf_da_erro_claro(tmp_path, capsys, conteudo, trecho):
    arquivo = tmp_path / "arquivo.pdf"
    arquivo.write_bytes(conteudo)

    with pytest.raises(ler_pdf.ErroDeUso, match=re.escape(trecho)) as erro:
        ler_pdf.extrair(arquivo)
    assert arquivo.as_posix() in str(erro.value), "o caminho sai com barra normal"
    assert ler_pdf.main([str(arquivo)]) == 2
    saida = capsys.readouterr()
    assert saida.out == "" and "erro: " in saida.err
    assert arquivo.as_posix() in saida.err


def test_ponteiro_do_lfs_manda_baixar_pelo_caminho_no_repositorio(tmp_path, capsys):
    # O git lfs compara o --include com o caminho a partir da raiz do repositório: com o
    # caminho absoluto ele não baixa nada, e a pessoa volta ao mesmo erro.
    ponteiro = b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"a" * 64 + b"\n"
    repositorio = tmp_path / "repo"
    (repositorio / ".git").mkdir(parents=True)
    (repositorio / "docs").mkdir()
    (repositorio / "docs/doc.pdf").write_bytes(ponteiro)

    assert ler_pdf.main(["doc.pdf"], raiz=repositorio / "docs") == 2
    erro = capsys.readouterr().err
    assert 'git lfs pull --include "docs/doc.pdf"' in erro, erro
    assert f'--include "{tmp_path.as_posix()}' not in erro

    # O git lfs lê colchetes, chaves, vírgula e barra invertida como padrão, e o shell
    # expande "$" e corta nas aspas: esses caracteres vão como "?", que casa com qualquer um.
    # O caso vizinho: o que não é ASCII, como o "ç" e o travessão, fica como está, porque
    # o "?" do git lfs casa com um byte só.
    # O Windows não aceita aspas em nome de arquivo: lá, o caso das aspas fica de fora.
    aspas, filtro = ("", "") if os.name == "nt" else (' "y"', " ?y?")
    nome = f"ação – [final], {{v2}} $x{aspas}.pdf"
    (repositorio / "docs" / nome).write_bytes(ponteiro)
    assert ler_pdf.main([nome], raiz=repositorio / "docs") == 2
    erro = capsys.readouterr().err
    assert f'--include "docs/ação – ?final?? ?v2? ?x{filtro}.pdf"' in erro, erro

    # Fora de um repositório, o filtro leva só o nome, que vale de qualquer pasta.
    solto = tmp_path / "solto.pdf"
    solto.write_bytes(ponteiro)
    with pytest.raises(ler_pdf.ErroDeUso) as excecao:
        ler_pdf.conferir_arquivo(solto)
    if not any((pasta / ".git").exists() for pasta in tmp_path.parents):
        assert '--include "solto.pdf"' in str(excecao.value)
    assert f'--include "{tmp_path.as_posix()}' not in str(excecao.value)


def test_arquivo_ausente_e_pasta(tmp_path, capsys):
    assert ler_pdf.main(["sub/nao-existe.pdf"], raiz=tmp_path) == 2
    erro = capsys.readouterr().err
    assert "não existe" in erro
    assert (tmp_path / "sub/nao-existe.pdf").as_posix() in erro and "\\" not in erro
    assert ler_pdf.main(["."], raiz=tmp_path) == 2
    assert "é uma pasta" in capsys.readouterr().err


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="o sistema não cria canos com nome")
def test_entrada_que_nao_e_arquivo_comum_nem_pasta(tmp_path, capsys):
    # Um cano com nome (ou /dev/null) existe e não é pasta: dizer "é uma pasta" confunde.
    cano = tmp_path / "cano.pdf"
    os.mkfifo(cano)
    assert ler_pdf.main(["cano.pdf"], raiz=tmp_path) == 2
    erro = capsys.readouterr().err
    assert "não é um arquivo comum" in erro and "é uma pasta" not in erro, erro

    cano_md = tmp_path / "cano.md"
    os.mkfifo(cano_md)
    assert gerar_pdf.main(["cano.md", "--saida", "cano-saida.pdf"], raiz=tmp_path) == 2
    erro = capsys.readouterr().err
    assert "não é um arquivo comum" in erro and "não existe" not in erro, erro
    assert gerar_pdf.main([".", "--saida", "pasta.pdf"], raiz=tmp_path) == 2
    assert "é uma pasta" in capsys.readouterr().err


def test_faixa_de_paginas():
    assert ler_pdf.faixa_de_paginas("5", 9) == [5]
    assert ler_pdf.faixa_de_paginas(" 3-7 ", 9) == [3, 4, 5, 6, 7]
    assert ler_pdf.faixa_de_paginas("9-9", 9) == [9]
    for invalida in ("0", "3-1", "a", "1,3", "2-", "-2", "1.5", ""):
        with pytest.raises(ler_pdf.ErroDeUso, match="faixa de páginas inválida"):
            ler_pdf.faixa_de_paginas(invalida, 9)
    with pytest.raises(ler_pdf.ErroDeUso, match="o arquivo tem 9 página"):
        ler_pdf.faixa_de_paginas("8-10", 9)
    assert ler_pdf.descrever_paginas([3, 4, 5, 9, 11, 12]) == "3 a 5, 9, 11 a 12"


def test_extrai_so_a_faixa_pedida_com_a_pagina_do_arquivo(tmp_path, capsys):
    arquivo = pdf_de_paginas(tmp_path / "tres.pdf", ["primeira: ação", "segunda", "terceira"])

    documento = ler_pdf.extrair(arquivo, "2-3")
    assert documento.total_de_paginas == 3
    assert [(p.numero, p.texto) for p in documento.paginas] == [(2, "segunda"), (3, "terceira")]
    assert [p.numero for p in ler_pdf.extrair(arquivo, [3, 1, 3]).paginas] == [1, 3]
    with pytest.raises(ler_pdf.ErroDeUso, match="fora do arquivo"):
        ler_pdf.extrair(arquivo, [4])

    assert ler_pdf.main([str(arquivo), "--paginas", "2-3"]) == 0
    saida = capsys.readouterr().out
    assert "- **Páginas:** 3\n- **Páginas lidas:** 2 a 3\n" in saida
    assert "## Página 2\n\nsegunda\n\n## Página 3\n\nterceira\n" in saida
    assert "## Página 1" not in saida

    assert ler_pdf.main([str(arquivo), "--paginas", "3-5"]) == 2
    assert "passa do fim" in capsys.readouterr().err


def test_cabecalho_identifica_o_arquivo(tmp_path, capsys):
    arquivo = pdf_de_paginas(tmp_path / "um.pdf", ["texto"])
    dados = arquivo.read_bytes()

    assert ler_pdf.main(["um.pdf", "--info"], raiz=tmp_path) == 0
    saida = capsys.readouterr().out
    assert saida.startswith("# um.pdf\n\n- **Arquivo:** `um.pdf`\n")
    assert f"- **Tamanho:** {len(dados)} bytes\n" in saida
    assert f"- **SHA-256:** `{hashlib.sha256(dados).hexdigest()}`\n" in saida
    assert "- **Páginas:** 1\n" in saida
    assert re.search(r"- \*\*Criado em:\*\* \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", saida)
    assert "## Página" not in saida

    assert ler_pdf.main(["um.pdf", "--info", "--paginas", "1"], raiz=tmp_path) == 2
    assert "--info" in capsys.readouterr().err


def test_pagina_sem_texto_avisa_e_o_resto_e_lido(tmp_path, capsys):
    arquivo = pdf_de_paginas(tmp_path / "misto.pdf", ["com texto", None, "também com texto"])

    assert ler_pdf.main([str(arquivo)]) == 0
    saida = capsys.readouterr()
    assert "## Página 2\n\n> Página sem camada de texto (digitalizada?).\n" in saida.out
    assert "aviso: página(s) sem camada de texto (digitalizada?): 2" in saida.err
    assert ler_pdf.extrair(arquivo).paginas_sem_texto == [2]

    assert ler_pdf.main([str(arquivo), "--paginas", "2"]) == ler_pdf.SEM_TEXTO
    assert "leia sem --paginas" in capsys.readouterr().err


def test_arquivo_inteiro_sem_texto_sai_com_3_e_nao_grava(tmp_path, capsys):
    arquivo = pdf_de_paginas(tmp_path / "digitalizado.pdf", [None, None])
    destino = tmp_path / "tmp" / "digitalizado.md"

    assert ler_pdf.extrair(arquivo).sem_camada_de_texto
    assert ler_pdf.main([str(arquivo), "--saida", str(destino)]) == ler_pdf.SEM_TEXTO == 3
    saida = capsys.readouterr()
    assert saida.out == ""
    for trecho in ("nenhuma das 2 página(s)", "versão com texto", "reconhecimento de caracteres"):
        assert trecho in saida.err
    assert not destino.exists()


def test_saida_grava_em_utf8_e_nao_apaga_arquivo_alheio(tmp_path, capsys):
    arquivo = pdf_de_paginas(tmp_path / "um.pdf", ["ação e coração"])

    assert ler_pdf.main(["um.pdf", "--saida", "tmp/um.md"], raiz=tmp_path) == 0
    assert "gravado: tmp/um.md (1 de 1 página(s))" in capsys.readouterr().out
    gravado = (tmp_path / "tmp" / "um.md").read_bytes()
    assert "ação e coração".encode() in gravado and b"\r" not in gravado
    assert ler_pdf.main(["um.pdf", "--saida", "tmp/um.md"], raiz=tmp_path) == 0, (
        "regrava o que gerou"
    )
    capsys.readouterr()

    notas = escrever(tmp_path, "notas.md", "anotações de outra pessoa\n")
    for destino, trecho in (
        ("notas.md", "não foi gerado"),
        ("um.pdf", "não um PDF"),
        (".", "pasta"),
    ):
        assert ler_pdf.main(["um.pdf", "--saida", destino], raiz=tmp_path) == 2
        erro = capsys.readouterr().err
        assert trecho in erro and tmp_path.as_posix() in erro and "\\" not in erro, erro
    assert notas.read_text(encoding="utf-8") == "anotações de outra pessoa\n"
    assert arquivo.read_bytes().startswith(b"%PDF-")


def test_limpar_texto_normaliza_e_marca_o_que_e_invalido():
    metade_solta = chr(0xD83D)  # metade de um par substituto, sem a outra
    til_separado = "a" + chr(0x303)  # a letra e o til em dois caracteres
    ligadura = chr(0xFB01)  # "fi" num caractere só
    bruto = f"cora{chr(0xE7)}{til_separado}o {ligadura}nal\r\ncom{chr(0)}nulo {metade_solta}  \n\n"

    texto, ilegiveis = ler_pdf.limpar_texto(bruto)

    assert texto == f"coração final\ncom{ler_pdf.SUBSTITUTO}nulo {ler_pdf.SUBSTITUTO}"
    assert ilegiveis == 2
    texto.encode("utf-8")  # grava sem erro
    par_valido = chr(0xD83D) + chr(0xDE00)
    assert ler_pdf.limpar_texto(par_valido) == (chr(0x1F600), 0)


def test_caractere_ilegivel_vira_aviso(tmp_path):
    resultado = gerar_de(tmp_path, "# Seta\n\nA seta → não está na fonte.\n")
    documento = ler_pdf.extrair(resultado.saida)
    assert documento.paginas[0].ilegiveis >= 1
    assert ler_pdf.SUBSTITUTO in documento.texto
    assert any("U+FFFD" in aviso and "página(s) 1" in aviso for aviso in ler_pdf.avisos(documento))


def test_pdf_com_senha(tmp_path):
    from reportlab.lib import pdfencrypt

    fechado = pdf_de_paginas(tmp_path / "fechado.pdf", ["segredo"], encrypt="senha-de-teste")
    with pytest.raises(ler_pdf.ErroDeUso, match="protegido por senha"):
        ler_pdf.extrair(fechado)

    protecao = pdfencrypt.StandardEncryption("", ownerPassword="dono-de-teste")
    aberto = pdf_de_paginas(tmp_path / "aberto.pdf", ["leitura livre"], encrypt=protecao)
    assert ler_pdf.extrair(aberto).texto == "leitura livre"


def test_tabelas_com_o_pdfplumber(gerado, capsys):
    pytest.importorskip("pdfplumber", reason="grupo opcional: uv sync --group tabelas")

    documento = ler_pdf.extrair(gerado.saida, tabelas=True)
    tabelas = [tabela for pagina in documento.paginas for tabela in pagina.tabelas]
    esperada = (
        ("Disciplina", "Situação", "Média"),
        ("Estrutura de Dados", "Aprovação", "8,5"),
        ("Otimização", "Conclusão", "9,25"),
    )
    assert esperada in tabelas
    assert all(sum(len(linha) for linha in tabela) > 1 for tabela in tabelas)

    assert ler_pdf.main([str(gerado.saida), "--tabelas"]) == 0
    saida = capsys.readouterr().out
    assert "### Tabela 1 da página 1\n\n| Disciplina | Situação | Média |\n|---|---|---|\n" in saida
    assert (
        ler_pdf.tabela_em_markdown((("a|b", "c"), ("d",))) == "| a\\|b | c |\n|---|---|\n| d |  |"
    )


def test_tabelas_sem_o_pdfplumber_diz_como_instalar(gerado, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "pdfplumber", None)  # faz o import falhar

    with pytest.raises(ler_pdf.ErroDeUso, match="uv sync --group tabelas"):
        ler_pdf.extrair(gerado.saida, tabelas=True)
    assert ler_pdf.main([str(gerado.saida), "--tabelas"]) == 2
    assert "python -m pip install pdfplumber" in capsys.readouterr().err
    assert ler_pdf.extrair(gerado.saida).total_de_paginas >= 1, "sem --tabelas, não precisa dele"


# --------------------------------------------------------------------------
# As skills dizem o que os scripts fazem
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("skill", "script", "modulo"),
    [(SKILL_LER, "ler_pdf.py", ler_pdf), (SKILL_GERAR, "gerar_pdf.py", gerar_pdf)],
)
def test_opcoes_citadas_na_skill_existem_no_script(skill, script, modulo, capsys):
    texto = (skill / "SKILL.md").read_text(encoding="utf-8")
    with pytest.raises(SystemExit) as fim:
        modulo.main(["--help"])
    assert fim.value.code == 0
    ajuda = capsys.readouterr().out

    comandos = [linha for linha in texto.split("\n") if f"scripts/{script}" in linha]
    assert comandos, "a skill mostra o comando do script"
    citadas = {opcao for linha in comandos for opcao in re.findall(r"--[a-z]+(?:-[a-z]+)*", linha)}
    citadas |= set(re.findall(r"`(--[a-z]+)[ `]", texto))
    citadas -= {"--group"}  # opção do uv, e não do script
    assert citadas, "a skill cita as opções do script"
    assert all(opcao in ajuda for opcao in citadas), sorted(citadas)


def test_saida_e_erros_vao_em_utf8_fora_do_terminal(gerado, tmp_path):
    # Simula o sistema em que a saída para um cano usaria a página de código antiga.
    ambiente = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    entrada = escrever(tmp_path, "seta.md", "# Avaliação\n\nUma seta → fora da fonte.\n")

    leitura = subprocess.run(
        [sys.executable, str(SKILL_LER / "scripts/ler_pdf.py"), str(gerado.saida)],
        capture_output=True,
        env=ambiente,
        check=True,
    )
    geracao = subprocess.run(
        [sys.executable, str(SKILL_GERAR / "scripts/gerar_pdf.py"), str(entrada)],
        capture_output=True,
        env=ambiente,
        cwd=tmp_path,
        check=True,
    )

    assert "Relatório de avaliação" in leitura.stdout.decode("utf-8")
    assert b"\r" not in leitura.stdout, "fim de linha LF em qualquer sistema"
    assert "título: Avaliação" in geracao.stdout.decode("utf-8")
    assert "gerado: saida/seta.pdf (" in geracao.stdout.decode("utf-8")
    assert "→ (U+2192)" in geracao.stderr.decode("utf-8")


def test_o_comando_de_ver_a_pagina_funciona(gerado, tmp_path):
    pytest.importorskip("pypdfium2", reason="grupo opcional: uv sync --group tabelas")
    texto = (SKILL_LER / "SKILL.md").read_text(encoding="utf-8")
    achou = re.search(
        r'uv run python -c "(.+pypdfium2.+)" tmp/obra\.pdf 12 tmp/obra-p12\.png', texto
    )
    assert achou, "a skill ler-pdf traz o comando que desenha a página"

    imagem = tmp_path / "pagina.png"
    subprocess.run(
        [sys.executable, "-c", achou.group(1), str(gerado.saida), "1", str(imagem)], check=True
    )
    assert imagem.read_bytes().startswith(b"\x89PNG") and imagem.stat().st_size > 5000
