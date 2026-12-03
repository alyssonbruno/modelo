"""Cria, aceita, revoga e lista as ADRs (registros de decisão) de docs/adr/.

Uso:
    uv run python tools/adr.py nova "Título da decisão"
    uv run python tools/adr.py aceitar NNNN
    uv run python tools/adr.py revogar NNNN --pela MMMM
    uv run python tools/adr.py lista [--vigentes]

O que faz:
    nova     cria o arquivo NNNN-titulo.md a partir de docs/adr/template.md, com o
             próximo número, a data de hoje e o link do log da sessão aberta. A ADR
             nasce sempre `Proposta`. Imprime o caminho do arquivo criado.
    aceitar  passa a ADR de `Proposta` para `Aceita`. Recusa enquanto o arquivo
             tiver campo por preencher.
    revogar  passa a ADR NNNN de `Aceita` para `Revogada pela [ADR MMMM](arquivo)`.
             A MMMM precisa estar `Aceita` e citar "ADR NNNN" no texto. As ADRs
             que já apontavam a NNNN como a que as revogou passam a apontar a MMMM.
    lista    mostra o número, o status e o título de cada ADR. Com --vigentes, só
             as `Aceita`.

NNNN vale com ou sem zeros à esquerda. Os comandos que gravam refazem os índices
(tools/indices.py) e não fazem commit: o commit é de quem roda, com o rodapé
`ADR: NNNN`. Diante de qualquer recusa, nada é gravado.

As regras das ADRs estão na ADR 0001 (docs/adr/0001-registrar-decisoes-com-adrs.md).

Como desfazer, antes do commit: `nova` se desfaz apagando o arquivo criado e
rodando `uv run python tools/indices.py`; `aceitar` e `revogar` se desfazem com
`git restore <arquivos alterados> docs/adr/README.md`. Depois do commit, use
`git revert <commit>`.

Códigos de saída: 0 = feito; 2 = erro de uso.
"""

from __future__ import annotations

import argparse
import posixpath
import re
import sys
from pathlib import Path

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import indices
from tools.comum import (
    MARCADOR,
    MODELO_ADR,
    PASTA_ADR,
    RAIZ,
    STATUS_ACEITA,
    STATUS_PROPOSTA,
    Adr,
    ErroDeUso,
    adrs,
    configuracao,
    gravar_texto,
    hoje,
    ler_texto,
    sessao_aberta,
    slug,
    trocar_campo,
)

# O que o modelo traz na primeira linha e a ferramenta troca.
NUMERO_DO_MODELO = "NNNN"
TITULO_DO_MODELO = "Título da decisão"
SESSAO_POR_PREENCHER = f"{MARCADOR}: link do log da sessão -->"
RE_NUMERO_NO_NOME = re.compile(r"^(\d{4})-")


def linhas_com_marcador(texto: str) -> list[tuple[int, str]]:
    """Linhas (número e conteúdo) que ainda têm o marcador de campo por preencher."""
    return [
        (numero, linha.strip())
        for numero, linha in enumerate(texto.split("\n"), start=1)
        if MARCADOR in linha
    ]


def _ler(arquivo: Path, nome: str) -> str:
    texto = ler_texto(arquivo) if arquivo.is_file() else None
    if texto is None:
        raise ErroDeUso(f"`{nome}` não existe ou não é texto")
    return texto.replace("\r\n", "\n")


def _numero(texto: str) -> int:
    """Número de ADR vindo da linha de comando, com ou sem zeros à esquerda."""
    limpo = texto.strip()
    if not re.fullmatch(r"[0-9]{1,4}", limpo) or int(limpo) == 0:
        raise ErroDeUso(f"{texto!r} não é um número de ADR: use de 1 a 9999, como em `0007` ou `7`")
    return int(limpo)


def _achar(raiz: Path, numero: int) -> Adr:
    candidatas = [adr for adr in adrs(raiz) if adr.numero == numero]
    if not candidatas:
        raise ErroDeUso(
            f"a ADR {numero:04d} não existe em {PASTA_ADR}/. Veja as que existem com "
            "`uv run python tools/adr.py lista`"
        )
    if len(candidatas) > 1:
        nomes = ", ".join(adr.caminho.name for adr in candidatas)
        raise ErroDeUso(
            f"há mais de um arquivo com o número {numero:04d}: {nomes}. Renumere um deles antes"
        )
    return candidatas[0]


def _proximo_numero(raiz: Path) -> int:
    """Maior número já usado em docs/adr/ mais um, mesmo em nome fora do formato."""
    pasta = raiz / PASTA_ADR
    usados = [0]
    if pasta.is_dir():
        for arquivo in pasta.iterdir():
            achou = RE_NUMERO_NO_NOME.match(arquivo.name)
            if achou:
                usados.append(int(achou.group(1)))
    proximo = max(usados) + 1
    if proximo > 9999:
        raise ErroDeUso("a numeração das ADRs chegou a 9999: não há número livre")
    return proximo


def criar(titulo: str, raiz: Path = RAIZ) -> tuple[Path, list[str]]:
    """Cria uma ADR `Proposta` do modelo. Devolve o caminho relativo e os avisos."""
    titulo = " ".join(titulo.split())
    if not titulo:
        raise ErroDeUso(
            'o título está vazio. Exemplo: `nova "Guardar os dados em arquivos de texto"`'
        )
    numero = _proximo_numero(raiz)
    limite = int(configuracao(raiz)["adr_slug_max"])
    caminho = Path(PASTA_ADR) / f"{numero:04d}-{slug(titulo, limite)}.md"
    if (raiz / caminho).exists():
        raise ErroDeUso(f"`{caminho.as_posix()}` já existe: a ferramenta nunca sobrescreve uma ADR")

    linhas = _ler(raiz / MODELO_ADR, MODELO_ADR).split("\n")
    if NUMERO_DO_MODELO not in linhas[0] or TITULO_DO_MODELO not in linhas[0]:
        raise ErroDeUso(
            f"a primeira linha de `{MODELO_ADR}` precisa ser "
            f"`# ADR {NUMERO_DO_MODELO}: {TITULO_DO_MODELO}`: é ela que a ferramenta troca"
        )
    linhas[0] = (
        linhas[0].replace(NUMERO_DO_MODELO, f"{numero:04d}").replace(TITULO_DO_MODELO, titulo)
    )

    avisos = []
    log = sessao_aberta(raiz)
    if log:
        relativo = posixpath.relpath(log.caminho.as_posix(), PASTA_ADR)
        sessao = f"[{log.id}]({relativo})"
    else:
        sessao = SESSAO_POR_PREENCHER
        avisos.append(
            "não há sessão aberta neste ramo: o campo `Sessão` ficou por preencher. Abra a "
            "sessão com `uv run python tools/sessao.py abrir <tema>` ou ponha o link do log à mão"
        )
    try:
        texto = trocar_campo("\n".join(linhas), "Data", hoje().isoformat())
        texto = trocar_campo(texto, "Sessão", sessao)
    except ErroDeUso as erro:
        raise ErroDeUso(f"`{MODELO_ADR}` está incompleto: {erro}") from erro

    indices.gerar(raiz, conferir=True)  # recusa antes de gravar se o índice não puder ser refeito
    gravar_texto(raiz / caminho, texto)
    indices.gerar(raiz)
    return caminho, avisos


def aceitar(numero: int, raiz: Path = RAIZ) -> Path:
    """Passa a ADR de `Proposta` para `Aceita`. Devolve o caminho relativo."""
    adr = _achar(raiz, numero)
    if adr.status != STATUS_PROPOSTA:
        raise ErroDeUso(
            f"a ADR {numero:04d} está com o status `{adr.status}`: só uma `{STATUS_PROPOSTA}` "
            "pode ser aceita"
        )
    pendentes = linhas_com_marcador(adr.texto)
    if pendentes:
        lista = "\n".join(f"  linha {n}: {linha[:90]}" for n, linha in pendentes)
        raise ErroDeUso(
            f"a ADR {numero:04d} ainda tem {len(pendentes)} campo(s) por preencher em "
            f"`{adr.caminho.as_posix()}`:\n{lista}\n"
            'Preencha cada um (ou escreva "Nenhuma.") e rode de novo'
        )
    indices.gerar(raiz, conferir=True)
    texto = trocar_campo(adr.texto.replace("\r\n", "\n"), "Status", STATUS_ACEITA)
    gravar_texto(raiz / adr.caminho, texto)
    indices.gerar(raiz)
    return adr.caminho


def revogar(numero: int, pela: int, raiz: Path = RAIZ) -> list[Path]:
    """Revoga a ADR `numero` pela ADR `pela`. Devolve os arquivos alterados."""
    if numero == pela:
        raise ErroDeUso(
            f"a ADR {numero:04d} não revoga a si mesma: informe em --pela a ADR nova que a "
            "substitui"
        )
    antiga = _achar(raiz, numero)
    nova = _achar(raiz, pela)
    if not antiga.aceita:
        raise ErroDeUso(
            f"a ADR {numero:04d} está com o status `{antiga.status}`: só uma ADR "
            f"`{STATUS_ACEITA}` pode ser revogada"
        )
    if not nova.aceita:
        raise ErroDeUso(
            f"a ADR {pela:04d} está com o status `{nova.status}`: a ADR que revoga precisa "
            f"estar `{STATUS_ACEITA}`. Se ela é `{STATUS_PROPOSTA}`, peça o aceite e rode "
            f"`uv run python tools/adr.py aceitar {pela:04d}` antes"
        )
    if not re.search(rf"\bADR {numero:04d}\b", nova.texto):
        raise ErroDeUso(
            f'o texto da ADR {pela:04d} não cita "ADR {numero:04d}". A ADR nova diz quais '
            "substitui e repete o que continua valendo delas. Se a "
            f"{pela:04d} ainda não foi mesclada, acrescente a citação. Se já foi, ela não se "
            f"edita: crie uma ADR nova que substitua a {numero:04d}"
        )
    status = f"Revogada pela [ADR {pela:04d}]({nova.caminho.name})"
    # As que a `numero` tinha revogado passam a apontar a ADR que vale hoje.
    alvos = [antiga, *(adr for adr in adrs(raiz) if adr.revogada_pela == numero)]
    novos = {
        adr.caminho: trocar_campo(adr.texto.replace("\r\n", "\n"), "Status", status)
        for adr in alvos
    }
    indices.gerar(raiz, conferir=True)
    for caminho, texto in novos.items():
        gravar_texto(raiz / caminho, texto)
    indices.gerar(raiz)
    return list(novos)


def linhas_da_lista(raiz: Path = RAIZ, vigentes: bool = False) -> list[str]:
    """Uma linha `NNNN  status  título` por ADR, em ordem de número."""
    escolhidas = [adr for adr in adrs(raiz) if adr.aceita or not vigentes]

    def status_curto(adr: Adr) -> str:
        if adr.revogada_pela is not None:
            return f"Revogada pela ADR {adr.revogada_pela:04d}"
        return adr.status or "(sem status)"

    largura = max((len(status_curto(adr)) for adr in escolhidas), default=0)
    return [
        f"{adr.numero:04d}  {status_curto(adr).ljust(largura)}  {adr.titulo or adr.slug}"
        for adr in escolhidas
    ]


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    analisador = argparse.ArgumentParser(
        prog="adr.py",
        description="Cria, aceita, revoga e lista as ADRs de docs/adr/.",
        epilog="Códigos de saída: 0 feito, 2 erro de uso. Nenhum comando faz commit.",
    )
    comandos = analisador.add_subparsers(dest="comando", required=True, metavar="comando")
    nova = comandos.add_parser("nova", help="cria uma ADR Proposta a partir do modelo")
    nova.add_argument("titulo", help="título da decisão, entre aspas")
    aceita = comandos.add_parser("aceitar", help="passa uma ADR de Proposta para Aceita")
    aceita.add_argument("numero", metavar="NNNN")
    revoga = comandos.add_parser("revogar", help="revoga uma ADR Aceita pela ADR que a substitui")
    revoga.add_argument("numero", metavar="NNNN")
    revoga.add_argument("--pela", required=True, metavar="MMMM", help="a ADR que a substitui")
    lista = comandos.add_parser("lista", help="mostra o número, o status e o título de cada ADR")
    lista.add_argument("--vigentes", action="store_true", help="só as ADRs de status Aceita")
    try:
        opcoes = analisador.parse_args(argv)
    except SystemExit as saida:
        return saida.code if isinstance(saida.code, int) else 2

    try:
        if opcoes.comando == "nova":
            caminho, avisos = criar(opcoes.titulo, raiz)
            for aviso in avisos:
                print(f"aviso: {aviso}", file=sys.stderr)
            print(caminho.as_posix())
        elif opcoes.comando == "aceitar":
            caminho = aceitar(_numero(opcoes.numero), raiz)
            print(f"{caminho.as_posix()}: {STATUS_ACEITA}")
            print("Registre no log da sessão quem aceitou e com que palavras.")
        elif opcoes.comando == "revogar":
            pela = _numero(opcoes.pela)
            for caminho in revogar(_numero(opcoes.numero), pela, raiz):
                print(f"{caminho.as_posix()}: Revogada pela ADR {pela:04d}")
        else:
            linhas = linhas_da_lista(raiz, vigentes=opcoes.vigentes)
            if not linhas:
                print("Nenhuma ADR aceita." if opcoes.vigentes else indices.SEM_ADRS)
            for linha in linhas:
                print(linha)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
