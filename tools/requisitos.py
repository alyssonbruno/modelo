"""Gera e confere os arquivos de requisitos, para quem não tem o uv.

Uso:
    uv run python tools/requisitos.py              regrava os dois arquivos a partir do uv.lock
    uv run python tools/requisitos.py --conferir   não grava; sai com 1 se algum estiver diferente

O que faz: o `uv.lock` é a fonte das versões. Os arquivos `requirements.txt`
(dependências de uso) e `requirements-dev.txt` (todas, com as de teste e as
opcionais) são gerados dele com `uv export`, para instalar com o `pip` onde o
uv não está disponível (docs/processo/contornos.md). Gerar exige o uv.
Conferir não exige: lê o `uv.lock` e compara os pacotes e as versões.

Como desfazer: `git checkout -- requirements.txt requirements-dev.txt`.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.comum import RAIZ, ErroDeUso, ler_texto

ARQUIVO_LOCK = "uv.lock"
ARQUIVO_USO = "requirements.txt"
ARQUIVO_TUDO = "requirements-dev.txt"

# As opções de cada arquivo. O cabeçalho que o uv grava repete o comando.
_OPCOES_COMUNS = ["--frozen", "--no-hashes", "--no-emit-project", "--format", "requirements-txt"]
OPCOES = {
    ARQUIVO_USO: ["--no-dev", *_OPCOES_COMUNS],
    ARQUIVO_TUDO: ["--all-groups", *_OPCOES_COMUNS],
}

_RE_REQUISITO = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;]+)")


def comando(arquivo: str) -> list[str]:
    """O comando do uv que gera um dos arquivos."""
    return ["uv", "export", *OPCOES[arquivo], "--output-file", arquivo]


def normalizar(nome: str) -> str:
    """Nome de pacote na forma canônica: minúsculo, com "-" entre as partes."""
    return re.sub(r"[-_.]+", "-", nome).lower()


def ler_requisitos(texto: str) -> dict[str, set[str]]:
    """Pacotes e versões das linhas `nome==versão` de um arquivo de requisitos."""
    pacotes: dict[str, set[str]] = {}
    for linha in texto.split("\n"):
        achou = _RE_REQUISITO.match(linha)
        if achou:
            pacotes.setdefault(normalizar(achou.group(1)), set()).add(achou.group(2))
    return pacotes


def esperados(raiz: Path = RAIZ) -> dict[str, dict[str, set[str]]]:
    """O que cada arquivo deve trazer, segundo o uv.lock.

    `requirements-dev.txt` leva todos os pacotes do uv.lock. `requirements.txt` leva
    as dependências de uso do projeto e tudo de que elas dependem.
    """
    arquivo = raiz / ARQUIVO_LOCK
    if not arquivo.is_file():
        raise ErroDeUso(f"não achei o {ARQUIVO_LOCK}: rode `uv lock`")
    import tomllib  # depois do tools.comum, que confere a versão do Python

    dados = tomllib.loads(arquivo.read_text(encoding="utf-8"))
    pacotes = dados.get("package", [])
    versoes: dict[str, set[str]] = {}
    dependencias: dict[str, set[str]] = {}
    opcionais: dict[str, dict[str, set[str]]] = {}
    projeto = None
    for pacote in pacotes:
        nome = normalizar(pacote["name"])
        origem = pacote.get("source", {})
        if "virtual" in origem or "editable" in origem:
            projeto = pacote
            continue
        versoes.setdefault(nome, set()).add(pacote["version"])
        alvo = dependencias.setdefault(nome, set())
        for dep in pacote.get("dependencies", []):
            alvo.add(normalizar(dep["name"]))
            for extra in dep.get("extra", []):
                alvo.add(f"{normalizar(dep['name'])}[{extra}]")
        for extra, deps in pacote.get("optional-dependencies", {}).items():
            opcionais.setdefault(nome, {})[extra] = {normalizar(d["name"]) for d in deps}
    if projeto is None:
        raise ErroDeUso(f"o {ARQUIVO_LOCK} não traz o projeto: rode `uv lock`")

    # Fecho das dependências de uso: o projeto, o que ele pede e o que elas pedem.
    fila = []
    for dep in projeto.get("dependencies", []):
        fila.append(normalizar(dep["name"]))
        fila.extend(f"{normalizar(dep['name'])}[{extra}]" for extra in dep.get("extra", []))
    de_uso: set[str] = set()
    vistos: set[str] = set()
    while fila:
        item = fila.pop()
        if item in vistos:
            continue
        vistos.add(item)
        achou = re.fullmatch(r"(.+)\[(.+)\]", item)
        if achou:
            fila.extend(opcionais.get(achou.group(1), {}).get(achou.group(2), set()))
            continue
        de_uso.add(item)
        fila.extend(dependencias.get(item, set()))

    return {
        ARQUIVO_USO: {nome: versoes[nome] for nome in sorted(de_uso) if nome in versoes},
        ARQUIVO_TUDO: dict(sorted(versoes.items())),
    }


def diferencas(raiz: Path = RAIZ) -> list[tuple[str, str]]:
    """Pares (arquivo, problema) do que difere entre os requisitos e o uv.lock."""
    problemas: list[tuple[str, str]] = []
    alvo = esperados(raiz)
    for arquivo, esperado in alvo.items():
        texto = ler_texto(raiz / arquivo) if (raiz / arquivo).is_file() else None
        if texto is None:
            problemas.append((arquivo, "o arquivo não existe"))
            continue
        atual = ler_requisitos(texto)
        for nome in sorted(set(esperado) - set(atual)):
            problemas.append((arquivo, f"falta o pacote {nome}"))
        for nome in sorted(set(atual) - set(esperado)):
            problemas.append((arquivo, f"o pacote {nome} sobra: o {ARQUIVO_LOCK} não o pede aqui"))
        for nome in sorted(set(atual) & set(esperado)):
            if atual[nome] != esperado[nome]:
                tem = ", ".join(sorted(atual[nome]))
                quer = ", ".join(sorted(esperado[nome]))
                problemas.append((arquivo, f"{nome} está em {tem}, e o {ARQUIVO_LOCK} diz {quer}"))
    return problemas


def gerar(raiz: Path = RAIZ) -> list[str]:
    """Regrava os dois arquivos com `uv export`. Devolve os nomes gravados."""
    if shutil.which("uv") is None:
        raise ErroDeUso(
            "gerar os requisitos exige o uv, que não está instalado. "
            "Para só conferir, use --conferir"
        )
    gravados = []
    for arquivo in OPCOES:
        resultado = subprocess.run(
            comando(arquivo),
            cwd=raiz,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if resultado.returncode != 0:
            raise ErroDeUso(f"`{' '.join(comando(arquivo))}` falhou: {resultado.stderr.strip()}")
        gravados.append(arquivo)
    return gravados


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    analisador = argparse.ArgumentParser(
        description="Gera e confere os arquivos de requisitos a partir do uv.lock.",
    )
    analisador.add_argument(
        "--conferir", action="store_true", help="não grava; sai com 1 se houver diferença"
    )
    opcoes = analisador.parse_args(argv)
    try:
        if opcoes.conferir:
            problemas = diferencas(raiz)
            for arquivo, problema in problemas:
                print(f"{arquivo}: {problema}", file=sys.stderr)
            if problemas:
                print("conserto: uv run python tools/requisitos.py", file=sys.stderr)
                return 1
            print("os arquivos de requisitos estão em dia com o uv.lock")
            return 0
        for arquivo in gerar(raiz):
            print(f"gravado: {arquivo}")
        return 0
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
