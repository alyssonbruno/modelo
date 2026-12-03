"""Gera as tabelas de índice das ADRs e dos logs de sessão.

Uso:
    uv run python tools/indices.py              regrava as tabelas entre os marcadores
    uv run python tools/indices.py --conferir   não grava; sai com 1 se alguma estiver desatualizada

O que faz: lê as ADRs de docs/adr/ e os logs de docs/sessoes/ e escreve, no
README.md de cada pasta, a tabela que fica entre as linhas `<!-- indice:inicio -->`
e `<!-- indice:fim -->`. O texto fora dos marcadores não muda. Se um README não
tiver os dois marcadores, a ferramenta recusa e não grava nenhum dos dois.

Como desfazer: `git restore docs/adr/README.md docs/sessoes/README.md` devolve os
dois arquivos ao último commit. Rodar a ferramenta de novo refaz as tabelas.

Códigos de saída: 0 = em dia ou regravado; 1 = desatualizado (só com --conferir);
2 = erro de uso.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.comum import (
    INDICE_ADR,
    INDICE_FIM,
    INDICE_INICIO,
    INDICE_SESSOES,
    RAIZ,
    RE_STATUS_REVOGADA,
    Adr,
    ErroDeUso,
    adrs,
    gravar_texto,
    ler_texto,
    logs_de_sessao,
)

SEM_ADRS = "Nenhuma ADR registrada."
SEM_SESSOES = "Nenhuma sessão registrada."


class ErroDeIndice(ErroDeUso):
    """Índice que não pode ser gerado. Guarda o arquivo para a verificação apontá-lo."""

    def __init__(self, arquivo: str, mensagem: str) -> None:
        super().__init__(mensagem)
        self.arquivo = arquivo


def _celula(texto: str) -> str:
    """Texto pronto para uma célula de tabela: numa linha só e com o `|` escapado."""
    return " ".join(texto.split()).replace("|", "\\|")


def _status_no_indice(adr: Adr, arquivo_de: dict[int, str]) -> str:
    """Status como aparece na tabela. A revogada leva o link da ADR que a revoga."""
    achou = RE_STATUS_REVOGADA.match(adr.status)
    if not achou:
        return _celula(adr.status)
    numero = achou.group(1)
    return f"Revogada pela [{numero}]({arquivo_de.get(int(numero), achou.group(2))})"


def tabela_adrs(raiz: Path = RAIZ) -> str:
    """Tabela das ADRs, em ordem de número, ou a frase de pasta vazia."""
    lista = adrs(raiz)
    if not lista:
        return SEM_ADRS
    arquivo_de: dict[int, str] = {}
    for adr in lista:
        arquivo_de.setdefault(adr.numero, adr.caminho.name)
    linhas = ["| Nº | Decisão | Status | Data |", "|----|---------|--------|------|"]
    for adr in lista:
        titulo = _celula(adr.titulo or adr.slug)
        status = _status_no_indice(adr, arquivo_de)
        link = f"[{titulo}]({adr.caminho.name})"
        linhas.append(f"| {adr.numero:04d} | {link} | {status} | {_celula(adr.data)} |")
    return "\n".join(linhas)


def tabela_sessoes(raiz: Path = RAIZ) -> str:
    """Tabela dos logs de sessão, do mais antigo ao mais novo, ou a frase de pasta vazia."""
    logs = logs_de_sessao(raiz)
    if not logs:
        return SEM_SESSOES
    linhas = ["| Sessão | Tema | Situação |", "|--------|------|----------|"]
    for log in logs:
        titulo = _celula(log.titulo or log.tema)
        linhas.append(f"| [{log.id}]({log.caminho.name}) | {titulo} | {_celula(log.situacao)} |")
    return "\n".join(linhas)


# Cada índice: o arquivo e a função que gera o que fica entre os marcadores.
INDICES: tuple[tuple[str, Callable[[Path], str]], ...] = (
    (INDICE_ADR, tabela_adrs),
    (INDICE_SESSOES, tabela_sessoes),
)


def _com_tabela(texto: str, tabela: str, caminho: str) -> str:
    """Devolve `texto` com `tabela` entre os marcadores. O resto fica como está."""
    linhas = texto.split("\n")
    inicios = [i for i, linha in enumerate(linhas) if linha.strip() == INDICE_INICIO]
    fins = [i for i, linha in enumerate(linhas) if linha.strip() == INDICE_FIM]
    if not inicios or not fins:
        raise ErroDeIndice(
            caminho,
            f"`{caminho}` não tem os marcadores do índice. Ponha estas duas linhas onde a "
            f"tabela deve ficar, uma logo depois da outra, e rode de novo: "
            f"`{INDICE_INICIO}` e `{INDICE_FIM}`",
        )
    if len(inicios) > 1 or len(fins) > 1 or fins[0] < inicios[0]:
        raise ErroDeIndice(
            caminho,
            f"`{caminho}` tem os marcadores do índice repetidos ou fora de ordem (início nas "
            f"linhas {', '.join(str(i + 1) for i in inicios)}; fim nas linhas "
            f"{', '.join(str(i + 1) for i in fins)}). Deixe um par só, com "
            f"`{INDICE_INICIO}` antes de `{INDICE_FIM}`",
        )
    novas = [*linhas[: inicios[0] + 1], "", *tabela.split("\n"), "", *linhas[fins[0] :]]
    return "\n".join(novas)


def gerar(raiz: Path = RAIZ, conferir: bool = False) -> list[str]:
    """Refaz as tabelas dos dois índices.

    Devolve os caminhos (relativos à raiz) dos índices que estavam desatualizados.
    Com `conferir`, só os aponta. Sem `conferir`, regrava cada um. Se algum índice
    não puder ser gerado, levanta ErroDeIndice antes de gravar qualquer arquivo.
    """
    novos: dict[str, str] = {}
    for caminho, tabela in INDICES:
        arquivo = raiz / caminho
        atual = ler_texto(arquivo) if arquivo.is_file() else None
        if atual is None:
            raise ErroDeIndice(
                caminho,
                f"`{caminho}` não existe ou não é texto. Recrie o arquivo com os marcadores "
                f"`{INDICE_INICIO}` e `{INDICE_FIM}` e rode de novo",
            )
        atual = atual.replace("\r\n", "\n")
        novo = _com_tabela(atual, tabela(raiz), caminho)
        if novo != atual:
            novos[caminho] = novo
    if not conferir:
        for caminho, novo in novos.items():
            gravar_texto(raiz / caminho, novo)
    return list(novos)


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    analisador = argparse.ArgumentParser(
        prog="indices.py",
        description="Gera as tabelas de índice das ADRs e dos logs de sessão.",
        epilog="Códigos de saída: 0 em dia ou regravado, 1 desatualizado, 2 erro de uso.",
    )
    analisador.add_argument(
        "--conferir",
        action="store_true",
        help="não grava; sai com 1 se alguma tabela estiver desatualizada",
    )
    try:
        opcoes = analisador.parse_args(argv)
    except SystemExit as saida:
        return saida.code if isinstance(saida.code, int) else 2

    try:
        caminhos = gerar(raiz, conferir=opcoes.conferir)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2

    if opcoes.conferir:
        if not caminhos:
            print("índices em dia")
            return 0
        for caminho in caminhos:
            print(f"desatualizado: {caminho}")
        print("conserto: rode `uv run python tools/indices.py` e inclua o resultado no commit")
        return 1
    for caminho in caminhos:
        print(f"regravado: {caminho}")
    if not caminhos:
        print("índices em dia: nada a regravar")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
