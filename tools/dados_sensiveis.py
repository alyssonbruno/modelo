"""Varre arquivos e textos atrás de dado pessoal, sensível ou sigiloso, sem mostrar o valor.

Uso:
    uv run python tools/dados_sensiveis.py CAMINHO...     varre arquivos e pastas
    uv run python tools/dados_sensiveis.py --preparados   varre o que está preparado para o commit
    uv run python tools/dados_sensiveis.py --stdin        varre o texto da entrada padrão
    opção --so-achados: os indícios aparecem, mas não mudam o código de saída

O que faz: procura formatos e termos e responde com uma linha por ocorrência,
`arquivo:linha  nível  categoria: tipo`, e com um resumo por categoria. Nenhuma
parte do valor encontrado é impressa, nem mascarada. Para um agente, ler um
arquivo já é enviá-lo ao serviço de IA: por isso o varredor roda antes da
leitura. Não altera nenhum arquivo e não usa a rede.

Níveis: "achado" é o formato que se confere; "indício" é o que pede o
julgamento de uma pessoa. Categorias:

    credencial     achado   chave privada; senha, token ou chave com valor longo; arquivo .env
    identificador  achado   e-mail fora dos domínios de exemplo; CPF; cartão de pagamento
    identificador  indício  telefone celular; data de nascimento e CEP, quando rotulados
    sensivel       indício  termo de tools/termos-sensiveis.txt; código de doença rotulado
    menor          indício  termo que indica criança ou adolescente
    sigilo         indício  marca de sigilo

O termo sensível vira achado quando o mesmo arquivo traz um identificador do
nível achado: é dado sensível vinculado a uma pessoa. "Rotulado" quer dizer que
a linha, ou a primeira linha do texto (o cabeçalho de uma tabela), nomeia o
dado: "CPF", "cartão", "nascimento", "CEP".

Lê texto, documentos de escritório em pacote compactado (.docx, .xlsx, .pptx,
.odt, .ods, .odp) e, com o pypdf instalado, PDF. Em PDF, a página vem no lugar
da linha. Em documento de escritório, vêm a parte interna e a linha do texto
tirado dela. O que o varredor não lê sai como "não lido", com o motivo: imagem
e outro binário, PDF digitalizado, as páginas sem texto de um PDF e as imagens
de dentro de um documento. A imagem posta numa página de PDF que tem texto ele
não percebe.

O varredor ajuda, mas não substitui a leitura da pessoa. Ele não vê nomes
próprios, não entende o contexto e erra para os dois lados: acusa texto que só
fala de um tema e deixa passar o que não tem formato conhecido.

Todo caminho pedido é varrido. Numa pasta, só ficam de fora as pastas do git e
do ambiente (PASTAS_IGNORADAS). Em arquivo do próprio repositório valem as
exceções registradas em tools/excecoes/ para as verificações `privacidade` e
`segredos`, que usam este motor. Sem a lista tools/termos-sensiveis.txt, ou com
ela vazia ou ilegível, o varredor não roda: é erro de uso.

Um programa que chama uma API de IA usa `varrer_texto` antes de montar o pedido.

Códigos de saída: 0 = algo foi lido e nada foi encontrado; 1 = há achado,
indício ou arquivo que não deu para ler, no todo ou em parte, ou nenhum arquivo
foi lido (o que não foi verificado não se envia sem a pessoa conferir); 2 = erro
de uso.
"""

from __future__ import annotations

import argparse
import codecs
import html
import io
import os
import re
import string
import subprocess
import sys
import unicodedata
import zipfile
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from fnmatch import fnmatch
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.comum import (
    PASTA_EXCECOES,
    PASTA_SKILLS,
    RAIZ,
    Contexto,
    ErroDeUso,
    configuracao,
    eh_repositorio_git,
    git,
    ler_excecoes,
)

# --------------------------------------------------------------------------
# Vocabulário da saída
# --------------------------------------------------------------------------

ACHADO = "achado"
INDICIO = "indício"
NAO_LIDO = "não lido"

CREDENCIAL = "credencial"
IDENTIFICADOR = "identificador"
SENSIVEL = "sensivel"
MENOR = "menor"
SIGILO = "sigilo"

TIPO_CHAVE_PRIVADA = "cabeçalho de chave privada"
TIPO_VALOR_LONGO = "senha, token ou chave com valor longo"
TIPO_AUTORIZACAO = "token em cabeçalho de autorização"
TIPO_TOKEN_ASSINADO = "token assinado (JWT)"
# Achado quando a senha tem cara de segredo; indício quando é curta ou só tem letras.
TIPO_ENDERECO_COM_SENHA = "endereço com usuário e senha"
TIPO_ARQUIVO_ENV = "arquivo .env"
TIPO_VALOR_DUVIDOSO = "possível senha, token ou chave"
TIPO_PALAVRA_LONGA = "palavra longa com cara de token"
TIPO_NOME_DE_SEGREDO = "arquivo com nome de segredo"
TIPO_EMAIL = "e-mail"
TIPO_CPF = "CPF"
TIPO_CPF_POSSIVEL = "possível CPF"
TIPO_CARTAO = "cartão de pagamento"
TIPO_CELULAR = "telefone celular"
TIPO_NASCIMENTO = "data de nascimento"
TIPO_CEP = "CEP"
TIPO_CID = "código de doença (CID)"
# Acrescentado ao tipo do termo sensível que está no mesmo arquivo de um identificador.
VINCULADO = ", vinculado a pessoa identificada"

ARQUIVO_DE_TERMOS = "tools/termos-sensiveis.txt"
# Categoria escrita na lista de termos -> (categoria da ocorrência, tipo da ocorrência).
CATEGORIAS_DE_TERMOS = {
    "saude": (SENSIVEL, "termo de saúde"),
    "religiao": (SENSIVEL, "termo de religião"),
    "opiniao-politica": (SENSIVEL, "termo de opinião política"),
    "filiacao-sindical": (SENSIVEL, "termo de filiação sindical"),
    "origem-racial-ou-etnica": (SENSIVEL, "termo de origem racial ou étnica"),
    "vida-sexual": (SENSIVEL, "termo de vida sexual"),
    "genetica-ou-biometria": (SENSIVEL, "termo de dado genético ou biométrico"),
    "menor": (MENOR, "termo de criança ou adolescente"),
    "sigilo": (SIGILO, "marca de sigilo"),
}

# --------------------------------------------------------------------------
# Limites e listas do motor
# --------------------------------------------------------------------------

# Abaixo disto o valor é curto demais para ser chave ou token de serviço.
TAMANHO_MINIMO = 12
# Pedaços que denunciam um valor de exemplo (comparados em minúsculas).
MARCAS_DE_EXEMPLO = (
    "exemplo",
    "example",
    "placeholder",
    "troque",
    "changeme",
    "ficticio",
    "fictício",
    "fake",
    "dummy",
    "test",
    "xxxx",
    "****",
    "....",
    "seu-",
    "sua-",
    "seu_",
    "sua_",
    "your-",
    "your_",
)
# Com menos caracteres diferentes que isto, o valor é enchimento ("000000000000").
VARIEDADE_MINIMA = 4

ARQUIVO_DE_AMBIENTE = ".env"
ARQUIVO_DE_AMBIENTE_DE_EXEMPLO = ".env.example"

# Documentos de escritório que são um pacote compactado de arquivos XML.
DOCUMENTOS_DE_ESCRITORIO = (".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp")
# Acima disto o arquivo não é lido: o varredor carrega o conteúdo inteiro na memória.
TAMANHO_MAXIMO = 50 * 1024 * 1024
# Teto do conteúdo descompactado de um documento de escritório (um pacote pequeno
# pode esconder um conteúdo enorme).
PACOTE_MAXIMO = 100 * 1024 * 1024
# Pastas que a varredura de uma pasta pula: o git e o que se recria.
PASTAS_IGNORADAS = (".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache")
# Quantas linhas a saída mostra de cada tipo em cada arquivo, antes de resumir o resto.
LINHAS_POR_TIPO = 5
# Quantos números de página a mensagem lista antes de cortar.
NUMEROS_NA_MENSAGEM = 20
# Imagens que um documento de escritório pode trazer dentro: o varredor não as lê.
IMAGENS = (
    ".png",
    ".jpg",
    ".jpeg",
    ".jfif",
    ".gif",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
    ".svg",
    ".emf",
    ".wmf",
    ".ico",
    ".heic",
)

# Arquivos que as verificações do repositório não conferem: as exceções (as chaves repetem
# os trechos aceitos), a lista de termos e a skill que fala deles. Pedidos pelo nome na
# linha de comando, eles são varridos como qualquer outro.
FORA_DA_CONFERENCIA = (
    f"{PASTA_EXCECOES}/",
    ARQUIVO_DE_TERMOS,
    f"{PASTA_SKILLS}/proteger-dados/",
)
# Gerados a partir das dependências: trazem só nomes de pacotes, e nenhum identificador.
ARQUIVOS_GERADOS = ("uv.lock", "requirements*.txt")

FORMATO_NAO_LIDO = "formato que o varredor não lê"

# --------------------------------------------------------------------------
# Expressões dos formatos
# --------------------------------------------------------------------------

_RE_CHAVE_PRIVADA = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")

# nome = "valor", nome: "valor", "nome": "valor", ["nome"] = "valor" e nome: tipo = "valor",
# tudo na mesma linha. O nome começa em início de palavra e é lido de uma vez só (`++`), para
# a busca seguir linear num arquivo de uma linha só, como os gerados e os minificados.
_RE_ATRIBUICAO = re.compile(
    r"""
    (?<![A-Za-z0-9_-])
    (?= [A-Za-z0-9_-]*? (?:senha|password|passwd|token|secret|segredo|api[_-]?key) )
    (?P<nome> [A-Za-z0-9_-]++ )
    ["']? [ \t]* (?: \] [ \t]* )?
    (?: : [ \t]* [A-Za-z_][A-Za-z0-9_.\[\]|, ]* = | [:=] )
    [ \t]*
    (?P<aspa>["']) (?P<valor> [^"'\s]++ ) (?P=aspa)
    """,
    re.IGNORECASE | re.VERBOSE,
)
# Referência a um valor guardado em outro lugar, em vez do valor.
_RE_REFERENCIA = re.compile(r"^\$|\{[^{}]*\}|<[^<>]*>|%\([^()]*\)|^[A-Za-z][A-Za-z0-9+.-]*://")

# O domínio se acha a partir do "@"; a parte de antes se lê de trás para a frente.
# Assim uma linha muito longa sem "@" não custa nada.
_RE_DOMINIO = re.compile(r"@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})")
_LETRAS_DO_USUARIO = frozenset(string.ascii_letters + string.digits + "._%+-")
_USUARIO_MAX = 64  # tamanho máximo da parte de antes do "@" num endereço
# "git@servidor" é o usuário de conexão dos serviços de hospedagem: não identifica uma pessoa.
_USUARIOS_DE_SERVICO = frozenset({"git"})

# Onze dígitos, com ou sem a pontuação do CPF. Sem a pontuação inteira, só vale rotulado.
_RE_CPF = re.compile(r"(?<![\d.])\d{3}(\.?)\d{3}\1\d{3}(-?)\d{2}(?!\d)")
# Dezesseis dígitos em quatro grupos, que não sejam pedaço de uma sequência maior.
_RE_CARTAO_EM_GRUPOS = re.compile(r"(?<![\d-])(?<!\d )\d{4}([ -])\d{4}\1\d{4}\1\d{4}(?!\1?\d)")
# De 13 a 19 dígitos, juntos ou em grupos: só vale como cartão quando rotulado.
_RE_NUMERO_LONGO = re.compile(r"(?<![\d-])(?<!\d )\d(?:[ -]?\d){12,18}(?![ -]?\d)")
# DDD e nove dígitos começados por 9, com alguma pontuação ou com o código do país.
_RE_CELULAR = re.compile(
    r"(?<![\d.,/-])(?:\+55[ .-]?)?(?:\([1-9]{2}\)|[1-9]{2})[ .-]?9\d{4}[ .-]?\d{4}(?![.,/-]?\d)"
)
_RE_DATA = re.compile(
    r"(?<![\d/.-])(?:\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2})(?![\d/.-])"
    r"|(?<!\d)\d{1,2}º?\s+de\s+[A-Za-zçÇ]+\s+de\s+\d{4}(?!\d)"
)
_RE_CEP = re.compile(r"(?<![\d.-])(?:\d{5}-?\d{3}|\d{2}\.\d{3}-\d{3})(?![\d-])")
# "CID" seguido do código: uma letra, dois dígitos e, às vezes, a subcategoria.
_RE_CID = re.compile(
    r"(?<![a-z])cid(?:[- ]?1[01])?\s*[:.-]?\s*[a-z]\d{2}(?:\.\d{1,2})?(?![a-z0-9])"
)

_RE_ROTULO_CPF = re.compile(r"(?<![a-z])cpf(?![a-z])", re.IGNORECASE)
_RE_ROTULO_CARTAO = re.compile(r"(?<![a-z])(?:cart[aã]o|cart[oõ]es|cards?)(?![a-z])", re.IGNORECASE)
_RE_ROTULO_NASCIMENTO = re.compile(
    r"(?<![a-z])(?:nasc(?:imento|id[oa]s?|eu)?|dn)(?![a-z0-9])", re.IGNORECASE
)
_RE_ROTULO_CEP = re.compile(r"(?<![a-z])cep(?![a-z])", re.IGNORECASE)

_RE_QUEBRA = re.compile(r"\n")
_RE_PRIMEIRA_LINHA = re.compile(r"\S[^\n]*")
_RE_ACENTOS = re.compile(r"[̀-ͯ]")
_RE_PALAVRA = re.compile(r"[a-z0-9]+")
# Quanto da linha, antes e depois do valor, se lê atrás do rótulo.
_JANELA_ANTES = 300
_JANELA_DEPOIS = 100

# --------------------------------------------------------------------------
# Tipos
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Ocorrencia:
    """O que o varredor encontrou: o lugar, o nível, a categoria e o tipo. Nunca o valor.

    `linha` é o número da linha. Em PDF, é o texto "página N". Em documento de
    escritório, é a parte interna e a linha do texto tirado dela.
    """

    arquivo: str
    linha: int | str | None
    nivel: str
    categoria: str
    tipo: str

    def onde(self) -> str:
        if self.linha is None or self.linha == "":
            return self.arquivo
        return f"{self.arquivo}:{self.linha}" if self.arquivo else str(self.linha)


class Deteccao(NamedTuple):
    """Ocorrência ainda com o trecho encontrado, para uso das verificações.

    O `trecho` serve só para casar a chave de uma exceção (`arquivo:trecho`).
    Ele fica vazio nas credenciais e nunca vai para a saída.
    """

    local: int | str | None
    nivel: str
    categoria: str
    tipo: str
    trecho: str = ""


class Parte(NamedTuple):
    """Um pedaço de texto de um arquivo e o rótulo do lugar dele.

    Arquivo de texto tem uma parte só, sem rótulo. PDF tem uma por página, e o
    rótulo ("página N") fica no lugar da linha. Documento de escritório tem uma
    por parte interna, e a linha do texto tirado dela vem depois do rótulo.
    """

    rotulo: str | None
    texto: str
    com_linha: bool = True


class Leitura(NamedTuple):
    """O texto tirado de um arquivo: as partes, o que ficou sem ler e se algo foi lido."""

    partes: list[Parte]
    motivo: str | None
    lido: bool = True


class Resultado(NamedTuple):
    """A varredura de um arquivo: as ocorrências e o que ficou sem ler.

    `motivo` diz o que não foi lido, no todo ou em parte. `lido` é falso quando
    nada do arquivo foi lido.
    """

    nome: str
    ocorrencias: list[Ocorrencia]
    motivo: str | None
    lido: bool = True


class Excecoes(NamedTuple):
    """As exceções das duas verificações que usam o motor (chave -> motivo)."""

    privacidade: dict[str, str]
    segredos: dict[str, str]


class Regras:
    """O que muda de um repositório para outro: os domínios de exemplo e os termos."""

    def __init__(
        self,
        dominios_de_exemplo: tuple[str, ...] | list[str] = (),
        termos: dict[tuple[str, ...], str] | None = None,
        problemas: list[tuple[int, str]] | None = None,
    ) -> None:
        self.dominios_de_exemplo = tuple(str(dominio).lower() for dominio in dominios_de_exemplo)
        # Palavras do termo, já sem acento e em minúsculas -> categoria escrita na lista.
        self.termos = dict(termos or {})
        # Linhas da lista que não valem, como pares (número da linha, o que está errado).
        self.problemas = list(problemas or [])
        self._por_primeira: dict[str, list[tuple[str, ...]]] = {}
        for palavras in sorted(self.termos, key=len, reverse=True):
            self._por_primeira.setdefault(palavras[0], []).append(palavras)

    def candidatos(self, palavra: str) -> list[tuple[str, ...]]:
        """Termos que começam pela palavra, os mais longos primeiro."""
        return self._por_primeira.get(palavra, [])


# --------------------------------------------------------------------------
# Regras: domínios de exemplo e lista de termos
# --------------------------------------------------------------------------


def dobrar(texto: str) -> str:
    """Texto em minúsculas e sem acentos, com as mesmas quebras de linha."""
    return _RE_ACENTOS.sub("", unicodedata.normalize("NFD", texto.lower()))


def ler_termos(arquivo: Path) -> tuple[dict[tuple[str, ...], str], list[tuple[int, str]]]:
    """Lê a lista de termos: devolve (palavras do termo -> categoria, linhas com problema).

    Cada linha útil é `categoria | termo`. Linhas vazias e as que começam com
    "#" são ignoradas. Arquivo ausente é lista vazia. O arquivo que não dá para
    ler é um problema da linha 0.
    """
    termos: dict[tuple[str, ...], str] = {}
    problemas: list[tuple[int, str]] = []
    if not arquivo.is_file():
        return termos, problemas
    try:
        texto = arquivo.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as erro:
        return termos, [(0, f"não deu para ler o arquivo como texto UTF-8 ({type(erro).__name__})")]
    for numero, linha in enumerate(texto.split("\n"), start=1):
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        categoria, separador, termo = (parte.strip() for parte in linha.partition("|"))
        palavras = tuple(_RE_PALAVRA.findall(dobrar(termo)))
        if not separador or not palavras:
            problemas.append((numero, "a linha não está no formato `categoria | termo`"))
        elif categoria not in CATEGORIAS_DE_TERMOS:
            conhecidas = ", ".join(CATEGORIAS_DE_TERMOS)
            problemas.append((numero, f"categoria desconhecida; as que existem: {conhecidas}"))
        else:
            termos[palavras] = categoria
    return termos, problemas


def carregar_regras(raiz: Path = RAIZ, config: dict[str, object] | None = None) -> Regras:
    """Regras de um repositório: `dominios_de_exemplo` da configuração e a lista de termos."""
    config = config if config is not None else configuracao(raiz)
    termos, problemas = ler_termos(raiz / ARQUIVO_DE_TERMOS)
    return Regras(list(config.get("dominios_de_exemplo") or []), termos, problemas)


def regras_conferidas(raiz: Path = RAIZ) -> Regras:
    """Regras para varrer de verdade. Lista de termos ausente, ilegível ou vazia é erro de uso.

    O varredor não segue sem a lista nem com meia lista: quem lê "nada
    encontrado" contaria com termos que não foram procurados.
    """
    lista = raiz / ARQUIVO_DE_TERMOS
    formato = "Cada linha dela é `categoria | termo`"
    if not lista.is_file():
        raise ErroDeUso(
            f"falta a lista de termos, esperada em {lista}. Sem ela o varredor não procura "
            f"termo sensível, de menor nem de sigilo. Restaure o arquivo. {formato}"
        )
    regras = carregar_regras(raiz)
    if regras.problemas:
        problemas = "; ".join(
            f"linha {numero}: {problema}" if numero else problema
            for numero, problema in regras.problemas
        )
        raise ErroDeUso(f"a lista de termos em {lista} não vale ({problemas}). Corrija a lista")
    if not regras.termos:
        raise ErroDeUso(
            f"a lista de termos em {lista} não tem nenhum termo. Sem termos o varredor não "
            f"procura termo sensível, de menor nem de sigilo. Restaure a lista. {formato}"
        )
    return regras


@lru_cache(maxsize=1)
def regras_deste_repositorio() -> Regras:
    """Regras do repositório em que este arquivo está, lidas uma vez só."""
    return regras_conferidas(RAIZ)


def ler_as_excecoes(raiz: Path = RAIZ) -> Excecoes:
    """Exceções válidas das verificações `privacidade` e `segredos`."""
    pasta = raiz / PASTA_EXCECOES
    return Excecoes(
        privacidade=ler_excecoes(pasta / "privacidade.txt")[0],
        segredos=ler_excecoes(pasta / "segredos.txt")[0],
    )


# --------------------------------------------------------------------------
# Conferência de cada formato
# --------------------------------------------------------------------------


def parece_segredo(valor: str) -> bool:
    """Diz se um valor entre aspas tem cara de segredo de verdade.

    Tem de ser longo, misturar letras e dígitos e não ser exemplo óbvio: marca
    de exemplo, enchimento ou referência a um valor guardado em outro lugar.
    """
    if len(valor) < TAMANHO_MINIMO or len(set(valor)) < VARIEDADE_MINIMA:
        return False
    if _RE_REFERENCIA.search(valor):
        return False
    minusculo = valor.lower()
    if any(marca in minusculo for marca in MARCAS_DE_EXEMPLO):
        return False
    return any(c.isalpha() for c in valor) and any(c.isdigit() for c in valor)


def arquivo_de_ambiente(nome: str) -> bool:
    """Diz se o nome é de arquivo `.env`, que costuma guardar segredos."""
    nome = nome.replace("\\", "/").rsplit("/", 1)[-1]
    if nome == ARQUIVO_DE_AMBIENTE_DE_EXEMPLO:
        return False
    return nome == ARQUIVO_DE_AMBIENTE or nome.startswith(ARQUIVO_DE_AMBIENTE + ".")


def dominio_de_exemplo(dominio: str, aceitos: tuple[str, ...] | list[str]) -> bool:
    """Diz se o domínio é um dos reservados para exemplos.

    Um item que começa com "." vale como terminação; os outros valem para o
    domínio e para os subdomínios dele.
    """
    dominio = dominio.lower()
    for aceito in aceitos:
        aceito = aceito.lower()
        if aceito.startswith("."):
            if dominio.endswith(aceito):
                return True
        elif dominio == aceito or dominio.endswith("." + aceito):
            return True
    return False


def cpf_valido(digitos: str) -> bool:
    """Diz se os onze dígitos têm os dois dígitos verificadores certos.

    Sequência de um dígito só ("00000000000") fecha a conta e não é CPF.
    """
    if len(digitos) != 11 or not digitos.isdigit() or len(set(digitos)) == 1:
        return False
    numeros = [int(digito) for digito in digitos]
    for tamanho in (9, 10):
        pesos = range(tamanho + 1, 1, -1)
        soma = sum(numero * peso for numero, peso in zip(numeros, pesos, strict=False))
        if soma * 10 % 11 % 10 != numeros[tamanho]:
            return False
    return True


def soma_de_cartao_confere(digitos: str) -> bool:
    """Diz se a sequência passa na soma de verificação dos cartões de pagamento.

    É a conta de módulo 10. O nome do algoritmo está no CREDITOS.md.
    """
    if not digitos.isdigit():
        return False
    soma = 0
    for posicao, digito in enumerate(reversed(digitos)):
        numero = int(digito)
        if posicao % 2 == 1:
            numero = numero * 2 - 9 if numero > 4 else numero * 2
        soma += numero
    return soma % 10 == 0


def _so_digitos(texto: str) -> str:
    return "".join(caractere for caractere in texto if caractere.isdigit())


class _Texto:
    """Um texto com a linha de cada posição e a conferência dos rótulos."""

    def __init__(self, texto: str) -> None:
        self.texto = texto
        self._inicios: list[int] | None = None
        primeira = _RE_PRIMEIRA_LINHA.search(texto)
        self.cabecalho = primeira.group(0)[: _JANELA_ANTES + _JANELA_DEPOIS] if primeira else ""

    def _linhas(self) -> list[int]:
        if self._inicios is None:
            self._inicios = [0, *(achou.end() for achou in _RE_QUEBRA.finditer(self.texto))]
        return self._inicios

    def numero(self, posicao: int) -> int:
        return bisect_right(self._linhas(), posicao)

    def rotulada(self, inicio: int, fim: int, rotulo: re.Pattern[str]) -> bool:
        """Diz se a linha do valor, ou a primeira linha do texto, traz o rótulo."""
        inicios = self._linhas()
        indice = bisect_right(inicios, inicio) - 1
        fim_da_linha = inicios[indice + 1] - 1 if indice + 1 < len(inicios) else len(self.texto)
        de = max(inicios[indice], inicio - _JANELA_ANTES)
        ate = min(fim_da_linha, fim + _JANELA_DEPOIS)
        return bool(rotulo.search(self.texto, de, ate) or rotulo.search(self.cabecalho))


def _emails(texto: str, regras: Regras) -> Iterator[tuple[int, int, str]]:
    """Endereços fora dos domínios de exemplo, como (início, fim, endereço)."""
    for achou in _RE_DOMINIO.finditer(texto):
        inicio = achou.start()
        limite = max(0, inicio - _USUARIO_MAX)
        while inicio > limite and texto[inicio - 1] in _LETRAS_DO_USUARIO:
            inicio -= 1
        usuario = texto[inicio : achou.start()]
        if inicio > 0 and texto[inicio - 1] == "\\":
            # Em código, "\n@arquivo.md" não é endereço: o "n" é da sequência de escape.
            usuario = usuario[1:]
        usuario = usuario.lstrip("._%+-")
        if not usuario or usuario in _USUARIOS_DE_SERVICO:
            continue
        if not dominio_de_exemplo(achou.group(1), regras.dominios_de_exemplo):
            yield achou.start() - len(usuario), achou.end(), usuario + achou.group(0)


def _formatos(texto: str, regras: Regras, indicios: bool) -> list[Deteccao]:
    """Detecções por formato: credenciais, identificadores e, com `indicios`, os rotulados."""
    if not unicodedata.is_normalized("NFC", texto):
        texto = unicodedata.normalize("NFC", texto)
    lido = _Texto(texto)
    # (início, fim, nível, categoria, tipo, trecho)
    brutas: list[tuple[int, int, str, str, str, str]] = []

    if "PRIVATE KEY" in texto:
        for achou in _RE_CHAVE_PRIVADA.finditer(texto):
            brutas.append((*achou.span(), ACHADO, CREDENCIAL, TIPO_CHAVE_PRIVADA, ""))
    for achou in _RE_ATRIBUICAO.finditer(texto):
        if parece_segredo(achou.group("valor")):
            brutas.append((*achou.span(), ACHADO, CREDENCIAL, TIPO_VALOR_LONGO, ""))

    tomados: set[tuple[int, int]] = set()  # trechos já tomados por um identificador
    if "@" in texto:
        for inicio, fim, endereco in _emails(texto, regras):
            brutas.append((inicio, fim, ACHADO, IDENTIFICADOR, TIPO_EMAIL, endereco))
    for achou in _RE_CPF.finditer(texto):
        pontuado = achou.group(1) == "." and achou.group(2) == "-"
        if not cpf_valido(_so_digitos(achou.group(0))):
            continue
        if pontuado or lido.rotulada(*achou.span(), _RE_ROTULO_CPF):
            brutas.append((*achou.span(), ACHADO, IDENTIFICADOR, TIPO_CPF, achou.group(0)))
            tomados.add(achou.span())
    cartoes = list(_RE_CARTAO_EM_GRUPOS.finditer(texto))
    if _RE_ROTULO_CARTAO.search(texto):
        cartoes += [
            achou
            for achou in _RE_NUMERO_LONGO.finditer(texto)
            if lido.rotulada(*achou.span(), _RE_ROTULO_CARTAO)
        ]
    for achou in cartoes:
        digitos = _so_digitos(achou.group(0))
        if achou.span() in tomados or len(set(digitos)) == 1 or not soma_de_cartao_confere(digitos):
            continue
        brutas.append((*achou.span(), ACHADO, IDENTIFICADOR, TIPO_CARTAO, achou.group(0)))
        tomados.add(achou.span())

    if indicios:
        em_ordem = sorted(tomados)
        inicios = [de for de, _ate in em_ordem]

        def livre(inicio: int, fim: int) -> bool:
            """Diz se o trecho não encosta no identificador que começa logo antes do fim dele."""
            indice = bisect_right(inicios, fim - 1)
            return indice == 0 or em_ordem[indice - 1][1] <= inicio

        for achou in _RE_CELULAR.finditer(texto):
            # Onze dígitos colados, sem pontuação nem código do país, não bastam.
            if not achou.group(0).isdigit() and livre(*achou.span()):
                brutas.append((*achou.span(), INDICIO, IDENTIFICADOR, TIPO_CELULAR, ""))
        if _RE_ROTULO_NASCIMENTO.search(texto):
            for achou in _RE_DATA.finditer(texto):
                if lido.rotulada(*achou.span(), _RE_ROTULO_NASCIMENTO):
                    brutas.append((*achou.span(), INDICIO, IDENTIFICADOR, TIPO_NASCIMENTO, ""))
        if _RE_ROTULO_CEP.search(texto):
            for achou in _RE_CEP.finditer(texto):
                if livre(*achou.span()) and lido.rotulada(*achou.span(), _RE_ROTULO_CEP):
                    brutas.append((*achou.span(), INDICIO, IDENTIFICADOR, TIPO_CEP, ""))

    vistas: set[tuple[int, int, str]] = set()
    deteccoes = []
    for inicio, fim, nivel, categoria, tipo, trecho in sorted(brutas):
        if (inicio, fim, tipo) in vistas:
            continue
        vistas.add((inicio, fim, tipo))
        deteccoes.append(Deteccao(lido.numero(inicio), nivel, categoria, tipo, trecho))
    return deteccoes


def _termos(texto: str, regras: Regras, so_sensiveis: bool) -> list[Deteccao]:
    """Detecções por termo da lista e por código de doença rotulado."""
    dobrado = dobrar(texto)
    lido = _Texto(dobrado)
    brutas: list[tuple[int, str, str]] = []  # (posição, categoria, tipo)
    if regras.termos:
        palavras = [(achou.group(0), achou.start()) for achou in _RE_PALAVRA.finditer(dobrado)]
        for indice, (palavra, posicao) in enumerate(palavras):
            for termo in regras.candidatos(palavra):
                tamanho = len(termo)
                seguintes = tuple(p for p, _ in palavras[indice : indice + tamanho])
                if tamanho == 1 or seguintes == termo:
                    brutas.append((posicao, *CATEGORIAS_DE_TERMOS[regras.termos[termo]]))
                    break
    if "cid" in dobrado:
        for achou in _RE_CID.finditer(dobrado):
            brutas.append((achou.start(), SENSIVEL, TIPO_CID))
    return [
        Deteccao(lido.numero(posicao), INDICIO, categoria, tipo)
        for posicao, categoria, tipo in sorted(brutas)
        if categoria == SENSIVEL or not so_sensiveis
    ]


def _tem_pessoa(deteccoes: list[Deteccao]) -> bool:
    return any(d.categoria == IDENTIFICADOR and d.nivel == ACHADO for d in deteccoes)


def promover(deteccoes: list[Deteccao]) -> list[Deteccao]:
    """Faz do termo sensível um achado quando o mesmo arquivo identifica uma pessoa."""
    if not _tem_pessoa(deteccoes):
        return deteccoes
    return [
        d._replace(nivel=ACHADO, tipo=d.tipo + VINCULADO) if d.categoria == SENSIVEL else d
        for d in deteccoes
    ]


# --------------------------------------------------------------------------
# Do arquivo ao texto
# --------------------------------------------------------------------------


def _texto_de(dados: bytes) -> str | None:
    """Texto de um arquivo, ou None se ele for binário.

    Tenta UTF-8. O que não é UTF-8 e não tem byte nulo é lido como Latin-1, a
    codificação das planilhas exportadas por programas antigos.
    """
    if dados.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            return dados.decode("utf-16")
        except UnicodeDecodeError:
            return None
    if b"\0" in dados:
        return None
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("latin-1")


def _numeros(numeros: list[int]) -> str:
    """Lista de números para a mensagem, cortada quando é longa."""
    mostrados = ", ".join(str(numero) for numero in numeros[:NUMEROS_NA_MENSAGEM])
    return mostrados + ("..." if len(numeros) > NUMEROS_NA_MENSAGEM else "")


def _paginas_do_pdf(dados: bytes) -> Leitura:
    try:
        from pypdf import PdfReader
    except ImportError:
        return Leitura(
            [],
            "falta o pypdf para ler PDF: instale com `uv sync` ou com "
            "`python -m pip install -r requirements.txt`",
            lido=False,
        )
    partes = []
    vazias: list[int] = []
    try:
        leitor = PdfReader(io.BytesIO(dados))
        if leitor.is_encrypted and not leitor.decrypt(""):
            return Leitura([], "PDF protegido por senha", lido=False)
        for numero, pagina in enumerate(leitor.pages, start=1):
            texto = pagina.extract_text() or ""
            if texto.strip():
                partes.append(Parte(f"página {numero}", texto, com_linha=False))
            else:
                vazias.append(numero)
    except Exception as erro:  # o pypdf levanta erros de vários tipos num PDF malformado
        return Leitura([], f"o pypdf não conseguiu ler o PDF ({type(erro).__name__})", lido=False)
    if not partes:
        return Leitura([], "PDF sem camada de texto (digitalizado?)", lido=False)
    if len(vazias) == 1:
        return Leitura(partes, f"página {vazias[0]} sem camada de texto (digitalizada?)")
    if vazias:
        return Leitura(partes, f"páginas {_numeros(vazias)} sem camada de texto (digitalizadas?)")
    return Leitura(partes, None)


# Fim de parágrafo dentro de célula de tabela: a célula fica na linha da tabela.
_RE_PARAGRAFO_EM_CELULA = re.compile(
    r"</(?:[\w.-]+:)?p>\s*(?=(?:</(?:[\w.-]+:)?txBody>\s*)?</(?:[\w.-]+:)?(?:tc|table-cell)>)"
)
_RE_MARCA = re.compile(r"<(/?)(?:[\w.-]+:)?([\w.-]+)[^>]*?(/?)>|<[^>]*>")
_MARCAS_DE_LINHA = frozenset({"p", "h", "tr", "row", "table-row", "si", "br", "cr", "line-break"})
_MARCAS_DE_ESPACO = frozenset({"tc", "c", "table-cell", "tab", "s"})
_RE_TEXTO_COMPARTILHADO = re.compile(r"<si\b[^>]*?(?:/>|>(.*?)</si>)", re.DOTALL)
_RE_CELULA_DE_TEXTO = re.compile(
    r"(<c\b[^>]*\bt=\"s\"[^>]*>\s*(?:<[^>]*>\s*)*?<v>)(\d+)(</v>)", re.DOTALL
)


def _sem_marcas(xml: str) -> str:
    """Texto de um XML de documento: parágrafos e linhas de tabela viram linhas."""

    def trocar(achou: re.Match[str]) -> str:
        nome = achou.group(2)
        if nome is None:
            return ""
        fecha = achou.group(1) == "/" or achou.group(3) == "/"
        if fecha and nome in _MARCAS_DE_LINHA:
            return "\n"
        if fecha and nome in _MARCAS_DE_ESPACO:
            return " "
        return ""

    return html.unescape(_RE_MARCA.sub(trocar, _RE_PARAGRAFO_EM_CELULA.sub(" ", xml)))


def _imagem_do_pacote(nome: str) -> bool:
    """Diz se a parte é uma imagem posta no documento (a miniatura dele não conta)."""
    nome = nome.lower()
    if nome.startswith(("thumbnails/", "docprops/thumbnail")):
        return False  # retrato do próprio documento, que o programa de escritório grava
    return nome.endswith(IMAGENS) or "objectreplacements/" in nome


def _quantos(numero: int, um: str, varios: str) -> str:
    return f"{numero} {um if numero == 1 else varios}"


def _partes_do_pacote(dados: bytes) -> Leitura:
    """Texto das partes XML de um documento de escritório, lido com o `zipfile`.

    As imagens e os objetos embutidos não são lidos: o motivo diz quantos são.
    """
    invalido = "não é um pacote compactado válido (documento protegido por senha ou corrompido?)"
    try:
        with zipfile.ZipFile(io.BytesIO(dados)) as pacote:
            membros = [membro for membro in pacote.infolist() if not membro.is_dir()]
            imagens = sum(1 for membro in membros if _imagem_do_pacote(membro.filename))
            embutidos = sum(1 for membro in membros if "/embeddings/" in membro.filename.lower())
            restante = PACOTE_MAXIMO
            brutos: list[tuple[str, str]] = []
            for membro in membros:
                if not membro.filename.lower().endswith((".xml", ".rels")):
                    continue
                with pacote.open(membro) as aberto:
                    conteudo = aberto.read(restante + 1)
                restante -= len(conteudo)
                if restante < 0:
                    grande = "o conteúdo do documento é grande demais para o varredor"
                    return Leitura([], grande, lido=False)
                brutos.append((membro.filename, conteudo.decode("utf-8", errors="replace")))
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError):
        return Leitura([], invalido, lido=False)

    # Planilha: o texto das células mora numa parte à parte e é levado de volta à linha dele,
    # para o cabeçalho da tabela ("CPF") ficar na mesma parte dos valores.
    compartilhados: list[str] = []
    for nome, xml in brutos:
        if nome.lower().endswith("sharedstrings.xml"):
            itens = _RE_TEXTO_COMPARTILHADO.finditer(xml)
            compartilhados = [item.group(1) or "" for item in itens]
    tem_planilha = any("/worksheets/" in nome.lower() for nome, _ in brutos)

    def texto_da_celula(achou: re.Match[str]) -> str:
        indice = int(achou.group(2))
        texto = compartilhados[indice] if indice < len(compartilhados) else ""
        return achou.group(1) + texto + achou.group(3)

    partes = []
    for nome, xml in brutos:
        minusculo = nome.lower()
        if minusculo.endswith(".rels"):
            texto = html.unescape(xml)  # os endereços dos links estão nos atributos
        elif tem_planilha and minusculo.endswith("sharedstrings.xml"):
            continue
        else:
            if compartilhados and "/worksheets/" in minusculo:
                xml = _RE_CELULA_DE_TEXTO.sub(texto_da_celula, xml)
            texto = _sem_marcas(xml)
        if texto.strip():
            partes.append(Parte(nome, texto))

    sem_ler = []
    if imagens:
        sem_ler.append(_quantos(imagens, "imagem", "imagens") + " dentro do documento")
    if embutidos:
        sem_ler.append(
            _quantos(embutidos, "objeto embutido", "objetos embutidos") + " no documento"
        )
    return Leitura(partes, " e ".join(sem_ler) or None)


def _partes(dados: bytes, nome: str) -> Leitura:
    """Divide o conteúdo de um arquivo em partes de texto, conforme o formato dele."""
    sufixo = Path(nome).suffix.lower()
    if dados.startswith(b"%PDF-") or sufixo == ".pdf":
        return _paginas_do_pdf(dados)
    if sufixo in DOCUMENTOS_DE_ESCRITORIO:
        return _partes_do_pacote(dados)
    texto = _texto_de(dados)
    if texto is None:
        return Leitura([], FORMATO_NAO_LIDO, lido=False)
    return Leitura([Parte(None, texto)], None)


def _no_lugar(parte: Parte, deteccoes: list[Deteccao]) -> list[Deteccao]:
    if parte.rotulo is None:
        return deteccoes
    if parte.com_linha:
        return [d._replace(local=f"{parte.rotulo}:{d.local}") for d in deteccoes]
    return [d._replace(local=parte.rotulo) for d in deteccoes]


def examinar(
    partes: list[Parte], nome: str, regras: Regras, indicios: bool = True
) -> list[Deteccao]:
    """Detecções das partes de um arquivo, antes das exceções e sem promover o termo sensível.

    Sem `indicios`, procura só o nível achado. O termo sensível entra assim
    mesmo quando o arquivo tem um identificador achado, porque aí ele é achado.
    """
    por_parte = [_formatos(parte.texto, regras, indicios) for parte in partes]
    if indicios or any(_tem_pessoa(achadas) for achadas in por_parte):
        for indice, parte in enumerate(partes):
            por_parte[indice] += _termos(parte.texto, regras, not indicios)
    deteccoes: list[Deteccao] = []
    if arquivo_de_ambiente(nome):
        deteccoes.append(Deteccao(None, ACHADO, CREDENCIAL, TIPO_ARQUIVO_ENV))
    for parte, achadas in zip(partes, por_parte, strict=True):
        deteccoes += _no_lugar(parte, sorted(achadas, key=lambda d: d.local))
    return deteccoes


def examinar_bytes(
    dados: bytes, nome: str, regras: Regras, indicios: bool = True
) -> tuple[list[Deteccao], str | None, bool]:
    """Detecções do conteúdo de um arquivo, o que ficou sem ler e se algo foi lido."""
    leitura = _partes(dados, nome)
    return examinar(leitura.partes, nome, regras, indicios), leitura.motivo, leitura.lido


# --------------------------------------------------------------------------
# Arquivos do repositório: exclusões das verificações e exceções
# --------------------------------------------------------------------------


def fora_da_conferencia(nome: str) -> bool:
    """Diz se as verificações do repositório pulam o arquivo (caminho relativo, com "/").

    Vale só para as verificações. O que se pede ao varredor pelo nome é sempre
    varrido.
    """
    return any(
        nome == trecho or (trecho.endswith("/") and nome.startswith(trecho))
        for trecho in FORA_DA_CONFERENCIA
    )


def com_excecoes(
    nome: str, deteccoes: list[Deteccao], motivo: str | None, excecoes: Excecoes
) -> tuple[list[Deteccao], str | None]:
    """Tira de um arquivo do repositório o que tem exceção registrada.

    As chaves: `arquivo:trecho` e `arquivo` (para o que não foi lido) em
    privacidade.txt; `arquivo:linha` e `arquivo` (para o arquivo .env) em
    segredos.txt.
    """
    ficam = []
    for deteccao in deteccoes:
        if deteccao.categoria == IDENTIFICADOR and deteccao.nivel == ACHADO:
            if f"{nome}:{deteccao.trecho}" in excecoes.privacidade:
                continue
        elif deteccao.categoria == CREDENCIAL:
            chave = nome if deteccao.local is None else f"{nome}:{deteccao.local}"
            if chave in excecoes.segredos:
                continue
        ficam.append(deteccao)
    if motivo and nome in excecoes.privacidade:
        motivo = None
    return ficam, motivo


_GUARDADO = "_varredura_de_dados_sensiveis"


def varrer_repositorio(ctx: Contexto) -> dict[str, tuple[list[Deteccao], str | None]]:
    """Varre uma vez os arquivos do repositório, para as verificações que usam o motor.

    Devolve, por arquivo, as detecções do nível achado (já sem as exceções e com
    o termo sensível promovido) e o que ficou sem ler. Pula os arquivos fora da
    conferência e, nos gerados, os identificadores. O resultado fica guardado no
    contexto: `privacidade` e `segredos` leem cada arquivo uma vez.
    """
    guardado = ctx.__dict__.get(_GUARDADO)
    if guardado is not None:
        return guardado
    regras = carregar_regras(ctx.raiz, ctx.config)
    excecoes = Excecoes(ctx.excecoes("privacidade"), ctx.excecoes("segredos"))
    resultado: dict[str, tuple[list[Deteccao], str | None]] = {}
    for arquivo in ctx.arquivos():
        nome = arquivo.as_posix()
        if fora_da_conferencia(nome):
            continue
        texto = ctx.texto(arquivo)
        em_pacote = arquivo.suffix.lower() in (".pdf", *DOCUMENTOS_DE_ESCRITORIO)
        if texto is not None and not em_pacote and not texto.startswith("%PDF-"):
            leitura = Leitura([Parte(None, texto)], None)
        else:
            try:
                leitura = _partes((ctx.raiz / arquivo).read_bytes(), nome)
            except OSError as erro:
                motivo = f"não deu para abrir o arquivo ({type(erro).__name__})"
                leitura = Leitura([], motivo, lido=False)
        deteccoes = examinar(leitura.partes, nome, regras, indicios=False)
        if any(fnmatch(arquivo.name, padrao) for padrao in ARQUIVOS_GERADOS):
            deteccoes = [d for d in deteccoes if d.categoria != IDENTIFICADOR]
        deteccoes, motivo = com_excecoes(nome, deteccoes, leitura.motivo, excecoes)
        resultado[nome] = (promover(deteccoes), motivo)
    ctx.__dict__[_GUARDADO] = resultado
    return resultado


# --------------------------------------------------------------------------
# Funções para quem chama o varredor
# --------------------------------------------------------------------------


def _ocorrencias(nome: str, deteccoes: list[Deteccao]) -> list[Ocorrencia]:
    """Ocorrências sem o trecho. Duas iguais na mesma linha contam uma vez."""
    unicas = dict.fromkeys(
        Ocorrencia(nome, d.local, d.nivel, d.categoria, d.tipo) for d in deteccoes
    )
    return list(unicas)


def varrer_texto(texto: str, nome: str = "", regras: Regras | None = None) -> list[Ocorrencia]:
    """Varre um texto e devolve as ocorrências, sem o valor de nenhuma.

    Serve ao programa que chama uma API de IA: varra o texto antes de montar o
    pedido e não envie se a lista vier com alguma ocorrência. Sem `regras`,
    valem as deste repositório.
    """
    regras = regras or regras_deste_repositorio()
    return _ocorrencias(nome, promover(examinar([Parte(None, texto)], nome, regras)))


def varrer_arquivo(
    caminho: Path | str, regras: Regras | None = None
) -> tuple[list[Ocorrencia], str | None]:
    """Varre um arquivo. Devolve as ocorrências e o que ficou sem ler, ou None.

    Com motivo, o arquivo não foi verificado, no todo ou em parte (as imagens
    de dentro de um documento, as páginas sem texto de um PDF). Não aplica as
    exceções do repositório: quem as aplica é a linha de comando.
    """
    caminho = Path(caminho)
    regras = regras or regras_deste_repositorio()
    nome = caminho.as_posix()
    dados, motivo = _ler(caminho)
    if dados is None:
        return _ocorrencias(nome, examinar([], nome, regras)), motivo
    deteccoes, motivo, _lido = examinar_bytes(dados, nome, regras)
    return _ocorrencias(nome, promover(deteccoes)), motivo


def _ler(caminho: Path) -> tuple[bytes | None, str | None]:
    try:
        if not caminho.is_file():
            return None, "não é um arquivo comum"
        if caminho.stat().st_size > TAMANHO_MAXIMO:
            megabytes = TAMANHO_MAXIMO // (1024 * 1024)
            return None, f"arquivo grande demais para o varredor (mais de {megabytes} MB)"
        return caminho.read_bytes(), None
    except OSError as erro:
        return None, f"não deu para abrir o arquivo ({type(erro).__name__})"


# --------------------------------------------------------------------------
# Linha de comando
# --------------------------------------------------------------------------


def _relativo(caminho: Path, raiz: Path) -> str | None:
    """Caminho dentro do repositório, com "/", ou None se o arquivo está fora dele."""
    try:
        return caminho.resolve().relative_to(raiz.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def _resultado(
    nome: str,
    no_repo: str | None,
    dados: bytes | None,
    motivo: str | None,
    regras: Regras,
    excecoes: Excecoes,
) -> Resultado:
    """Varre o conteúdo de um arquivo. Em arquivo do repositório, valem as exceções."""
    lido = False
    if dados is None:
        deteccoes = examinar([], nome, regras)
    else:
        deteccoes, motivo, lido = examinar_bytes(dados, nome, regras)
    if no_repo is not None:
        sem_ler = motivo
        deteccoes, motivo = com_excecoes(no_repo, deteccoes, motivo, excecoes)
        # A exceção do arquivo não lido registra que a pessoa responsável o conferiu.
        lido = lido or (sem_ler is not None and motivo is None)
    return Resultado(nome, _ocorrencias(nome, promover(deteccoes)), motivo, lido)


def _arquivos_de(caminho: Path) -> Iterator[Path]:
    """O arquivo, ou os arquivos da pasta e das pastas de dentro dela, em ordem."""
    if not caminho.is_dir():
        yield caminho
        return
    for pasta, pastas, arquivos in os.walk(caminho):
        pastas[:] = sorted(nome for nome in pastas if nome not in PASTAS_IGNORADAS)
        for nome in sorted(arquivos):
            arquivo = Path(pasta) / nome
            if arquivo.is_file():
                yield arquivo


def varrer_caminhos(caminhos: list[str], raiz: Path = RAIZ) -> list[Resultado]:
    """Varre os arquivos e as pastas pedidos, sem pular nenhum arquivo deles.

    Caminho que não existe é erro de uso. Numa pasta, só as PASTAS_IGNORADAS
    ficam de fora.
    """
    faltam = [caminho for caminho in caminhos if not Path(caminho).exists()]
    if faltam:
        raise ErroDeUso(f"caminho não encontrado: {', '.join(faltam)}")
    regras = regras_conferidas(raiz)
    excecoes = ler_as_excecoes(raiz)
    resultados = []
    for caminho in caminhos:
        for arquivo in _arquivos_de(Path(caminho)):
            dados, motivo = _ler(arquivo)
            no_repo = _relativo(arquivo, raiz)
            resultados.append(
                _resultado(arquivo.as_posix(), no_repo, dados, motivo, regras, excecoes)
            )
    return resultados


def _preparados(raiz: Path) -> list[tuple[str, bytes | None]]:
    """Nome e conteúdo, como está preparado, de cada arquivo que vai entrar no commit."""
    if not eh_repositorio_git(raiz):
        raise ErroDeUso("--preparados só funciona dentro de um repositório git")
    saida = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z", raiz=raiz)
    nomes = [nome for nome in saida.split("\0") if nome]
    pediveis = [nome for nome in nomes if "\n" not in nome]
    conteudos: dict[str, bytes | None] = dict.fromkeys(nomes)
    if pediveis:
        # Um processo só entrega o conteúdo de todos os arquivos, na ordem do pedido.
        pedido = "".join(f":{nome}\n" for nome in pediveis).encode("utf-8")
        processo = subprocess.run(
            ["git", "cat-file", "--batch"],
            cwd=raiz,
            input=pedido,
            capture_output=True,
            check=False,
        )
        saida_bruta = processo.stdout
        posicao = 0
        for nome in pediveis:
            fim = saida_bruta.find(b"\n", posicao)
            if fim < 0:
                break
            cabecalho = saida_bruta[posicao:fim].split(b" ")
            posicao = fim + 1
            if cabecalho[-1] == b"missing" or len(cabecalho) < 3 or not cabecalho[-1].isdigit():
                continue
            tamanho = int(cabecalho[-1])
            if cabecalho[-2] == b"blob":
                conteudos[nome] = saida_bruta[posicao : posicao + tamanho]
            posicao += tamanho + 1
    return list(conteudos.items())


def varrer_preparados(raiz: Path = RAIZ) -> list[Resultado]:
    """Varre o conteúdo preparado para o commit (o do índice do git), sem pular arquivo."""
    regras = regras_conferidas(raiz)
    excecoes = ler_as_excecoes(raiz)
    resultados = []
    for nome, dados in _preparados(raiz):
        motivo = None
        if dados is None:
            motivo = "o git não entregou o conteúdo preparado deste arquivo"
        elif len(dados) > TAMANHO_MAXIMO:
            megabytes = TAMANHO_MAXIMO // (1024 * 1024)
            dados, motivo = None, f"arquivo grande demais para o varredor (mais de {megabytes} MB)"
        resultados.append(_resultado(nome, nome, dados, motivo, regras, excecoes))
    return resultados


def varrer_entrada(raiz: Path = RAIZ) -> list[Resultado]:
    """Varre o texto da entrada padrão. Entrada vazia conta como não lida."""
    regras = regras_conferidas(raiz)
    fluxo = getattr(sys.stdin, "buffer", None)
    dados = fluxo.read() if fluxo is not None else sys.stdin.read().encode("utf-8")
    nome = "(entrada padrão)"
    texto = _texto_de(dados)
    if texto is None:
        return [Resultado(nome, [], FORMATO_NAO_LIDO, lido=False)]
    if not texto.strip():
        return [Resultado(nome, [], "a entrada padrão veio vazia", lido=False)]
    return [Resultado(nome, varrer_texto(texto, nome, regras), None)]


NADA_LIDO = "Nenhum arquivo foi lido: nada foi conferido."
NADA_PREPARADO = (
    "Nada preparado para o commit: nenhum arquivo foi lido. Rode o varredor depois do `git add`."
)


def relatorio(
    resultados: list[Resultado], so_achados: bool = False, nada_lido: str = NADA_LIDO
) -> str:
    """Texto da saída: uma linha por ocorrência e o resumo por categoria. Sem valores.

    `nada_lido` é a frase para quando nenhum arquivo foi lido.
    """
    linhas = []
    por_categoria: dict[str, Counter[str]] = {}
    for resultado in resultados:
        mostradas: Counter[tuple[str, str, str]] = Counter()
        for ocorrencia in resultado.ocorrencias:
            por_categoria.setdefault(ocorrencia.categoria, Counter())[ocorrencia.nivel] += 1
            grupo = (ocorrencia.nivel, ocorrencia.categoria, ocorrencia.tipo)
            mostradas[grupo] += 1
            if mostradas[grupo] <= LINHAS_POR_TIPO:
                linhas.append(
                    f"{ocorrencia.onde()}  {ocorrencia.nivel}  "
                    f"{ocorrencia.categoria}: {ocorrencia.tipo}"
                )
        for (nivel, categoria, tipo), total in mostradas.items():
            if total > LINHAS_POR_TIPO:
                resto = _quantos(total - LINHAS_POR_TIPO, "ocorrência", "ocorrências")
                linhas.append(
                    f"{resultado.nome}  {nivel}  {categoria}: {tipo} (mais {resto} neste arquivo)"
                )
        if resultado.motivo:
            linhas.append(f"{resultado.nome}  {NAO_LIDO}  {resultado.motivo}")

    sem_ler = sum(1 for resultado in resultados if resultado.motivo and not resultado.lido)
    em_parte = sum(1 for resultado in resultados if resultado.motivo and resultado.lido)
    arquivos = _quantos(len(resultados), "arquivo", "arquivos")
    if linhas:
        linhas.append("")
        linhas.append(f"Resumo ({arquivos}):")
        for categoria in (CREDENCIAL, IDENTIFICADOR, SENSIVEL, MENOR, SIGILO):
            contagem = por_categoria.get(categoria)
            if contagem:
                partes = []
                if contagem[ACHADO]:
                    partes.append(_quantos(contagem[ACHADO], "achado", "achados"))
                if contagem[INDICIO]:
                    partes.append(_quantos(contagem[INDICIO], "indício", "indícios"))
                linhas.append(f"  {categoria}: {', '.join(partes)}")
        if sem_ler:
            linhas.append(f"  {NAO_LIDO}: {_quantos(sem_ler, 'arquivo', 'arquivos')}")
        if em_parte:
            linhas.append(f"  lido só em parte: {_quantos(em_parte, 'arquivo', 'arquivos')}")
    if not any(resultado.lido for resultado in resultados):
        linhas.append(nada_lido)
    elif not linhas:
        linhas.append(f"Nada encontrado ({arquivos}).")
    if por_categoria or sem_ler or em_parte:
        linhas.append(
            "Com achado, indício ou arquivo não lido, não abra nem envie o conteúdo: siga a "
            f"skill proteger-dados ({PASTA_SKILLS}/proteger-dados/SKILL.md)."
        )
    if so_achados and any(contagem[INDICIO] for contagem in por_categoria.values()):
        linhas.append("Com --so-achados, os indícios não mudam o código de saída.")
    linhas.append(
        "O varredor ajuda, mas não substitui a leitura da pessoa: não vê nomes próprios, "
        "não entende o contexto e erra para os dois lados."
    )
    return "\n".join(linhas)


def codigo_de_saida(resultados: list[Resultado], so_achados: bool = False) -> int:
    """0 só quando algo foi lido e nada pede atenção.

    1 com achado, com indício (sem `so_achados`), com arquivo não lido, no todo
    ou em parte, e quando nenhum arquivo foi lido.
    """
    if not any(resultado.lido for resultado in resultados):
        return 1
    for resultado in resultados:
        if resultado.motivo:
            return 1
        for ocorrencia in resultado.ocorrencias:
            if ocorrencia.nivel == ACHADO or not so_achados:
                return 1
    return 0


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    analisador = argparse.ArgumentParser(
        description=(
            "Varre arquivos e textos atrás de dado pessoal, sensível ou sigiloso, "
            "sem mostrar o valor."
        ),
        epilog=(
            "Códigos de saída: 0 nada encontrado; 1 achado, indício, arquivo não lido ou "
            "nenhum arquivo lido; 2 erro de uso."
        ),
    )
    analisador.add_argument("caminhos", nargs="*", metavar="CAMINHO", help="arquivos e pastas")
    analisador.add_argument(
        "--preparados", action="store_true", help="varre o que está preparado para o commit"
    )
    analisador.add_argument("--stdin", action="store_true", help="varre o texto da entrada padrão")
    analisador.add_argument(
        "--so-achados",
        action="store_true",
        help="os indícios aparecem, mas não mudam o código de saída",
    )
    opcoes = analisador.parse_args(argv)

    try:
        modos = sum((bool(opcoes.caminhos), opcoes.preparados, opcoes.stdin))
        if modos != 1:
            raise ErroDeUso(
                "diga o que varrer, de um jeito só: um ou mais caminhos, --preparados ou --stdin"
            )
        if opcoes.preparados:
            resultados = varrer_preparados(raiz)
        elif opcoes.stdin:
            resultados = varrer_entrada(raiz)
        else:
            resultados = varrer_caminhos(opcoes.caminhos, raiz)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    nada_lido = NADA_PREPARADO if opcoes.preparados and not resultados else NADA_LIDO
    print(relatorio(resultados, opcoes.so_achados, nada_lido))
    return codigo_de_saida(resultados, opcoes.so_achados)


if __name__ == "__main__":
    raise SystemExit(main())
