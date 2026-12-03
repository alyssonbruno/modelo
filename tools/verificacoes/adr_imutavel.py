"""Verificação `adr_imutavel`: ADR aceita só muda a linha de status, e a revogada não muda.

O que confere: cada ADR que está `Aceita` na base de comparação continua com o
mesmo texto. Só a linha `- **Status:**` pode ter mudado, e só para
`Revogada pela [ADR NNNN](arquivo.md)`. Apagar ou renomear a ADR também reprova.
Para mudar uma decisão aceita, cria-se uma ADR nova que a substitui.

A ADR que está revogada na base é registro histórico: não muda em nada, nem na
linha de status. Sem isso, uma decisão seria reescrita em dois passos: primeiro
só o status passa a revogada, depois o texto muda e o status volta a `Aceita`.

A comparação parte do ponto em que o trabalho saiu da base (`git merge-base`),
para o que mudou na base depois disso não contar como mudança deste trabalho. Se
não há ponto comum, compara com a própria base.

Só roda com `--base`:
    uv run python tools/verificar.py --base origin/main --so adr_imutavel

Exceções em tools/excecoes/adr_imutavel.txt, com o nome do arquivo da ADR como
chave. Servem para a correção do link de um arquivo renomeado.

As regras estão na ADR 0001 (docs/adr/0001-registrar-decisoes-com-adrs.md).
"""

from __future__ import annotations

from pathlib import Path

from tools.comum import (
    AVISO,
    PASTA_ADR,
    PASTA_EXCECOES,
    RE_ARQUIVO_ADR,
    RE_CAMPO,
    RE_STATUS_REVOGADA,
    REPROVOU,
    SEM_GIT_CONSERTO,
    SEM_GIT_PROBLEMA,
    STATUS_ACEITA,
    Achado,
    Contexto,
    ErroDeUso,
    GitAusente,
    base_existe,
    campos,
    git,
)

NOME = "adr_imutavel"
DESCRICAO = "ADR aceita na base só muda a linha de status, e a revogada não muda"
PRECISA_DE_BASE = True

ARQUIVO_DE_EXCECOES = f"{PASTA_EXCECOES}/{NOME}.txt"
CONSERTO = (
    "desfaça a mudança e crie uma ADR nova que a substitua "
    '(`uv run python tools/adr.py nova "Título"`). Se foi só a correção do link de um '
    "arquivo renomeado, peça à pessoa responsável a exceção `{nome} | motivo` em "
    f"{ARQUIVO_DE_EXCECOES}"
)
CONSERTO_DA_REVOGADA = (
    "desfaça a mudança. Para a decisão voltar a valer ou mudar, crie uma ADR nova "
    '(`uv run python tools/adr.py nova "Título"`). Se foi só a correção do link de um '
    "arquivo renomeado, peça à pessoa responsável a exceção `{nome} | motivo` em "
    f"{ARQUIVO_DE_EXCECOES}"
)


def _achado(nivel: str, arquivo: str, mensagem: str, conserto: str, linha: int | None = None):
    return Achado(
        nivel=nivel,
        verificacao=NOME,
        arquivo=arquivo,
        mensagem=mensagem,
        linha=linha,
        conserto=conserto,
    )


def _linhas(texto: str) -> list[str]:
    """As linhas do texto, sem contar o fim de linha de cada sistema nem o do arquivo.

    A marca de ordem dos bytes do começo também não conta: `Contexto.texto` a tira, e o
    texto que vem do git a traz.
    """
    return texto.removeprefix("\ufeff").replace("\r\n", "\n").rstrip("\n").split("\n")


def _sem_status(texto: str) -> tuple[list[str], int | None]:
    """As linhas do texto sem a linha de status, e o índice em que ela estava."""
    linhas = _linhas(texto)
    for indice, linha in enumerate(linhas):
        if linha.startswith("## "):
            break
        achou = RE_CAMPO.match(linha)
        if achou and achou.group(1).strip() == "Status":
            return [*linhas[:indice], *linhas[indice + 1 :]], indice
    return linhas, None


def _primeira_diferenca(antes: list[str], agora: list[str], status: int | None) -> int:
    """Número, no arquivo de agora, da primeira linha que difere da base."""
    indice = next(
        (i for i, (a, b) in enumerate(zip(antes, agora, strict=False)) if a != b),
        min(len(antes), len(agora)),
    )
    if status is not None and indice >= status:
        indice += 1
    return indice + 1


def verificar(ctx: Contexto) -> list[Achado]:
    base = ctx.base or ""
    if not base:
        return [
            _achado(
                REPROVOU,
                "",
                "a verificação compara o trabalho com uma base, e nenhuma foi informada",
                "rode `uv run python tools/verificar.py --base origin/main --so adr_imutavel`",
            )
        ]
    try:
        existe = base_existe(base, ctx.raiz)
    except GitAusente:
        return [_achado(REPROVOU, "", SEM_GIT_PROBLEMA, SEM_GIT_CONSERTO)]
    if not existe:
        return [
            _achado(
                REPROVOU,
                "",
                f"a base `{base}` não existe neste repositório",
                "confira o nome dado em --base e traga a referência com `git fetch`",
            )
        ]
    ponto = git("merge-base", base, "HEAD", raiz=ctx.raiz, conferir=False) or base
    mudancas = git(
        "diff", "--name-status", "--no-renames", "-z", ponto, "--", PASTA_ADR, raiz=ctx.raiz
    )
    partes = [parte for parte in mudancas.split("\0") if parte]
    excecoes = ctx.excecoes(NOME)
    achados: list[Achado] = []
    mudaram: set[str] = set()

    for estado, caminho in zip(partes[0::2], partes[1::2], strict=False):
        nome = Path(caminho).name
        if Path(caminho).parent != Path(PASTA_ADR) or not RE_ARQUIVO_ADR.match(nome):
            continue
        if estado.startswith("A"):
            continue  # arquivo novo: não existia na base
        try:
            texto_na_base = git("show", f"{ponto}:{caminho}", raiz=ctx.raiz)
        except ErroDeUso:
            continue
        status_na_base = campos(texto_na_base).get("Status", "")
        revogada_na_base = bool(RE_STATUS_REVOGADA.match(status_na_base))
        if status_na_base != STATUS_ACEITA and not revogada_na_base:
            continue
        mudaram.add(nome)
        if nome in excecoes or caminho in excecoes:
            continue
        conserto = CONSERTO.format(nome=nome)
        texto = ctx.texto(caminho)
        if texto is None and revogada_na_base:
            achados.append(
                _achado(
                    REPROVOU,
                    caminho,
                    "a ADR estava revogada na base e foi apagada ou renomeada",
                    "restaure o arquivo com o mesmo nome: a ADR revogada é registro histórico "
                    "e não se apaga",
                )
            )
            continue
        if texto is None:
            achados.append(
                _achado(
                    REPROVOU,
                    caminho,
                    "a ADR estava aceita na base e foi apagada ou renomeada",
                    "restaure o arquivo com o mesmo nome: ADR aceita não se apaga. Para ela "
                    "deixar de valer, crie a ADR que a substitui e rode "
                    "`uv run python tools/adr.py revogar NNNN --pela MMMM`",
                )
            )
            continue
        if revogada_na_base:
            antes, agora = _linhas(texto_na_base), _linhas(texto)
            if antes != agora:
                achados.append(
                    _achado(
                        REPROVOU,
                        caminho,
                        "a ADR estava revogada na base e mudou: a ADR revogada é registro "
                        "histórico, não muda nem volta a valer",
                        CONSERTO_DA_REVOGADA.format(nome=nome),
                        _primeira_diferenca(antes, agora, None),
                    )
                )
            continue
        antes, _ = _sem_status(texto_na_base)
        agora, indice_do_status = _sem_status(texto)
        if antes != agora:
            achados.append(
                _achado(
                    REPROVOU,
                    caminho,
                    "a ADR estava aceita na base e o texto dela mudou: ADR aceita só muda a "
                    "linha de status",
                    conserto,
                    _primeira_diferenca(antes, agora, indice_do_status),
                )
            )
            continue
        status = campos(texto).get("Status", "")
        if status != STATUS_ACEITA and not RE_STATUS_REVOGADA.match(status):
            achados.append(
                _achado(
                    REPROVOU,
                    caminho,
                    f"a ADR estava aceita na base e o status passou a `{status}`: uma ADR "
                    "aceita só deixa de valer quando outra a revoga",
                    f"devolva o status a `{STATUS_ACEITA}`. Para revogá-la, crie a ADR que a "
                    "substitui e rode `uv run python tools/adr.py revogar NNNN --pela MMMM`",
                    (indice_do_status or 0) + 1,
                )
            )

    for chave in excecoes:
        if Path(chave).name not in mudaram:
            achados.append(
                _achado(
                    AVISO,
                    ARQUIVO_DE_EXCECOES,
                    f"a exceção `{chave}` não está em uso: essa ADR não mudou em relação à base",
                    "apague a linha: a exceção vale para uma correção e sai depois do merge",
                )
            )
    return achados
