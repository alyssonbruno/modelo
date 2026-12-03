"""Guarda de comandos: diz se um agente pode rodar um comando de shell, sem executá-lo.

Uso:
    uv run python tools/guarda_comando.py --comando "git push --force"
    uv run python tools/guarda_comando.py -- git push --force
    uv run python tools/guarda_comando.py --stdin                (lê o comando da entrada padrão)
    uv run python tools/guarda_comando.py --stdin --campo a.b    (a entrada é JSON; o comando
                                                                  está no campo "b" de "a")
    opções: --ramo NOME (padrão: o ramo atual)

O que faz: separa o comando em trechos (nos operadores `&&`, `||`, `;`, `|` e
nas quebras de linha, respeitando as aspas) e olha o programa e os argumentos de
cada trecho. Texto entre aspas não bloqueia: uma mensagem de commit pode citar
um comando proibido. As chaves de fora de aspas são abertas como o bash abre
(`tmp/{a,b}` são duas palavras). O que o shell executaria por dentro também é
avaliado: `sh -c "..."`, `$(...)` e crases, mesmo entre aspas duplas ou no texto
entregue com `<<MARCA` sem aspas na marca. O programa que só roda outro (`sudo`,
`env`, `timeout`, `xargs`, `uv run`, `find -exec` e os demais da tabela
`_ENVOLTORIOS`) não esconde o comando que ele roda, e o `git` e os comandos de
mesclar são achados também depois de um programa que a guarda não conhece. O
`cd` só muda a pasta do trecho ligado a ele por `&&`: nos outros casos, o trecho
seguinte é avaliado nas pastas em que pode rodar. Não executa nada e não altera
nenhum arquivo. Só olha se uma pasta ou um arquivo citado existe.

Códigos de saída: 0 = liberado, sem imprimir nada; 2 = bloqueado, com `motivo:`
e `alternativa:` em stderr. Erro de uso, configuração malformada e qualquer
falha da própria guarda também saem com 2, com uma linha `erro:`: na dúvida, a
guarda fecha. Quem liga a guarda a uma ferramenta bloqueia o comando sempre que
o código não for 0.

As regras, cada uma com motivo e alternativa segura:
    reescrita-de-historico   envio forçado, rebase, filter-branch e filter-repo
    perda-de-trabalho        reset --hard, clean -f, descartar tudo, apagar ramo, etiqueta e
                             stash, no repositório e no servidor
    ramo-protegido           commit, envio, merge e o que mais cria commit num ramo de
                             `ramos_protegidos` ou o move
    contorno-das-protecoes   --no-verify, core.hooksPath, as variáveis que trocam a
                             configuração do git, mexer em .git/hooks e em .git/config, e
                             `tools/ganchos.py instalar --forcar`
    mesclar-pr               os comandos de `comandos_de_mesclar`
    apagar-em-massa          remoção recursiva fora de `pastas_descartaveis`, das subpastas de
                             `pastas_de_trabalho` e da pasta temporária
    segredos                 todo comando que cita o `.env` ou uma variante dele, menos os que
                             não mostram o conteúdo (o `.env.example` pode)
    baixar-e-executar        programa baixado da rede e entregue a um interpretador

As listas entre crases moram em [tool.modelo] do pyproject.toml.

Limites: é cinto de segurança contra acidente, não fronteira. A guarda só vê o
comando que recebe. Não vê o que um script faz por dentro (nem o código passado
a `python -c`), não resolve apelidos, variáveis do shell nem o resultado de uma
substituição (`cat $(echo .env)`), não sabe o que chega a um programa pela
entrada (`xargs`), e a ferramenta de editar arquivos não passa por ela. O
arquivo gravado num comando e executado no comando seguinte também passa. A
tabela dos programas que só rodam outro é fechada: depois de um programa que
não está nela, a guarda acha o `git` e os comandos de mesclar, e não acha o
`rm` nem o shell (`docker exec <contêiner> rm -rf ...` mexe em outra máquina).
O ramo considerado é o da pasta em que a guarda roda: `git -C outra-pasta` e
`cd outro-repositorio` não mudam o ramo que ela usa, e com o HEAD solto as
regras que dependem do ramo ficam de fora. A leitura segue as regras do shell
POSIX (aspas, escapes, operadores): em outros shells, como os do Windows, ela
pega menos. A fronteira é a regra do servidor
(docs/processo/proteger-o-ramo-principal.md). Como ligar a guarda a uma
ferramenta: docs/processo/guard-rails.md.
"""

from __future__ import annotations

import argparse
import dataclasses
import fnmatch
import functools
import itertools
import json
import posixpath
import re
import shlex
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.comum import RAIZ, ErroDeUso, configuracao, lista_de_textos, ramo_atual


@dataclass(frozen=True)
class Bloqueio:
    """Por que um comando não roda e o que fazer no lugar."""

    regra: str
    motivo: str
    alternativa: str


# --------------------------------------------------------------------------
# Leitura do comando: do texto para os trechos
# --------------------------------------------------------------------------


@dataclass
class Trecho:
    """Um comando simples: o que fica entre dois operadores do shell."""

    palavras: list[str] = field(default_factory=list)  # programa e argumentos, sem as aspas
    saidas: list[str] = field(default_factory=list)  # arquivos que recebem a saída (>, >>)
    entradas: list[str] = field(default_factory=list)  # arquivos lidos pela entrada (<)
    internos: list[str] = field(default_factory=list)  # comandos de $(...), de crases e de <(...)
    corpo: str = ""  # texto entregue pela entrada com <<MARCA ou com <<<
    liga: str = ""  # operador que vem depois: "|", "&&", ";"...
    atribuidas: dict[str, str] = field(default_factory=dict)  # de `VAR=$(comando)`: VAR e comando


_SEPARADORES = ("&&", "||", ";;", "|&", ";", "|", "&", "(", ")")
_REDIRECOES = ("&>>", "&>", ">>", ">&", ">|", "<<<", "<<-", "<<", "<&", "<>", ">", "<")
# O que a palavra depois de cada redireção é. As que faltam aqui são arquivos de saída.
_PAPEIS = {"<": "entrada", "<<<": "texto-entregue", "<&": "descritor-de-entrada"}
_FIM_DE_PALAVRA = " \t\r\n;|&()<>"
_RE_ATRIBUI_SUBSTITUICAO = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=\$\(\)")
# Palavras do shell que vêm antes do programa e não são o programa.
_PALAVRAS_DO_SHELL = {"{", "}", "!", "if", "then", "elif", "else", "do", "while", "until"}
# Marcas do leitor para `{`, `}`, `,` e `.` fora de aspas: é com eles que o shell faz de uma
# palavra várias (`tmp/{a,b}`, `{a..c}`). São letras de uso privado, que o leitor tira do
# comando antes de começar.
_ABRE, _FECHA, _VIRGULA, _PONTO = "\ue000", "\ue001", "\ue002", "\ue003"
_RE_MARCAS = re.compile(f"[{_ABRE}{_FECHA}{_VIRGULA}{_PONTO}]")
_SEM_MARCAS = str.maketrans({_ABRE: "{", _FECHA: "}", _VIRGULA: ",", _PONTO: "."})
_PALAVRAS_DE_UMA = 64  # em quantas palavras as chaves de uma palavra podem dar
_MARCAS_DE_UMA = 512  # quantas marcas a guarda lê numa palavra com chaves
_RE_SEQUENCIA_DE_LETRAS = re.compile(r"([A-Za-z])\.\.([A-Za-z])(?:\.\.-?(\d{1,4}))?")
# O que o `git rev-parse` devolve quando perguntam pela pasta: a guarda sabe a resposta, e a
# palavra `$(git rev-parse --git-dir)/hooks` é lida como o caminho que ela é.
_RAIZ_DO_GIT = "$(raiz-do-git)"
_RE_PASTA_DO_GIT = re.compile(
    r"\s*git\s+rev-parse\s+(?:--(show-toplevel)|--(?:absolute-)?git-(?:common-)?dir"
    r"|--git-path\s+([\w./-]+))\s*"
)


def _comeca_com(texto: str, posicao: int, opcoes: tuple[str, ...]) -> str:
    return next((opcao for opcao in opcoes if texto.startswith(opcao, posicao)), "")


def _fecha_aspas_simples(texto: str, posicao: int) -> int:
    """Posição da aspa simples que fecha a aberta antes de `posicao`."""
    fim = texto.find("'", posicao)
    return len(texto) if fim < 0 else fim


_RE_ESCAPE = re.compile(
    r"\\(?:x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,8})|([0-7]{1,3})|c(.)|(.))",
    re.S,
)
_ESCAPES = {
    "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t",
    "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?",
}  # fmt: skip


def _sem_escapes(texto: str) -> str:
    """O texto de um `$'...'` com os escapes trocados pelas letras (`\\x2e` é o ponto)."""

    def letra(achado: re.Match[str]) -> str:
        em_hexa = achado[1] or achado[2] or achado[3]
        if em_hexa or achado[4]:
            codigo = int(em_hexa, 16) if em_hexa else int(achado[4], 8) % 256
            invalido = codigo > 0x10FFFF or 0xD800 <= codigo <= 0xDFFF
            return "\ufffd" if invalido else chr(codigo)
        if achado[5]:
            return chr(ord(achado[5]) & 0x1F)
        return _ESCAPES.get(achado[6], achado[0])  # o escape que não existe fica como está

    return _RE_ESCAPE.sub(letra, texto).split("\0", 1)[0]  # o shell corta o texto no nulo


def _fecha_aspas_com_cifrao(texto: str, posicao: int) -> int:
    """Posição da aspa que fecha um `$'...'`: nele, `\\'` não fecha."""
    while posicao < len(texto) and texto[posicao] != "'":
        posicao += 2 if texto[posicao] == "\\" else 1
    return min(posicao, len(texto))


def _fecha_crase(texto: str, posicao: int) -> int:
    """Posição da crase que fecha a aberta antes de `posicao`."""
    while posicao < len(texto) and texto[posicao] != "`":
        posicao += 2 if texto[posicao] == "\\" else 1
    return min(posicao, len(texto))


def _fecha_aspas_duplas(texto: str, posicao: int) -> int:
    """Posição da aspa dupla que fecha a aberta antes de `posicao`, pulando as substituições."""
    while posicao < len(texto):
        letra = texto[posicao]
        if letra == '"':
            return posicao
        if letra == "\\":
            posicao += 2
        elif letra == "`" or texto.startswith("$(", posicao):
            posicao = _substituicao(texto, posicao)[1]
        else:
            posicao += 1
    return len(texto)


@functools.lru_cache(maxsize=32)
def _pares(texto: str) -> dict[int, int]:
    """Para cada "(" do texto, a posição do ")" que o fecha, sem olhar as aspas.

    Calculado uma vez por texto: perguntar pelo par de cada "((" custaria o
    quadrado do tamanho num comando cheio de parênteses.
    """
    pares: dict[int, int] = {}
    abertos: list[int] = []
    for achado in re.finditer(r"[()]", texto):
        if achado[0] == "(":
            abertos.append(achado.start())
        elif abertos:
            pares[abertos.pop()] = achado.start()
    return pares


def _fecha_conta(texto: str, posicao: int) -> int:
    """Posição do `))` que fecha a conta aberta com `((` antes de `posicao`, ou -1.

    É conta (`(( n << 2 ))`, `$(( n + 1 ))`) quando os dois parênteses se fecham
    juntos. Senão são dois parênteses de comando, e o shell lê assim.
    """
    pares = _pares(texto)
    interno = pares.get(posicao - 1, -1)
    return interno if interno > 0 and pares.get(posicao - 2) == interno + 1 else -1


def _le_marca(texto: str, posicao: int) -> tuple[str, bool, int]:
    """Lê a marca depois de `<<`. Devolve (marca sem aspas, se tinha aspas, onde ela acaba)."""
    while posicao < len(texto) and texto[posicao] in " \t":
        posicao += 1
    marca: list[str] = []
    com_aspas = False
    while posicao < len(texto) and texto[posicao] not in _FIM_DE_PALAVRA:
        letra = texto[posicao]
        if letra == "\\":
            com_aspas = True
            marca.append(texto[posicao + 1 : posicao + 2])
            posicao += 2
        elif letra in "'\"":
            com_aspas = True
            fim = texto.find(letra, posicao + 1)
            fim = len(texto) if fim < 0 else fim
            marca.append(texto[posicao + 1 : fim])
            posicao = fim + 1
        else:
            marca.append(letra)
            posicao += 1
    return "".join(marca), com_aspas, min(posicao, len(texto))


def _corpo(
    texto: str, posicao: int, marca: str, tira_tabs: bool, na_substituicao: bool = False
) -> tuple[str, int]:
    """Texto entregue com `<<MARCA`, a partir de `posicao`. Devolve (texto, onde ele acaba).

    Dentro de `$( )`, o bash aceita a marca colada ao parêntese que fecha (`MARCA)`).
    """
    linhas = []
    while posicao < len(texto):
        fim = texto.find("\n", posicao)
        fim = len(texto) if fim < 0 else fim
        linha = texto[posicao:fim]
        limpa = linha.lstrip("\t") if tira_tabs else linha
        if limpa == marca:
            posicao = min(fim + 1, len(texto))
            break
        if na_substituicao and marca and limpa.startswith(f"{marca})"):
            posicao = fim - len(limpa) + len(marca)
            break
        linhas.append(linha)
        posicao = min(fim + 1, len(texto))
    return "\n".join(linhas) + "\n", posicao


def _fecha_parentese(texto: str, posicao: int) -> int:
    """Posição do ")" que fecha o parêntese aberto antes de `posicao`.

    Pula o que o shell não lê como parêntese: aspas, escapes, comentários,
    contas e o texto entregue com `<<MARCA`, que vai até a linha da marca.
    """
    nivel = 1
    marcas: list[tuple[str, bool]] = []
    comeco_de_palavra = True
    while posicao < len(texto):
        letra = texto[posicao]
        no_comeco, comeco_de_palavra = comeco_de_palavra, False
        if letra == "\\":
            posicao += 2
        elif letra == "'":
            posicao = _fecha_aspas_simples(texto, posicao + 1) + 1
        elif texto.startswith("$'", posicao):
            posicao = _fecha_aspas_com_cifrao(texto, posicao + 2) + 1
        elif letra == '"':
            posicao = _fecha_aspas_duplas(texto, posicao + 1) + 1
        elif letra == "`" or texto.startswith("$(", posicao):
            posicao = _substituicao(texto, posicao)[1]
        elif letra == "#" and no_comeco:
            fim = texto.find("\n", posicao)
            posicao = len(texto) if fim < 0 else fim
        elif letra == "\n" and marcas:
            posicao += 1
            for marca, tira_tabs in marcas:
                posicao = _corpo(texto, posicao, marca, tira_tabs, na_substituicao=True)[1]
            marcas.clear()
            comeco_de_palavra = True
        elif texto.startswith("<<<", posicao):
            posicao += 3
        elif texto.startswith("<<", posicao):
            tira_tabs = texto.startswith("<<-", posicao)
            marca, _, posicao = _le_marca(texto, posicao + (3 if tira_tabs else 2))
            if marca:
                marcas.append((marca, tira_tabs))
        elif no_comeco and texto.startswith("((", posicao) and _fecha_conta(texto, posicao + 2) > 0:
            posicao = _fecha_conta(texto, posicao + 2) + 2
        else:
            if letra == "(":
                nivel += 1
            elif letra == ")":
                nivel -= 1
                if nivel == 0:
                    return posicao
            comeco_de_palavra = letra in " \t\r\n;|&()"
            posicao += 1
    return len(texto)


def _substituicao(texto: str, posicao: int) -> tuple[list[str], int]:
    """Lê a substituição que começa em `posicao`: crases, `$(...)`, `<(...)` ou `$((...))`.

    Devolve os comandos que o shell executaria nela e a posição seguinte.
    """
    if texto[posicao] == "`":
        fim = _fecha_crase(texto, posicao + 1)
        return [texto[posicao + 1 : fim]], fim + 1
    if texto.startswith("$((", posicao):
        fim = _fecha_conta(texto, posicao + 3)
        if fim > 0:  # é conta: só roda o que estiver em outra substituição, dentro dela
            return _substituicoes(texto[posicao + 3 : fim]), fim + 2
    fim = _fecha_parentese(texto, posicao + 2)
    return [texto[posicao + 2 : fim]], fim + 1


def _pasta_do_git(comandos: list[str]) -> str:
    """O caminho que a substituição devolve, se ela é um `git rev-parse` que pede uma pasta."""
    achado = _RE_PASTA_DO_GIT.fullmatch(comandos[0]) if len(comandos) == 1 else None
    if achado is None:
        return ""
    if achado[1]:
        return _RAIZ_DO_GIT
    return f"{_RAIZ_DO_GIT}/.git/{achado[2]}" if achado[2] else f"{_RAIZ_DO_GIT}/.git"


def _fim_do_grupo(palavra: str, inicio: int) -> int:
    """Onde fecha a chave aberta logo antes de `inicio`, ou -1 se ela não abre um grupo.

    É a regra do bash: a chave fecha no primeiro `}` do mesmo nível que vem
    depois de uma vírgula ou de um `..` desse nível. Antes disso, o `}` é uma
    letra como outra qualquer (`{}x,}` dá `}x` e a palavra vazia).
    """
    nivel = 0
    separa = False
    for achado in _RE_MARCAS.finditer(palavra, inicio):
        marca, posicao = achado[0], achado.start()
        if marca == _ABRE:
            nivel += 1
        elif marca == _FECHA:
            if nivel:
                nivel -= 1
            elif separa:
                return posicao
        elif nivel == 0 and not separa:
            seguintes = palavra[posicao + 1 : posicao + 3]
            separa = marca == _VIRGULA or (seguintes[:1] == _PONTO and seguintes[1:] != _FECHA)
    return -1


def _alternativas(miolo: str) -> list[str]:
    """Os pedaços do miolo de um grupo, cortado nas vírgulas do primeiro nível."""
    pedacos: list[str] = []
    nivel = 0
    inicio = 0
    for achado in _RE_MARCAS.finditer(miolo):
        if achado[0] == _ABRE:
            nivel += 1
        elif achado[0] == _FECHA:
            nivel -= nivel > 0
        elif achado[0] == _VIRGULA and nivel == 0:
            pedacos.append(miolo[inicio : achado.start()])
            inicio = achado.end()
    return [*pedacos, miolo[inicio:]]


def _sequencia(miolo: str) -> list[str] | None:
    """As letras de `{a..e}`. A sequência de números fica como está: só dá números."""
    achado = _RE_SEQUENCIA_DE_LETRAS.fullmatch(miolo)
    if achado is None:
        return None
    primeira, ultima = ord(achado[1]), ord(achado[2])
    sentido = 1 if primeira <= ultima else -1
    passo = sentido * (int(achado[3] or 1) or 1)
    return [chr(codigo) for codigo in range(primeira, ultima + sentido, passo)]


def _chaves_demais() -> ErroDeUso:
    return ErroDeUso(
        f"uma palavra do comando tem chaves que dão mais de {_PALAVRAS_DE_UMA} palavras, ou "
        "chaves que a guarda não sabe ler, e ela não confere pela metade. Escreva os nomes por "
        "extenso ou divida o comando"
    )


def _expande(palavra: str) -> list[str]:
    """As palavras que o bash faz da palavra marcada pelo leitor (ver `_expande_chaves`)."""
    inicio = -1
    while True:
        inicio = palavra.find(_ABRE, inicio + 1)
        if inicio < 0:
            return [palavra]
        if inicio == 0 and palavra[1:2] in ("", _FECHA):
            continue  # o `{` sozinho e o `{}` do começo da palavra ficam como estão
        fim = _fim_do_grupo(palavra, inicio + 1)
        if fim >= 0:
            break
    miolo = palavra[inicio + 1 : fim]
    if _VIRGULA in miolo:
        meios = [meio for pedaco in _alternativas(miolo) for meio in _expande(pedaco)]
    elif "," in miolo:
        # Fechou por um `..` e traz uma vírgula entre aspas ou com barra: o bash trata os dois
        # casos de jeitos diferentes, e daqui não dá para saber qual é.
        raise _chaves_demais()
    else:
        literal = miolo.translate(_SEM_MARCAS)
        meios = _sequencia(literal) or [f"{{{literal}}}"]
    caudas = _expande(palavra[fim + 1 :])
    if len(meios) * len(caudas) > _PALAVRAS_DE_UMA:
        raise _chaves_demais()
    antes = palavra[:inicio]
    return [f"{antes}{meio}{cauda}" for meio in meios for cauda in caudas]


def _expande_chaves(palavra: str) -> list[str]:
    """As palavras que o shell faz de uma palavra com chaves: `tmp/{a,b}` dá `tmp/a` e `tmp/b`.

    Só contam as chaves, as vírgulas e os pontos que o leitor marcou (os de fora
    de aspas), e a regra é a do bash, inclusive nos casos estranhos. Acima de
    `_PALAVRAS_DE_UMA` resultados, erro de uso: a guarda não confere pela
    metade. A sequência de números (`{1..9}`) fica como está.
    """
    if palavra.count(_ABRE) > _PALAVRAS_DE_UMA or len(_RE_MARCAS.findall(palavra)) > _MARCAS_DE_UMA:
        raise _chaves_demais()
    return [nova.translate(_SEM_MARCAS) for nova in _expande(palavra)]


def _substituicoes(texto: str) -> list[str]:
    """Comandos das substituições de um texto que o shell expande como entre aspas duplas."""
    achadas: list[str] = []
    posicao = 0
    while posicao < len(texto):
        if texto[posicao] == "\\":
            posicao += 2
        elif texto[posicao] == "`" or texto.startswith("$(", posicao):
            comandos, posicao = _substituicao(texto, posicao)
            achadas.extend(comandos)
        else:
            posicao += 1
    return achadas


class _Leitor:
    """Lê o comando letra a letra, como o shell: aspas, escapes, operadores e redireções."""

    def __init__(self, texto: str) -> None:
        self.texto = _RE_MARCAS.sub("\ufffd", texto)  # as marcas do leitor não vêm do comando
        self.posicao = 0
        self.trechos = [Trecho()]
        # Os pedaços da palavra em montagem (None: fora de palavra). Ficam numa lista porque
        # somar letra a letra a um texto custa o quadrado do tamanho da palavra.
        self.pedacos: list[str] | None = None
        self.papel = ""  # o que a próxima palavra é ("" = argumento)
        self.da_palavra: list[str] = []  # substituições da palavra em montagem
        self.chaves = 0  # chaves abertas fora de aspas, na palavra em montagem
        self.da_variavel = 0  # chaves abertas de um `${...}`: nele, nada se expande
        self.cifrao = -2  # posição do último `$` fora de aspas
        # Cada <<MARCA à espera do fim da linha: trecho, marca, tira tabs, a marca tinha aspas.
        self.marcas: list[tuple[Trecho, str, bool, bool]] = []

    def ler(self) -> list[Trecho]:
        """Devolve todos os trechos, inclusive os vazios (o `liga` deles conta os parênteses).

        Levanta `ErroDeUso` se as chaves de uma palavra dão palavras demais.
        """
        texto = self.texto
        while self.posicao < len(texto):
            letra = texto[self.posicao]
            if letra == "'":
                fim = _fecha_aspas_simples(texto, self.posicao + 1)
                self._junta(texto[self.posicao + 1 : fim])
                self.posicao = fim + 1
            elif texto.startswith("$'", self.posicao):
                fim = _fecha_aspas_com_cifrao(texto, self.posicao + 2)
                self._junta(_sem_escapes(texto[self.posicao + 2 : fim]))
                self.posicao = fim + 1
            elif letra == '"':
                self._aspas_duplas()
            elif letra == "\\":
                seguinte = texto[self.posicao + 1 : self.posicao + 2]
                if seguinte != "\n":  # barra no fim da linha: o comando continua na outra
                    self._junta(seguinte)
                self.posicao += 2
            elif letra == "`" or texto.startswith(("$(", "<(", ">("), self.posicao):
                self._interno()
            elif letra == "#" and self.pedacos is None:
                fim = texto.find("\n", self.posicao)
                self.posicao = len(texto) if fim < 0 else fim
            elif letra == "\n":
                self._separa("\n")
                self.posicao += 1
                self._pula_corpos()
            elif letra in " \t\r":
                self._fecha_palavra()
                self.posicao += 1
            elif self._conta():
                pass
            elif redirecao := _comeca_com(texto, self.posicao, _REDIRECOES):
                if self.pedacos is not None and "".join(self.pedacos).isdigit():
                    self.pedacos = None  # o número colado antes de ">" é o descritor
                self._fecha_palavra()
                self.posicao += len(redirecao)
                if redirecao in ("<<", "<<-"):
                    marca, com_aspas, self.posicao = _le_marca(texto, self.posicao)
                    self.marcas.append((self.trechos[-1], marca, redirecao == "<<-", com_aspas))
                else:
                    padrao = "descritor" if redirecao == ">&" else "saida"
                    self.papel = _PAPEIS.get(redirecao, padrao)
            elif separador := _comeca_com(texto, self.posicao, _SEPARADORES):
                self._separa(separador)
                self.posicao += len(separador)
            elif letra in "{}" or (self.chaves and letra in ",."):
                self._chave(letra)
                self.posicao += 1
            else:
                if letra == "$":
                    self.cifrao = self.posicao
                self._junta(letra)
                self.posicao += 1
        self._fecha_palavra()
        return self.trechos

    def _chave(self, letra: str) -> None:
        """Junta `{`, `}`, `,` ou `.` de fora de aspas, com a marca de que pode expandir."""
        if letra == "{" and (self.da_variavel or self.cifrao == self.posicao - 1):
            self.da_variavel += 1  # `${VAR}`: é a variável, e o shell não expande nada dentro
        elif self.da_variavel:
            self.da_variavel -= letra == "}"
        elif letra == "{":
            self.chaves += 1
            letra = _ABRE
        elif self.chaves:  # antes da primeira chave aberta, nenhum deles expande nada
            letra = {"}": _FECHA, ",": _VIRGULA, ".": _PONTO}[letra]
        self._junta(letra)

    def _junta(self, pedaco: str) -> None:
        if self.pedacos is None:
            self.pedacos = []
        self.pedacos.append(pedaco)

    def _fecha_palavra(self) -> None:
        if self.pedacos is None:
            return
        palavra, papel, da_palavra = "".join(self.pedacos), self.papel, self.da_palavra
        self.pedacos, self.papel, self.da_palavra = None, "", []
        com_chaves, self.chaves, self.da_variavel = self.chaves, 0, 0
        trecho = self.trechos[-1]
        if com_chaves and papel:  # a palavra de uma redireção não se expande
            palavra = palavra.translate(_SEM_MARCAS)
        elif com_chaves:  # as palavras vazias que as chaves deixam somem, como no shell
            *outras, palavra = [nova for nova in _expande_chaves(palavra) if nova] or [None]
            trecho.palavras.extend(outras)
            if palavra is None:
                return
        if papel == "saida" or (papel == "descritor" and not (palavra.isdigit() or palavra == "-")):
            trecho.saidas.append(palavra)
        elif papel == "entrada":
            trecho.entradas.append(palavra)
        elif papel == "texto-entregue":
            trecho.corpo += palavra + "\n"
        elif not papel:
            trecho.palavras.append(palavra)
            atribuicao = _RE_ATRIBUI_SUBSTITUICAO.fullmatch(palavra)
            if atribuicao and len(da_palavra) == 1:
                trecho.atribuidas[atribuicao[1]] = da_palavra[0]

    def _separa(self, operador: str) -> None:
        self._fecha_palavra()
        self.papel = ""
        self.trechos[-1].liga = operador
        self.trechos.append(Trecho())

    def _aspas_duplas(self) -> None:
        texto = self.texto
        self.posicao += 1
        self._junta("")
        while self.posicao < len(texto) and texto[self.posicao] != '"':
            letra = texto[self.posicao]
            seguinte = texto[self.posicao + 1 : self.posicao + 2]
            if letra == "\\" and seguinte and seguinte in '"\\$`\n':
                if seguinte != "\n":
                    self._junta(seguinte)
                self.posicao += 2
            elif letra == "`" or texto.startswith("$(", self.posicao):
                self._interno()  # o shell executa a substituição mesmo entre aspas duplas
            else:
                self._junta(letra)
                self.posicao += 1
        self.posicao += 1

    def _interno(self) -> None:
        """Guarda os comandos de uma substituição (crases, `$(...)`, `<(...)`), lidos à parte."""
        do_shell = not self.texto.startswith(("<(", ">("), self.posicao)
        comandos, self.posicao = _substituicao(self.texto, self.posicao)
        self.trechos[-1].internos.extend(comandos)
        self.da_palavra.extend(comandos)
        self._junta((_pasta_do_git(comandos) if do_shell else "") or "$()")

    def _conta(self) -> bool:
        """Pula a conta `(( ... ))` no começo de um comando: nela, `<<` não entrega texto."""
        if self.pedacos is not None or not self.texto.startswith("((", self.posicao):
            return False
        trecho = self.trechos[-1]
        if not all(palavra in _PALAVRAS_DO_SHELL for palavra in trecho.palavras):
            return False
        fim = _fecha_conta(self.texto, self.posicao + 2)
        if fim < 0:
            return False
        # O bash faz a conta. O `sh` de alguns sistemas lê dois parênteses de comando e roda o
        # que está dentro: por isso o miolo também é avaliado como comando.
        trecho.internos.append(self.texto[self.posicao + 2 : fim])
        self.posicao = fim + 2
        return True

    def _pula_corpos(self) -> None:
        """Depois da quebra de linha, guarda o texto de cada `<<MARCA` até a linha da marca."""
        for trecho, marca, tira_tabs, com_aspas in self.marcas:
            corpo, self.posicao = _corpo(self.texto, self.posicao, marca, tira_tabs)
            trecho.corpo += corpo
            if not com_aspas:  # sem aspas na marca, o shell executa `$( )` e crases do texto
                trecho.internos.extend(_substituicoes(corpo))
        self.marcas.clear()


def _tem_conteudo(trecho: Trecho) -> bool:
    return bool(trecho.palavras or trecho.saidas or trecho.entradas or trecho.internos)


def separar(comando: str) -> list[Trecho]:
    """Separa o comando em trechos, respeitando aspas, escapes, redireções e chaves.

    Levanta `ErroDeUso` se as chaves de uma palavra dão palavras demais.
    """
    return [trecho for trecho in _Leitor(comando).ler() if _tem_conteudo(trecho)]


# --------------------------------------------------------------------------
# Programa e argumentos de um trecho
# --------------------------------------------------------------------------

_RE_ATRIBUICAO = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_RE_NOME_DE_VARIAVEL = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(?:(?:\[[^\]]*\])?\+?=.*)?", re.S)
_RE_VARIAVEL_DO_WINDOWS = re.compile(r"\$env:([A-Za-z_][A-Za-z0-9_]*)", re.I)
_RE_PYTHON = re.compile(r"^(?:python[\d.]*|py)$")
_RE_UNIDADE = re.compile(r"^[A-Za-z]:/")

# Opções do `uv run` e dos parecidos cujo valor é a palavra seguinte.
_OPCOES_DO_RUN = (
    "--with", "--with-editable", "--with-requirements", "-w", "-p", "--python", "--project",
    "--directory", "--group", "--only-group", "--no-group", "--extra", "--env-file", "--index",
    "--default-index", "--index-url", "-i", "--extra-index-url", "--find-links", "-f",
    "--package", "--from", "--color", "--cache-dir", "--config-file", "--upgrade-package", "-P",
    "--refresh-package", "--reinstall-package", "--resolution", "--prerelease",
    "--exclude-newer", "--link-mode", "--config-setting", "-C", "--python-preference",
)  # fmt: skip
# Programas que só rodam outro programa: o que interessa vem depois deles. Cada um traz quantas
# palavras próprias vêm antes do comando (a duração do `timeout`) e as opções cujo valor é a
# palavra seguinte, para o valor não ser lido como o programa.
_ENVOLTORIOS: dict[str, tuple[int, tuple[str, ...]]] = {
    "sudo": (0, (
        "-u", "-g", "-C", "-h", "-p", "-U", "-r", "-t", "-T", "-D", "-R", "--user", "--group",
        "--host", "--prompt", "--chdir", "--chroot", "--role", "--type", "--other-user",
        "--close-from",
    )),
    "doas": (0, ("-u", "-C")),
    "command": (0, ()),
    "builtin": (0, ()),
    "exec": (0, ("-a",)),
    "nohup": (0, ()),
    "env": (0, ("-u", "-C", "--unset", "--chdir")),
    "nice": (0, ("-n", "--adjustment")),
    "ionice": (0, ("-c", "-n", "--class", "--classdata")),
    "xargs": (0, (
        "-n", "-L", "-P", "-I", "-d", "-s", "-E", "-a", "--max-args", "--max-lines",
        "--max-procs", "--delimiter", "--max-chars", "--arg-file", "--process-slot-var",
    )),
    "timeout": (1, ("-s", "-k", "--signal", "--kill-after")),
    "setsid": (0, ()),
    "stdbuf": (0, ("-i", "-o", "-e", "--input", "--output", "--error")),
    "chronic": (0, ()),
    "busybox": (0, ()),
    "time": (0, ("-f", "-o", "--format", "--output")),
    "uvx": (0, _OPCOES_DO_RUN),
    "watch": (0, ("-n", "--interval", "-q", "--equexit")),
    "flock": (1, ("-w", "--timeout", "-E", "--conflict-exit-code", "-c", "--command")),
    "strace": (0, (
        "-e", "-o", "-p", "-s", "-u", "-E", "-a", "-b", "-I", "-O", "-S", "-P", "-X", "-U",
        "--trace", "--output", "--attach", "--string-limit", "--user", "--env",
    )),
    "ltrace": (0, ("-e", "-o", "-p", "-s", "-u", "-a", "-l", "-n", "-x", "-A", "-D", "-F", "-w")),
    "taskset": (1, ()),
    "chroot": (1, ()),
    "runuser": (0, (
        "-u", "--user", "-g", "--group", "-G", "--supp-group", "-s", "--shell", "-c",
        "--command", "--session-command", "-w", "--whitelist-environment",
    )),
    "unshare": (0, (
        "-S", "--setuid", "-G", "--setgid", "-R", "--root", "-w", "--wd", "--propagation",
        "--map-user", "--map-group",
    )),
    "ssh-agent": (0, ("-a", "-t", "-E", "-O", "-P")),
    "npx": (0, ("-p", "--package", "-c", "--call", "-w", "--workspace")),
    "systemd-run": (0, (
        "-p", "--property", "-u", "--unit", "-E", "--setenv", "-M", "--machine", "-H", "--host",
        "--uid", "--gid", "--slice", "--description", "--working-directory", "--nice",
        "--on-active", "--on-calendar",
    )),
    "faketime": (1, ()),
    "pkexec": (0, ("--user",)),
    "fakeroot": (0, ("-l", "--lib", "--faked", "-i", "-s", "-b")),
    "unbuffer": (0, ()),
    "caffeinate": (0, ("-t", "-w")),
}  # fmt: skip
# Os mesmos, com duas palavras: `npm exec <comando>`, `direnv exec <pasta> <comando>`.
_OPCOES_DO_NPM = ("-p", "--package", "-c", "--call", "-w", "--workspace")
_DE_DUAS_PALAVRAS: dict[tuple[str, str], tuple[int, tuple[str, ...]]] = {
    ("npm", "exec"): (0, _OPCOES_DO_NPM),
    ("npm", "x"): (0, _OPCOES_DO_NPM),
    ("pnpm", "exec"): (0, ()),
    ("pnpm", "dlx"): (0, ()),
    ("yarn", "exec"): (0, ()),
    ("yarn", "dlx"): (0, ()),
    ("bun", "x"): (0, ()),
    ("direnv", "exec"): (1, ()),
}
# Quem recebe numa opção o texto que um shell vai rodar: os programas (`su -c "..."`) e os
# envoltórios, em que a opção vem antes do programa (`flock arquivo -c "..."`). A opção curta
# é `-c`, e as longas vêm com o mínimo de letras da abreviação.
_RODAM_O_TEXTO = {"su", "sg", "script"}
_ENVOLTORIOS_COM_TEXTO = {"flock", "runuser", "npx", "npm"}
_OPCOES_DE_TEXTO = {"--command": 5, "--session-command": 4, "--call": 4}
# Programas que só citam o nome de outro: o `git` nos argumentos deles não é um comando.
_SO_CITAM = {
    "echo", "printf", "man", "tldr", "info", "help", "which", "type", "whereis", "whatis",
    "apropos", "hash", "alias", "complete",
}  # fmt: skip
# Gerenciadores de ambiente: `<nome> run <comando>` roda o comando.
_RODAM_COM_RUN = {"uv", "poetry", "pdm", "hatch", "pipenv"}
_DIVIDEM_O_TEXTO = ("-S", "--split-string")  # no `env`: o valor é o comando, num texto só

_SHELLS = {"sh", "bash", "zsh", "dash", "ash", "ksh", "mksh", "fish", "pwsh", "powershell"}
_SHELLS_DO_WINDOWS = {"pwsh", "powershell"}
_INTERPRETADORES = {"perl", "ruby", "node", "php"}
_EXECUTAM_SEMPRE = {"iex", "invoke-expression"}
_BAIXADORES = {"curl", "wget", "iwr", "irm", "invoke-webrequest", "invoke-restmethod"}
_ENTRADA_PADRAO = {"-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0"}
# Programas que não alteram o arquivo que recebem: podem olhar `.git/hooks` e `.git/config`.
_SO_LEEM = {
    "ls", "dir", "cat", "tac", "nl", "head", "tail", "less", "more", "file", "stat", "wc", "test",
    "[", "[[", "echo", "printf", "grep", "rg", "diff", "cmp", "sort", "cut", "awk", "cd", "pushd",
    "md5sum", "sha256sum",
}  # fmt: skip
_REMOVEDORES = {"rm", "rmdir", "rd", "del", "erase", "remove-item", "ri"}
# Programas que não mostram o conteúdo do arquivo que recebem: podem receber o `.env`.
_NAO_MOSTRAM = {
    "ls", "dir", "test", "[", "[[", "stat", "touch", "wc", "echo", "printf", "chmod", "chown",
    "find", "basename", "dirname", "realpath", "readlink", "du", "tree",
}  # fmt: skip
_GIT_NAO_MOSTRA = {"check-ignore", "ls-files", "status", "rm"}
_BUSCADORES = {"grep", "egrep", "fgrep", "rg", "ag", "ack"}  # o primeiro argumento é o padrão
_DEIXAM_DE_FORA = {
    "--exclude",
    "--exclude-dir",
    "--ignore",
}  # opções que tiram um arquivo da leitura
_COPIADORES = {"cp", "mv", "copy", "copy-item", "move", "move-item"}  # o último é o destino
_MUDAM_DE_PASTA = {"cd", "pushd", "chdir", "set-location", "sl"}
_PASTA_DESCONHECIDA = "~?"  # depois de `cd -` e de `popd`: nenhum caminho relativo é confiável
_PASTAS_POSSIVEIS = 32  # em quantas pastas a guarda avalia um trecho (ver `_muda_de_pasta`)

_FORCAR = "--forcar"  # a opção de `tools/ganchos.py instalar` que grava por cima do alheio
_VARIAVEIS_DE_CONFIGURACAO = {
    "GIT_CONFIG", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_GLOBAL",
    "GIT_CONFIG_SYSTEM",
}  # fmt: skip
_VARIAVEIS_DE_TEMPORARIO = (
    "$TMPDIR", "${TMPDIR}", "${TMPDIR:-/tmp}", "$TEMP", "${TEMP}", "$TMP", "${TMP}", "%TEMP%",
    "%TMP%", "$env:TEMP", "$env:TMP",
)  # fmt: skip

_GIT_GLOBAIS_COM_VALOR = {
    "-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env",
    "--attr-source", "--exec-path",
}  # fmt: skip
# Opções do git cujo valor é a palavra seguinte. O valor não conta como opção nem como alvo.
_GIT_LONGAS_COM_VALOR = {
    "--message", "--file", "--author", "--date", "--trailer", "--fixup", "--reuse-message",
    "--reedit-message", "--template", "--cleanup", "--push-option", "--repo", "--receive-pack",
    "--exec", "--strategy", "--strategy-option", "--source", "--pathspec-from-file", "--exclude",
    "--local-user", "--into-name", "--grep",
}  # fmt: skip
_GIT_CURTAS_COM_VALOR = {
    "commit": "mFcCt",
    "merge": "mFsX",
    "pull": "sX",
    "tag": "mFu",
    "push": "o",
    "stash": "m",
    "clean": "e",
    "restore": "s",
    "branch": "u",
    "revert": "m",
    "cherry-pick": "m",
    "update-ref": "m",
    "checkout": "bB",
    "switch": "cC",
    "worktree": "bB",
    # O texto procurado não é arquivo lido: `git log -S '.env'`, `git grep -e '\.env'`.
    "log": "SG",
    "diff": "SG",
    "show": "SG",
    "grep": "e",
}
# Opções que criam o ramo cujo nome recebem (com o mínimo de letras da abreviação) e, delas, as
# que o criam de novo por cima do que existe: é assim que um ramo protegido seria movido.
_CRIAM_RAMO = {"--orphan": 3, "--create": 3, "--force-create": 9}
_RECRIAM_RAMO = {"--force-create": 9}
_FALSO_NO_GIT = {"false", "no", "off", "0"}

_NIVEL_MAXIMO = 20  # profundidade de comandos dentro de comandos (sh -c, $(...))
_ALVOS_DO_FIND = 16  # quantos alvos de um `find` entram no lugar do `{}`
_EXECUTAM_NO_FIND = ("-exec", "-execdir", "-ok", "-okdir")
_FILTROS_DO_FIND = (
    "-name", "-iname", "-lname", "-ilname", "-path", "-ipath", "-wholename", "-iwholename",
    "-regex", "-iregex",
)  # fmt: skip
_LEITURAS_MAXIMAS = 16  # quantas leituras de um trecho a guarda avalia (ver `_programas`)


class _Seguintes(NamedTuple):
    """Os trechos que vêm depois de um, sem copiar a lista a cada trecho."""

    trechos: list[Trecho]
    inicio: int
    executam: dict[int, bool]  # por índice: o cano que começa ali executa o que recebe?

    def primeiro(self) -> Trecho | None:
        return self.trechos[self.inicio] if self.inicio < len(self.trechos) else None

    def cano_executa(self) -> bool:
        """Algum programa do cano que começa no primeiro seguinte executa o que chega nele?

        A resposta de cada trecho fica guardada: num cano comprido, perguntar de
        novo a cada trecho custaria o quadrado do tamanho.
        """
        percorridos = []
        resposta = False
        for indice in range(self.inicio, len(self.trechos)):
            if indice in self.executam:
                resposta = self.executam[indice]
                break
            percorridos.append(indice)
            leitura = _programas(self.trechos[indice].palavras)[0]
            resposta = _executa_a_entrada(leitura.nome, leitura.args)
            if resposta or self.trechos[indice].liga not in ("|", "|&"):
                break
        self.executam.update(dict.fromkeys(percorridos, resposta))
        return resposta


_SEM_SEGUINTES = _Seguintes([], 0, {})


class _Leitura(NamedTuple):
    """Uma leitura do trecho: o programa, os argumentos e o que veio antes."""

    nome: str  # sem a pasta, sem `.exe` e em minúsculas
    args: list[str]
    antes: list[str]  # variáveis, envoltórios e as opções deles
    bruto: str  # o programa como foi escrito


def _nome(palavra: str) -> str:
    """Nome do programa: sem a pasta, sem `.exe` e em minúsculas."""
    return palavra.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")


def _divide(texto: str) -> list[str]:
    try:
        return shlex.split(texto)
    except ValueError:  # aspas sem par: fica a divisão simples
        return texto.split()


def _depois_do_run(palavras: list[str], indice: int) -> int | None:
    """Em `uv [opções] run ...`, o índice da palavra depois de `run`. None se não é `run`."""
    while indice < len(palavras) and palavras[indice].startswith("-"):
        indice += 2 if palavras[indice] in _OPCOES_DO_RUN else 1
    if palavras[indice : indice + 2] == ["tool", "run"]:
        return indice + 2
    return indice + 1 if palavras[indice : indice + 1] == ["run"] else None


def _programas(palavras: list[str]) -> list[_Leitura]:
    """As leituras possíveis do trecho. A primeira é a principal.

    Há mais de uma quando um envoltório traz uma opção que a guarda não
    conhece: a palavra seguinte pode ser o valor da opção ou o programa, e as
    duas leituras são avaliadas. Cada leitura nova começa mais adiante no
    trecho: o número delas não passa do número de palavras.
    """
    leituras: list[_Leitura] = []
    # Cada partida: as palavras, o índice, o que veio antes, o envoltório em curso (com as
    # opções de valor dele e as palavras próprias que faltam pular).
    partidas: list[tuple[list[str], int, list[str], str, tuple[str, ...] | None, int]] = [
        (palavras, 0, [], "", None, 0)
    ]
    while partidas:
        if len(leituras) >= _LEITURAS_MAXIMAS:
            raise ErroDeUso(
                f"o comando tem mais de {_LEITURAS_MAXIMAS} opções que a guarda não conhece antes "
                "do programa, e ela não sabe qual palavra é o programa. Simplifique o comando"
            )
        palavras, indice, antes, envoltorio, com_valor, a_pular = partidas.pop()
        duvida = False  # a palavra anterior é uma opção desconhecida, que pode levar um valor
        outra = False  # esta leitura já deixou a outra na fila
        nome, bruto = "", ""
        while indice < len(palavras):
            palavra = palavras[indice]
            if com_valor is not None and len(palavra) > 1 and palavra.startswith("-"):
                antes.append(palavra)
                curta = not palavra.startswith("--")
                duvida = False
                if envoltorio == "env" and _valor_colado(palavra, _DIVIDEM_O_TEXTO) is not None:
                    colado = _valor_colado(palavra, _DIVIDEM_O_TEXTO)
                    texto = colado or " ".join(palavras[indice + 1 : indice + 2])
                    resto = palavras[indice + (1 if colado else 2) :]
                    palavras, indice, com_valor = [*_divide(texto), *resto], 0, None
                    continue
                if palavra == "--":
                    com_valor = () if a_pular else None
                elif palavra in com_valor:
                    antes.extend(palavras[indice + 1 : indice + 2])
                    indice += 1
                elif "=" not in palavra and not (curta and palavra[:2] in com_valor):
                    duvida = True
                indice += 1
                continue
            if duvida and not outra:
                # A outra leitura: esta palavra é o valor da opção, e o programa vem depois.
                outra = True
                partidas.append((palavras, indice + 1, [*antes], envoltorio, com_valor, a_pular))
            duvida = False
            if com_valor is not None and a_pular:
                antes.append(palavra)
                a_pular -= 1
            elif palavra in _PALAVRAS_DO_SHELL or _RE_ATRIBUICAO.match(palavra):
                antes.append(palavra)
            elif palavra == "function":
                antes.extend(palavras[indice : indice + 2])
                indice += 1  # o nome da função
            elif _nome(palavra) in _ENVOLTORIOS:
                envoltorio = _nome(palavra)
                antes.append(envoltorio)
                a_pular, com_valor = _ENVOLTORIOS[envoltorio]
            elif (_nome(palavra), "".join(palavras[indice + 1 : indice + 2])) in _DE_DUAS_PALAVRAS:
                envoltorio = _nome(palavra)
                antes.extend([envoltorio, palavras[indice + 1]])
                a_pular, com_valor = _DE_DUAS_PALAVRAS[envoltorio, palavras[indice + 1]]
                indice += 1
            elif _nome(palavra) in _RODAM_COM_RUN and _depois_do_run(palavras, indice + 1):
                depois_do_run = _depois_do_run(palavras, indice + 1) or 0
                antes.extend([_nome(palavra), *palavras[indice + 1 : depois_do_run]])
                envoltorio, com_valor, a_pular = "run", _OPCOES_DO_RUN, 0
                indice = depois_do_run - 1
            else:
                nome, bruto = _nome(palavra), palavra
                break
            indice += 1
        leituras.append(_Leitura(nome, palavras[indice + 1 :] if bruto else [], antes, bruto))
    return leituras


def _valor_colado(palavra: str, opcoes: tuple[str, ...]) -> str | None:
    """Se a palavra é uma das opções, o valor colado a ela ("" se o valor é a palavra seguinte)."""
    for opcao in opcoes:
        if palavra == opcao:
            return ""
        if opcao.startswith("--") and palavra.startswith(f"{opcao}="):
            return palavra[len(opcao) + 1 :]
        if not opcao.startswith("--") and palavra.startswith(opcao) and palavra[:2] != "--":
            return palavra[len(opcao) :]
    return None


def _subcomando(args: list[str]) -> tuple[str, list[str], dict[str, str]]:
    """Subcomando do git e os argumentos dele, pulando as opções globais.

    Devolve também a configuração passada na linha de comando (`-c chave=valor` e
    `--config-env chave=VARIAVEL`), com a chave em minúsculas. O valor que vem de
    uma variável fica vazio.
    """
    chaves: dict[str, str] = {}
    indice = 0
    while indice < len(args):
        argumento = args[indice]
        if argumento.startswith("--config-env="):
            chaves[argumento.split("=", 2)[1].lower()] = ""
            indice += 1
        elif argumento in _GIT_GLOBAIS_COM_VALOR:
            valor = args[indice + 1] if indice + 1 < len(args) else ""
            if argumento == "-c":
                chave, igual, conteudo = valor.partition("=")
                chaves[chave.lower()] = conteudo if igual else "true"
            elif argumento == "--config-env":
                chaves[valor.split("=", 1)[0].lower()] = ""
            indice += 2
        elif argumento.startswith("-"):
            indice += 1
        else:
            return argumento, args[indice + 1 :], chaves
    return "", [], chaves


def _argumentos(
    resto: list[str], curtas_com_valor: str = ""
) -> tuple[set[str], list[str], list[str]]:
    """Separa (opções, posicionais, o que vem depois de `--`).

    As opções saem sem o valor: `--force-with-lease=x` vira `--force-with-lease`,
    e `-am texto` vira `-a` e `-m`. O valor de uma opção não entra em nenhuma das
    listas: é assim que a mensagem de um commit nunca bloqueia.
    """
    opcoes: set[str] = set()
    posicionais: list[str] = []
    indice = 0
    while indice < len(resto):
        argumento = resto[indice]
        indice += 1
        if argumento == "--":
            return opcoes, posicionais, resto[indice:]
        if argumento.startswith("--"):
            nome = argumento.split("=", 1)[0]
            opcoes.add(nome)
            if "=" not in argumento and nome in _GIT_LONGAS_COM_VALOR:
                indice += 1
        elif argumento.startswith("-") and len(argumento) > 1:
            for lugar, letra in enumerate(argumento[1:], start=1):
                opcoes.add(f"-{letra}")
                if letra in curtas_com_valor:
                    if lugar == len(argumento) - 1:
                        indice += 1  # o valor é a palavra seguinte
                    break  # senão, o valor é o resto desta palavra
        else:
            posicionais.append(argumento)
    return opcoes, posicionais, []


def _tem(opcoes: set[str], nome: str, minimo: int = 3) -> bool:
    """Alguma opção é `nome` ou uma abreviação dele com `minimo` letras ou mais?

    O git e os programas que usam o `getopt` aceitam a opção longa abreviada até
    onde ela não se confunde com outra: `git reset --h` vale por `--hard`. O
    mínimo padrão é `--` e uma letra. A abreviação que se confunde com outra
    opção também conta: o programa a recusa, e bloqueá-la não custa nada. O
    mínimo só é maior quando o começo do nome é outra opção (`--force` em
    `--force-create`).
    """
    return any(nome.startswith(opcao) and len(opcao) >= minimo for opcao in opcoes)


def _valores(
    resto: list[str], curtas: str, longas: Mapping[str, int] | None = None, outras: str = ""
) -> list[str]:
    """Os valores dados às opções pedidas, colados a elas ou na palavra seguinte.

    `curtas` são as letras (`-B nome`, `-Bnome`, `-qB nome`) e `longas`, os nomes
    com o mínimo de letras da abreviação (`--orphan nome`, `--orphan=nome`).
    `outras` são letras que também levam valor e não foram pedidas: em `-bB`, o
    `B` é o valor do `-b`. Para no `--`.
    """
    valores: list[str] = []
    for indice, argumento in enumerate(resto):
        seguinte = resto[indice + 1 : indice + 2]
        if argumento == "--":
            break
        if argumento.startswith("--"):
            nome, igual, valor = argumento.partition("=")
            if any(_tem({nome}, longa, minimo) for longa, minimo in (longas or {}).items()):
                valores += [valor] if igual else seguinte
        elif argumento.startswith("-"):
            for lugar, letra in enumerate(argumento[1:], start=1):
                if letra in curtas:
                    valores += [argumento[lugar + 1 :]] if lugar + 1 < len(argumento) else seguinte
                if letra in curtas or letra in outras:
                    break
    return valores


# --------------------------------------------------------------------------
# O que a guarda sabe enquanto lê um comando
# --------------------------------------------------------------------------


@dataclass
class _Contexto:
    """A configuração e o que os trechos anteriores do mesmo comando mudaram."""

    ramo: str  # ramo em que o trecho roda ("" = não se sabe)
    raiz: str  # raiz do repositório, com "/"
    protegidos: list[str]
    descartaveis: list[str]
    de_trabalho: list[str]
    de_mesclar: list[list[str]]
    pasta: str = ""  # pasta em que o trecho é avaliado, a partir da raiz ("" = a própria raiz)
    # As pastas em que o trecho pode rodar. São mais de uma quando não dá para saber se um `cd`
    # deu certo: o trecho é avaliado em cada uma, e basta uma delas para bloquear.
    pastas: list[str] = field(default_factory=lambda: [""])
    se_falhar: list[str] | None = None  # depois de `cd X ||`: as pastas, se o `cd` deu certo
    voltam: list[str] | None = None  # depois de `cd X &&`: as pastas de antes, se o `cd` falhou
    no_cano: bool = False  # o trecho recebe a saída de outro por `|` e roda num subshell
    anterior: str = ""  # `&&` ou `||`, se o trecho vem depois de um deles: ele pode nem rodar
    cd_em_duvida: bool = False  # algum `cd` do comando pode não ter valido para o que veio depois
    temporarias: set[str] = field(default_factory=set)  # variáveis que receberam `$(mktemp)`
    baixados: set[str] = field(default_factory=set)  # arquivos que um baixador gravou
    movidos: set[str] = field(default_factory=set)  # destinos de `mv`
    nivel: int = 0

    def interno(self) -> _Contexto:
        """Contexto de um comando de dentro (`$( )`, `sh -c`): herda o estado e não o devolve."""
        return dataclasses.replace(
            self,
            temporarias=set(self.temporarias),
            baixados=set(self.baixados),
            movidos=set(self.movidos),
            pastas=list(self.pastas),
            se_falhar=None,
            voltam=None,
            no_cano=False,
            anterior="",
            nivel=self.nivel + 1,
        )


def _contexto(ramo: str, config: Mapping[str, object], raiz: Path | str) -> _Contexto:
    de_mesclar = []
    for comando in lista_de_textos(config, "comandos_de_mesclar"):
        partes = comando.split()
        de_mesclar.append(partes)
        if not partes or any(aspa in comando for aspa in "'\"`"):
            # Na dúvida, a guarda fecha: a entrada que não casaria com nada liberaria o merge.
            raise ErroDeUso(
                f"a entrada {comando!r} de `comandos_de_mesclar`, no pyproject.toml, está vazia ou "
                "tem aspas: escreva as palavras do comando separadas por espaço, sem aspas"
            )
    return _Contexto(
        ramo=ramo,
        raiz=posixpath.normpath(str(raiz).replace("\\", "/")),
        protegidos=lista_de_textos(config, "ramos_protegidos"),
        descartaveis=lista_de_textos(config, "pastas_descartaveis"),
        de_trabalho=lista_de_textos(config, "pastas_de_trabalho"),
        de_mesclar=de_mesclar,
    )


def _caminho_em(alvo: str, pasta: str, raiz: str) -> str:
    """O alvo, visto de `pasta`, como caminho normalizado a partir da raiz quando fica nela."""
    caminho = alvo.replace("\\", "/")
    if caminho.startswith(_RAIZ_DO_GIT):  # o que `$(git rev-parse --show-toplevel)` devolve
        caminho = raiz + caminho[len(_RAIZ_DO_GIT) :]
    solto = caminho.startswith(("/", "~", "$", "%")) or _RE_UNIDADE.match(caminho)
    if pasta and not solto:
        caminho = posixpath.join(pasta, caminho)
    normal = posixpath.normpath(caminho) if caminho else "."
    if normal == raiz:
        return "."
    return normal.removeprefix(f"{raiz}/")


def _caminho(alvo: str, ctx: _Contexto) -> str:
    """O alvo como caminho normalizado, na pasta em que o trecho está sendo avaliado."""
    return _caminho_em(alvo, ctx.pasta, ctx.raiz)


# --------------------------------------------------------------------------
# Regras
# --------------------------------------------------------------------------

_SEM_FORCAR = "traga o ramo remoto por merge (`git pull --no-rebase`) e envie de novo, sem forçar"
_ENVIE_O_RAMO = "envie o ramo da sessão (`git push -u origin <ramo da sessão>`) e abra o PR"
_USE_UM_RAMO = (
    "leve as alterações para um ramo próprio com `git switch -c <ramo>` e trabalhe nele. A skill "
    "`sessao` abre o ramo e o log"
)
_CONSERTE = (
    "conserte o que o gancho apontou. Se o gancho errou, registre no log da sessão e proponha o "
    "ajuste (docs/processo/guard-rails.md)"
)
_SO_A_PEDIDO = (
    "os ganchos são os de `tools/ganchos.py`, e só mudam a pedido da pessoa responsável. Para "
    "reinstalar os que faltam, `uv run python tools/ganchos.py instalar`"
)
_ILEGIVEL = (
    f"o comando tem mais de {_NIVEL_MAXIMO} comandos uns dentro dos outros (`$( )`, `sh -c`), e a "
    "guarda não lê tão fundo. Divida o comando em comandos menores"
)


def _historico(motivo: str, alternativa: str) -> Bloqueio:
    return Bloqueio("reescrita-de-historico", motivo, alternativa)


def _perda(motivo: str, alternativa: str) -> Bloqueio:
    return Bloqueio("perda-de-trabalho", motivo, alternativa)


def _protegido(motivo: str, alternativa: str) -> Bloqueio:
    return Bloqueio("ramo-protegido", motivo, alternativa)


def _contorno(motivo: str, alternativa: str = _CONSERTE) -> Bloqueio:
    return Bloqueio("contorno-das-protecoes", motivo, alternativa)


def _apagar(motivo: str, alternativa: str) -> Bloqueio:
    return Bloqueio("apagar-em-massa", motivo, alternativa)


def _ramo_de(referencia: str) -> str:
    """Nome do ramo de uma referência: sem o `+` de forçar e sem `refs/heads/`."""
    nome = referencia.removeprefix("+")
    return nome.removeprefix("refs/heads/").removeprefix("heads/")


def _push(
    opcoes: set[str], posicionais: list[str], chaves: Mapping[str, str], ctx: _Contexto
) -> Bloqueio | None:
    if opcoes & {"-n", "--dry-run"}:
        return None  # ensaio: o git mostra o que enviaria e não envia
    destinos = posicionais[1:]  # o primeiro posicional é o repositório remoto
    # O destino também pode vir da configuração passada no próprio comando.
    destinos += [v for chave, v in chaves.items() if re.fullmatch(r"remote\..+\.push", chave)]
    forcado = "-f" in opcoes or any(
        _tem(opcoes, nome) for nome in ("--force-with-lease", "--force-if-includes")
    )
    if forcado or any(destino.startswith("+") for destino in destinos):
        return _historico(
            "o envio forçado troca o histórico do servidor pelo local e apaga os commits que "
            "outras sessões já enviaram",
            _SEM_FORCAR,
        )
    todos = [nome for nome in ("--all", "--mirror", "--branches") if _tem(opcoes, nome)]
    if todos:
        return _protegido(
            f"`{todos[0]}` envia todos os ramos de uma vez, inclusive os protegidos", _ENVIE_O_RAMO
        )
    for destino in destinos:
        alvo = destino.rpartition(":")[2]
        if alvo in ("HEAD", "@"):
            alvo = ctx.ramo
        alvo = _ramo_de(alvo)
        if alvo in ctx.protegidos or "*" in alvo:
            return _protegido(
                f"o envio mudaria o ramo protegido `{alvo}`, que só muda por PR mesclado pela "
                "pessoa responsável",
                _ENVIE_O_RAMO,
            )
    if not destinos and ctx.ramo in ctx.protegidos and "--tags" not in opcoes:
        return _protegido(
            f"sem destino, o envio vai para o ramo atual, `{ctx.ramo}`, que é protegido",
            _ENVIE_O_RAMO,
        )
    apaga = "-d" in opcoes or _tem(opcoes, "--delete") or _tem(opcoes, "--prune")
    if apaga or any(destino.startswith(":") for destino in destinos):
        return _perda(
            "o comando apaga ramo ou etiqueta no servidor, e isso não se desfaz daqui",
            "peça a confirmação da pessoa responsável, com o nome do que seria apagado e o "
            "motivo (docs/processo/guard-rails.md, seção 3). Com a confirmação, é ela quem roda "
            "o comando",
        )
    return None


def _chave_dos_ganchos(chave: str) -> bool:
    """A chave de configuração do git muda de onde vêm os ganchos?"""
    return chave in ("core.hookspath", "include.path") or chave.startswith("includeif.")


def _e_tudo(alvo: str) -> bool:
    """O pathspec do git quer dizer "tudo"? (`.`, `./*`, `:/`, `:(top)`...)"""
    resto = alvo
    if resto.startswith(":("):
        magia, fecha, resto = resto[2:].partition(")")
        if not fecha or "exclude" in magia:
            return False
    elif resto.startswith((":!", ":^")):
        return False
    elif resto.startswith(":/"):
        resto = resto[2:]
    return posixpath.normpath(resto or ".") in (".", "*", "**", "**/*")


def _do_remoto(referencia: str, ramo: str) -> bool:
    """A referência é o mesmo ramo, no remoto? (`origin/main`, `@{u}`)"""
    if referencia in ("@{u}", "@{upstream}", f"{ramo}@{{u}}", f"{ramo}@{{upstream}}"):
        return True
    remoto, barra, nome = referencia.removeprefix("refs/remotes/").partition("/")
    return bool(remoto and barra) and nome == ramo


def _move_o_protegido(
    subcomando: str, resto: list[str], opcoes: set[str], posicionais: list[str], ctx: _Contexto
) -> str:
    """Nome do ramo protegido que o comando criaria de novo ou moveria, de qualquer ramo.

    `posicionais` traz também o que vem depois de `--`: no `git branch`, são nomes de ramo.
    """
    forca = "-f" in opcoes or _tem(opcoes, "--force")
    candidatos: list[str] = []
    if subcomando == "branch":
        # `-M` e `-C` são `--move` e `--copy` com `--force`: o último nome é o ramo de destino.
        para_outro = any(_tem(opcoes, nome) for nome in ("--move", "--copy"))
        if opcoes & {"-M", "-C"} or (forca and (para_outro or opcoes & {"-m", "-c"})):
            candidatos = [*posicionais[:1], *posicionais[-1:]]
        elif forca:
            candidatos = posicionais[:1]
    elif subcomando in ("checkout", "switch"):
        recria, cria = ("B", "b") if subcomando == "checkout" else ("C", "c")
        candidatos = _valores(resto, recria, _RECRIAM_RAMO, outras=cria)
    elif subcomando == "worktree" and posicionais[:1] == ["add"]:
        candidatos = _valores(resto, "B", outras="b")
    elif subcomando == "update-ref":
        candidatos = [_ramo_de(posicional) for posicional in posicionais[:1]]
    elif subcomando == "fetch":
        for referencia in posicionais[1:]:
            origem, dois_pontos, destino = referencia.rpartition(":")
            de_fora = posicionais[0] != "." and _ramo_de(origem) == _ramo_de(destino)
            if dois_pontos and not (de_fora and not origem.startswith("+")):
                candidatos.append(_ramo_de(destino))
    return next((nome for nome in candidatos if nome in ctx.protegidos), "")


def _git(args: list[str], ctx: _Contexto) -> Bloqueio | None:
    subcomando, resto, chaves = _subcomando(args)
    apelido = chaves.get(f"alias.{subcomando.lower()}")
    if apelido:  # o apelido definido no próprio comando vale pelo que ele manda rodar
        if apelido.startswith("!"):
            return _avaliar(f"{apelido[1:]} {shlex.join(resto)}", ctx.interno())
        return _git([*apelido.split(), *resto], ctx)
    opcoes, posicionais, caminhos = _argumentos(resto, _GIT_CURTAS_COM_VALOR.get(subcomando, ""))
    ramo, protegidos = ctx.ramo, ctx.protegidos
    alvos = [*posicionais, *caminhos]
    # O comando que o git roda: `git submodule foreach <texto>` e `git bisect run <comando>`.
    verbo = {"submodule": "foreach", "bisect": "run"}.get(subcomando, "")
    if verbo and verbo in resto:
        rodado = resto[resto.index(verbo) + 1 :]
        while rodado[:1] and rodado[0].startswith("-"):
            rodado = rodado[1:]
        # O `foreach` entrega o texto a um shell, e o `run` roda o programa com os argumentos.
        texto = " ".join(rodado) if verbo == "foreach" else shlex.join(rodado)
        bloqueio = _avaliar(texto, ctx.interno())
        if bloqueio:
            return bloqueio

    # Contorno das proteções.
    if any(_chave_dos_ganchos(chave) for chave in chaves):
        return _contorno(
            "a configuração passada no comando (`core.hooksPath`, `include.path`) troca os "
            "ganchos instalados por outros, ou por nenhum"
        )
    # `--no-v` é o mínimo: antes disso, a abreviação serve a qualquer opção com `--no-`.
    if _tem(opcoes, "--no-verify", 6) or (subcomando == "commit" and "-n" in opcoes):
        return _contorno("a opção pula os ganchos, que são as verificações deste repositório")
    so_le = any(opcao.startswith("--get") or opcao in ("-l", "--list") for opcao in opcoes)
    so_le = so_le or posicionais[:1] in (["get"], ["list"])
    muda_os_ganchos = any(_chave_dos_ganchos(posicional.lower()) for posicional in posicionais)
    if subcomando == "config" and muda_os_ganchos and not so_le:
        return _contorno(
            "mudar `core.hooksPath` ou `include.path` troca os ganchos instalados por outros, ou "
            "por nenhum",
            "para só ler o valor, use `git config --get core.hooksPath`. A pasta dos ganchos só "
            "muda a pedido da pessoa responsável",
        )
    # A seção inteira (`core`, `include`) e o arquivo aberto no editor levam a chave junto.
    mexe_na_secao = posicionais[:1] in (["remove-section"], ["rename-section"]) or any(
        _tem(opcoes, nome) for nome in ("--remove-section", "--rename-section")
    )
    secoes = {posicional.lower().split(".")[0] for posicional in posicionais}
    da_secao = bool(secoes & {"core", "include", "includeif"})
    edita = "-e" in opcoes or _tem(opcoes, "--edit") or posicionais[:1] == ["edit"]
    if subcomando == "config" and (edita or (mexe_na_secao and da_secao)):
        return _contorno(
            "o comando mexe na seção da configuração do git que diz de onde vêm os ganchos "
            "(`core.hooksPath`, `include.path`), ou abre o arquivo inteiro para edição",
            "mude a chave que você quer pelo nome (`git config <chave> <valor>`) e leia com "
            "`git config --get <chave>`. A pasta dos ganchos só muda a pedido da pessoa "
            "responsável",
        )

    # Reescrita de histórico.
    if subcomando in ("push", "send-pack"):
        return _push(opcoes, posicionais, chaves, ctx)
    if subcomando == "rebase" and not opcoes & {"--abort", "--quit"}:
        return _historico(
            "o rebase reescreve commits: quem já os recebeu fica com outro histórico, e o envio "
            "seguinte só passaria forçado",
            "para trazer outro ramo, `git merge <ramo>`. Para desfazer um commit, "
            "`git revert <commit>`",
        )
    com_rebase = "-r" in opcoes or chaves.get("pull.rebase", "false") not in _FALSO_NO_GIT
    for argumento in resto:
        opcao, _, valor = argumento.partition("=")
        if _tem({opcao}, "--rebase"):
            com_rebase = valor not in _FALSO_NO_GIT
    if subcomando == "pull" and com_rebase:
        return _historico(
            "`git pull` com rebase reescreve os commits locais",
            "use `git pull --no-rebase`, que traz o ramo remoto por merge",
        )
    if subcomando in ("filter-branch", "filter-repo"):
        return _historico(
            f"`git {subcomando}` reescreve o histórico inteiro do repositório",
            "diga à pessoa responsável o que precisa sair do histórico. Se foi um segredo, o "
            "primeiro passo é trocá-lo",
        )

    # Perda de trabalho.
    forca = "-f" in opcoes or _tem(opcoes, "--force")
    if subcomando == "reset" and _tem(opcoes, "--hard"):
        return _perda(
            "`git reset --hard` descarta as alterações sem commit e não deixa registro",
            "guarde as alterações com `git stash` ou faça um commit. Para desfazer um commit, "
            "`git revert <commit>`",
        )
    sem_pedir_forca = chaves.get("clean.requireforce", "true") in _FALSO_NO_GIT
    if subcomando == "clean" and (forca or sem_pedir_forca) and not opcoes & {"-n", "--dry-run"}:
        return _perda(
            "`git clean` com `-f` apaga arquivos que o git não acompanha e não recupera",
            "rode `git clean -n` para ver a lista e apague pelo nome só o que conferiu",
        )
    descarta_tudo = any(_e_tudo(alvo) for alvo in alvos)
    na_pasta = "-W" in opcoes or _tem(opcoes, "--worktree")
    so_tira_do_indice = bool(opcoes & {"--staged", "-S"}) and not na_pasta
    sobrescreve_tudo = (
        subcomando == "checkout-index" and forca and ("-a" in opcoes or _tem(opcoes, "--all"))
    )
    if (
        (subcomando == "checkout" and descarta_tudo)
        or (subcomando == "restore" and descarta_tudo and not so_tira_do_indice)
        or sobrescreve_tudo
        or (subcomando == "read-tree" and _tem(opcoes, "--reset"))
    ):
        return _perda(
            "o comando descarta todas as alterações sem commit da pasta",
            "restaure arquivo por arquivo (`git restore <arquivo>`) ou guarde tudo com `git stash`",
        )
    if subcomando in ("checkout", "switch") and (forca or _tem(opcoes, "--discard-changes")):
        return _perda(
            "a troca de ramo forçada descarta as alterações sem commit",
            "faça um commit ou guarde as alterações com `git stash` antes de trocar de ramo",
        )
    apaga = "-d" in opcoes or _tem(opcoes, "--delete")
    if subcomando == "branch" and ("-D" in opcoes or (apaga and forca)):
        return _perda(
            "`git branch -D` apaga o ramo mesmo sem merge, e os commits dele ficam sem referência",
            "`git branch -d <ramo>` só apaga o que já foi mesclado. O resto fica para a pessoa "
            "responsável",
        )
    if subcomando == "tag" and apaga:
        return _perda(
            "apagar uma etiqueta remove um ponto de referência do histórico",
            "peça à pessoa responsável, com o nome da etiqueta e o motivo",
        )
    if subcomando == "stash" and posicionais[:1] in (["drop"], ["clear"]):
        return _perda(
            f"`git stash {posicionais[0]}` apaga trabalho guardado, sem volta",
            "veja o que há com `git stash list` e recupere com `git stash apply`",
        )

    # Ramo protegido.
    movido = _move_o_protegido(subcomando, resto, opcoes, alvos, ctx)
    if movido:
        return _protegido(
            f"o comando move o ramo protegido `{movido}` sem PR: ele só muda por PR mesclado pela "
            "pessoa responsável",
            f"para atualizar o ramo local, `git switch {movido}` e `git pull --ff-only`. Para "
            "trabalhar, abra um ramo próprio com `git switch -c <ramo>`",
        )
    if subcomando == "update-ref" and apaga:
        return _perda(
            "`git update-ref -d` apaga a referência, e os commits dela ficam soltos",
            "`git branch -d <ramo>` só apaga o que já foi mesclado. O resto fica para a pessoa "
            "responsável",
        )
    if ramo not in protegidos:
        return None
    em_curso = bool(opcoes & {"--abort", "--quit"})
    if subcomando == "commit" or (
        subcomando in ("cherry-pick", "revert", "am") and not (em_curso or "--skip" in opcoes)
    ):
        return _protegido(
            f"o ramo `{ramo}` é protegido, e `git {subcomando}` criaria um commit nele: ele só "
            "muda por PR mesclado pela pessoa responsável",
            _USE_UM_RAMO,
        )
    # Só avançar o ramo até o remoto dele (sem nome, o git usa o remoto que o ramo acompanha).
    so_avanca = "--ff-only" in opcoes and all(_do_remoto(p, ramo) for p in posicionais)
    if subcomando == "merge" and not em_curso and not so_avanca:
        return _protegido(
            f"o merge no ramo protegido `{ramo}` é feito pela pessoa responsável, no PR",
            "deixe o PR pronto e avise. Para atualizar o ramo local, use `git pull --ff-only`",
        )
    de_outro = [p for p in posicionais[1:] if _ramo_de(p.partition(":")[0]) != ramo]
    if subcomando == "pull" and de_outro:
        return _protegido(
            f"o `git pull` traria `{de_outro[0]}` para o ramo protegido `{ramo}`, e esse merge é "
            "feito pela pessoa responsável, no PR",
            "deixe o PR pronto e avise. Para atualizar o ramo local, use `git pull --ff-only`",
        )
    return None


def _ramo_depois(nome: str, args: list[str], ctx: _Contexto) -> str:
    """Ramo em que o próximo trecho roda: muda depois de `git switch` e de `git checkout`."""
    ramo = ctx.ramo
    if nome != "git":
        return ramo
    subcomando, resto, _ = _subcomando(args)
    opcoes, posicionais, caminhos = _argumentos(resto, _GIT_CURTAS_COM_VALOR.get(subcomando, ""))
    if subcomando == "branch":
        # `git branch -m <novo>` e `git branch -m <este> <novo>` trocam o nome do ramo atual.
        nomes = [*posicionais, *caminhos]
        troca_o_nome = bool(opcoes & {"-m", "-M"}) or _tem(opcoes, "--move")
        do_atual = len(nomes) == 1 or (len(nomes) == 2 and nomes[0] == ramo)
        return nomes[-1] if troca_o_nome and do_atual else ramo
    if subcomando not in ("switch", "checkout"):
        return ramo
    criados = _valores(resto, "bB" if subcomando == "checkout" else "cC", _CRIAM_RAMO)
    if criados:
        return criados[-1]  # `-b nome`, `-bnome`, `--orphan nome`: o ramo novo é o atual
    if not posicionais:
        return ramo
    if posicionais[0] == "-" or opcoes & {"-d", "--detach"}:
        return ""  # volta ao ramo anterior ou solta o HEAD: a guarda não sabe qual é
    if subcomando == "checkout" and (caminhos or len(posicionais) > 1):
        return ramo  # restaura arquivos, não troca de ramo
    if subcomando == "checkout" and _existe(posicionais[0], ctx):
        return ramo  # `git checkout <arquivo>` restaura o arquivo, e o ramo segue o mesmo
    return posicionais[0]


def _existe(alvo: str, ctx: _Contexto) -> bool:
    """O alvo existe, visto de alguma das pastas em que o trecho pode rodar? (só olha, não abre)"""
    for pasta in ctx.pastas:
        caminho = _caminho_em(alvo, pasta, ctx.raiz)
        if caminho.startswith(("~", "$", "%")):
            continue
        try:
            if Path(ctx.raiz, caminho).exists():
                return True
        except (OSError, ValueError):
            continue
    return False


def _e_pasta(caminho: str, raiz: str) -> bool:
    """O caminho (como o `_caminho_em` devolve) é uma pasta que existe? (só olha)"""
    if caminho.startswith(("~", "$", "%")):
        return False
    try:
        return Path(raiz, caminho or ".").is_dir()
    except (OSError, ValueError):
        return False


def _juntas(*listas: list[str]) -> list[str]:
    """As pastas das listas, sem repetir. Acima do teto, erro de uso: a guarda não chuta."""
    pastas = list(dict.fromkeys(itertools.chain(*listas)))
    if len(pastas) > _PASTAS_POSSIVEIS:
        raise ErroDeUso(
            "o comando muda de pasta várias vezes, para pastas que ainda não existem, e a guarda "
            "não sabe em que pasta o resto roda. Divida-o em comandos menores, ou use caminhos a "
            "partir da raiz no lugar do `cd`"
        )
    return pastas


def _muda_de_pasta(ctx: _Contexto, trecho: Trecho, leitura: _Leitura) -> None:
    """Depois de um `cd`, guarda em que pastas os trechos seguintes podem rodar.

    Se a pasta existe agora e o `cd` roda sempre, ele vale. Se não, só vale com
    certeza para o que depende dele: os trechos ligados por `&&` (`_avaliar`
    devolve as pastas de antes quando essa sequência acaba). Com `;` e na linha
    seguinte, o comando roda mesmo que o `cd` falhe, e ficam as duas pastas, a
    nova e a de antes. Com `||`, o trecho seguinte só roda se o `cd` falhou (na
    pasta de antes), e depois dele ficam as duas, a não ser que ele saia do
    shell (`cd x || exit 1`; o `return` fora de função não sai). Num cano ou com
    `&`, o `cd` roda num subshell e a pasta não muda. O `cd` que vem depois de
    um `||` pode ser pulado sem parar o comando: ficam sempre as duas pastas.
    """
    nome, args = leitura.nome, leitura.args
    no_subshell = ctx.no_cano or trecho.liga in ("|", "|&", "&")
    if ctx.se_falhar is not None:
        novas, ctx.se_falhar = ctx.se_falhar, None
        sai = nome == "exit" and not no_subshell
        ctx.pastas = novas if sai else _juntas(ctx.pastas, novas)
    if nome == "popd":
        ctx.pastas = [_PASTA_DESCONHECIDA]
    if nome not in _MUDAM_DE_PASTA:
        return
    if no_subshell:
        ctx.cd_em_duvida = True
        return
    posicionais = [argumento for argumento in args if not argumento.startswith("-")]
    novas = []
    for pasta in ctx.pastas:
        destino = _caminho_em(posicionais[0], pasta, ctx.raiz) if posicionais else "~"
        novas.append(_PASTA_DESCONHECIDA if "-" in args[:1] else "" if destino == "." else destino)
    novas = _juntas(novas)
    # Depois de `&&` ou de `||`, o próprio `cd` pode nem rodar: a pasta existir não basta. E
    # depois de `||`, o que vem a seguir roda também quando ele é pulado (`a || cd x && b`).
    certo = not ctx.anterior and all(_e_pasta(nova, ctx.raiz) for nova in novas)
    if ctx.anterior == "||":
        ctx.pastas = _juntas(novas, ctx.pastas)
        ctx.cd_em_duvida = True
    elif trecho.liga == "||":
        ctx.se_falhar = novas
        ctx.cd_em_duvida = True
    elif certo:
        ctx.pastas = novas
    elif trecho.liga == "&&":
        ctx.voltam = _juntas(ctx.voltam or [], ctx.pastas)
        ctx.pastas = novas
    else:
        ctx.pastas = _juntas(novas, ctx.pastas)
        ctx.cd_em_duvida = True


def _em_ordem(esperadas: list[str], args: list[str]) -> bool:
    """Os argumentos trazem as palavras esperadas, nesta ordem, só com opções entre elas?

    A palavra logo depois de uma opção pode ser o valor dela (`-R dono/repo`) e
    não desfaz a sequência. Qualquer outra palavra é outro comando.
    """
    achadas = 0
    depois_de_opcao = False
    for argumento in args:
        if achadas == len(esperadas):
            break
        if argumento.startswith("-") and len(argumento) > 1:
            depois_de_opcao = "=" not in argumento
        elif argumento == esperadas[achadas]:
            achadas += 1
            depois_de_opcao = False
        elif depois_de_opcao:
            depois_de_opcao = False
        else:
            return False
    return achadas == len(esperadas)


def _mescla_pela_api(args: list[str]) -> bool:
    """`<programa> api ... /merge` com método que altera: o mesmo que mesclar o PR."""
    if not _em_ordem(["api"], args):
        return False
    metodo = ""
    campos = False
    termina_em_merge = False
    for indice, argumento in enumerate(args):
        colado = _valor_colado(argumento, ("-X", "--method"))
        if colado is not None:
            metodo = (colado or " ".join(args[indice + 1 : indice + 2])).upper()
        elif argumento.split("=", 1)[0] in ("-f", "-F", "--field", "--raw-field", "--input"):
            campos = True
        elif not argumento.startswith("-"):
            caminho = argumento.split("?", 1)[0].rstrip("/")
            termina_em_merge = termina_em_merge or caminho.endswith("/merge")
    return termina_em_merge and (metodo or ("POST" if campos else "GET")) not in ("GET", "HEAD")


def _mescla_pr(nome: str, args: list[str], ctx: _Contexto) -> Bloqueio | None:
    for partes in ctx.de_mesclar:
        if _nome(partes[0]) != nome:
            continue
        pela_api = _mescla_pela_api(args)
        if pela_api or _em_ordem(partes[1:], args):
            comando = f"{nome} api .../merge" if pela_api else " ".join(partes)
            return Bloqueio(
                "mesclar-pr",
                f"`{comando}` mescla um PR, e quem mescla é a pessoa responsável, depois de "
                "revisar",
                "tire o PR do rascunho, diga na conversa o que foi verificado e espere",
            )
    return None


def _raizes_do_temporario() -> set[str]:
    """Pastas temporárias do sistema, em minúsculas e sem a barra do fim."""
    daqui = tempfile.gettempdir().replace("\\", "/")
    return {raiz.rstrip("/").lower() for raiz in ("/tmp", "/var/tmp", "/private/tmp", daqui)}


def _com_nome(caminho: str) -> bool:
    """O caminho, dentro de uma pasta, aponta algo pelo nome? (e não a pasta, nem tudo nela)"""
    partes = posixpath.normpath(caminho or ".").split("/")
    primeira = partes[0]
    if any(".." in parte for parte in partes) or primeira.startswith(("[", "$", "`")):
        return False  # sai da pasta, ou começa por algo que pode dar em nada (`tmp/$NOME`)
    return bool(re.sub(r"[*?.{},]", "", primeira))


def _descartavel(alvo: str, ctx: _Contexto) -> bool:
    """O alvo pode ser apagado inteiro, sem perda?

    Pode o que fica dentro do repositório numa pasta de `pastas_descartaveis`, a
    subpasta com nome de uma pasta de `pastas_de_trabalho`, o que tem nome
    dentro da pasta temporária do sistema e a pasta que o próprio comando criou
    com `mktemp`. O nome de uma lista só vale em caminho de dentro do
    repositório: `~/build` e `/outro/projeto/build` não são descartáveis.
    """
    bruto = alvo.replace("\\", "/")
    for variavel in _VARIAVEIS_DE_TEMPORARIO:
        if bruto.startswith(f"{variavel}/"):
            return _com_nome(bruto[len(variavel) + 1 :])
    for variavel in ctx.temporarias:
        for forma in (f"${variavel}", f"${{{variavel}}}"):
            if bruto.rstrip("/") == forma:
                return True
            if bruto.startswith(f"{forma}/"):
                return _com_nome(bruto[len(forma) + 1 :])
    caminho = _caminho(alvo, ctx)
    partes = caminho.split("/")
    for movido in ctx.movidos:  # o que um `mv` do mesmo comando acabou de pôr ali
        if f"{caminho}/".startswith(f"{movido}/") or movido.startswith(f"{caminho}/"):
            return False
    if any(".." in parte for parte in partes):
        return False  # sai da pasta (o `..` pode vir dentro de chaves: `build/{..,x}`)
    if caminho.startswith("/") or _RE_UNIDADE.match(caminho):
        minusculo = caminho.lower()
        for raiz in _raizes_do_temporario():
            if minusculo.startswith(f"{raiz}/"):
                return _com_nome(caminho[len(raiz) + 1 :])
        return False
    if caminho.startswith(("~", "$", "%")):
        return False  # a pasta pessoal, ou uma variável que a guarda não conhece
    if any(fnmatch.fnmatchcase(parte, nome) for parte in partes for nome in ctx.descartaveis):
        return True
    return partes[0] in ctx.de_trabalho and len(partes) > 1 and _com_nome(partes[1])


def _apaga_em_massa(leitura: _Leitura, ctx: _Contexto) -> Bloqueio | None:
    nome, args = leitura.nome, leitura.args
    if nome not in _REMOVEDORES:
        return None
    recursivo = False
    alvos: list[str] = []
    so_alvos = False
    for argumento in args:
        chave_do_windows = nome != "rm" and re.fullmatch(r"/[A-Za-z]", argumento)
        if so_alvos or not (argumento.startswith("-") or chave_do_windows):
            alvos.append(argumento)
        elif argumento == "--":
            so_alvos = True
        elif argumento.startswith("--"):
            recursivo = recursivo or _tem({argumento}, "--recursive")
        else:
            letras = r"-[A-Za-z]+" if nome == "rm" else r"-[rRfivIdP]+"
            agrupadas = re.fullmatch(letras, argumento) and set(argumento) & {"r", "R"}
            do_windows = argumento.lower() == "/s" or _tem({argumento.lower()}, "-recurse", 2)
            recursivo = recursivo or bool(agrupadas) or (nome != "rm" and do_windows)
    if not recursivo:
        return None
    fora = [alvo for alvo in alvos if not _descartavel(alvo, ctx)]
    if "xargs" in leitura.antes and not alvos:
        fora = ["o que chegar pela entrada"]
    if not fora:
        return None
    return _apagar(
        f"a remoção recursiva de `{fora[0]}` apaga uma pasta inteira, fora das pastas que se "
        "recriam (`pastas_descartaveis`, no pyproject.toml), das subpastas das pastas de "
        "trabalho (`pastas_de_trabalho`) e da pasta temporária do sistema",
        "se o conteúdo é versionado, use `git rm -r <pasta>` e faça o commit, que guarda a "
        "volta. Se não é, mostre o comando exato à pessoa responsável e deixe que ela o rode",
    )


def _sincroniza_apagando(nome: str, args: list[str], ctx: _Contexto) -> Bloqueio | None:
    """`rsync --delete`: apaga no destino tudo o que não está na origem."""
    if nome != "rsync" or not any(argumento.startswith("--del") for argumento in args):
        return None
    ensaio = any(a == "--dry-run" or re.fullmatch(r"-[A-Za-z]*n[A-Za-z]*", a) for a in args)
    posicionais = [argumento for argumento in args if not argumento.startswith("-")]
    if ensaio or len(posicionais) < 2 or _descartavel(posicionais[-1], ctx):
        return None
    return _apagar(
        f"o `rsync` com `--delete` apaga em `{posicionais[-1]}` tudo o que não está na origem",
        "rode com `--dry-run` para ver o que sairia e mostre o comando à pessoa responsável, ou "
        "copie sem `--delete`",
    )


def _e_segredo(palavra: str) -> bool:
    """A palavra cita o `.env`, uma variante dele ou um curinga que casa com um dos dois?"""
    for pedaco in re.split(r"[=:@,;]", palavra.replace("\\", "/")):
        nome = pedaco.rsplit("/", 1)[-1].lower()
        if nome == ".env" or (nome.startswith(".env.") and nome != ".env.example"):
            return True
        curinga = re.search(r"[*?\[]", nome)
        if curinga and nome.startswith("."):
            fixo = nome[: curinga.start()]  # o que o nome tem de certo, antes do curinga
            if ".env".startswith(fixo) or fixo.startswith(".env."):
                return True
    return False


def _sem_os_padroes(args: list[str]) -> tuple[list[str], bool]:
    """Os argumentos de um buscador, sem o texto procurado que vem em `-e` ou em `--regexp`.

    Devolve também se o padrão veio numa opção (`-e`, `-f`): aí nenhum posicional é
    padrão. O arquivo de padrões de `-f` fica na lista: ele é lido.
    """
    lidos: list[str] = []
    a_parte = False
    indice = 0
    while indice < len(args):
        argumento = args[indice]
        indice += 1
        if argumento == "--regexp" or argumento.startswith("--regexp="):
            a_parte = True
            indice += argumento == "--regexp"
            continue
        if argumento.split("=", 1)[0] == "--file":
            a_parte = True
        elif argumento.startswith("-") and not argumento.startswith("--"):
            # A primeira letra que leva valor fecha o grupo: o resto da palavra é o valor dela.
            com_valor = next((n for n, letra in enumerate(argumento) if letra in "efmABCdD"), 0)
            if com_valor and argumento[com_valor] == "e":
                a_parte = True
                indice += com_valor == len(argumento) - 1  # o padrão é a palavra seguinte
                argumento = argumento[:com_valor]
            elif com_valor and argumento[com_valor] == "f":
                a_parte = True
                lidos.append(argumento[com_valor + 1 :])  # o arquivo de padrões, se veio colado
        lidos.append(argumento)
    return lidos, a_parte


def _arquivos_lidos(nome: str, args: list[str]) -> list[str]:
    """Os argumentos de que o programa pode mostrar, copiar ou carregar o conteúdo."""
    # Com estas opções, o arquivo dá a lista de nomes, e o programa mostra as linhas dele.
    da_lista = any(a.startswith(("--files0-from", "-files0-from", "--fromfile")) for a in args)
    if nome in _NAO_MOSTRAM and not da_lista:
        return []
    if nome == "fd" and not any(
        a.startswith("--exec") or re.fullmatch(r"-[A-Za-z]*[xX][A-Za-z]*", a) for a in args
    ):
        return []  # só mostra os nomes, salvo quando roda um comando para cada achado
    if nome == "git":
        subcomando, resto, _ = _subcomando(args)
        if subcomando in _GIT_NAO_MOSTRA:
            return []
        curtas = _GIT_CURTAS_COM_VALOR.get(subcomando, "")
        opcoes, posicionais, caminhos = _argumentos(resto, curtas)
        if subcomando == "grep" and not opcoes & {"-e", "-f"}:
            posicionais = posicionais[1:]  # o primeiro é o texto procurado
        return [*posicionais, *caminhos]
    # A opção que deixa o arquivo de fora (`--exclude=.env`, `--exclude .env`) não o lê.
    exclui = [argumento.split("=", 1)[0] in _DEIXAM_DE_FORA for argumento in args]
    args = [
        argumento
        for indice, argumento in enumerate(args)
        if not exclui[indice]
        and not (indice and exclui[indice - 1] and "=" not in args[indice - 1])
    ]
    # No buscador, o primeiro argumento é o padrão, salvo se o padrão vem numa opção (`-e`, `-f`).
    padrao_a_parte = False
    if nome in _BUSCADORES:
        args, padrao_a_parte = _sem_os_padroes(args)
    opcoes = [argumento for argumento in args if argumento.startswith("-")]
    posicionais = [argumento for argumento in args if not argumento.startswith("-")]
    if nome in _BUSCADORES and not padrao_a_parte:
        return [*opcoes, *posicionais[1:]]
    para_pasta = any(o == "-t" or o.startswith("--target-directory") for o in opcoes)
    if nome in _COPIADORES and not para_pasta and len(posicionais) > 1:
        return [*opcoes, *posicionais[:-1]]
    return args


def _le_segredo(trecho: Trecho, leitura: _Leitura) -> Bloqueio | None:
    citados = [*_arquivos_lidos(leitura.nome, leitura.args), *leitura.antes, *trecho.entradas]
    segredo = next((palavra for palavra in citados if _e_segredo(palavra)), None)
    if segredo is None:
        return None
    return Bloqueio(
        "segredos",
        f"o comando usa `{segredo}`, que guarda valores de segredos, e o agente não lê, não "
        "exibe, não copia nem carrega segredo",
        "os nomes das variáveis estão no `.env.example`. Para saber se o arquivo existe, "
        "`test -f .env`. Para criá-lo, `cp .env.example .env`. O resto fica com a pessoa "
        "responsável",
    )


def _variavel_de_contorno(nome: str) -> str:
    """Motivo do bloqueio se a variável troca a configuração do git, e com ela os ganchos."""
    if nome in _VARIAVEIS_DE_CONFIGURACAO or nome.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VAL")):
        return (
            f"a variável `{nome}` troca a configuração do git por fora do repositório, e com ela "
            "os ganchos instalados"
        )
    return ""


def _desliga_ganchos(trecho: Trecho, leitura: _Leitura) -> Bloqueio | None:
    """Variável de ambiente que desliga os ganchos: no comando, exportada ou em `$env:`."""
    nomes: list[str] = []
    if leitura.nome:
        nomes += [a.split("=", 1)[0] for a in leitura.antes if _RE_ATRIBUICAO.match(a)]
    argumentos = [a.split("=", 1)[0] for a in leitura.args if not a.startswith(("-", "+"))]
    opcoes = "".join(a for a in leitura.args if a.startswith("-") and not a.startswith("--"))
    if (
        (leitura.nome == "export" and "n" not in opcoes)
        or (leitura.nome in ("declare", "typeset") and "x" in opcoes)
        or leitura.nome in ("set", "setx", "setenv")
    ):
        nomes += argumentos
    for palavra in trecho.palavras:
        do_windows = _RE_VARIAVEL_DO_WINDOWS.match(palavra)
        if do_windows:
            nomes.append(do_windows[1].upper())
    motivo = next((m for m in map(_variavel_de_contorno, nomes) if m), "")
    return _contorno(motivo) if motivo else None


def _executa_a_entrada(nome: str, args: list[str]) -> bool:
    """O programa vai executar como código o que chegar pela entrada padrão?"""
    if nome in _EXECUTAM_SEMPRE:
        return True
    shell = nome in _SHELLS
    if not shell and nome not in _INTERPRETADORES and not _RE_PYTHON.match(nome):
        return False
    return _codigo_do_interpretador(nome, args)[0] in ("", "entrada")


def _codigo_do_interpretador(nome: str, args: list[str]) -> tuple[str, str]:
    """De onde o shell ou o interpretador tira o código: (origem, palavra).

    A origem é "texto" (o código é a palavra: `-c`, `-e`), "arquivo" (a palavra é
    o script), "modulo", "entrada" (a entrada padrão, pedida com `-s` ou `-`) ou
    "" (sem script nem texto: lê a entrada padrão).
    """
    shell = nome in _SHELLS
    if nome in _SHELLS_DO_WINDOWS:
        for indice, argumento in enumerate(args):
            opcao = argumento.lower()
            if opcao == "-c" or (len(opcao) > 3 and "-commandwithargs".startswith(opcao)):
                return "texto", " ".join(args[indice + 1 :])
            if len(opcao) > 1 and "-file".startswith(opcao):
                return "arquivo", " ".join(args[indice + 1 : indice + 2])
        return "", ""
    com_valor = ("-o", "-O", "+o", "+O", "--rcfile", "--init-file") if shell else ("-W", "-X")
    texto = le_a_entrada = False
    indice = 0
    while indice < len(args):
        argumento = args[indice]
        indice += 1
        if argumento in _ENTRADA_PADRAO:
            return "entrada", argumento
        if argumento == "--" or not argumento.startswith(("-", "+")):
            palavra = args[indice] if argumento == "--" and indice < len(args) else argumento
            if argumento == "--" and indice >= len(args):
                break
            return ("texto" if texto else "entrada" if le_a_entrada else "arquivo"), palavra
        if argumento in com_valor:
            indice += 1
        elif argumento.startswith("--"):
            continue
        elif shell:
            texto = texto or (argumento[0] == "-" and "c" in argumento)
            le_a_entrada = le_a_entrada or (argumento[0] == "-" and "s" in argumento)
            if argumento[-1] in "oO":
                indice += 1  # `-eo pipefail`: o valor do `o` é a palavra seguinte
        elif argumento in ("-c", "-e", "-m"):
            origem = "modulo" if argumento == "-m" else "texto"
            return origem, " ".join(args[indice : indice + 1])
    return ("entrada" if le_a_entrada else ""), ""


def _arquivos_baixados(trecho: Trecho, nome: str, args: list[str]) -> set[str]:
    """Arquivos em que um baixador grava o que traz da rede."""
    if nome not in _BAIXADORES:
        return set()
    gravados = list(trecho.saidas)
    pasta = ""
    com_o_nome_remoto = nome == "wget"  # sem dizer a saída, o wget grava com o nome do endereço
    letra = {"curl": "o", "wget": "O"}.get(nome, "")  # a opção curta que diz o arquivo de saída
    for indice, argumento in enumerate(args):
        seguinte = " ".join(args[indice + 1 : indice + 2])
        longa = _valor_colado(argumento, ("--output", "--output-document"))
        da_pasta = _valor_colado(argumento, ("--directory-prefix", "--output-dir", "-P"))
        curta = letra and re.fullmatch(rf"-[A-Za-z]*?{letra}(.*)", argumento, flags=re.S)
        if argumento.lower() == "-outfile":
            gravados.append(seguinte)
        elif longa is not None or curta:
            valor = curta[1] if curta else longa
            gravados.append(valor or seguinte)
            com_o_nome_remoto = False
        elif da_pasta is not None and nome in ("curl", "wget"):
            pasta = da_pasta or seguinte
        elif argumento == "--remote-name" or (
            nome == "curl" and re.fullmatch("-[A-Za-z]*O[A-Za-z]*", argumento)
        ):
            com_o_nome_remoto = True
    if com_o_nome_remoto:  # o arquivo leva o nome do fim do endereço
        enderecos = [a.split("?", 1)[0].split("#", 1)[0] for a in args if "://" in a]
        nomes = [endereco.rstrip("/").rsplit("/", 1)[-1] for endereco in enderecos]
        gravados += [posixpath.join(pasta, nome_remoto) for nome_remoto in nomes if nome_remoto]
    return {posixpath.normpath(arquivo) for arquivo in gravados if arquivo and arquivo != "-"}


def _baixa_e_executa(
    trecho: Trecho, leitura: _Leitura, seguintes: _Seguintes, ctx: _Contexto
) -> Bloqueio | None:
    nome, args = leitura.nome, leitura.args
    bloqueio = Bloqueio(
        "baixar-e-executar",
        "o comando executa um programa baixado da rede sem que ninguém o tenha lido",
        "baixe para um arquivo em `tmp/`, leia, mostre à pessoa responsável e só então execute, "
        "em outro comando",
    )
    if nome in _BAIXADORES and trecho.liga in ("|", "|&") and seguintes.cano_executa():
        return bloqueio
    # O que foi baixado chega ao interpretador por uma substituição.
    shell = nome in _SHELLS or nome in ("eval", "source", ".") or nome in _EXECUTAM_SEMPRE
    interpretador = nome in _INTERPRETADORES or bool(_RE_PYTHON.match(nome))
    traz_da_rede = any(
        _programas(interno.palavras)[0].nome in _BAIXADORES
        for texto in trecho.internos
        for interno in separar(texto)
    )
    if traz_da_rede and (shell or interpretador):
        origem, palavra = _codigo_do_interpretador(nome, args)
        if shell or (origem in ("texto", "arquivo") and "$()" in palavra):
            return bloqueio
    # Num shell do Windows, `iex (irm <endereço>)` executa o que o parêntese traz.
    seguinte = seguintes.primeiro()
    do_parentese = seguinte.palavras if seguinte is not None and trecho.liga == "(" else []
    if nome in _EXECUTAM_SEMPRE and _programas(do_parentese)[0].nome in _BAIXADORES:
        return bloqueio
    # O arquivo que um trecho anterior baixou é executado neste.
    if not ctx.baixados:
        return None
    executados = [leitura.bruto]
    if shell or interpretador:
        origem, palavra = _codigo_do_interpretador(nome, args)
        executados += (
            [palavra] if origem == "arquivo" else args[:1] if nome in ("source", ".") else []
        )
    if nome == "chmod" and any(
        re.fullmatch(r"[ugoa]*[+=][rwXst]*x[rwxXst]*|[0-7]*[1357][0-7]*", a) for a in args
    ):
        executados += args
    if any(posixpath.normpath(arquivo) in ctx.baixados for arquivo in executados if arquivo):
        return bloqueio
    return None


def _da_pasta_do_git(palavra: str, ctx: _Contexto) -> str:
    """Se a palavra é um caminho de `.git/hooks` ou o `.git/config`, o nome do lugar."""
    if palavra.startswith("-") or any(letra.isspace() for letra in palavra):
        return ""
    partes = _caminho(palavra, ctx).split("/")
    if (".git", "hooks") in itertools.pairwise(partes):
        return ".git/hooks"
    return ".git/config" if partes[-2:] == [".git", "config"] else ""


def _comandos_do_find(args: list[str]) -> list[list[str]]:
    """Os comandos que o `find` roda para cada achado (`-exec ... ;`, `-ok ... +`)."""
    comandos = []
    indice = 0
    while indice < len(args):
        if args[indice] in _EXECUTAM_NO_FIND:
            fim = indice + 1
            while fim < len(args) and args[fim] not in (";", "+"):
                fim += 1
            comandos.append(args[indice + 1 : fim])
            indice = fim
        indice += 1
    return comandos


def _partida_do_find(args: list[str]) -> tuple[list[str], list[str]]:
    """Os pontos de partida de um `find` e a expressão que vem depois deles."""
    indice = 0
    while indice < len(args) and (
        args[indice] in ("-H", "-L", "-P", "-D") or args[indice][:2] == "-O"
    ):
        indice += 2 if args[indice] == "-D" else 1
    partida = list(itertools.takewhile(lambda a: a[:1] not in ("-", "(", "!", ","), args[indice:]))
    return partida or ["."], args[indice + len(partida) :]


def _mexe_nos_ganchos(trecho: Trecho, leitura: _Leitura, ctx: _Contexto) -> Bloqueio | None:
    nome, args = leitura.nome, leitura.args
    so_le = nome in _SO_LEEM
    mexidos = args
    if nome == "find":  # o `find` só lê quando não apaga e quando o que ele roda só lê
        rodados = [_programas(comando)[0].nome for comando in _comandos_do_find(args)]
        so_le = "-delete" not in args and all(rodado in _SO_LEEM for rodado in rodados)
        do_git = [inicio for inicio in _partida_do_find(args)[0] if _caminho(inicio, ctx) == ".git"]
        if do_git and not so_le:
            return _contorno(
                f"o `find` apaga ou altera arquivos a partir de `{do_git[0]}`, onde ficam os "
                "ganchos (`.git/hooks`) e a configuração do git",
                _SO_A_PEDIDO,
            )
    elif nome == "sed":  # o `sed` só lê quando não grava no próprio arquivo
        so_le = not any(a.startswith(("-i", "--in-place")) for a in args)
    elif nome in ("cp", "copy", "copy-item"):  # quem copia só mexe no destino
        mexidos = [argumento for argumento in args if not argumento.startswith("-")][-1:]
    lugares = [_da_pasta_do_git(saida, ctx) for saida in trecho.saidas]
    if not so_le:
        lugares += [_da_pasta_do_git(argumento, ctx) for argumento in mexidos]
    lugar = next((lugar for lugar in lugares if lugar), "")
    if lugar == ".git/hooks":
        return _contorno("o comando mexe em `.git/hooks`, onde ficam os ganchos", _SO_A_PEDIDO)
    if lugar:
        return _contorno(
            "o comando grava em `.git/config`, de onde o git tira a pasta dos ganchos "
            "(`core.hooksPath`)",
            "a configuração do repositório muda com `git config <chave> <valor>`. A pasta dos "
            "ganchos só muda a pedido da pessoa responsável",
        )
    if _instala_por_cima(leitura):
        return _contorno(
            "`tools/ganchos.py instalar --forcar` grava por cima de gancho que não é desta "
            "ferramenta, e pode gravar numa pasta de ganchos compartilhada com outros repositórios",
            "peça à pessoa responsável: só ela decide trocar o gancho alheio. Para instalar os "
            "ganchos que faltam sem tocar nos alheios, `uv run python tools/ganchos.py instalar`",
        )
    return None


def _instala_por_cima(leitura: _Leitura) -> bool:
    """O comando roda `tools/ganchos.py instalar --forcar` (a opção pode vir abreviada)?

    O programa pode vir como arquivo (`tools/ganchos.py`, com ou sem o python
    na frente) ou como módulo, pelo nome inteiro ou pelo curto, rodado de dentro
    de `tools/` (`python -m tools.ganchos`, `python -mganchos`,
    `uv run -m tools.ganchos`, `uv run --module ganchos`).
    """
    nome, args = leitura.nome, leitura.args
    modulo = _modulo_do_run(leitura)
    if modulo is None and _RE_PYTHON.match(nome):
        modulo = _modulo_do_python(args)
    if modulo is not None:
        if modulo[0].rsplit(".", 1)[-1] != "ganchos":
            return False
        depois = modulo[1]
    elif nome == "ganchos.py":
        depois = args
    elif _RE_PYTHON.match(nome):
        script = _script_do_python(args)
        depois = (
            args[script + 1 :] if script is not None and _nome(args[script]) == "ganchos.py" else []
        )
    else:
        return False
    if "instalar" not in depois:
        return False
    opcoes = depois[depois.index("instalar") + 1 :]
    return any(len(o.split("=")[0]) > 2 and _FORCAR.startswith(o.split("=")[0]) for o in opcoes)


# Opções do python cujo valor vem colado ou na palavra seguinte. Depois de `-c` e de `-m` não
# vem mais opção do python: o resto é do comando ou do módulo.
_OPCOES_DO_PYTHON_COM_VALOR = "cmWX"


def _opcoes_do_python(args: list[str]) -> tuple[str, str, int]:
    """Lê as opções do python: (a letra que encerrou a leitura, o valor dela, o índice seguinte).

    A letra é "c" ou "m" quando elas vêm, ou "" quando as opções acabam antes
    (o índice é o do script, se houver).
    """
    indice = 0
    while indice < len(args) and args[indice].startswith("-") and args[indice] != "-":
        palavra = args[indice]
        indice += 1
        if palavra == "--":
            break
        if palavra.startswith("--"):
            indice += palavra == "--check-hash-based-pycs"
            continue
        for posicao, letra in enumerate(palavra[1:], 2):
            if letra not in _OPCOES_DO_PYTHON_COM_VALOR:
                continue
            valor = palavra[posicao:]
            if not valor:
                valor = "".join(args[indice : indice + 1])
                indice += 1
            if letra in "cm":
                return letra, valor, indice
            break
    return "", "", indice


def _modulo_do_python(args: list[str]) -> tuple[str, list[str]] | None:
    """Em `python [opções] -m <módulo> ...`, o módulo e o que vem depois dele."""
    letra, valor, indice = _opcoes_do_python(args)
    return (valor, args[indice:]) if letra == "m" else None


def _script_do_python(args: list[str]) -> int | None:
    """Em `python [opções] <script> ...`, o índice do script (None com `-c`, `-m` ou sem script)."""
    letra, _valor, indice = _opcoes_do_python(args)
    return indice if not letra and indice < len(args) else None


def _modulo_do_run(leitura: _Leitura) -> tuple[str, list[str]] | None:
    """Em `uv run [opções] -m <módulo> ...` (ou `--module`), o módulo e o que vem depois dele."""
    antes = leitura.antes
    inicios = [
        indice + 1
        for indice, palavra in enumerate(antes)
        if palavra == "uvx" or (palavra == "run" and "uv" in antes[:indice])
    ]
    if not inicios:
        return None
    palavras = [*antes, leitura.bruto, *leitura.args] if leitura.bruto else antes
    indice = inicios[-1]
    while indice < len(palavras) and palavras[indice].startswith("-"):
        palavra = palavras[indice]
        indice += 1
        if palavra in ("-m", "--module"):
            return "".join(palavras[indice : indice + 1]), palavras[indice + 1 :]
        if palavra.startswith("--module="):
            return palavra.removeprefix("--module="), palavras[indice:]
        if palavra.startswith("-m") and not palavra.startswith("--"):
            return palavra[2:], palavras[indice:]
        if palavra == "--":
            break
        indice += palavra in _OPCOES_DO_RUN
    return None


class _AcaoDoFind(NamedTuple):
    """O que o `find` faz com cada achado: `-delete` ou um comando de `-exec`."""

    comando: list[str]  # vazio no `-delete`
    filtrada: bool  # só age no que passou antes por um filtro de nome


def _acoes_do_find(
    expressao: list[str], acoes: list[_AcaoDoFind], indice: int = 0, filtrado: bool = False
) -> tuple[bool, int]:
    """Lê a expressão do `find` até o fim, ou até o ")" que a fecha, e junta as ações.

    A ação é filtrada quando, no mesmo ramo de `-o`, vem depois de um filtro de
    nome que diz algum nome (ou de `-empty`). O filtro negado (`-not`) e o que
    vem depois da ação não contam: `find . -name x -o -delete` e
    `find . -delete -name x` apagam tudo. Devolve (todo ramo da expressão exige
    um nome?, o índice seguinte).
    """
    todos_os_ramos = True
    neste_ramo = filtrado
    negado = False
    while indice < len(expressao):
        palavra = expressao[indice]
        indice += 1
        if palavra == ")":
            break
        if palavra in ("!", "-not"):
            negado = True
            continue
        if palavra in ("-o", "-or", ","):
            todos_os_ramos = todos_os_ramos and neste_ramo
            neste_ramo = filtrado
        elif palavra == "(":
            de_dentro, indice = _acoes_do_find(expressao, acoes, indice, neste_ramo)
            neste_ramo = neste_ramo or (de_dentro and not negado)
        elif palavra in _FILTROS_DO_FIND:
            padrao = " ".join(expressao[indice : indice + 1])
            indice += 1
            neste_ramo = neste_ramo or (bool(padrao.strip("*?./")) and not negado)
        elif palavra == "-empty":
            neste_ramo = neste_ramo or not negado
        elif palavra == "-delete":
            acoes.append(_AcaoDoFind([], neste_ramo))
        elif palavra in _EXECUTAM_NO_FIND:
            fim = indice
            while fim < len(expressao) and expressao[fim] not in (";", "+"):
                fim += 1
            acoes.append(_AcaoDoFind(expressao[indice:fim], neste_ramo))
            indice = fim + 1
        negado = False
    return todos_os_ramos and neste_ramo, indice


def _find(args: list[str], ctx: _Contexto) -> Bloqueio | None:
    """O `find` que apaga o que acha, e os comandos que ele roda para cada achado."""
    partida, expressao = _partida_do_find(args)
    acoes: list[_AcaoDoFind] = []
    _acoes_do_find(expressao, acoes)

    removedores = _REMOVEDORES | {"unlink", "shred"}
    apaga_sem_filtro = any(
        not acao.filtrada and _programas(acao.comando)[0].nome in {*removedores, ""}
        for acao in acoes
    )
    fora = [inicio for inicio in partida if not _descartavel(inicio, ctx)]
    if apaga_sem_filtro and fora:
        return _apagar(
            f"o `find` apaga tudo o que encontra a partir de `{fora[0]}`, sem um filtro pelo "
            "nome antes de apagar e fora das pastas que se recriam",
            "filtre pelo nome antes da ação (`find . -name '*.pyc' -delete`). Para apagar mais "
            "do que isso, rode sem `-delete` para ver a lista e mostre o comando à pessoa "
            "responsável",
        )
    # No lugar do `{}`, entra o que o `find` acharia: o nome filtrado ou o ponto de partida.
    filtros = [
        (opcao, padrao)
        for opcao, padrao in itertools.pairwise(expressao)
        if opcao in _FILTROS_DO_FIND and not opcao.endswith("regex")
    ]
    com_nome = [
        padrao if "path" in opcao or "wholename" in opcao else posixpath.join(inicio, padrao)
        for opcao, padrao in filtros
        for inicio in partida
    ]
    for acao in acoes:
        alvos = com_nome if acao.filtrada and com_nome else [*partida, *com_nome]
        if not any("{}" in palavra for palavra in acao.comando):
            alvos = alvos[:1]
        if len(alvos) > _ALVOS_DO_FIND:
            raise ErroDeUso(
                f"o `find` tem mais de {_ALVOS_DO_FIND} pontos de partida e filtros de nome, e a "
                "guarda não confere tantos. Divida o comando em comandos menores"
            )
        for alvo in alvos if acao.comando else []:
            palavras = [palavra.replace("{}", alvo) for palavra in acao.comando]
            bloqueio = _avaliar_trecho(Trecho(palavras=palavras), _SEM_SEGUINTES, ctx.interno())
            if bloqueio:
                return bloqueio
    return None


def _textos_escritos(trecho: Trecho) -> list[str]:
    """O que os comandos de `$( )` e de `<( )` do trecho escrevem, quando dá para saber.

    Dá para saber com `echo`, com `printf` e com o texto entregue por `<<MARCA`:
    é o bastante para `bash <(echo ...)` e `eval "$(echo ...)"` não esconderem o comando.
    """
    textos: list[str] = []
    for interno in trecho.internos:
        for de_dentro in separar(interno):
            leitura = _programas(de_dentro.palavras)[0]
            if leitura.nome in ("echo", "printf"):
                textos.append(" ".join(leitura.args).replace("\\n", "\n"))
            if de_dentro.corpo:
                textos.append(de_dentro.corpo)
    return textos


def _codigo_entregue(trecho: Trecho, leitura: _Leitura, seguinte: Trecho | None) -> list[str]:
    """Texto que o trecho entrega a um shell para executar.

    Cobre `sh -c "..."`, `eval "..."`, `sh <<MARCA`, `sh <<< "..."`, `cmd /c ...`, o
    texto que entra num shell pelo `|` (`cat <<MARCA | sh`, `echo "..." | sh`) ou
    por uma substituição (`bash <(echo ...)`), o `trap`, o `watch` e a opção `-c`
    de quem roda um shell (`su -c "..."`).
    """
    nome, args = leitura.nome, leitura.args
    codigos: list[str] = []
    if nome in _RODAM_O_TEXTO:
        codigos += _valores(args, "c", _OPCOES_DE_TEXTO)
    if _ENVOLTORIOS_COM_TEXTO.intersection(leitura.antes):
        codigos += _valores(leitura.antes, "c", _OPCOES_DE_TEXTO)
    if "watch" in leitura.antes and leitura.bruto:  # o `watch` junta tudo e entrega ao `sh -c`
        codigos.append(" ".join([leitura.bruto, *args]))
    if nome == "trap":
        codigos += [argumento for argumento in args if not argumento.startswith("-")][:1]
    if nome == "eval":
        codigos.append(" ".join(args))
        if any("$()" in argumento for argumento in args):
            codigos += _textos_escritos(trecho)
    elif nome == "cmd" and args[:1] and args[0].lower() in ("/c", "/k"):
        codigos.append(" ".join(args[1:]))
    elif nome in ("source", "."):
        codigos += _textos_escritos(trecho) if args[:1] == ["$()"] else []
    elif nome in _SHELLS:
        origem, palavra = _codigo_do_interpretador(nome, args)
        da_entrada = origem in ("", "entrada") and "$()" in trecho.entradas
        if origem == "texto":
            codigos.append(palavra)
        elif trecho.corpo:
            codigos.append(trecho.corpo)
        if da_entrada or (origem in ("texto", "arquivo") and "$()" in palavra):
            codigos += _textos_escritos(trecho)
    if codigos or nome in _SHELLS or nome in ("eval", "cmd", "source", "."):
        return codigos
    if seguinte is not None and trecho.liga in ("|", "|&"):
        do_seguinte = _programas(seguinte.palavras)[0]
        if do_seguinte.nome in _SHELLS and _executa_a_entrada(do_seguinte.nome, do_seguinte.args):
            if trecho.corpo:
                return [trecho.corpo]
            if nome in ("echo", "printf"):
                return [" ".join(args)]
    return []


def _regras(
    trecho: Trecho, leitura: _Leitura, seguintes: _Seguintes, ctx: _Contexto
) -> Bloqueio | None:
    nome, args = leitura.nome, leitura.args
    if nome == "git-filter-repo":  # o mesmo programa, instalado fora do git
        leitura = leitura._replace(nome="git", args=["filter-repo", *args])
        nome, args = leitura.nome, leitura.args
    # A remoção recursiva vem antes do `.env`: em `rm -rf tmp/.*`, o que importa é a pasta.
    bloqueio = (
        _desliga_ganchos(trecho, leitura)
        or _apaga_em_massa(leitura, ctx)
        or _le_segredo(trecho, leitura)
    )
    if bloqueio or nome == "git":
        return bloqueio or _git(args, ctx)
    return (
        _mescla_pr(nome, args, ctx)
        or _mexe_nos_ganchos(trecho, leitura, ctx)
        or _sincroniza_apagando(nome, args, ctx)
        or _baixa_e_executa(trecho, leitura, seguintes, ctx)
        or (_find(args, ctx) if nome == "find" else None)
        or _do_programa_escondido(leitura, ctx)
    )


def _do_programa_escondido(leitura: _Leitura, ctx: _Contexto) -> Bloqueio | None:
    """O `git` ou o comando de mesclar que um programa desconhecido recebe para rodar.

    A tabela de envoltórios é fechada, e esta é a rede para o que falta nela:
    `programa-novo git push --force` é avaliado também a partir do `git`. Só
    vale para o git e para os programas de `comandos_de_mesclar`: o `rm` e o
    shell depois de `docker exec` ou de `ssh` mexem em outra máquina.
    """
    de_interesse = {"git", *(_nome(partes[0]) for partes in ctx.de_mesclar)}
    if leitura.nome in _SO_CITAM | _BUSCADORES | de_interesse:
        return None
    for indice, argumento in enumerate(leitura.args):
        if not argumento.startswith("-") and _nome(argumento) in de_interesse:
            escondido = Trecho(palavras=leitura.args[indice:])
            return _avaliar_trecho(escondido, _SEM_SEGUINTES, ctx.interno())
    return None


def _atualiza(ctx: _Contexto, trecho: Trecho, leitura: _Leitura) -> None:
    """Guarda o que o trecho muda para os seguintes: o ramo, a pasta e os arquivos que ele cria."""
    nome, args = leitura.nome, leitura.args
    ctx.ramo = _ramo_depois(nome, args, ctx)
    posicionais = [argumento for argumento in args if not argumento.startswith("-")]
    if nome in ("mv", "move", "move-item") and len(posicionais) > 1:
        *origens, destino = posicionais
        destinos = [destino]
        if destino.endswith("/"):  # o destino é pasta: cada origem cai dentro dela
            origens = [posixpath.basename(origem.rstrip("/")) for origem in origens]
            destinos = [posixpath.join(destino, origem) for origem in origens]
        ctx.movidos |= {_caminho_em(d, pasta, ctx.raiz) for d in destinos for pasta in ctx.pastas}
    _muda_de_pasta(ctx, trecho, leitura)
    ctx.baixados |= _arquivos_baixados(trecho, nome, args)
    # A variável só vale como pasta temporária enquanto nada mais mexe nela.
    for palavra in trecho.palavras:
        mexida = _RE_NOME_DE_VARIAVEL.fullmatch(palavra)
        if mexida:
            ctx.temporarias.discard(mexida[1])
    for variavel, comando in trecho.atribuidas.items():
        if [_programas(t.palavras)[0].nome for t in separar(comando)] == ["mktemp"]:
            ctx.temporarias.add(variavel)


def _avaliar_trecho(trecho: Trecho, seguintes: _Seguintes, ctx: _Contexto) -> Bloqueio | None:
    if ctx.nivel > _NIVEL_MAXIMO:
        raise ErroDeUso(_ILEGIVEL)
    for interno in trecho.internos:
        bloqueio = _avaliar(interno, ctx.interno())
        if bloqueio:
            return dataclasses.replace(
                bloqueio,
                motivo=f"{bloqueio.motivo} (o trecho está em crases ou em `$( )`, e o shell "
                "o executa mesmo entre aspas duplas)",
                alternativa=f"{bloqueio.alternativa}. Se era só texto, use aspas simples (no "
                "texto entregue com `<<MARCA`, ponha a marca entre aspas simples)",
            )
    leituras = _programas(trecho.palavras)
    seguinte = seguintes.primeiro()
    for leitura in leituras:
        for pasta in ctx.pastas:
            ctx.pasta = pasta
            bloqueio = _regras(trecho, leitura, seguintes, ctx)
            if bloqueio and bloqueio.regra == "apagar-em-massa" and ctx.cd_em_duvida:
                return dataclasses.replace(
                    bloqueio,
                    alternativa="se a remoção era para a pasta do `cd`, ligue o `cd` à remoção com "
                    "`&&`, sem nada entre os dois: com `;`, `||`, `|` ou em outra linha, a "
                    f"remoção roda nesta pasta quando o `cd` falha. Senão, {bloqueio.alternativa}",
                )
            if bloqueio:
                return bloqueio
        for codigo in _codigo_entregue(trecho, leitura, seguinte):
            bloqueio = _avaliar(codigo, ctx.interno())
            if bloqueio:
                return bloqueio
    _atualiza(ctx, trecho, leituras[0])
    return None


def _avaliar(comando: str, ctx: _Contexto) -> Bloqueio | None:
    if ctx.nivel > _NIVEL_MAXIMO:
        raise ErroDeUso(_ILEGIVEL)
    trechos = _Leitor(comando).ler()
    cheios = [trecho for trecho in trechos if _tem_conteudo(trecho)]
    pastas: list[list[str]] = []  # as pastas de antes de cada parêntese aberto
    executam: dict[int, bool] = {}
    feitos = 0
    for trecho in trechos:
        if _tem_conteudo(trecho):
            feitos += 1
            bloqueio = _avaliar_trecho(trecho, _Seguintes(cheios, feitos, executam), ctx)
            if bloqueio:
                return bloqueio
            ctx.no_cano = trecho.liga in ("|", "|&")
            ctx.anterior = trecho.liga if trecho.liga in ("&&", "||") else ""
        # A sequência de `&&` que dependia de um `cd` acabou: o resto roda mesmo que ele falhe.
        acabou = _tem_conteudo(trecho) and trecho.liga not in ("&&", "|", "|&")
        if ctx.voltam is not None and (acabou or trecho.liga == "("):
            ctx.pastas = _juntas(ctx.pastas, ctx.voltam)
            ctx.voltam, ctx.cd_em_duvida = None, True
        # O `cd` de dentro dos parênteses não vale depois deles.
        if trecho.liga == "(":
            if ctx.se_falhar is not None:  # `cd x || ( ... )`: sair do parêntese não sai do shell
                ctx.pastas = _juntas(ctx.pastas, ctx.se_falhar)
                ctx.se_falhar = None
            pastas.append(ctx.pastas)
            ctx.no_cano, ctx.anterior = False, ""
        elif trecho.liga == ")" and pastas:
            ctx.pastas = pastas.pop()
    return None


def avaliar(
    comando: str,
    ramo: str = "",
    config: Mapping[str, object] | None = None,
    raiz: Path = RAIZ,
) -> Bloqueio | None:
    """Avalia um comando de shell sem executá-lo.

    Devolve None se o comando pode rodar, ou o `Bloqueio` da primeira regra que
    ele fere. `ramo` é o ramo em que o comando vai rodar ("" se não se sabe: as
    regras que dependem do ramo ficam de fora). `config` são os valores de
    [tool.modelo]; sem ele, a função lê o pyproject.toml de `raiz`. `raiz` é a
    pasta do repositório: o caminho absoluto de dentro dela vale como relativo.

    Levanta `ErroDeUso` quando não consegue dar o veredito: a configuração tem
    o tipo errado, ou o comando traz comandos demais uns dentro dos outros.
    """
    ctx = _contexto(ramo, configuracao(raiz) if config is None else config, raiz)
    try:
        return _avaliar(comando, ctx)
    except RecursionError as erro:
        raise ErroDeUso(_ILEGIVEL) from erro


# --------------------------------------------------------------------------
# Linha de comando
# --------------------------------------------------------------------------


_RE_COMECO_DE_JSON = re.compile(r'[\s\[]*\{\s*"(?:[^"\\]|\\.)*"\s*:')


def _campo_do_json(texto: str, caminho: str) -> str:
    try:
        valor = json.loads(texto)
    except json.JSONDecodeError as erro:
        raise ErroDeUso(f"com --campo, a entrada padrão tem de ser JSON ({erro})") from erro
    for chave in caminho.split("."):
        if not isinstance(valor, dict) or chave not in valor:
            raise ErroDeUso(
                f"o campo `{caminho}` não está no JSON da entrada. Confira o nome do campo em que "
                "a ferramenta entrega o comando e ligue a guarda só à execução de comandos"
            )
        valor = valor[chave]
    if not isinstance(valor, str):
        raise ErroDeUso(f"o campo `{caminho}` do JSON da entrada não é um texto")
    return valor


def _e_json(texto: str) -> bool:
    """A entrada parece o JSON de uma ferramenta, e não um comando?

    Parece quando começa por um objeto com chave (`{"campo": ...`), sozinho, numa
    lista, repetido ou cortado no meio. Nenhum comando de shell começa assim:
    `{ git status; }` e `[ "$CI" ] && ...` não têm a chave seguida de dois-pontos.
    """
    if _RE_COMECO_DE_JSON.match(texto):
        return True
    try:
        return isinstance(json.loads(texto), dict)  # o objeto vazio, `{}`
    except ValueError:
        return False


def _comando_pedido(opcoes: argparse.Namespace, depois_do_traco: list[str] | None) -> str:
    fontes = [
        opcoes.comando is not None,
        depois_do_traco is not None,
        opcoes.stdin,
    ]
    if sum(fontes) != 1:
        raise ErroDeUso(
            "informe o comando de uma destas três formas, e só de uma: "
            '--comando "texto"; -- seguido do comando; ou --stdin'
        )
    if opcoes.campo and not opcoes.stdin:
        raise ErroDeUso("--campo só vale junto com --stdin")
    if opcoes.comando is not None:
        return opcoes.comando
    if depois_do_traco is not None:
        return shlex.join(depois_do_traco)
    # Alguns shells do Windows põem a marca de ordem de bytes no começo do que entregam.
    texto = sys.stdin.read().removeprefix("\ufeff")
    if opcoes.campo:
        return _campo_do_json(texto, opcoes.campo)
    if _e_json(texto):
        raise ErroDeUso(
            "a entrada padrão é JSON, e não um comando. Informe com --campo o campo em que a "
            "ferramenta entrega o comando (por exemplo, `--stdin --campo entrada.comando`)"
        )
    return texto


def _ramo(raiz: Path) -> str:
    """Ramo atual, ou "" se não dá para saber (sem o git, nenhum comando do git roda)."""
    try:
        return ramo_atual(raiz)
    except OSError:
        return ""


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    argumentos = list(sys.argv[1:] if argv is None else argv)
    depois_do_traco = None
    if "--" in argumentos:
        corte = argumentos.index("--")
        argumentos, depois_do_traco = argumentos[:corte], argumentos[corte + 1 :]
    analisador = argparse.ArgumentParser(
        description="Avalia um comando de shell, sem executá-lo, e diz se um agente pode rodá-lo.",
        epilog="Códigos de saída: 0 liberado; 2 bloqueado (motivo e alternativa em stderr), erro "
        "de uso ou falha da guarda. Também aceita o comando depois de `--`.",
    )
    analisador.add_argument("--comando", help="o comando, num texto só")
    analisador.add_argument("--stdin", action="store_true", help="lê o comando da entrada padrão")
    analisador.add_argument(
        "--campo",
        metavar="CAMINHO",
        help="com --stdin: a entrada é JSON, e o comando está neste campo (níveis com ponto)",
    )
    analisador.add_argument("--ramo", help="ramo em que o comando vai rodar (padrão: o ramo atual)")
    opcoes = analisador.parse_args(argumentos)

    try:
        comando = _comando_pedido(opcoes, depois_do_traco)
        ramo = opcoes.ramo if opcoes.ramo is not None else _ramo(raiz)
        bloqueio = avaliar(comando, ramo, configuracao(raiz), raiz)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    except Exception as erro:
        # Na dúvida, a guarda fecha: a falha dela não pode liberar o comando.
        detalhe = " ".join(f"{type(erro).__name__}: {erro}".split())
        print(
            f"erro: a guarda não conseguiu avaliar o comando ({detalhe}). Por segurança, ele "
            "fica bloqueado. Se o pyproject.toml está quebrado, conserte-o e rode de novo",
            file=sys.stderr,
        )
        return 2
    if bloqueio is None:
        return 0
    print(f"bloqueado pela guarda de comandos (regra: {bloqueio.regra})", file=sys.stderr)
    print(f"motivo: {bloqueio.motivo}", file=sys.stderr)
    print(f"alternativa: {bloqueio.alternativa}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
