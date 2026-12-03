"""Gera um PDF A4 a partir de um arquivo Markdown.

Uso:
    uv run python .agents/skills/gerar-pdf/scripts/gerar_pdf.py ENTRADA.md
    uv run python .agents/skills/gerar-pdf/scripts/gerar_pdf.py ENTRADA.md --conferir
    uv run python .agents/skills/gerar-pdf/scripts/gerar_pdf.py ENTRADA.md --saida saida/NOME.pdf
    uv run python .agents/skills/gerar-pdf/scripts/gerar_pdf.py ENTRADA.md --titulo "T" --autor "A"
    uv run python .agents/skills/gerar-pdf/scripts/gerar_pdf.py ENTRADA.md --fonte PASTA/Fonte.ttf

O que faz: lê o Markdown com o markdown-it-py e monta o PDF com o reportlab,
sem programa externo. Converte títulos, parágrafos, negrito, itálico, código em
linha, links, listas com e sem número (também aninhadas), citações, blocos de
código, tabelas, linha horizontal e imagens locais. O PDF sai em A4, com o
número da página no rodapé, o título e o autor nos metadados e o idioma pt-BR.

A fonte do texto é a TrueType que acompanha o reportlab, embutida no arquivo.
--fonte embute outra. O código usa a fonte monoespaçada padrão do PDF, que não
é embutida, a não ser que exista um arquivo "<Fonte>Mono.ttf" ao lado do
arquivo indicado em --fonte.

Nada some calado: o que o conversor não sabe converter e cada caractere que a
fonte não cobre viram um aviso na saída de erros, com a linha do Markdown.

Sem --saida, grava em saida/<nome da entrada>.pdf, na pasta atual. Com
--conferir, lê o PDF de volta com o script da skill ler-pdf e confere o número
de páginas e a presença do texto de cada título.

Como desfazer: apague o PDF gerado. O Markdown de entrada nunca é alterado.

Códigos de saída: 0 = gerou (com ou sem avisos); 1 = a conferência falhou;
2 = erro de uso (entrada ausente, saída inválida, fonte ilegível).
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import unquote
from xml.sax.saxutils import escape, quoteattr, unescape

try:
    import reportlab
    from markdown_it import MarkdownIt
    from markdown_it.tree import SyntaxTreeNode
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFError, TTFont
    from reportlab.platypus import (
        BaseDocTemplate,
        Flowable,
        Frame,
        HRFlowable,
        Image,
        PageTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )
    from reportlab.platypus import paragraph as reportlab_paragrafo
    from reportlab.platypus.doctemplate import LayoutError
except ImportError as _falta:  # mensagem clara no lugar do rastro de erro
    print(
        f"erro: falta um pacote para gerar PDF ({_falta.name}): rode `uv sync` ou, sem o uv, "
        "`python -m pip install -r requirements.txt`",
        file=sys.stderr,
    )
    raise SystemExit(2) from _falta

# Página: A4 com a mesma margem dos quatro lados.
LARGURA_DA_PAGINA, ALTURA_DA_PAGINA = A4
MARGEM = 2.5 * cm
LARGURA_UTIL = LARGURA_DA_PAGINA - 2 * MARGEM
ALTURA_UTIL = ALTURA_DA_PAGINA - 2 * MARGEM
LARGURA_MINIMA = 5 * cm  # o aninhamento nunca estreita o texto além disto

IDIOMA = "pt-BR"
PASTA_DE_SAIDA = "saida"

# Corpos e entrelinhas, em pontos.
CORPO = (11, 15.5)
CORPO_DA_CITACAO = (10, 14)
CORPO_DA_CELULA = (9.5, 12.5)
CORPO_DO_CODIGO = (9, 11.5)
CORPO_DO_RODAPE = 9
# Título de nível N: corpo, entrelinha, espaço antes e espaço depois.
TITULOS = {
    1: (20, 25, 6, 10),
    2: (15, 19, 14, 6),
    3: (12.5, 16, 12, 5),
    4: (11, 15, 10, 4),
}

CALHA_DA_LISTA = 16  # espaço do marcador, à esquerda do texto do item
RECUO_DA_CITACAO = 22
MARCADORES = ("•", "–")  # alternam a cada nível de lista sem número
ESPACO_SEM_QUEBRA = "\u00a0"
MARGEM_DO_CODIGO = 6  # entre o fundo do bloco e o texto
RECUO_DA_CONTINUACAO = 12  # das linhas que continuam uma linha de código quebrada
TABULACAO = 4
MARGEM_DA_CELULA = 4
PIXEL = 0.75  # um pixel de imagem, em pontos (96 pixels por polegada)

COR_DO_LINK = "#1a4b8c"
COR_DO_FUNDO_DO_CODIGO = colors.HexColor("#f2f2f2")
COR_DO_CODIGO_EM_LINHA = "#ececec"
COR_DA_CITACAO = colors.HexColor("#333333")
COR_DO_FIO = colors.HexColor("#888888")
COR_DO_CABECALHO = colors.HexColor("#e4e4e4")

FONTE_MONO_PADRAO = "Courier"  # uma das fontes que todo leitor de PDF tem; não é embutida
ESQUEMAS_DE_LINK = ("http", "https", "mailto")
# Arquivos ao lado do indicado em --fonte, pelo sufixo do nome ("Fonte-Bold.ttf").
SUFIXOS_DAS_VARIANTES = {
    "negrito": ("-Bold",),
    "italico": ("-Italic", "-Oblique"),
    "negrito_italico": ("-BoldItalic", "-BoldOblique"),
    "mono": ("Mono", "Mono-Regular"),
}
MAXIMO_DE_CARACTERES_NO_AVISO = 30
# Parágrafo de marcação maior que isto sai em fatias de linhas inteiras (ver `fatiar`).
CARACTERES_PARA_FATIAR = 20_000
LINHAS_POR_FATIA = 40

_RE_ESQUEMA = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]+):")
# Cada comentário termina no primeiro "-->". Com ".*?" no lugar, a expressão podia fechar
# em qualquer "-->" adiante, e a linha que não era só comentário levava tempo exponencial.
_RE_COMENTARIOS = re.compile(r"^\s*(?:<!--(?:(?!-->).)*-->\s*)+$", re.DOTALL)
_RE_QUEBRA_HTML = re.compile(r"^<br\s*/?>$", re.IGNORECASE)
_RE_CHAVE_YAML = re.compile(r"^[A-Za-z_][\w-]*:(\s|$)")
_RE_MARCA = re.compile(r"<[^>]*>")
# Sintaxes comuns que não são do Markdown lido aqui: saem como estão escritas, com aviso.
SINTAXES_NAO_CONVERTIDAS = (
    (re.compile(r"~~\S"), "texto riscado (~~texto~~)"),
    # O rótulo não tem "[": sem isso, cada "[^" de "[^[^[^..." lia até o fim do texto.
    (re.compile(r"\[\^[^\[\]\s]+\]"), "nota de rodapé ([^1])"),
    (re.compile(r"^\[[ xX]\] "), "lista de tarefas ([ ] e [x])"),
)


class ErroDeUso(Exception):
    """Erro que o script mostra à pessoa e encerra com código 2."""


# --------------------------------------------------------------------------
# Fontes
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Fontes:
    """Nomes das fontes registradas no reportlab, por papel."""

    normal: str
    negrito: str
    italico: str
    negrito_italico: str
    mono: str
    descricao: str  # o que a mensagem final diz sobre as fontes

    def do_texto(self, negrito: bool, italico: bool) -> str:
        if negrito and italico:
            return self.negrito_italico
        if negrito:
            return self.negrito
        return self.italico if italico else self.normal


def _registrar(arquivo: Path) -> str:
    """Registra uma fonte TrueType e devolve o nome interno dela."""
    nome = "F" + hashlib.sha256(str(arquivo.resolve()).encode("utf-8")).hexdigest()[:12]
    if nome not in pdfmetrics.getRegisteredFontNames():
        try:
            pdfmetrics.registerFont(TTFont(nome, str(arquivo)))
        except (TTFError, OSError) as erro:
            raise ErroDeUso(
                f"o reportlab não conseguiu ler a fonte {arquivo.as_posix()}: {erro}. "
                "Indique um arquivo de fonte TrueType (.ttf)."
            ) from erro
    return nome


def _nome_base(arquivo: Path) -> str:
    """Nome da família: "Fonte-Regular.ttf" e "Fonte.ttf" dão "Fonte"."""
    return re.sub(r"[-_ ]?Regular$", "", arquivo.stem, flags=re.IGNORECASE)


def _irmas(arquivo: Path) -> dict[str, Path]:
    """Arquivos de negrito, itálico e monoespaçada que estão ao lado da fonte."""
    base = _nome_base(arquivo)
    achadas = {}
    for papel, sufixos in SUFIXOS_DAS_VARIANTES.items():
        for sufixo in sufixos:
            candidata = arquivo.with_name(base + sufixo + arquivo.suffix)
            if candidata.is_file() and candidata.resolve() != arquivo.resolve():
                achadas[papel] = candidata
                break
    return achadas


def preparar_fontes(arquivo: Path | None = None) -> tuple[Fontes, list[str]]:
    """Registra as fontes do documento. Devolve as fontes e os avisos.

    Sem `arquivo`, usa a fonte TrueType que acompanha o reportlab. Com ele,
    usa essa fonte e as variantes que estiverem na mesma pasta.
    """
    avisos = []
    if arquivo is None:
        pasta = Path(reportlab.__file__).resolve().parent / "fonts"
        arquivos = {
            "normal": pasta / "Vera.ttf",
            "negrito": pasta / "VeraBd.ttf",
            "italico": pasta / "VeraIt.ttf",
            "negrito_italico": pasta / "VeraBI.ttf",
        }
        faltam = [caminho.name for caminho in arquivos.values() if not caminho.is_file()]
        if faltam:
            raise ErroDeUso(
                f"esta instalação do reportlab não traz a fonte padrão ({', '.join(faltam)}). "
                "Indique uma fonte TrueType com --fonte."
            )
        origem = "a que acompanha o reportlab"
    else:
        if not arquivo.is_file():
            raise ErroDeUso(
                f"o arquivo de fonte {arquivo.as_posix()} não existe. Confira o caminho."
            )
        arquivos = {"normal": arquivo, **_irmas(arquivo)}
        base = _nome_base(arquivo)
        for papel, rotulo in (("negrito", "negrito"), ("italico", "itálico")):
            if papel not in arquivos:
                procurados = " ou ".join(
                    base + sufixo + arquivo.suffix for sufixo in SUFIXOS_DAS_VARIANTES[papel]
                )
                avisos.append(
                    f"não achei o arquivo de {rotulo} ao lado de {arquivo.name} (procurei "
                    f"{procurados}): o {rotulo} sai igual ao texto normal"
                )
        origem = arquivo.name
    nomes = {papel: _registrar(caminho) for papel, caminho in arquivos.items()}
    normal = nomes["normal"]
    negrito = nomes.get("negrito", normal)
    italico = nomes.get("italico", normal)
    negrito_italico = nomes.get("negrito_italico") or (italico if italico != normal else negrito)
    pdfmetrics.registerFontFamily(
        normal, normal=normal, bold=negrito, italic=italico, boldItalic=negrito_italico
    )
    if "mono" in nomes:
        mono = nomes["mono"]
        do_codigo = f"{arquivos['mono'].name} (embutida)"
    else:
        mono = FONTE_MONO_PADRAO
        do_codigo = f"{FONTE_MONO_PADRAO} (padrão do PDF, não embutida)"
    descricao = f"texto: {origem} (embutida); código: {do_codigo}"
    return Fontes(normal, negrito, italico, negrito_italico, mono, descricao), avisos


def _cobre(nome_da_fonte: str):
    """Devolve a função que diz se a fonte tem desenho para um caractere."""
    fonte = pdfmetrics.getFont(nome_da_fonte)
    mapa = getattr(getattr(fonte, "face", None), "charToGlyph", None)
    if mapa is not None:  # fonte TrueType

        def cobre(caractere: str) -> bool:
            return ord(caractere) in mapa

        return cobre

    # Fonte padrão do PDF: vale a codificação dela e a das fontes de símbolos que a socorrem.
    codificacoes = [fonte.encName, *(f.encName for f in getattr(fonte, "substitutionFonts", []))]

    def cobre(caractere: str) -> bool:
        for codificacao in codificacoes:
            with contextlib.suppress(UnicodeEncodeError):
                caractere.encode(codificacao)
                return True
        return False

    return cobre


def _nomear(caractere: str) -> str:
    codigo = f"U+{ord(caractere):04X}"
    visivel = unicodedata.category(caractere)[0] not in "CZ"
    return f"{caractere} ({codigo})" if visivel else f"({codigo})"


def caracteres_sem_cobertura(usados: dict[str, set[str]]) -> dict[str, list[str]]:
    """Para cada fonte, os caracteres usados que ela não sabe desenhar."""
    faltam = {}
    for nome, caracteres in usados.items():
        cobre = _cobre(nome)
        # Espaços não têm desenho, e o reportlab troca o espaço sem quebra pelo comum.
        fora = sorted(c for c in caracteres if not c.isspace() and not cobre(c))
        if fora:
            faltam[nome] = fora
    return faltam


# --------------------------------------------------------------------------
# Elementos próprios
# --------------------------------------------------------------------------


class Recuado(Flowable):
    """Desloca um elemento para a direita. É o que forma as listas e as citações."""

    def __init__(self, conteudo: Flowable, recuo: float):
        super().__init__()
        self.conteudo = conteudo
        self.recuo = recuo

    def wrap(self, largura, altura):
        tela = getattr(self, "canv", None)
        largura_do_conteudo, self.height = self.conteudo.wrapOn(tela, largura - self.recuo, altura)
        self.width = largura_do_conteudo + self.recuo
        return self.width, self.height

    def split(self, largura, altura):
        tela = getattr(self, "canv", None)
        partes = self.conteudo.splitOn(tela, largura - self.recuo, altura)
        return [Recuado(parte, self.recuo) for parte in partes]

    def drawOn(self, canvas, x, y, _sW=0):
        self.conteudo.drawOn(canvas, x + self.recuo, y, _sW)

    def getSpaceBefore(self):
        return self.conteudo.getSpaceBefore()

    def getSpaceAfter(self):
        return self.conteudo.getSpaceAfter()

    def getKeepWithNext(self):
        # Depois de juntar um elemento com o seguinte, o reportlab o solta gravando o valor
        # no próprio elemento. Sem ler esse valor, ele juntaria de novo, sem parar.
        if "keepWithNext" in self.__dict__:
            return self.keepWithNext
        return self.conteudo.getKeepWithNext()


class Paragrafo(Paragraph):
    """Parágrafo do reportlab com o começo das linhas certo depois de uma quebra dura.

    Ao quebrar em linhas, o reportlab marca o começo da linha que vem depois de uma quebra
    dura (dois espaços ou barra no fim da linha) na própria quebra, que fecha a linha de
    antes. Na virada da página, a parte de cima perdia essa quebra, e a de baixo começava
    por ela: uma linha em branco no alto da página seguinte e uma linha de espaço sobrando
    no pé da página. Com a parte de baixo podendo deixar uma linha só no pé da página,
    como nas fatias, o corte de uma linha só caía num erro do reportlab.
    """

    def breakLines(self, width):
        linhas = super().breakLines(width)
        quebra = getattr(reportlab_paragrafo, "_FK_BREAK", None)
        frags = self.frags
        if quebra is None or getattr(linhas, "kind", 0) != 1:
            return linhas
        for linha in linhas.lines[1:]:
            inicio = getattr(linha, "sFW", None)
            if isinstance(inicio, int) and inicio < len(frags) and _e_quebra(frags[inicio], quebra):
                linha.sFW = inicio + 1
        return linhas


def _e_quebra(peca, quebra) -> bool:
    """A peça já quebrada (`[largura, (fragmento, texto), ...]`) é uma quebra de linha."""
    try:
        return isinstance(peca, list) and peca[1][0]._fkind == quebra
    except (AttributeError, IndexError, TypeError):
        return False


def fatiar(paragrafo: Paragraph, largura: float) -> list[Paragraph]:
    """Parte um parágrafo longo em fatias de linhas inteiras, quebrando as linhas uma vez só.

    A cada página, o reportlab volta a quebrar em linhas todo o resto do parágrafo: num
    parágrafo de centenas de páginas, o tempo cresce com o quadrado do tamanho (1,6 MB
    num parágrafo só levavam 8 minutos). As fatias têm as mesmas linhas do parágrafo
    inteiro. Só a primeira leva o marcador e o espaço de antes, e só a última, o espaço
    de depois. Se o reportlab mudar por dentro, o parágrafo sai inteiro, como antes.
    """
    try:
        paragrafo.wrap(largura, ALTURA_UTIL)
        linhas = paragrafo.blPara.lines
        dividir = paragrafo._get_split_blParaFunc()  # a mesma que o split do reportlab usa
        total = len(linhas)
        if total <= LINHAS_POR_FATIA or paragrafo.style.firstLineIndent:
            return [paragrafo]
        # O espaço vai no estilo, e não na fatia: a parte que o reportlab corta na virada
        # da página nasce do estilo e perderia o que estivesse só na fatia. A fatia que
        # continua o parágrafo pode deixar uma linha só no pé da página, como ele deixaria.
        estilo = paragrafo.style
        sem_depois = {"spaceAfter": 0, "keepWithNext": 0}
        continua = {"spaceBefore": 0, "allowOrphans": 1}
        estilos = {
            "primeira": ParagraphStyle(f"{estilo.name}-primeira", parent=estilo, **sem_depois),
            "meio": ParagraphStyle(f"{estilo.name}-meio", parent=estilo, **continua, **sem_depois),
            "ultima": ParagraphStyle(f"{estilo.name}-ultima", parent=estilo, **continua),
        }
        fatias = []
        for inicio in range(0, total, LINHAS_POR_FATIA):
            fim = min(inicio + LINHAS_POR_FATIA, total)
            posicao = "primeira" if inicio == 0 else "ultima" if fim == total else "meio"
            fatias.append(
                Paragrafo(
                    None,
                    estilos[posicao],
                    bulletText=paragrafo.bulletText if inicio == 0 else None,
                    frags=dividir(paragrafo.blPara, inicio, fim),
                )
            )
    except (AttributeError, TypeError):
        return [paragrafo]
    return fatias


def quebrar_linha_de_codigo(linha: str, fonte: str, corpo: float, largura: float) -> list[str]:
    """Parte uma linha de código nos pedaços que cabem na largura.

    O primeiro pedaço usa a largura inteira, e os seguintes deixam livre o
    recuo da marca de continuação. Prefere quebrar depois de um espaço.
    Juntar os pedaços devolve a linha original.
    """
    pedacos = []
    resto = linha
    cabe = largura
    while resto:
        soma = 0.0
        corte = len(resto)
        for indice, caractere in enumerate(resto):
            soma += pdfmetrics.stringWidth(caractere, fonte, corpo)
            if soma > cabe and indice > 0:
                corte = indice
                break
        if corte < len(resto):
            espaco = resto.rfind(" ", 0, corte)
            if espaco >= corte * 0.6:  # um espaço perto do fim: quebra na palavra
                corte = espaco + 1
        pedacos.append(resto[:corte])
        resto = resto[corte:]
        cabe = largura - RECUO_DA_CONTINUACAO
    return pedacos or [""]


class BlocoDeCodigo(Flowable):
    """Bloco de código com fundo. A linha longa já chega quebrada: nada é cortado na margem.

    `linhas` traz pares (texto, continua): `continua` marca o pedaço que segue
    uma linha quebrada, desenhado com recuo e uma seta cinza.
    """

    def __init__(self, linhas: list[tuple[str, bool]], fonte: str, largura: float):
        super().__init__()
        self.linhas = linhas
        self.fonte = fonte
        self.width = largura
        self.spaceBefore = 3
        self.spaceAfter = 9

    def wrap(self, largura, altura):
        self.height = len(self.linhas) * CORPO_DO_CODIGO[1] + 2 * MARGEM_DO_CODIGO
        return self.width, self.height

    def split(self, largura, altura):
        cabem = int((altura - 2 * MARGEM_DO_CODIGO) // CORPO_DO_CODIGO[1])
        if cabem >= len(self.linhas):
            return [self]
        if cabem < 1:
            return []
        return [
            BlocoDeCodigo(self.linhas[:cabem], self.fonte, self.width),
            BlocoDeCodigo(self.linhas[cabem:], self.fonte, self.width),
        ]

    def draw(self):
        tela = self.canv
        corpo, entrelinha = CORPO_DO_CODIGO
        tela.saveState()
        tela.setFillColor(COR_DO_FUNDO_DO_CODIGO)
        tela.rect(0, 0, self.width, self.height, stroke=0, fill=1)
        tela.setStrokeColor(COR_DO_FIO)
        tela.setLineWidth(0.6)
        y = self.height - MARGEM_DO_CODIGO - corpo
        for texto, continua in self.linhas:
            x = MARGEM_DO_CODIGO
            if continua:
                # Seta desenhada, e não um caractere: ela não entra no texto copiado do PDF.
                tela.lines(
                    [
                        (x + 2, y + corpo * 0.6, x + 2, y + 2),
                        (x + 2, y + 2, x + 8, y + 2),
                        (x + 6, y + 4, x + 8, y + 2),
                        (x + 6, y, x + 8, y + 2),
                    ]
                )
                x += RECUO_DA_CONTINUACAO
            tela.setFillColor(colors.black)
            tela.setFont(self.fonte, corpo)
            tela.drawString(x, y, texto)
            y -= entrelinha
        tela.restoreState()


# --------------------------------------------------------------------------
# Conversão do Markdown
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Contexto:
    """Onde o elemento está: quanto recuar e dentro de quê."""

    recuo: float = 0.0
    nivel_de_lista: int = 0
    citacao: bool = False

    @property
    def largura(self) -> float:
        return LARGURA_UTIL - self.recuo

    def mais_recuado(self, quanto: float, **mudancas) -> Contexto:
        recuo = min(self.recuo + quanto, LARGURA_UTIL - LARGURA_MINIMA)
        return replace(self, recuo=recuo, **mudancas)


class _Marcacao:
    """Monta a marcação de um parágrafo com as marcas sempre bem aninhadas.

    Um bloco no meio do texto (uma imagem) fecha as marcas abertas, entra como
    segmento próprio e reabre as marcas no parágrafo seguinte.
    """

    def __init__(self):
        self.segmentos: list[str | Flowable] = []
        self._atual: list[str] = []
        self._abertas: list[tuple[str, str]] = []
        self._tem_texto = False

    def texto(self, texto: str) -> None:
        self._atual.append(escape(texto))
        self._tem_texto = self._tem_texto or bool(texto.strip())

    def cru(self, marcacao: str) -> None:
        self._atual.append(marcacao)

    def abrir(self, abre: str, fecha: str) -> None:
        self._atual.append(abre)
        self._abertas.append((abre, fecha))

    def fechar(self) -> None:
        self._atual.append(self._abertas.pop()[1])

    def bloco(self, elemento: Flowable) -> None:
        self._guardar()
        self.segmentos.append(elemento)
        self._atual = [abre for abre, _ in self._abertas]

    def fim(self) -> list[str | Flowable]:
        self._guardar()
        return self.segmentos

    def _guardar(self) -> None:
        if self._tem_texto:
            fechos = [fecha for _, fecha in reversed(self._abertas)]
            self.segmentos.append("".join([*self._atual, *fechos]))
        self._atual = []
        self._tem_texto = False


class Conversor:
    """Transforma a árvore do Markdown nos elementos que o reportlab põe na página."""

    def __init__(self, fontes: Fontes, pasta: Path):
        self.fontes = fontes
        self.pasta = pasta  # as imagens se acham a partir da pasta do Markdown
        self.avisos: list[str] = []
        self.titulos: list[str] = []  # o texto de cada título, para a conferência
        self.titulo_principal = ""  # o primeiro título de nível 1
        self.usados: dict[str, set[str]] = {}
        self._linha_atual = 0
        self._sintaxes_avisadas: set[str] = set()
        self._estilos = self._criar_estilos()
        self._variantes: dict[tuple, ParagraphStyle] = {}

    # ---- apoio ----

    def _criar_estilos(self) -> dict[str, ParagraphStyle]:
        fontes = self.fontes
        corpo = ParagraphStyle(
            "corpo",
            fontName=fontes.normal,
            fontSize=CORPO[0],
            leading=CORPO[1],
            spaceAfter=7,
            bulletFontName=fontes.normal,
            bulletFontSize=CORPO[0],
            alignment=TA_LEFT,
        )
        estilos = {
            "corpo": corpo,
            "citacao": ParagraphStyle(
                "citacao",
                parent=corpo,
                fontSize=CORPO_DA_CITACAO[0],
                leading=CORPO_DA_CITACAO[1],
                bulletFontSize=CORPO_DA_CITACAO[0],
                textColor=COR_DA_CITACAO,
            ),
            "celula": ParagraphStyle(
                "celula",
                parent=corpo,
                fontSize=CORPO_DA_CELULA[0],
                leading=CORPO_DA_CELULA[1],
                spaceAfter=0,
            ),
        }
        for nivel, (tamanho, entrelinha, antes, depois) in TITULOS.items():
            estilos[f"titulo{nivel}"] = ParagraphStyle(
                f"titulo{nivel}",
                parent=corpo,
                fontName=fontes.negrito,
                fontSize=tamanho,
                leading=entrelinha,
                spaceBefore=antes,
                spaceAfter=depois,
                keepWithNext=1,
            )
        return estilos

    def _variante(self, base: ParagraphStyle, **mudancas) -> ParagraphStyle:
        """Estilo `base` com algumas mudanças, criado uma vez só."""
        if not mudancas:
            return base
        chave = (base.name, *sorted(mudancas.items()))
        if chave not in self._variantes:
            nome = f"{base.name}-{len(self._variantes)}"
            self._variantes[chave] = ParagraphStyle(nome, parent=base, **mudancas)
        return self._variantes[chave]

    def _avisar(self, mensagem: str, no=None) -> None:
        linha = no.map[0] + 1 if no is not None and no.map else self._linha_atual
        self.avisos.append(f"linha {linha}: {mensagem}" if linha else mensagem)

    def _usar(self, texto: str, fonte: str) -> None:
        self.usados.setdefault(fonte, set()).update(texto)

    def _recuar(self, elemento: Flowable, contexto: Contexto) -> Flowable:
        return Recuado(elemento, contexto.recuo) if contexto.recuo else elemento

    def _texto_puro(self, no) -> str:
        if no.type in ("text", "code_inline"):
            return no.content
        if no.type in ("softbreak", "hardbreak"):
            return " "
        return "".join(self._texto_puro(filho) for filho in no.children)

    # ---- texto corrido ----

    def _linha(self, no, contexto: Contexto, negrito: bool = False, imagens: bool = True):
        """Converte o conteúdo de um parágrafo em segmentos: marcação ou imagem."""
        marcacao = _Marcacao()
        if no is not None:
            self._percorrer(no, marcacao, contexto, negrito, False, imagens)
        return marcacao.fim()

    def _percorrer(self, no, marcacao, contexto, negrito, italico, imagens) -> None:
        for filho in no.children:
            tipo = filho.type
            if tipo == "text":
                marcacao.texto(filho.content)
                self._usar(filho.content, self.fontes.do_texto(negrito, italico))
                self._avisar_sintaxe_nao_convertida(filho.content)
            elif tipo == "softbreak":
                marcacao.texto(" ")
            elif tipo == "hardbreak":
                marcacao.cru("<br/>")
            elif tipo == "code_inline":
                marcacao.cru(
                    f'<font face="{self.fontes.mono}" backColor="{COR_DO_CODIGO_EM_LINHA}">'
                )
                marcacao.texto(filho.content)
                marcacao.cru("</font>")
                self._usar(filho.content, self.fontes.mono)
            elif tipo == "strong":
                marcacao.abrir("<b>", "</b>")
                self._percorrer(filho, marcacao, contexto, True, italico, imagens)
                marcacao.fechar()
            elif tipo == "em":
                marcacao.abrir("<i>", "</i>")
                self._percorrer(filho, marcacao, contexto, negrito, True, imagens)
                marcacao.fechar()
            elif tipo == "link":
                self._link(filho, marcacao, contexto, negrito, italico, imagens)
            elif tipo == "image":
                self._imagem_no_texto(filho, marcacao, contexto, imagens)
            elif tipo == "html_inline":
                self._html_em_linha(filho, marcacao, negrito, italico)
            else:
                self._avisar(f"marcação '{tipo}' não é convertida: saiu como texto simples")
                texto = self._texto_puro(filho)
                marcacao.texto(texto)
                self._usar(texto, self.fontes.do_texto(negrito, italico))

    def _avisar_sintaxe_nao_convertida(self, texto: str) -> None:
        """Avisa uma vez por documento de cada sintaxe que sai como está escrita."""
        for padrao, nome in SINTAXES_NAO_CONVERTIDAS:
            if nome not in self._sintaxes_avisadas and padrao.search(texto):
                self._sintaxes_avisadas.add(nome)
                self._avisar(
                    f"{nome} não faz parte do Markdown que o conversor lê: saiu como está "
                    "escrito, aqui e nas outras ocorrências"
                )

    def _link(self, no, marcacao, contexto, negrito, italico, imagens) -> None:
        destino = str(no.attrs.get("href", ""))
        esquema = _RE_ESQUEMA.match(destino)
        if esquema and esquema.group(1).lower() in ESQUEMAS_DE_LINK:
            marcacao.abrir(f'<a href={quoteattr(destino)} color="{COR_DO_LINK}">', "</a>")
            self._percorrer(no, marcacao, contexto, negrito, italico, imagens)
            marcacao.fechar()
            return
        self._avisar(
            f"o link para {destino!r} só funciona dentro do repositório: no PDF saiu o texto, "
            "sem o endereço"
        )
        self._percorrer(no, marcacao, contexto, negrito, italico, imagens)

    def _html_em_linha(self, no, marcacao, negrito, italico) -> None:
        bruto = no.content
        if _RE_QUEBRA_HTML.match(bruto.strip()):
            marcacao.cru("<br/>")
        elif not _RE_COMENTARIOS.match(bruto):
            self._avisar(f"HTML em linha não é convertido: {bruto!r} saiu como texto")
            marcacao.texto(bruto)
            self._usar(bruto, self.fontes.do_texto(negrito, italico))

    def _imagem_no_texto(self, no, marcacao, contexto, imagens) -> None:
        descricao = " ".join(self._texto_puro(no).split()) or "sem descrição"
        elemento = self._imagem(no, contexto) if imagens else None
        if not imagens:
            self._avisar(
                f"imagem em título ou em célula de tabela não é incluída ({descricao!r}): "
                "ponha a imagem num parágrafo próprio"
            )
        if elemento is not None:
            marcacao.bloco(elemento)
            return
        substituto = f"[imagem não incluída: {descricao}]"
        marcacao.texto(substituto)
        self._usar(substituto, self.fontes.normal)

    def _imagem(self, no, contexto: Contexto) -> Flowable | None:
        """A imagem local, reduzida para caber na página. None, com aviso, se não der."""
        destino = unquote(str(no.attrs.get("src", "")))
        if _RE_ESQUEMA.match(destino):
            self._avisar(
                f"a imagem {destino!r} não é um arquivo local e não foi incluída: baixe-a e "
                "aponte o arquivo"
            )
            return None
        arquivo = self.pasta / destino
        if not arquivo.is_file():
            self._avisar(
                f"a imagem {destino!r} não foi achada e não foi incluída: o caminho vale a "
                "partir da pasta do Markdown"
            )
            return None
        try:
            largura, altura = ImageReader(str(arquivo)).getSize()
        except Exception:  # o leitor de imagens levanta tipos variados
            self._avisar(
                f"a imagem {destino!r} não foi incluída: o arquivo não é uma imagem que o "
                "conversor leia. Use PNG ou JPEG"
            )
            return None
        largura, altura = largura * PIXEL, altura * PIXEL
        escala = min(1.0, contexto.largura / largura, ALTURA_UTIL * 0.9 / altura)
        imagem = Image(str(arquivo), width=largura * escala, height=altura * escala)
        imagem.hAlign = "CENTER"
        imagem.spaceBefore = 4
        imagem.spaceAfter = 10
        return self._recuar(imagem, contexto)

    def _paragrafo(self, marcacao: str, estilo: ParagraphStyle, marcador: str | None = None):
        try:
            return Paragrafo(marcacao, estilo, bulletText=marcador)
        except ValueError:
            # Rede de proteção: marcação que o reportlab recusa sai como texto simples.
            self._avisar(
                "o reportlab recusou a marcação deste parágrafo: ele saiu sem negrito, "
                "itálico nem links"
            )
            return Paragrafo(_RE_MARCA.sub("", marcacao), estilo, bulletText=marcador)

    def _paragrafos(self, segmentos, estilo, contexto, marcador: str | None = None, calha=0.0):
        """Elementos de um parágrafo. `marcador` é o símbolo ou o número do item de lista."""
        if marcador is not None:
            com_marcador = self._variante(estilo, bulletIndent=-calha)
            self._usar(marcador, estilo.bulletFontName)
        saida = []
        for segmento in segmentos or [None]:
            if isinstance(segmento, str):
                if marcador is not None:
                    paragrafo = self._paragrafo(segmento, com_marcador, marcador)
                    marcador = None
                else:
                    paragrafo = self._paragrafo(segmento, estilo)
                partes = (
                    fatiar(paragrafo, contexto.largura)
                    if len(segmento) > CARACTERES_PARA_FATIAR
                    else [paragrafo]
                )
                saida.extend(self._recuar(parte, contexto) for parte in partes)
                continue
            if marcador is not None:
                # Item que não começa por texto: o marcador vai numa linha só dele.
                sozinho = self._variante(com_marcador, keepWithNext=1)
                vazio = Paragrafo(ESPACO_SEM_QUEBRA, sozinho, bulletText=marcador)
                saida.append(self._recuar(vazio, contexto))
                marcador = None
            if segmento is not None:
                saida.append(segmento)
        return saida

    # ---- blocos ----

    def converter(self, markdown: str) -> list[Flowable]:
        """Converte o texto em Markdown na lista de elementos do PDF."""
        analisador = MarkdownIt("commonmark").enable("table")
        tokens = analisador.parse(markdown)
        # O analisador descarta, sem avisar, o que passa do limite de aninhamento dele
        # (e o resto do documento junto). Aqui isso vira erro, antes de gerar qualquer coisa.
        limite = analisador.options.maxNesting
        fundo = [token for token in tokens if token.nesting == 1 and token.level >= limite - 1]
        if fundo:
            linha = fundo[0].map[0] + 1 if fundo[0].map else 0
            raise ErroDeUso(
                f"o Markdown aninha listas ou citações fundo demais perto da linha {linha}: o "
                "analisador descartaria o que vem depois. Reduza os níveis de aninhamento. "
                "Nada foi gravado."
            )
        elementos = self._blocos(SyntaxTreeNode(tokens).children, Contexto())
        # O título fica com o que vem depois. No último elemento não há o que vem depois, e
        # o reportlab tentaria sem parar juntar com o nada o título maior que a página.
        ultimo = elementos[-1] if elementos else None
        if isinstance(ultimo, Recuado):
            ultimo = ultimo.conteudo
        if isinstance(ultimo, Paragraph) and ultimo.getKeepWithNext():
            # No estilo, e não no elemento: a parte cortada na virada da página nasce dele.
            ultimo.style = self._variante(ultimo.style, keepWithNext=0)
        return elementos

    def _blocos(self, nos, contexto: Contexto) -> list[Flowable]:
        saida = []
        for no in nos:
            if no.map:
                self._linha_atual = no.map[0] + 1
            tratar = getattr(self, f"_bloco_{no.type}", None)
            if tratar is None:
                saida.extend(self._bloco_desconhecido(no, contexto))
            else:
                saida.extend(tratar(no, contexto))
        return saida

    def _estilo_do_texto(self, contexto: Contexto, apertado: bool = False) -> ParagraphStyle:
        base = self._estilos["citacao" if contexto.citacao else "corpo"]
        return self._variante(base, spaceAfter=3) if apertado else base

    def _bloco_desconhecido(self, no, contexto: Contexto):
        self._avisar(f"o elemento '{no.type}' não é convertido: saiu como texto simples", no)
        texto = " ".join(self._texto_puro(no).split())
        if not texto:
            return []
        self._usar(texto, self.fontes.normal)
        estilo = self._estilo_do_texto(contexto)
        return [self._recuar(self._paragrafo(escape(texto), estilo), contexto)]

    def _bloco_heading(self, no, contexto: Contexto):
        conteudo = no.children[0] if no.children else None
        texto = " ".join(self._texto_puro(conteudo).split()) if conteudo is not None else ""
        if not texto:
            return []
        self.titulos.append(texto)
        if no.tag == "h1" and not self.titulo_principal:
            self.titulo_principal = texto
        estilo = self._estilos[f"titulo{min(int(no.tag[1]), max(TITULOS))}"]
        segmentos = self._linha(conteudo, contexto, negrito=True, imagens=False)
        return self._paragrafos(segmentos, estilo, contexto)

    def _bloco_paragraph(self, no, contexto: Contexto, marcador=None, calha=0.0, apertado=False):
        conteudo = no.children[0] if no.children else None
        segmentos = self._linha(conteudo, contexto)
        estilo = self._estilo_do_texto(contexto, apertado)
        return self._paragrafos(segmentos, estilo, contexto, marcador, calha)

    def _bloco_bullet_list(self, no, contexto: Contexto):
        marcador = MARCADORES[contexto.nivel_de_lista % len(MARCADORES)]
        itens = [filho for filho in no.children if filho.type == "list_item"]
        return self._lista(itens, [marcador] * len(itens), contexto)

    def _bloco_ordered_list(self, no, contexto: Contexto):
        itens = [filho for filho in no.children if filho.type == "list_item"]
        try:
            primeiro = int(no.attrs.get("start", 1))
        except (TypeError, ValueError):
            primeiro = 1
        marcadores = [f"{primeiro + indice}." for indice in range(len(itens))]
        return self._lista(itens, marcadores, contexto)

    def _lista(self, itens, marcadores: list[str], contexto: Contexto):
        estilo = self._estilo_do_texto(contexto)
        mais_largo = max(
            (
                pdfmetrics.stringWidth(m, estilo.bulletFontName, estilo.bulletFontSize)
                for m in marcadores
            ),
            default=0,
        )
        calha = max(CALHA_DA_LISTA, mais_largo + 6)
        do_item = contexto.mais_recuado(calha, nivel_de_lista=contexto.nivel_de_lista + 1)
        calha = do_item.recuo - contexto.recuo  # menor que o pedido se o recuo chegou ao teto
        saida = []
        for marcador, item in zip(marcadores, itens, strict=True):
            filhos = list(item.children)
            if filhos and filhos[0].type == "paragraph":
                primeiro, filhos = filhos[0], filhos[1:]
                if primeiro.map:
                    self._linha_atual = primeiro.map[0] + 1
                saida.extend(
                    self._bloco_paragraph(primeiro, do_item, marcador, calha, primeiro.hidden)
                )
            else:
                saida.extend(self._paragrafos([], estilo, do_item, marcador, calha))
            saida.extend(self._blocos(filhos, do_item))
        if contexto.nivel_de_lista == 0:
            saida.append(Spacer(1, 4))
        return saida

    def _bloco_list_item(self, no, contexto: Contexto):
        return self._blocos(no.children, contexto)  # item fora de lista: só o conteúdo

    def _bloco_blockquote(self, no, contexto: Contexto):
        return self._blocos(no.children, contexto.mais_recuado(RECUO_DA_CITACAO, citacao=True))

    def _bloco_fence(self, no, contexto: Contexto):
        return [self._codigo(no.content, contexto)]

    _bloco_code_block = _bloco_fence

    def _codigo(self, texto: str, contexto: Contexto) -> Flowable:
        fonte = self.fontes.mono
        largura = contexto.largura - 2 * MARGEM_DO_CODIGO
        linhas = []
        for linha in texto.rstrip("\n").split("\n"):
            linha = linha.rstrip("\r").expandtabs(TABULACAO)
            pedacos = quebrar_linha_de_codigo(linha, fonte, CORPO_DO_CODIGO[0], largura)
            linhas.extend((pedaco, indice > 0) for indice, pedaco in enumerate(pedacos))
        self._usar(texto, fonte)
        return self._recuar(BlocoDeCodigo(linhas, fonte, contexto.largura), contexto)

    def _bloco_hr(self, no, contexto: Contexto):
        fio = HRFlowable(
            width="100%", thickness=0.6, color=COR_DO_FIO, spaceBefore=8, spaceAfter=10
        )
        return [self._recuar(fio, contexto)]

    def _bloco_html_block(self, no, contexto: Contexto):
        if _RE_COMENTARIOS.match(no.content):
            return []  # comentário não aparece em nenhum leitor de Markdown
        self._avisar("bloco de HTML não é convertido: saiu como texto literal", no)
        return [self._codigo(no.content, contexto)]

    def _bloco_table(self, no, contexto: Contexto):
        linhas_de_nos = [
            linha
            for secao in no.children
            for linha in secao.children
            if linha.type == "tr" and linha.children
        ]
        if not linhas_de_nos:
            return []
        colunas = max(len(linha.children) for linha in linhas_de_nos)
        naturais = [0.0] * colunas  # largura do texto numa linha só
        minimas = [0.0] * colunas  # largura da palavra mais longa
        dados = []
        for linha in linhas_de_nos:
            celulas = []
            for coluna, celula in enumerate(linha.children):
                paragrafos, texto, fontes = self._celula(celula, contexto)

                def medir(trecho: str, fontes=fontes) -> float:
                    return max(
                        pdfmetrics.stringWidth(trecho, fonte, CORPO_DA_CELULA[0])
                        for fonte in fontes
                    )

                naturais[coluna] = max(naturais[coluna], medir(texto))
                minimas[coluna] = max([minimas[coluna], *map(medir, texto.split())])
                celulas.append(paragrafos or "")
            celulas += [""] * (colunas - len(celulas))
            dados.append(celulas)
        larguras = self._larguras_das_colunas(naturais, minimas, contexto.largura, no)
        tabela = Table(
            dados,
            colWidths=larguras,
            repeatRows=1 if len(dados) > 1 else 0,
            splitInRow=1,
            hAlign="LEFT",
            spaceBefore=3,
            spaceAfter=10,
        )
        tabela.setStyle(
            TableStyle(
                [
                    # Sem isto, a tabela cita a fonte padrão do reportlab, que não é embutida.
                    ("FONTNAME", (0, 0), (-1, -1), self.fontes.normal),
                    ("GRID", (0, 0), (-1, -1), 0.5, COR_DO_FIO),
                    ("BACKGROUND", (0, 0), (-1, 0), COR_DO_CABECALHO),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), MARGEM_DA_CELULA),
                    ("RIGHTPADDING", (0, 0), (-1, -1), MARGEM_DA_CELULA),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        return [self._recuar(tabela, contexto)]

    def _celula(self, no, contexto: Contexto) -> tuple[list[Flowable], str, list[str]]:
        """Parágrafos de uma célula, o texto dela sem marcas e as fontes que ela usa."""
        cabecalho = no.type == "th"
        estilo_css = str(no.attrs.get("style", ""))
        mudancas = {}
        if "right" in estilo_css:
            mudancas["alignment"] = TA_RIGHT
        elif "center" in estilo_css:
            mudancas["alignment"] = TA_CENTER
        if cabecalho:
            mudancas["fontName"] = self.fontes.negrito
        estilo = self._variante(self._estilos["celula"], **mudancas)
        conteudo = no.children[0] if no.children else None
        segmentos = self._linha(conteudo, contexto, negrito=cabecalho, imagens=False)
        marcacao = " ".join(segmentos)
        fontes = [self.fontes.negrito if cabecalho else self.fontes.normal]
        if "<font " in marcacao:  # o código em linha é mais largo que o texto
            fontes.append(self.fontes.mono)
        texto = " ".join(unescape(_RE_MARCA.sub(" ", marcacao)).split())
        return [self._paragrafo(segmento, estilo) for segmento in segmentos], texto, fontes

    def _larguras_das_colunas(self, naturais, minimas, disponivel: float, no) -> list[float]:
        """Reparte a largura: a coluna de texto curto fica justa, e a de texto longo quebra."""
        folga = 2 * MARGEM_DA_CELULA + 1
        naturais = [largura + folga for largura in naturais]
        if sum(naturais) <= disponivel:
            return naturais
        teto = disponivel / len(naturais)  # palavra maior que isto será partida
        if teto <= folga:  # a coluna não teria largura nem para uma letra
            linha = no.map[0] + 1 if no.map else self._linha_atual
            raise ErroDeUso(
                f"a tabela da linha {linha} tem {len(naturais)} colunas e não cabe na largura "
                f"da página: divida a tabela em tabelas de até {math.ceil(disponivel / folga) - 1} "
                "colunas. Nada foi gravado."
            )
        minimas = [min(largura + folga, teto) for largura in minimas]
        if any(largura >= teto for largura in minimas):
            self._avisar(
                f"a tabela tem {len(naturais)} colunas e não cabe folgada na página: há "
                "palavras partidas entre linhas. Confira o resultado ou divida a tabela",
                no,
            )
        sobra = disponivel - sum(minimas)
        desejo = [natural - minima for natural, minima in zip(naturais, minimas, strict=True)]
        total = sum(desejo) or 1.0
        return [minima + sobra * quer / total for minima, quer in zip(minimas, desejo, strict=True)]


# --------------------------------------------------------------------------
# Geração
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Resultado:
    """O que `gerar` devolve."""

    saida: Path
    paginas: int
    titulo: str
    titulos: tuple[str, ...]
    avisos: tuple[str, ...]
    fontes: str


def sem_cabecalho_yaml(texto: str) -> tuple[str, int]:
    """Troca o cabeçalho YAML do começo por linhas vazias. Devolve (texto, linhas trocadas).

    As linhas vazias mantêm a numeração, para os avisos apontarem a linha certa.
    """
    linhas = texto.split("\n")
    if len(linhas) < 3 or linhas[0].strip() != "---" or not _RE_CHAVE_YAML.match(linhas[1]):
        return texto, 0
    for indice in range(2, len(linhas)):
        if linhas[indice].strip() in ("---", "..."):
            return "\n".join([""] * (indice + 1) + linhas[indice + 1 :]), indice + 1
    return texto, 0


def avisos_de_cobertura(fontes: Fontes, usados: dict[str, set[str]]) -> list[str]:
    """Um aviso para o texto e outro para o código, com os caracteres que a fonte não cobre."""
    do_texto: set[str] = set()
    do_codigo: set[str] = set()
    for nome, caracteres in caracteres_sem_cobertura(usados).items():
        (do_codigo if nome == fontes.mono else do_texto).update(caracteres)
    avisos = []
    for onde, caracteres in (("do texto", sorted(do_texto)), ("do código", sorted(do_codigo))):
        if not caracteres:
            continue
        mostrados = ", ".join(_nomear(c) for c in caracteres[:MAXIMO_DE_CARACTERES_NO_AVISO])
        if len(caracteres) > MAXIMO_DE_CARACTERES_NO_AVISO:
            mostrados += f" e mais {len(caracteres) - MAXIMO_DE_CARACTERES_NO_AVISO}"
        avisos.append(
            f"a fonte {onde} não cobre {len(caracteres)} caractere(s), que sai(em) como um "
            f"quadrado: {mostrados}. Troque-os no Markdown ou use --fonte com uma fonte que "
            "os cubra"
        )
    return avisos


def _conferir_caminhos(entrada: Path, saida: Path) -> None:
    nome = saida.as_posix()  # nas mensagens, o caminho vai com barra normal em todo sistema
    if not entrada.exists():
        raise ErroDeUso(f"o arquivo de entrada {entrada.as_posix()} não existe. Confira o caminho.")
    if entrada.is_dir():
        raise ErroDeUso(f"a entrada {entrada.as_posix()} é uma pasta. Indique o arquivo Markdown.")
    if not entrada.is_file():
        raise ErroDeUso(
            f"a entrada {entrada.as_posix()} não é um arquivo comum (é um dispositivo, um cano "
            "ou um soquete). Indique o arquivo Markdown."
        )
    if saida.suffix.lower() != ".pdf":
        raise ErroDeUso(f"a saída precisa terminar em .pdf: {nome}")
    if saida.resolve() == entrada.resolve():
        raise ErroDeUso("a saída é o próprio arquivo de entrada: escolha outro nome em --saida.")
    if saida.is_dir():
        raise ErroDeUso(f"--saida aponta uma pasta: {nome}. Indique o nome do arquivo.")
    if saida.is_file():
        with saida.open("rb") as arquivo:
            comeco = arquivo.read(1024)
        if comeco and b"%PDF-" not in comeco:
            raise ErroDeUso(
                f"{nome} já existe e não é um PDF: o script não grava por cima. "
                "Escolha outro nome em --saida."
            )


def gerar(
    entrada: Path,
    saida: Path,
    titulo: str | None = None,
    autor: str | None = None,
    fonte: Path | None = None,
) -> Resultado:
    """Converte o Markdown de `entrada` no PDF `saida` e devolve o que foi feito."""
    _conferir_caminhos(entrada, saida)
    try:
        markdown = entrada.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as erro:
        raise ErroDeUso(
            f"{entrada.as_posix()} não está em UTF-8 ({erro.reason} no byte {erro.start}). "
            "Grave o arquivo em UTF-8 e tente de novo."
        ) from erro
    markdown, linhas_de_yaml = sem_cabecalho_yaml(markdown.replace("\r\n", "\n"))
    fontes, avisos = preparar_fontes(fonte)
    if linhas_de_yaml:
        avisos.append(
            f"o cabeçalho YAML do começo ({linhas_de_yaml} linhas) não entra no PDF: "
            "use --titulo e --autor para os metadados"
        )
    conversor = Conversor(fontes, entrada.parent)
    elementos = conversor.converter(markdown)
    if not elementos:
        raise ErroDeUso(f"{entrada.as_posix()} não tem conteúdo para converter: nada foi gravado.")
    avisos += conversor.avisos
    usados = dict(conversor.usados)
    usados.setdefault(fontes.normal, set()).update("0123456789")  # o número da página
    avisos += avisos_de_cobertura(fontes, usados)

    titulo_do_documento = titulo or conversor.titulo_principal or entrada.stem
    paginas = 0

    def rodape(tela, documento) -> None:
        nonlocal paginas
        paginas = max(paginas, tela.getPageNumber())
        tela.saveState()
        tela.setFont(fontes.normal, CORPO_DO_RODAPE)
        tela.setFillColor(COR_DO_FIO)
        tela.drawCentredString(LARGURA_DA_PAGINA / 2, MARGEM / 2, str(tela.getPageNumber()))
        tela.restoreState()

    saida.parent.mkdir(parents=True, exist_ok=True)
    documento = BaseDocTemplate(
        str(saida),
        pagesize=A4,
        leftMargin=MARGEM,
        rightMargin=MARGEM,
        topMargin=MARGEM,
        bottomMargin=MARGEM,
        title=titulo_do_documento,
        author=autor or "",
        subject="",
        creator="gerar_pdf.py",
        lang=IDIOMA,
        displayDocTitle=True,
        initialFontName=fontes.normal,
    )
    quadro = Frame(
        MARGEM,
        MARGEM,
        LARGURA_UTIL,
        ALTURA_UTIL,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
        id="texto",
    )
    # O rodapé entra no fim da página, para o número vir depois do texto na leitura do PDF.
    documento.addPageTemplates([PageTemplate(id="pagina", frames=[quadro], onPageEnd=rodape)])
    try:
        documento.build(elementos)
    except LayoutError as erro:
        raise ErroDeUso(
            "um elemento não coube na página e o PDF não foi gerado: "
            f"{str(erro).splitlines()[0][:200]}. Divida a tabela, a imagem ou o bloco indicado."
        ) from erro
    return Resultado(
        saida=saida,
        paginas=paginas,
        titulo=titulo_do_documento,
        titulos=tuple(conversor.titulos),
        avisos=tuple(avisos),
        fontes=fontes.descricao,
    )


# --------------------------------------------------------------------------
# Conferência
# --------------------------------------------------------------------------


def _carregar_ler_pdf():
    """Importa o script da skill ler-pdf pelo caminho, sem depender de pacote instalado."""
    caminho = Path(__file__).resolve().parents[2] / "ler-pdf" / "scripts" / "ler_pdf.py"
    if not caminho.is_file():
        raise ErroDeUso(
            f"--conferir usa o script da skill ler-pdf, que não está em {caminho.as_posix()}. "
            "Mantenha as duas skills lado a lado ou gere sem --conferir e leia o PDF à parte."
        )
    nome = "_skill_ler_pdf"
    if nome in sys.modules:
        return sys.modules[nome]
    especificacao = importlib.util.spec_from_file_location(nome, caminho)
    modulo = importlib.util.module_from_spec(especificacao)
    sys.modules[nome] = modulo
    try:
        especificacao.loader.exec_module(modulo)
    except BaseException:
        del sys.modules[nome]
        raise
    return modulo


def _sem_espacos(texto: str) -> str:
    return "".join(unicodedata.normalize("NFC", texto).split())


def conferir(resultado: Resultado) -> list[str]:
    """Lê o PDF de volta e devolve os problemas encontrados (lista vazia = conferido)."""
    ler_pdf = _carregar_ler_pdf()
    try:
        lido = ler_pdf.extrair(resultado.saida)
    except ler_pdf.ErroDeUso as erro:
        return [f"o PDF gerado não pôde ser lido de volta: {erro}"]
    problemas = []
    if lido.total_de_paginas < 1:
        problemas.append("o PDF gerado não tem nenhuma página")
    elif lido.total_de_paginas != resultado.paginas:
        problemas.append(
            f"o gerador contou {resultado.paginas} página(s), e a leitura achou "
            f"{lido.total_de_paginas}"
        )
    texto = _sem_espacos(lido.texto)
    for titulo in resultado.titulos:
        if _sem_espacos(titulo) not in texto:
            problemas.append(
                f"o título {titulo!r} não está no texto lido de volta: veja se ele tem "
                "caractere que a fonte não cobre"
            )
    return problemas


# --------------------------------------------------------------------------
# Linha de comando
# --------------------------------------------------------------------------


def saida_segura() -> None:
    """Ajusta a saída para os acentos não saírem trocados nem derrubarem o script.

    Fora do terminal (num cano, num arquivo, na integração contínua), a saída e
    os erros vão em UTF-8 e com fim de linha LF: em alguns sistemas o padrão
    seria a página de código antiga e o fim de linha CRLF. No terminal fica a
    codificação dele, e o caractere que ele não sabe mostrar vira "?".
    """
    for fluxo in (sys.stdout, sys.stderr):
        if not hasattr(fluxo, "reconfigure"):
            continue
        with contextlib.suppress(OSError, ValueError):
            if fluxo.isatty():
                fluxo.reconfigure(errors="replace")
            else:
                fluxo.reconfigure(encoding="utf-8", errors="replace", newline="\n")


def _mostrar(caminho: Path, raiz: Path) -> str:
    """O caminho relativo à raiz, quando está dentro dela, sempre com barra normal."""
    try:
        return caminho.resolve().relative_to(raiz.resolve()).as_posix()
    except ValueError:
        return caminho.as_posix()


def main(argv: list[str] | None = None, raiz: Path | None = None) -> int:
    """`raiz` é a pasta contra a qual os caminhos relativos valem (padrão: a pasta atual)."""
    saida_segura()
    analisador = argparse.ArgumentParser(
        prog="gerar_pdf.py",
        description="Gera um PDF A4 a partir de um arquivo Markdown.",
        epilog="Códigos de saída: 0 gerou; 1 a conferência falhou; 2 erro de uso.",
    )
    analisador.add_argument("entrada", type=Path, metavar="ENTRADA.md")
    analisador.add_argument(
        "--saida", type=Path, metavar="ARQ.pdf", help=f"padrão: {PASTA_DE_SAIDA}/<nome>.pdf"
    )
    analisador.add_argument(
        "--titulo", help="título dos metadados (padrão: o primeiro título de nível 1)"
    )
    analisador.add_argument("--autor", help="autor dos metadados (padrão: vazio)")
    analisador.add_argument(
        "--fonte", type=Path, metavar="ARQ.ttf", help="fonte TrueType a embutir no texto"
    )
    analisador.add_argument(
        "--conferir", action="store_true", help="lê o PDF de volta e confere páginas e títulos"
    )
    opcoes = analisador.parse_args(argv)
    raiz = Path.cwd() if raiz is None else Path(raiz)
    entrada = raiz / opcoes.entrada
    saida = raiz / (opcoes.saida or Path(PASTA_DE_SAIDA) / f"{entrada.stem}.pdf")
    fonte = raiz / opcoes.fonte if opcoes.fonte else None

    try:
        resultado = gerar(entrada, saida, titulo=opcoes.titulo, autor=opcoes.autor, fonte=fonte)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    for aviso in resultado.avisos:
        print(f"aviso: {aviso}", file=sys.stderr)
    tamanho = saida.stat().st_size
    print(f"gerado: {_mostrar(saida, raiz)} ({resultado.paginas} página(s), {tamanho} bytes)")
    print(f"título: {resultado.titulo}")
    print(f"fontes: {resultado.fontes}")
    if resultado.avisos:
        print(f"avisos: {len(resultado.avisos)} (na saída de erros)")
    if not opcoes.conferir:
        return 0

    try:
        problemas = conferir(resultado)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    for problema in problemas:
        print(f"erro: conferência: {problema}", file=sys.stderr)
    if problemas:
        return 1
    print(
        f"conferido: {resultado.paginas} página(s) e {len(resultado.titulos)} título(s) "
        "no texto lido de volta"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
