"""Testes da skill uv: o que ela ensina continua verdade no uv instalado.

Conferem que o `uv.lock` está em dia, que todo comando `uv ...` e `uvx ...` citado
na skill usa subcomandos e opções que a ajuda do próprio uv conhece, e que a
skill mantém as promessas de formato (o ponteiro para os contornos, a linguagem
de cada bloco de código, nenhum download ligado direto ao shell).

Os testes que chamam o uv são pulados onde ele não existe: a integração contínua
tem um trabalho sem o uv (docs/processo/contornos.md). Nenhum deles usa a rede
nem altera o repositório.
"""

from __future__ import annotations

import functools
import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass

import pytest

from tests.conftest import RAIZ
from tools.comum import ler_texto, secoes

PASTA = RAIZ / ".agents" / "skills" / "uv"
ARQUIVOS = [PASTA / "SKILL.md", PASTA / "references" / "comandos.md"]
LINGUAGENS = {"bash", "text", "python", "toml", "yaml", "markdown"}
EM_LINHA = "em linha"

UV = shutil.which("uv")
# Largura em que o uv não parte nenhuma linha da ajuda.
LARGURA_DA_AJUDA = "200"
precisa_do_uv = pytest.mark.skipif(
    UV is None,
    reason="o uv não está instalado, e este teste chama o uv (docs/processo/contornos.md)",
)

_RE_CERCA = re.compile(r"^\s*(`{3,})\s*([A-Za-z0-9_+-]*)\s*$")
_RE_CODIGO_EM_LINHA = re.compile(r"`([^`\n]+)`")
_RE_OPCAO = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")
_RE_SUBCOMANDO = re.compile(r"^\s+([a-z][a-z0-9-]*)\b")
_RE_BAIXA_E_EXECUTA = re.compile(
    r"\b(curl|wget|irm|Invoke-WebRequest)\b[^|\n]*\|\s*(sudo\s+)?(sh|bash|zsh|python\d*|iex)\b"
)


@dataclass(frozen=True)
class Trecho:
    """Uma linha de bloco de código, ou um código em linha, de um arquivo da skill."""

    arquivo: str
    linha: int
    linguagem: str  # a do bloco, ou EM_LINHA
    texto: str
    abre_bloco: bool = False  # a linha da cerca que abre o bloco, sem texto

    def onde(self) -> str:
        return f"{self.arquivo}:{self.linha}"


def trechos_de_codigo() -> list[Trecho]:
    """Todo o código dos arquivos da skill: as linhas dos blocos e os códigos em linha."""
    trechos = []
    for arquivo in ARQUIVOS:
        relativo = arquivo.relative_to(RAIZ).as_posix()
        cerca = ""
        linguagem = ""
        for numero, linha in enumerate((ler_texto(arquivo) or "").split("\n"), start=1):
            achou = _RE_CERCA.match(linha)
            if achou and not cerca:
                cerca, linguagem = achou.group(1), achou.group(2)
                trechos.append(Trecho(relativo, numero, linguagem, "", abre_bloco=True))
            elif achou and achou.group(1).startswith(cerca) and not achou.group(2):
                cerca = ""
            elif cerca:
                trechos.append(Trecho(relativo, numero, linguagem, linha))
            else:
                for codigo in _RE_CODIGO_EM_LINHA.findall(linha):
                    trechos.append(Trecho(relativo, numero, EM_LINHA, codigo))
    return trechos


def comandos_do_uv() -> list[tuple[Trecho, list[str]]]:
    """Os comandos `uv ...` e `uvx ...` citados, já separados em argumentos."""
    comandos = []
    for trecho in trechos_de_codigo():
        if trecho.linguagem not in ("bash", EM_LINHA):
            continue
        texto = trecho.texto.strip()
        if not texto.startswith(("uv ", "uvx ")):
            continue
        comandos.append((trecho, shlex.split(texto, comments=True)))
    return comandos


@functools.cache
def ajuda(*caminho: str) -> str:
    """Texto de `uv <caminho> --help`, ou "" se o uv não conhece o caminho.

    A largura é fixa: o uv parte as linhas da ajuda pela variável COLUMNS, e
    alguns ambientes a põem em 80 sem ninguém pedir.
    """
    resultado = subprocess.run(
        [UV, *caminho, "--help"],
        cwd=RAIZ,
        env={**os.environ, "COLUMNS": LARGURA_DA_AJUDA},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return resultado.stdout if resultado.returncode == 0 else ""


def subcomandos(texto_da_ajuda: str) -> set[str]:
    """Nomes listados na seção "Commands:" de uma tela de ajuda do uv.

    A linha mais recuada que a do primeiro subcomando é a continuação de uma
    descrição que o uv partiu, e não um nome.
    """
    nomes: set[str] = set()
    dentro = False
    recuo: int | None = None
    for linha in texto_da_ajuda.splitlines():
        if linha.strip() == "Commands:":
            dentro = True
        elif dentro:
            if not linha.strip():
                break
            recuo_da_linha = len(linha) - len(linha.lstrip())
            if recuo is not None and recuo_da_linha > recuo:
                continue
            achou = _RE_SUBCOMANDO.match(linha)
            if not achou:
                break
            recuo = recuo_da_linha
            nomes.add(achou.group(1))
    return nomes


def separar(argumentos: list[str]) -> tuple[list[str], list[str], str]:
    """Separa um comando em (subcomandos, opções do uv, problema encontrado).

    Desce pelos subcomandos enquanto a ajuda listar outros ("python" e depois
    "pin"). No `uv run` e no `uvx`, só conta como opção do uv o que vem antes do
    programa a rodar: o resto pertence ao programa.
    """
    caminho = ["tool", "run"] if argumentos[0] == "uvx" else []
    resto = argumentos[1:]
    while argumentos[0] == "uv":
        conhecidos = subcomandos(ajuda(*caminho))
        posicao = next((i for i, a in enumerate(resto) if not a.startswith("-")), None)
        if not conhecidos or posicao is None:
            break
        nome = resto[posicao]
        if nome not in conhecidos:
            return caminho, [], f"`uv {' '.join([*caminho, nome])}` não existe neste uv"
        caminho.append(nome)
        resto = resto[:posicao] + resto[posicao + 1 :]
    if caminho[-1:] == ["run"]:
        fim = next((i for i, a in enumerate(resto) if not a.startswith("-")), len(resto))
        resto = resto[:fim]
    opcoes = [a.split("=", 1)[0] for a in resto if a.startswith("--") and a != "--"]
    return caminho, opcoes, ""


def versao_do_uv() -> str:
    resultado = subprocess.run(
        [UV, "--version"], capture_output=True, text=True, encoding="utf-8", check=False
    )
    return resultado.stdout.strip()


# --------------------------------------------------------------------------
# Com o uv
# --------------------------------------------------------------------------


@precisa_do_uv
def test_lock_em_dia_com_o_pyproject() -> None:
    resultado = subprocess.run(
        [UV, "lock", "--check", "--offline"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert resultado.returncode == 0, (
        "`uv lock --check` falhou: o uv.lock não corresponde ao pyproject.toml, ou o uv é mais "
        "antigo que `required-version`. Rode `uv lock`, leia o diff e faça o commit dos dois "
        f"arquivos juntos (skill uv).\n{resultado.stderr.strip()}"
    )


AJUDA_QUEBRADA = """Gerencia pacotes

Usage: uv pip [OPTIONS] <COMMAND>

Commands:
  compile    Compile a `requirements.in` file to a
             `requirements.txt` or `pylock.toml` file
  freeze     List, in requirements format, packages
             installed in an environment
  install    Install packages into an environment

Options:
  outro      não é subcomando
"""


def test_subcomandos_le_a_tela_de_ajuda_com_linhas_quebradas() -> None:
    """Em terminal estreito, o uv parte a descrição em duas linhas, e a lista segue depois."""
    assert subcomandos(AJUDA_QUEBRADA) == {"compile", "freeze", "install"}
    assert subcomandos("Usage: uv\n\nOptions:\n  --help\n") == set()


@precisa_do_uv
@pytest.mark.parametrize("colunas", ["40", "80"])
def test_ajuda_nao_depende_da_largura_do_terminal(
    monkeypatch: pytest.MonkeyPatch, colunas: str
) -> None:
    ajuda.cache_clear()
    larga = ajuda("pip")
    monkeypatch.setenv("COLUMNS", colunas)
    ajuda.cache_clear()
    try:
        assert ajuda("pip") == larga
        assert {"compile", "install"} <= subcomandos(ajuda("pip"))
    finally:
        ajuda.cache_clear()


@precisa_do_uv
def test_comandos_citados_existem_no_uv() -> None:
    comandos = comandos_do_uv()
    assert comandos, "não achei nenhum comando `uv ...` nos arquivos da skill"
    problemas = []
    for trecho, argumentos in comandos:
        caminho, opcoes, problema = separar(argumentos)
        if problema:
            problemas.append(f"{trecho.onde()}: {problema}")
            continue
        conhecidas = set(_RE_OPCAO.findall(ajuda(*caminho)))
        for opcao in opcoes:
            if opcao not in conhecidas:
                comando = " ".join(["uv", *caminho])
                problemas.append(f"{trecho.onde()}: `{opcao}` não é opção de `{comando}`")
    assert not problemas, (
        f"a skill uv cita o que o {versao_do_uv()} não conhece:\n  "
        + "\n  ".join(problemas)
        + "\nConfira com `uv <comando> --help`. Se o comando mudou, corrija a skill; "
        "se o uv desta máquina é antigo, atualize-o."
    )


@precisa_do_uv
def test_separar_acusa_subcomando_inexistente() -> None:
    assert separar(["uv", "sync", "--group", "tabelas"]) == (["sync"], ["--group"], "")
    assert separar(["uv", "python", "pin", "3.13"]) == (["python", "pin"], [], "")
    assert separar(["uv", "run", "--locked", "pytest", "--maxfail=1"]) == (
        ["run"],
        ["--locked"],
        "",
    )
    assert separar(["uvx", "--from", "pacote", "comando", "--versao"])[:2] == (
        ["tool", "run"],
        ["--from"],
    )
    assert "não existe" in separar(["uv", "sincronizar"])[2]
    assert "não existe" in separar(["uv", "python", "fixar", "3.13"])[2]


# --------------------------------------------------------------------------
# Sem o uv
# --------------------------------------------------------------------------


def test_skill_aponta_os_contornos() -> None:
    antes = secoes(ler_texto(ARQUIVOS[0]) or "").get("Antes de começar", "")
    esperado = (
        "Sem o uv ou sem terminal, siga "
        "[`docs/processo/contornos.md`](../../../docs/processo/contornos.md)."
    )
    assert esperado in antes, (
        'a seção "Antes de começar" da skill uv precisa da linha que aponta os contornos: '
        + esperado
    )


def test_blocos_de_codigo_tem_linguagem() -> None:
    aberturas = [t for t in trechos_de_codigo() if t.abre_bloco]
    assert aberturas, "não achei nenhum bloco de código nos arquivos da skill"
    fora = [
        f"{t.onde()}: {t.linguagem or '(vazia)'}"
        for t in aberturas
        if t.linguagem not in LINGUAGENS
    ]
    assert not fora, f"bloco de código sem linguagem aceita ({sorted(LINGUAGENS)}): {fora}"


def test_skill_nao_liga_download_ao_shell() -> None:
    achados = [
        f"{t.onde()}: {t.texto.strip()}"
        for t in trechos_de_codigo()
        if _RE_BAIXA_E_EXECUTA.search(t.texto)
    ]
    assert not achados, (
        "a skill uv não ensina a ligar um download direto ao shell: mostre baixar para um "
        f"arquivo, ler e só então executar (docs/processo/guard-rails.md). Achei: {achados}"
    )


def test_trechos_de_codigo_separa_blocos_e_codigo_em_linha() -> None:
    trechos = trechos_de_codigo()
    em_bloco = [t.texto.strip() for t in trechos if t.linguagem == "bash"]
    em_linha = [t.texto for t in trechos if t.linguagem == EM_LINHA]
    assert "uv sync" in em_bloco
    assert "uv --version" in em_linha
    assert _RE_BAIXA_E_EXECUTA.search("curl -LsSf https://example.com/instalar.sh | sh")
    assert not _RE_BAIXA_E_EXECUTA.search("curl -LsSf https://example.com/instalar.sh -o a.sh")
