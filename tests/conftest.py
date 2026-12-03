"""Apoio comum aos testes.

Os testes nunca mexem no repositório de verdade: quem precisa de git usa a
fixture `repo` (repositório vazio) ou `modelo` (cópia mínima do modelo), as duas
em pasta temporária. `RAIZ` aponta o repositório de verdade, só para leitura.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

RAIZ = Path(__file__).resolve().parent.parent


def git(raiz: Path, *args: str) -> str:
    """Roda o git numa pasta de teste e devolve a saída. Falha se o git falhar."""
    resultado = subprocess.run(
        ["git", *args],
        cwd=raiz,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return resultado.stdout.strip()


def escrever(raiz: Path, caminho: str, texto: str) -> Path:
    """Grava um arquivo de teste em UTF-8 com LF e devolve o caminho."""
    arquivo = raiz / caminho
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with arquivo.open("w", encoding="utf-8", newline="\n") as saida:
        saida.write(texto)
    return arquivo


def carregar_script(caminho: Path | str, nome: str | None = None) -> ModuleType:
    """Importa um script pelo caminho (os das skills não ficam num pacote)."""
    caminho = Path(caminho)
    if not caminho.is_absolute():
        caminho = RAIZ / caminho
    nome = nome or f"_script_{caminho.stem}"
    especificacao = importlib.util.spec_from_file_location(nome, caminho)
    assert especificacao and especificacao.loader, f"não consegui carregar {caminho}"
    modulo = importlib.util.module_from_spec(especificacao)
    sys.modules[nome] = modulo
    especificacao.loader.exec_module(modulo)
    return modulo


def _iniciar_git(raiz: Path) -> None:
    git(raiz, "init", "--quiet", "--initial-branch=main")
    git(raiz, "config", "user.name", "Pessoa de Teste")
    git(raiz, "config", "user.email", "pessoa@example.com")
    git(raiz, "config", "commit.gpgsign", "false")
    git(raiz, "config", "core.autocrlf", "false")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Repositório git vazio, no ramo main, com identidade e um commit inicial."""
    raiz = tmp_path / "repo"
    raiz.mkdir()
    _iniciar_git(raiz)
    git(raiz, "commit", "--quiet", "--allow-empty", "-m", "chore: commit inicial")
    return raiz


@pytest.fixture
def modelo(tmp_path: Path) -> Path:
    """Cópia mínima do modelo num repositório git temporário, no ramo main.

    Traz o pyproject.toml, as ferramentas de tools/, os modelos e os índices de
    docs/adr e docs/sessoes (sem ADRs nem logs) e um ESTADO.md mínimo. Serve
    para testar as ferramentas de sessão, de ADR e de índice de ponta a ponta.
    """
    raiz = tmp_path / "modelo"
    raiz.mkdir()
    shutil.copy2(RAIZ / "pyproject.toml", raiz / "pyproject.toml")
    shutil.copytree(
        RAIZ / "tools",
        raiz / "tools",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    for pasta in ("docs/adr", "docs/sessoes"):
        (raiz / pasta).mkdir(parents=True)
        for nome in ("README.md", "template.md"):
            shutil.copy2(RAIZ / pasta / nome, raiz / pasta / nome)
    escrever(
        raiz,
        "docs/sessoes/ESTADO.md",
        "# Estado do projeto\n\n**Última atualização:** nenhuma sessão ainda\n\n"
        "## Resumo\n\nVazio.\n",
    )
    escrever(raiz, ".gitignore", ".venv/\n__pycache__/\n")
    _iniciar_git(raiz)
    git(raiz, "add", "-A")
    git(raiz, "commit", "--quiet", "-m", "chore: commit inicial")
    return raiz
