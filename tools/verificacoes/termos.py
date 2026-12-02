"""Termos vetados: nomes que nunca podem aparecer no repositório.

O que confere: nenhum termo de tools/termos-vetados.txt aparece no conteúdo de
um arquivo de texto nem no caminho de um arquivo. A comparação não diferencia
maiúsculas de minúsculas e vale por palavra inteira: "lima" não casa com
"limão" nem com "climatizar", e casa com "relatorio_lima.md". Acento conta. Um
termo com mais de uma palavra casa também quando a linha quebra no meio dele.

A lista nasce vazia. Quem adota o modelo põe nela os nomes de clientes, de
pessoas e de marcas que não podem aparecer. Cada linha é `termo | motivo`;
linha sem motivo não vale e reprova.

Ficam de fora: a própria lista, a pasta tools/excecoes/ (as chaves repetem os
termos) e as pastas com um arquivo `.ponte` (cópias feitas por
tools/pontes.py).

Exceções em tools/excecoes/termos.txt, com a chave `arquivo:termo`.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from tools.comum import PASTA_EXCECOES, REPROVOU, Achado, Contexto, ler_excecoes

NOME = "termos"
DESCRICAO = "nenhum termo de tools/termos-vetados.txt aparece no repositório"

ARQUIVO_DE_TERMOS = "tools/termos-vetados.txt"

# Quantas linhas a mensagem lista quando o termo se repete no arquivo.
_LINHAS_NA_MENSAGEM = 5


def _nfc(texto: str) -> str:
    """Forma única dos acentos, para "ã" casar com "a" seguido de til."""
    return unicodedata.normalize("NFC", texto)


def ler_termos(raiz: Path) -> tuple[dict[str, str], list[int]]:
    """Lê a lista: devolve (termo -> motivo, números das linhas sem motivo)."""
    validos, sem_motivo = ler_excecoes(raiz / ARQUIVO_DE_TERMOS)
    return {_nfc(termo): motivo for termo, motivo in validos.items()}, sem_motivo


def expressao(termos: list[str]) -> re.Pattern[str]:
    """Uma só expressão regular para todos os termos: cada termo é um grupo.

    Letra ou dígito colado ao termo impede o casamento. O sublinhado e o hífen
    não impedem, porque separam palavras em nomes de arquivo e de variável.
    """
    grupos = []
    for termo in termos:
        palavras = [re.escape(palavra) for palavra in termo.split()]
        grupos.append("(" + r"\s+".join(palavras) + ")")
    return re.compile(r"(?<![^\W_])(?:" + "|".join(grupos) + r")(?![^\W_])", re.IGNORECASE)


def ocorrencias(padrao: re.Pattern[str], termos: list[str], texto: str) -> dict[str, list[int]]:
    """Termos que aparecem no texto, cada um com as linhas em que aparece."""
    achadas: dict[str, list[int]] = {}
    # A linha se conta a partir da ocorrência anterior: uma passada só pelo texto.
    linha, contado = 1, 0
    for achou in padrao.finditer(texto):
        termo = termos[(achou.lastindex or 1) - 1]
        linha += texto.count("\n", contado, achou.start())
        contado = achou.start()
        linhas = achadas.setdefault(termo, [])
        if not linhas or linhas[-1] != linha:
            linhas.append(linha)
    return achadas


def _arquivos_de_conteudo(ctx: Contexto) -> list[Path]:
    """Arquivos do repositório, menos as cópias de skills feitas por tools/pontes.py."""
    arquivos = ctx.arquivos()
    pontes = {arquivo.parent for arquivo in arquivos if arquivo.name == ".ponte"}
    return [arquivo for arquivo in arquivos if not pontes.intersection(arquivo.parents)]


def _onde_mais(linhas: list[int]) -> str:
    """Complemento da mensagem quando o termo aparece em mais de uma linha."""
    if len(linhas) < 2:
        return ""
    mostradas = ", ".join(str(numero) for numero in linhas[:_LINHAS_NA_MENSAGEM])
    resto = "..." if len(linhas) > _LINHAS_NA_MENSAGEM else ""
    return f" (em {len(linhas)} linhas deste arquivo: {mostradas}{resto})"


def _excecao(arquivo: str, termo: str) -> str:
    return (
        "Se este arquivo precisa citar o nome, proponha à pessoa responsável a linha "
        f"`{arquivo}:{termo} | motivo` em tools/excecoes/termos.txt."
    )


def verificar(ctx: Contexto) -> list[Achado]:
    motivos, sem_motivo = ler_termos(ctx.raiz)
    achados = [
        Achado(
            nivel=REPROVOU,
            verificacao=NOME,
            arquivo=ARQUIVO_DE_TERMOS,
            linha=numero,
            mensagem="linha sem motivo: o termo dela não está sendo conferido",
            conserto="escreva a linha no formato `termo | motivo`",
        )
        for numero in sem_motivo
    ]
    if not motivos:
        return achados

    # Os mais longos primeiro: entre "nome" e "nome composto", vale o mais específico.
    termos = sorted(motivos, key=len, reverse=True)
    padrao = expressao(termos)
    excecoes = {_nfc(chave).casefold() for chave in ctx.excecoes(NOME)}
    for arquivo in _arquivos_de_conteudo(ctx):
        nome = arquivo.as_posix()
        if nome == ARQUIVO_DE_TERMOS or nome.startswith(PASTA_EXCECOES + "/"):
            continue
        texto = ctx.texto(arquivo)
        no_conteudo = ocorrencias(padrao, termos, _nfc(texto)) if texto else {}
        no_caminho = ocorrencias(padrao, termos, _nfc(nome))
        for termo in termos:
            if termo not in no_caminho and termo not in no_conteudo:
                continue
            if _nfc(f"{nome}:{termo}").casefold() in excecoes:
                continue
            motivo = motivos[termo]
            if termo in no_caminho:
                achados.append(
                    Achado(
                        nivel=REPROVOU,
                        verificacao=NOME,
                        arquivo=nome,
                        mensagem=(
                            f'o termo vetado "{termo}" está no caminho do arquivo '
                            f"(motivo do veto: {motivo})"
                        ),
                        conserto=f"renomeie o arquivo ou a pasta. {_excecao(nome, termo)}",
                    )
                )
            if termo in no_conteudo:
                linhas = no_conteudo[termo]
                achados.append(
                    Achado(
                        nivel=REPROVOU,
                        verificacao=NOME,
                        arquivo=nome,
                        linha=linhas[0],
                        mensagem=(
                            f'o termo vetado "{termo}" aparece no texto{_onde_mais(linhas)} '
                            f"(motivo do veto: {motivo})"
                        ),
                        conserto=(
                            "troque o nome por um papel ou por um nome fictício, como "
                            f'"Pessoa de Teste". {_excecao(nome, termo)}'
                        ),
                    )
                )
    return achados
