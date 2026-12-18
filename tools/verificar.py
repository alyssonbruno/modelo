"""Roda as verificações do repositório e diz o que consertar.

Uso:
    uv run python tools/verificar.py                 as verificações ligadas
    uv run python tools/verificar.py --lista         mostra as que existem e as ligadas
    uv run python tools/verificar.py --so skills,adrs
    uv run python tools/verificar.py --base origin/main
    uv run python tools/verificar.py --estrito       aviso também reprova
    uv run python tools/verificar.py --todas         também as desligadas

Ligar e desligar: só rodam as verificações da lista `verificacoes_ligadas`, em
[tool.modelo] do pyproject.toml. O modelo vem com a lista vazia: a sessão
inaugural do repositório pergunta à pessoa responsável quais ligar
(docs/processo/adotar-o-modelo.md). Sem a chave, todas rodam, como antes de a
lista existir: configuração que falta não desliga proteção calada. Os ganchos do
git, o `encerrar` da sessão e a integração contínua rodam só as ligadas. `--so`
escolhe entre as ligadas; com `--todas`, entre todas.

O que faz: carrega cada módulo de tools/verificacoes/, roda todos (uma falha
não para as outras) e lista os achados no fim, cada um com o arquivo, a linha e
o conserto. Não altera nenhum arquivo.

Cada verificação tem um de três resultados: passou, aviso (pede julgamento de
uma pessoa e não reprova) ou reprovou (régua objetiva).

Códigos de saída: 0 = nenhuma reprovação; 1 = alguma reprovação (ou aviso, com
--estrito); 2 = erro de uso ou verificação que quebrou.

As verificações com PRECISA_DE_BASE comparam o trabalho com uma referência do
git e só rodam com --base.
"""

from __future__ import annotations

import argparse
import importlib
import pkgutil
import sys
import traceback
from pathlib import Path
from types import ModuleType, SimpleNamespace

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import verificacoes
from tools.comum import (
    AVISO,
    RAIZ,
    REPROVOU,
    Achado,
    Contexto,
    ErroDeUso,
    configuracao,
    lista_de_textos,
)

CHAVE_LIGADAS = "verificacoes_ligadas"


def modulos() -> list[ModuleType | SimpleNamespace]:
    """Módulos de tools/verificacoes/ que seguem o contrato, em ordem de nome."""
    achados = []
    for info in pkgutil.iter_modules(verificacoes.__path__):
        if info.name.startswith("_"):
            continue
        try:
            modulo = importlib.import_module(f"tools.verificacoes.{info.name}")
        except Exception as erro:
            # Um módulo que não carrega não pode calar os outros: ele entra como
            # verificação que quebra, e o executor a relata e segue.
            achados.append(_quebrada(info.name, erro))
            continue
        if hasattr(modulo, "NOME") and hasattr(modulo, "verificar"):
            achados.append(modulo)
    return sorted(achados, key=lambda m: m.NOME)


def _quebrada(nome: str, erro: Exception) -> SimpleNamespace:
    """Substituto de um módulo que não carregou: ao rodar, levanta o erro da carga."""

    def verificar(_ctx: Contexto) -> list[Achado]:
        raise erro

    return SimpleNamespace(
        NOME=nome,
        DESCRICAO="o módulo desta verificação não carregou",
        PRECISA_DE_BASE=False,
        verificar=verificar,
    )


def ligadas(raiz: Path = RAIZ) -> list[str] | None:
    """Os nomes de `verificacoes_ligadas`, ou None (todas) se a chave falta.

    Nome que não é de verificação nenhuma é erro de uso: o erro de digitação
    não pode desligar uma verificação sem ninguém ver.
    """
    config = configuracao(raiz)
    if CHAVE_LIGADAS not in config:
        return None
    nomes = lista_de_textos(config, CHAVE_LIGADAS)
    existentes = [m.NOME for m in modulos()]
    desconhecidas = [nome for nome in nomes if nome not in existentes]
    if desconhecidas:
        raise ErroDeUso(
            f"`{CHAVE_LIGADAS}`, em [tool.modelo] do pyproject.toml, cita verificação que não "
            f"existe: {', '.join(desconhecidas)}. As que existem: {', '.join(existentes)}"
        )
    return nomes


def desligadas(raiz: Path = RAIZ) -> list[str]:
    """As verificações que existem e não estão ligadas."""
    nomes = ligadas(raiz)
    if nomes is None:
        return []
    return [m.NOME for m in modulos() if m.NOME not in nomes]


def rodar(
    raiz: Path = RAIZ,
    base: str | None = None,
    so: list[str] | None = None,
    todas: bool = False,
) -> tuple[list[tuple[str, str, list[Achado]]], list[str]]:
    """Roda as verificações ligadas e devolve (resultados, puladas).

    Cada resultado é (nome, descrição, achados). Uma verificação que levanta
    exceção vira um achado de reprovação, para que as outras rodem até o fim.
    As desligadas não rodam nem entram em `puladas` (veja `desligadas`), salvo
    com `todas`.
    """
    if base is not None and (not base.strip() or base.startswith("-")):
        raise ErroDeUso(
            f"`--base` pede uma referência do git (ramo, etiqueta ou hash), e recebeu `{base}`. "
            "Exemplo: `--base origin/main`"
        )
    disponiveis = modulos()
    nomes = [m.NOME for m in disponiveis]
    if so:
        desconhecidas = [nome for nome in so if nome not in nomes]
        if desconhecidas:
            raise ErroDeUso(
                f"verificação desconhecida: {', '.join(desconhecidas)}. "
                f"As que existem: {', '.join(nomes)}"
            )
    fora = set() if todas else set(desligadas(raiz))
    contexto = Contexto(raiz=raiz, base=base)
    resultados = []
    puladas = []
    for modulo in disponiveis:
        if (so and modulo.NOME not in so) or modulo.NOME in fora:
            continue
        if getattr(modulo, "PRECISA_DE_BASE", False) and not base:
            puladas.append(modulo.NOME)
            continue
        try:
            achados = list(modulo.verificar(contexto))
        except Exception as erro:
            detalhe = traceback.format_exc(limit=3).strip().splitlines()[-1]
            achados = [
                Achado(
                    nivel=REPROVOU,
                    verificacao=modulo.NOME,
                    arquivo="",
                    mensagem=f"a verificação quebrou: {erro!r} ({detalhe})",
                    conserto="corrija o módulo em tools/verificacoes/ ou o arquivo que ele lia",
                )
            ]
        resultados.append((modulo.NOME, getattr(modulo, "DESCRICAO", ""), achados))
    return resultados, puladas


def veredito(achados: list[Achado]) -> str:
    if any(a.nivel == REPROVOU for a in achados):
        return REPROVOU
    if achados:
        return AVISO
    return "passou"


def relatorio(
    resultados: list[tuple[str, str, list[Achado]]],
    puladas: list[str],
    desligadas: list[str] | None = None,
) -> str:
    """Texto do resultado: uma linha por verificação e, depois, os achados."""
    linhas = []
    for nome, descricao, achados in resultados:
        contagem = f" ({len(achados)})" if achados else ""
        linhas.append(f"{veredito(achados):9} {nome}{contagem}: {descricao}")
    for nome in puladas:
        linhas.append(f"{'pulada':9} {nome}: só roda com --base <referência do git>")
    if desligadas:
        linhas.append(
            f"{'desligada':9} {', '.join(desligadas)}: para ligar, ponha o nome em "
            f"`{CHAVE_LIGADAS}`, no pyproject.toml; para rodar uma vez, use --todas"
        )
    todos = [a for _, _, achados in resultados for a in achados]
    if todos:
        linhas.append("")
    for achado in todos:
        linhas.append(f"[{achado.nivel}] {achado.verificacao}: {achado.onde()}")
        linhas.append(f"    {achado.mensagem}")
        if achado.conserto:
            linhas.append(f"    conserto: {achado.conserto}")
    reprovacoes = sum(1 for a in todos if a.nivel == REPROVOU)
    avisos = sum(1 for a in todos if a.nivel == AVISO)
    linhas.append("")
    linhas.append(
        f"{len(resultados)} verificações, {reprovacoes} reprovações, {avisos} avisos"
        + (f", {len(puladas)} puladas" if puladas else "")
        + (f", {len(desligadas)} desligadas" if desligadas else "")
    )
    return "\n".join(linhas)


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    analisador = argparse.ArgumentParser(
        description="Roda as verificações do repositório.",
        epilog="Códigos de saída: 0 sem reprovação, 1 com reprovação, 2 erro de uso.",
    )
    analisador.add_argument("--so", help="só estas verificações, separadas por vírgula")
    analisador.add_argument("--base", help="referência do git para comparar (ex.: origin/main)")
    analisador.add_argument("--estrito", action="store_true", help="aviso também reprova")
    analisador.add_argument("--lista", action="store_true", help="lista as verificações e sai")
    analisador.add_argument(
        "--todas", action="store_true", help=f"roda também as que não estão em {CHAVE_LIGADAS}"
    )
    opcoes = analisador.parse_args(argv)

    try:
        fora = desligadas(raiz)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2

    if opcoes.lista:
        for modulo in modulos():
            marca = " (precisa de --base)" if getattr(modulo, "PRECISA_DE_BASE", False) else ""
            estado = "desligada" if modulo.NOME in fora else "ligada"
            print(f"{estado:9} {modulo.NOME}{marca}: {getattr(modulo, 'DESCRICAO', '')}")
        return 0

    so = None
    if opcoes.so is not None:
        so = [nome.strip() for nome in opcoes.so.split(",") if nome.strip()]
        if not so:
            print("erro: --so pede ao menos um nome de verificação (veja --lista)", file=sys.stderr)
            return 2
    try:
        resultados, puladas = rodar(raiz=raiz, base=opcoes.base, so=so, todas=opcoes.todas)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    fora_do_pedido = [] if opcoes.todas else [nome for nome in fora if not so or nome in so]
    print(relatorio(resultados, puladas, fora_do_pedido))
    todos = [a for _, _, achados in resultados for a in achados]
    quebrou = any("a verificação quebrou" in a.mensagem for a in todos)
    if quebrou:
        return 2
    if any(a.nivel == REPROVOU for a in todos):
        return 1
    if opcoes.estrito and todos:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
