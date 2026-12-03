"""Roda as verificações do repositório e diz o que consertar.

Uso:
    uv run python tools/verificar.py                 todas as verificações
    uv run python tools/verificar.py --lista         mostra as verificações que existem
    uv run python tools/verificar.py --so skills,adrs
    uv run python tools/verificar.py --base origin/main
    uv run python tools/verificar.py --estrito       aviso também reprova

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
from tools.comum import AVISO, RAIZ, REPROVOU, Achado, Contexto, ErroDeUso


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


def rodar(
    raiz: Path = RAIZ,
    base: str | None = None,
    so: list[str] | None = None,
) -> tuple[list[tuple[str, str, list[Achado]]], list[str]]:
    """Roda as verificações e devolve (resultados, puladas).

    Cada resultado é (nome, descrição, achados). Uma verificação que levanta
    exceção vira um achado de reprovação, para que as outras rodem até o fim.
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
    contexto = Contexto(raiz=raiz, base=base)
    resultados = []
    puladas = []
    for modulo in disponiveis:
        if so and modulo.NOME not in so:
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


def relatorio(resultados: list[tuple[str, str, list[Achado]]], puladas: list[str]) -> str:
    """Texto do resultado: uma linha por verificação e, depois, os achados."""
    linhas = []
    for nome, descricao, achados in resultados:
        contagem = f" ({len(achados)})" if achados else ""
        linhas.append(f"{veredito(achados):9} {nome}{contagem}: {descricao}")
    for nome in puladas:
        linhas.append(f"{'pulada':9} {nome}: só roda com --base <referência do git>")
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
    opcoes = analisador.parse_args(argv)

    if opcoes.lista:
        for modulo in modulos():
            marca = " (precisa de --base)" if getattr(modulo, "PRECISA_DE_BASE", False) else ""
            print(f"{modulo.NOME}{marca}: {getattr(modulo, 'DESCRICAO', '')}")
        return 0

    so = None
    if opcoes.so is not None:
        so = [nome.strip() for nome in opcoes.so.split(",") if nome.strip()]
        if not so:
            print("erro: --so pede ao menos um nome de verificação (veja --lista)", file=sys.stderr)
            return 2
    try:
        resultados, puladas = rodar(raiz=raiz, base=opcoes.base, so=so)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    print(relatorio(resultados, puladas))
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
