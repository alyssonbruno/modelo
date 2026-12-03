"""Lê um PDF e devolve o texto em Markdown, com uma seção por página.

Uso:
    uv run python .agents/skills/ler-pdf/scripts/ler_pdf.py ARQUIVO.pdf
    uv run python .agents/skills/ler-pdf/scripts/ler_pdf.py ARQUIVO.pdf --info
    uv run python .agents/skills/ler-pdf/scripts/ler_pdf.py ARQUIVO.pdf --paginas 3-7
    uv run python .agents/skills/ler-pdf/scripts/ler_pdf.py ARQUIVO.pdf --saida tmp/ARQUIVO.md
    uv run python .agents/skills/ler-pdf/scripts/ler_pdf.py ARQUIVO.pdf --tabelas

O que faz: confere que o arquivo é mesmo um PDF, calcula o tamanho e o SHA-256,
lê os metadados e extrai o texto com o pypdf. A saída é Markdown: um cabeçalho
que identifica o arquivo e uma seção "## Página N" por página. N é a página do
arquivo (a que o leitor de PDF mostra), e não o número impresso na folha. O
texto sai normalizado em NFC, as ligaduras tipográficas viram as letras que
representam e o que não é caractere válido vira U+FFFD. Com --tabelas, o
pdfplumber (opcional) acrescenta as tabelas que encontrar em cada página.

O PDF nunca é alterado. O script só grava alguma coisa com --saida.

Como desfazer: apague o arquivo indicado em --saida.

Códigos de saída: 0 = leu; 2 = erro de uso (arquivo ausente, arquivo que não é
PDF, faixa de páginas inválida, PDF com senha); 3 = nenhuma das páginas lidas
tem camada de texto.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import re
import sys
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

SEM_TEXTO = 3  # código de saída: nenhuma das páginas lidas tem camada de texto

INSTALAR = "rode `uv sync` ou, sem o uv, `python -m pip install -r requirements.txt`"
INSTALAR_TABELAS = "rode `uv sync --group tabelas` ou, sem o uv, `python -m pip install pdfplumber`"

SUBSTITUTO = "\ufffd"  # o caractere de substituição do Unicode
# Começo do arquivo que o git guarda no lugar de um arquivo grande que ele não baixou.
MARCA_DE_PONTEIRO = b"version https://git-lfs"
# Leitores de PDF aceitam a marca "%PDF-" em qualquer ponto deste começo do arquivo.
JANELA_DA_MARCA = 1024
# Linha que este script grava no cabeçalho: serve para reconhecer uma saída anterior.
CAMPO_DO_SHA = "- **SHA-256:** `"

AVISO_SEM_TEXTO = "> Página sem camada de texto (digitalizada?)."

# Ligaduras tipográficas (U+FB00 a U+FB06) e as letras que cada uma representa.
LIGADURAS = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}

# Rótulo do cabeçalho e chave do dicionário de informações do PDF, na ordem de exibição.
CAMPOS_DOS_METADADOS = (
    ("Título", "/Title"),
    ("Autor", "/Author"),
    ("Assunto", "/Subject"),
    ("Palavras-chave", "/Keywords"),
    ("Criado com", "/Creator"),
    ("Produzido com", "/Producer"),
    ("Criado em", "/CreationDate"),
    ("Modificado em", "/ModDate"),
)

_RE_FAIXA = re.compile(r"^\s*(\d+)\s*(?:-\s*(\d+)\s*)?$")
_RE_DATA = re.compile(r"^D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?(.*)$")


class ErroDeUso(Exception):
    """Erro que o script mostra à pessoa e encerra com código 2."""


@dataclass(frozen=True)
class Pagina:
    """Uma página lida. `numero` é a página do arquivo, a partir de 1."""

    numero: int
    texto: str
    tabelas: tuple[tuple[tuple[str, ...], ...], ...] = ()
    ilegiveis: int = 0  # quantos U+FFFD o texto tem
    erro: str = ""  # por que a página não foi lida, se não foi

    @property
    def tem_texto(self) -> bool:
        return bool(self.texto.strip())


@dataclass(frozen=True)
class Documento:
    """O que `extrair` devolve: a identificação do arquivo e as páginas pedidas."""

    caminho: Path
    tamanho: int  # em bytes
    sha256: str
    total_de_paginas: int
    metadados: dict[str, str]
    paginas: tuple[Pagina, ...]

    @property
    def texto(self) -> str:
        """O texto das páginas lidas, uma depois da outra."""
        return "\n\n".join(pagina.texto for pagina in self.paginas if pagina.tem_texto)

    @property
    def paginas_sem_texto(self) -> list[int]:
        return [pagina.numero for pagina in self.paginas if not pagina.tem_texto]

    @property
    def sem_camada_de_texto(self) -> bool:
        """True se alguma página foi lida e nenhuma delas tem texto."""
        return bool(self.paginas) and not any(pagina.tem_texto for pagina in self.paginas)


# --------------------------------------------------------------------------
# Texto
# --------------------------------------------------------------------------


def limpar_texto(bruto: str) -> tuple[str, int]:
    """Normaliza o texto extraído. Devolve (texto, quantos U+FFFD ele tem).

    O texto de um PDF pode trazer metades soltas de par substituto e caracteres
    de controle, que quebram a gravação em UTF-8 ou somem na tela. Aqui eles
    viram U+FFFD, para o problema ficar à vista.
    """
    # Par substituto válido vira o caractere que representa; metade solta vira U+FFFD.
    texto = bruto.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    texto = texto.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n")
    texto = "".join(
        SUBSTITUTO if unicodedata.category(c) == "Cc" and c not in "\n\t" else c for c in texto
    )
    for ligadura, letras in LIGADURAS.items():
        texto = texto.replace(ligadura, letras)
    texto = unicodedata.normalize("NFC", texto)
    texto = "\n".join(linha.rstrip() for linha in texto.split("\n")).strip("\n")
    return texto, texto.count(SUBSTITUTO)


def _uma_linha(valor: object) -> str:
    """Valor de metadado como texto limpo, numa linha só."""
    texto, _ = limpar_texto(str(valor))
    return " ".join(texto.split())


def _data_legivel(valor: str) -> str:
    """Data do PDF (D:AAAAMMDDHHmmSS+HH'mm') como AAAA-MM-DD HH:MM:SS e o fuso.

    Só entra o que o arquivo traz: uma data sem dia nem hora sai sem dia nem hora.
    """
    achou = _RE_DATA.match(valor)
    if not achou:
        return valor
    ano, mes, dia, hora, minuto, segundo, fuso = achou.groups()
    data = "-".join(parte for parte in (ano, mes, dia) if parte)
    if hora:
        data += " " + ":".join(parte for parte in (hora, minuto, segundo) if parte)
    fuso = fuso.replace("'", ":").strip(": ")
    if fuso.startswith("Z") or fuso in ("+00:00", "-00:00", "+00"):
        fuso = "UTC"
    return f"{data} {fuso}".strip()


# --------------------------------------------------------------------------
# Arquivo
# --------------------------------------------------------------------------


def _no_repositorio(caminho: Path) -> str:
    """O filtro do `git lfs pull --include` que acha o arquivo, entre aspas duplas no shell.

    O git lfs compara o filtro com o caminho a partir da raiz do repositório git. Fora de
    um repositório, vai só o nome do arquivo. O git lfs lê colchetes, chaves, vírgula e
    barra invertida como padrão, e o shell expande "$" e corta nas aspas. Por isso, o
    caractere ASCII que não é letra, algarismo, espaço, ponto, hífen, sublinhado ou barra
    vai como "?", que casa com um caractere qualquer. Fora do ASCII nada muda: o "?" do
    git lfs casa com um byte só, e não com o travessão ou o "ç", que têm mais de um.
    """
    absoluto = caminho.resolve()
    filtro = absoluto.name
    for pasta in absoluto.parents:
        if (pasta / ".git").exists():
            filtro = absoluto.relative_to(pasta).as_posix()
            break
    return "".join(c if not c.isascii() or c.isalnum() or c in " ._-/" else "?" for c in filtro)


def conferir_arquivo(caminho: Path) -> None:
    """Levanta ErroDeUso, com o que fazer, se o arquivo não for um PDF de verdade."""
    nome = caminho.as_posix()  # nas mensagens, o caminho vai com barra normal em todo sistema
    if not caminho.exists():
        raise ErroDeUso(f"o arquivo {nome} não existe. Confira o caminho e o nome.")
    if caminho.is_dir():
        raise ErroDeUso(f"{nome} é uma pasta. Indique o arquivo PDF.")
    if not caminho.is_file():
        raise ErroDeUso(
            f"{nome} não é um arquivo comum (é um dispositivo, um cano ou um soquete). "
            "Indique o arquivo PDF."
        )
    with caminho.open("rb") as arquivo:
        inicio = arquivo.read(JANELA_DA_MARCA)
    if not inicio:
        raise ErroDeUso(f"o arquivo {nome} está vazio. Baixe ou copie o PDF de novo.")
    if inicio.startswith(MARCA_DE_PONTEIRO):
        raise ErroDeUso(
            f"{nome} é só o ponteiro do armazenamento de arquivos grandes do git: o PDF "
            f'não foi baixado. Rode `git lfs pull --include "{_no_repositorio(caminho)}"` '
            "dentro do repositório e tente de novo."
        )
    if b"%PDF-" in inicio:
        return
    comeco = inicio.lstrip().lower()
    if comeco.startswith((b"<!doctype", b"<html", b"<head", b"<?xml")):
        raise ErroDeUso(
            f"{nome} não é um PDF: é uma página da web gravada com esse nome. É comum o "
            "sítio entregar uma página de erro ou de entrada no lugar do arquivo. Baixe o PDF "
            "de novo e confira o que veio."
        )
    raise ErroDeUso(
        f"{nome} não é um PDF: não começa por %PDF- (começa por {inicio[:16]!r}). "
        "Confira se é o arquivo certo. Documento de outro formato se exporta para PDF no "
        "programa que o criou."
    )


def _sha256(caminho: Path) -> str:
    resumo = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for pedaco in iter(lambda: arquivo.read(1 << 20), b""):
            resumo.update(pedaco)
    return resumo.hexdigest()


def faixa_de_paginas(texto: str, total: int) -> list[int]:
    """Páginas de "N" ou "N-M", conferidas contra o total do arquivo."""
    achou = _RE_FAIXA.match(texto)
    if not achou:
        raise ErroDeUso(
            f"faixa de páginas inválida: {texto!r}. Use um número (5) ou um intervalo (3-7)."
        )
    inicio = int(achou.group(1))
    fim = int(achou.group(2) or inicio)
    if inicio < 1 or fim < inicio:
        raise ErroDeUso(
            f"faixa de páginas inválida: {texto!r}. As páginas começam em 1, e o intervalo "
            "vai da menor para a maior (3-7)."
        )
    if fim > total:
        raise ErroDeUso(f"a faixa {texto.strip()} passa do fim: o arquivo tem {total} página(s).")
    return list(range(inicio, fim + 1))


def _numeros_pedidos(paginas: str | Iterable[int] | None, total: int) -> list[int]:
    if paginas is None:
        return list(range(1, total + 1))
    if isinstance(paginas, str):
        return faixa_de_paginas(paginas, total)
    numeros = sorted(set(paginas))
    fora = [numero for numero in numeros if not 1 <= numero <= total]
    if fora:
        raise ErroDeUso(
            f"página(s) fora do arquivo: {', '.join(map(str, fora))}. Ele tem {total} página(s)."
        )
    return numeros


def _abrir(caminho: Path):
    """Abre o PDF com o pypdf e devolve o leitor, já sem a proteção de senha vazia."""
    try:
        from pypdf import PdfReader
        from pypdf.errors import DependencyError
    except ImportError as erro:
        raise ErroDeUso(f"falta o pacote pypdf: {INSTALAR}") from erro
    nome = caminho.as_posix()
    try:
        leitor = PdfReader(caminho)
        com_senha = leitor.is_encrypted and not leitor.decrypt("")
    except DependencyError as erro:
        raise ErroDeUso(
            f"{nome} é cifrado, e o pypdf pede outro pacote para abri-lo ({erro}). "
            "Peça à pessoa responsável a versão sem proteção."
        ) from erro
    except Exception as erro:  # arquivo corrompido faz o pypdf levantar tipos variados
        raise ErroDeUso(
            f"o pypdf não conseguiu abrir {nome}: {erro}. O arquivo pode estar corrompido "
            "ou incompleto: baixe-o de novo."
        ) from erro
    if com_senha:
        raise ErroDeUso(
            f"{nome} é protegido por senha. Peça à pessoa responsável a versão sem senha: "
            "o script não tenta descobrir senhas."
        )
    return leitor


def _metadados(leitor) -> dict[str, str]:
    try:
        informacoes = leitor.metadata
    except Exception:  # dicionário de informações malformado: segue sem os metadados
        informacoes = None
    if not informacoes:
        return {}
    dados = {}
    for rotulo, chave in CAMPOS_DOS_METADADOS:
        try:
            valor = informacoes.get(chave)
        except Exception:  # um campo ilegível não impede a leitura dos outros
            continue
        texto = _uma_linha(valor) if valor is not None else ""
        if texto:
            dados[rotulo] = _data_legivel(texto) if chave.endswith("Date") else texto
    return dados


def _celula(valor: object) -> str:
    return _uma_linha(valor) if valor is not None else ""


def _tabelas_das_paginas(caminho: Path, numeros: list[int]) -> dict[int, tuple]:
    """Tabelas de cada página, lidas pelo pdfplumber (importado só aqui: é opcional)."""
    try:
        import pdfplumber
    except ImportError as erro:
        raise ErroDeUso(
            f"a opção --tabelas usa o pacote pdfplumber, que é opcional: {INSTALAR_TABELAS}"
        ) from erro
    achadas = {}
    try:
        with pdfplumber.open(caminho) as pdf:
            for numero in numeros:
                brutas = pdf.pages[numero - 1].extract_tables()
                # Uma "tabela" de uma célula só é uma caixa ou um fundo colorido: fica de fora.
                achadas[numero] = tuple(
                    tuple(tuple(_celula(c) for c in linha) for linha in tabela)
                    for tabela in brutas
                    if sum(len(linha) for linha in tabela) > 1
                )
    except Exception as erro:  # o pdfplumber levanta tipos variados diante de PDF incomum
        raise ErroDeUso(
            f"o pdfplumber não conseguiu ler as tabelas de {caminho.as_posix()}: {erro}. "
            "Leia o texto sem --tabelas e confira a tabela na página."
        ) from erro
    return achadas


def extrair(
    caminho: Path | str,
    paginas: str | Iterable[int] | None = None,
    tabelas: bool = False,
) -> Documento:
    """Lê o PDF e devolve a identificação do arquivo e o texto das páginas pedidas.

    `paginas` é None (todas), um texto "N" ou "N-M", ou uma lista de números de
    página do arquivo, a partir de 1. Uma lista vazia lê só a identificação.
    Com `tabelas`, cada página traz também as tabelas que o pdfplumber achou.
    """
    caminho = Path(caminho)
    conferir_arquivo(caminho)
    leitor = _abrir(caminho)
    try:
        total = len(leitor.pages)
    except Exception as erro:  # a árvore de páginas pode estar quebrada
        raise ErroDeUso(
            f"o pypdf não conseguiu contar as páginas de {caminho.as_posix()}: {erro}. "
            "O arquivo pode estar corrompido: baixe-o de novo."
        ) from erro
    numeros = _numeros_pedidos(paginas, total)
    achadas = _tabelas_das_paginas(caminho, numeros) if tabelas and numeros else {}
    lidas = []
    for numero in numeros:
        try:
            bruto = leitor.pages[numero - 1].extract_text() or ""
            erro = ""
        except Exception as falha:  # uma página ilegível não impede a leitura das outras
            bruto, erro = "", f"{type(falha).__name__}: {falha}"
        texto, ilegiveis = limpar_texto(bruto)
        lidas.append(
            Pagina(
                numero=numero,
                texto=texto,
                tabelas=achadas.get(numero, ()),
                ilegiveis=ilegiveis,
                erro=erro,
            )
        )
    return Documento(
        caminho=caminho,
        tamanho=caminho.stat().st_size,
        sha256=_sha256(caminho),
        total_de_paginas=total,
        metadados=_metadados(leitor),
        paginas=tuple(lidas),
    )


# --------------------------------------------------------------------------
# Saída em Markdown
# --------------------------------------------------------------------------


def descrever_paginas(numeros: list[int]) -> str:
    """Lista compacta de páginas: [3, 4, 5, 9] vira "3 a 5, 9"."""
    trechos = []
    inicio = anterior = None
    for numero in [*numeros, None]:
        if inicio is None:
            inicio = anterior = numero
        elif numero is not None and numero == anterior + 1:
            anterior = numero
        else:
            trechos.append(str(inicio) if inicio == anterior else f"{inicio} a {anterior}")
            inicio = anterior = numero
    return ", ".join(trechos)


def cabecalho(documento: Documento) -> str:
    """Identificação do arquivo: nome, tamanho, SHA-256, páginas e metadados."""
    nome = documento.caminho.name
    linhas = [
        f"# {nome}",
        "",
        f"- **Arquivo:** `{nome}`",
        f"- **Tamanho:** {documento.tamanho} bytes",
        f"{CAMPO_DO_SHA}{documento.sha256}`",
        f"- **Páginas:** {documento.total_de_paginas}",
    ]
    lidas = [pagina.numero for pagina in documento.paginas]
    if lidas and len(lidas) != documento.total_de_paginas:
        linhas.append(f"- **Páginas lidas:** {descrever_paginas(lidas)}")
    linhas.extend(f"- **{rotulo}:** {valor}" for rotulo, valor in documento.metadados.items())
    return "\n".join(linhas)


def tabela_em_markdown(tabela: tuple[tuple[str, ...], ...]) -> str:
    """Tabela em Markdown. A primeira linha vira o cabeçalho."""
    colunas = max(len(linha) for linha in tabela)
    linhas = []
    for indice, linha in enumerate(tabela):
        celulas = [celula.replace("|", "\\|") for celula in linha]
        celulas += [""] * (colunas - len(celulas))
        linhas.append("| " + " | ".join(celulas) + " |")
        if indice == 0:
            linhas.append("|" + "---|" * colunas)
    return "\n".join(linhas)


def para_markdown(documento: Documento) -> str:
    """O documento em Markdown: o cabeçalho e uma seção por página lida."""
    partes = [cabecalho(documento)]
    for pagina in documento.paginas:
        partes.append(f"## Página {pagina.numero}")
        if pagina.erro:
            partes.append(f"> Página não lida: {pagina.erro}")
        elif not pagina.tem_texto:
            partes.append(AVISO_SEM_TEXTO)
        else:
            partes.append(pagina.texto)
        for indice, tabela in enumerate(pagina.tabelas, start=1):
            partes.append(f"### Tabela {indice} da página {pagina.numero}")
            partes.append(tabela_em_markdown(tabela))
    return "\n\n".join(partes) + "\n"


def avisos(documento: Documento) -> list[str]:
    """O que a pessoa precisa saber sobre a leitura, além do texto."""
    lista = []
    com_erro = [pagina.numero for pagina in documento.paginas if pagina.erro]
    if com_erro:
        lista.append(f"o pypdf não leu a(s) página(s) {descrever_paginas(com_erro)}")
    sem_texto = [n for n in documento.paginas_sem_texto if n not in com_erro]
    if sem_texto and not documento.sem_camada_de_texto:
        lista.append(
            f"página(s) sem camada de texto (digitalizada?): {descrever_paginas(sem_texto)}"
        )
    ilegiveis = {p.numero: p.ilegiveis for p in documento.paginas if p.ilegiveis}
    if ilegiveis:
        lista.append(
            f"{sum(ilegiveis.values())} caractere(s) ilegível(is), trocado(s) por U+FFFD, "
            f"na(s) página(s) {descrever_paginas(sorted(ilegiveis))}: confira esses trechos "
            "na página, porque a fonte do PDF não informa que letras são"
        )
    return lista


def explicar_sem_texto(documento: Documento) -> str:
    """Mensagem do código de saída 3: o que aconteceu e as saídas possíveis."""
    lidas = len(documento.paginas)
    if lidas == documento.total_de_paginas:
        alcance = "O arquivo parece digitalizado: cada página é uma imagem."
    else:
        alcance = (
            "As páginas lidas parecem digitalizadas: cada uma é uma imagem. O arquivo tem "
            f"{documento.total_de_paginas} páginas: leia sem --paginas para saber se outra "
            "tem texto."
        )
    return (
        f"erro: nenhuma das {lidas} página(s) lida(s) de {documento.caminho.name} tem camada "
        f"de texto.\n{alcance}\nO que fazer:\n"
        "  1. peça ou procure a versão com texto (o arquivo original, e não a digitalização);\n"
        "  2. se só existe a imagem, o reconhecimento de caracteres é um passo à parte, feito\n"
        "     com programa externo que este repositório não traz: quem decide instalar um é a\n"
        "     pessoa responsável;\n"
        "  3. não escreva o conteúdo de cabeça: sem texto lido, não há trecho para citar.\n"
        "Nada foi gravado."
    )


# --------------------------------------------------------------------------
# Linha de comando
# --------------------------------------------------------------------------


def gravar_texto(caminho: Path, texto: str) -> None:
    """Grava em UTF-8 com fim de linha LF, em qualquer sistema."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(texto)


def _conferir_saida(saida: Path, entrada: Path) -> None:
    """Recusa gravar por cima do PDF ou de um arquivo que este script não gerou."""
    nome = saida.as_posix()
    if saida.suffix.lower() == ".pdf" or saida.resolve() == entrada.resolve():
        raise ErroDeUso(
            f"--saida é o arquivo de texto a gravar, e não um PDF: {nome}. "
            "Use um nome terminado em .md, de preferência em tmp/."
        )
    if saida.is_dir():
        raise ErroDeUso(f"--saida aponta uma pasta: {nome}. Indique o nome do arquivo.")
    if saida.is_file():
        with saida.open("rb") as arquivo:
            comeco = arquivo.read(4096)
        if CAMPO_DO_SHA.encode("utf-8") not in comeco:
            raise ErroDeUso(
                f"{nome} já existe e não foi gerado por este script. Escolha outro nome em "
                "--saida ou apague o arquivo, se ele não serve mais."
            )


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


def main(argv: list[str] | None = None, raiz: Path | None = None) -> int:
    """`raiz` é a pasta contra a qual os caminhos relativos valem (padrão: a pasta atual)."""
    saida_segura()
    analisador = argparse.ArgumentParser(
        prog="ler_pdf.py",
        description="Lê um PDF e devolve o texto em Markdown, com uma seção por página.",
        epilog="Códigos de saída: 0 leu; 2 erro de uso; 3 nenhuma página lida tem texto.",
    )
    analisador.add_argument("arquivo", type=Path, metavar="ARQUIVO.pdf")
    analisador.add_argument("--paginas", metavar="N-M", help="uma página (5) ou um intervalo")
    analisador.add_argument("--saida", type=Path, metavar="ARQ.md", help="grava em arquivo")
    analisador.add_argument("--info", action="store_true", help="mostra só o cabeçalho")
    analisador.add_argument(
        "--tabelas", action="store_true", help="acrescenta as tabelas (usa o pdfplumber)"
    )
    opcoes = analisador.parse_args(argv)
    raiz = Path.cwd() if raiz is None else Path(raiz)

    try:
        if opcoes.info and (opcoes.paginas or opcoes.tabelas):
            raise ErroDeUso(
                "--info mostra só a identificação do arquivo: use sem --paginas e sem --tabelas."
            )
        entrada = raiz / opcoes.arquivo
        saida = raiz / opcoes.saida if opcoes.saida else None
        if saida is not None:
            _conferir_saida(saida, entrada)
        documento = extrair(
            entrada,
            paginas=() if opcoes.info else opcoes.paginas,
            tabelas=opcoes.tabelas,
        )
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2

    if documento.sem_camada_de_texto:
        print(explicar_sem_texto(documento), file=sys.stderr)
        return SEM_TEXTO

    for aviso in avisos(documento):
        print(f"aviso: {aviso}", file=sys.stderr)
    texto = cabecalho(documento) + "\n" if opcoes.info else para_markdown(documento)
    if saida is None:
        sys.stdout.write(texto)
    else:
        gravar_texto(saida, texto)
        lidas = len(documento.paginas)
        destino = opcoes.saida.as_posix()
        print(f"gravado: {destino} ({lidas} de {documento.total_de_paginas} página(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
