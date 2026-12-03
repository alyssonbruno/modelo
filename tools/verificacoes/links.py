"""Todo link relativo de um Markdown aponta para algo que existe no repositório.

Uso:
    uv run python tools/verificar.py --so links

O que confere, em cada arquivo `.md` do repositório:

- o alvo de um link relativo é um arquivo ou uma pasta do repositório;
- nenhum link usa caminho absoluto (`/pasta/arquivo`, `C:\\pasta`) nem `file://`,
  que só funcionam na máquina de quem escreveu;
- nenhum link sai da raiz do repositório.

"Do repositório" quer dizer: está na lista de `Contexto.arquivos()`. Um alvo que
só existe no disco de uma pessoa (ignorado pelo git) quebra para quem clona, e
por isso reprova. Os nomes são comparados com maiúsculas e minúsculas, para o
link funcionar igual em todos os sistemas.

O que fica de fora: links externos (`https:`, `mailto:`), âncoras (`#secao`),
blocos de código, código em linha e comentários HTML. Quem acha os links é
`tools.comum.links_markdown`, que só lê a forma `[texto](alvo)`: links por
referência (`[texto][ref]`) e em HTML (`<a href>`) não são conferidos. Também
ficam de fora as pastas com um arquivo `.ponte`, que são cópias das skills
criadas por `tools/pontes.py --copiar`.

Exceções em tools/excecoes/links.txt (chave: `arquivo:alvo`, com o alvo como
está escrito no link), para o modelo cujo link só vale no lugar para onde o
arquivo é copiado.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from pathlib import Path

from tools.comum import REPROVOU, Achado, Contexto, alvo_local, links_markdown

NOME = "links"
DESCRICAO = "os links relativos dos arquivos .md apontam para o que existe no repositório"

# Arquivo que marca uma pasta como cópia das skills (tools/pontes.py --copiar).
ARQUIVO_DE_PONTE = ".ponte"

_RE_UNIDADE = re.compile(r"^[A-Za-z]:[\\/]")


@dataclass(frozen=True)
class Mapa:
    """Os caminhos do repositório, com "/", para conferir se um alvo existe."""

    raiz: Path
    arquivos: frozenset[str]
    pastas: frozenset[str]  # "." é a raiz

    def tem(self, caminho: str) -> bool:
        return caminho in self.arquivos or caminho in self.pastas

    def com_outra_caixa(self, caminho: str) -> str | None:
        """O caminho do repositório que só difere em maiúsculas e minúsculas."""
        procurado = caminho.lower()
        for existente in sorted(self.arquivos | self.pastas):
            if existente.lower() == procurado:
                return existente
        return None


def mapa_do_repositorio(ctx: Contexto) -> Mapa:
    arquivos = ctx.arquivos()
    return Mapa(
        raiz=ctx.raiz,
        arquivos=frozenset(caminho.as_posix() for caminho in arquivos),
        pastas=frozenset(pai.as_posix() for caminho in arquivos for pai in caminho.parents),
    )


def pastas_de_ponte(ctx: Contexto) -> set[Path]:
    """Pastas que são cópia das skills: nada dentro delas é conferido."""
    return {caminho.parent for caminho in ctx.arquivos() if caminho.name == ARQUIVO_DE_PONTE}


def dentro_de_ponte(caminho: Path, pontes: set[Path]) -> bool:
    return any(pai in pontes for pai in caminho.parents)


def _relativo(destino: str, pasta: str) -> str:
    return posixpath.relpath(destino, pasta or ".")


def _no_disco(caminho: Path) -> str:
    """Diz se o caminho é "pasta" ou "arquivo" no disco, ou "" se não existe."""
    try:
        if caminho.is_dir():
            return "pasta"
        return "arquivo" if caminho.exists() else ""
    except (OSError, ValueError):  # nome longo demais ou com caractere que o sistema recusa
        return ""


def problema_do_alvo(alvo: str, pasta: str, mapa: Mapa) -> tuple[str, str] | None:
    """Diz o que há de errado no alvo de um link escrito num arquivo de `pasta`.

    Devolve (mensagem, conserto), ou None se o alvo serve ou não é conferido
    (link externo ou só âncora). `pasta` é relativa à raiz, com "/"; a raiz é "".
    """
    if alvo.lower().startswith("file:"):
        return (
            f"o link `{alvo}` usa `file://`, que só abre na máquina de quem escreveu",
            "troque por um caminho relativo ao arquivo que tem o link",
        )
    absoluto_posix = alvo.startswith("/") and not alvo.startswith("//")
    if absoluto_posix or alvo.startswith("\\") or _RE_UNIDADE.match(alvo):
        conserto = "troque por um caminho relativo ao arquivo que tem o link"
        na_raiz = (alvo_local(alvo) or "").strip("/") if absoluto_posix else ""
        if na_raiz and mapa.tem(posixpath.normpath(na_raiz)):
            conserto = f"troque por `{_relativo(posixpath.normpath(na_raiz), pasta)}`"
        return (f"o link `{alvo}` usa caminho absoluto", conserto)

    local = alvo_local(alvo)
    if not local:
        return None  # externo, ou só âncora
    destino = posixpath.normpath(posixpath.join(pasta, local))
    if destino == ".." or destino.startswith("../"):
        return (
            f"o link `{alvo}` sai da raiz do repositório",
            "aponte para um arquivo do repositório ou use o endereço público completo",
        )
    if mapa.tem(destino):
        return None

    parecido = mapa.com_outra_caixa(destino)
    if parecido:
        return (
            f"o link `{alvo}` aponta para `{destino}`, mas o repositório tem `{parecido}`: "
            "maiúsculas e minúsculas contam",
            f"troque o alvo por `{_relativo(parecido, pasta)}`",
        )
    if "\\" in local:
        return (
            f"o link `{alvo}` separa as pastas com `\\`, que só vale em um sistema",
            "use `/` no caminho",
        )
    no_disco = _no_disco(mapa.raiz / destino)
    if no_disco == "pasta":
        return (
            f"o link `{alvo}` aponta para a pasta `{destino}`, que não tem arquivo no repositório: "
            "ela está vazia ou o git a ignora",
            "aponte para um arquivo versionado ou tire o link",
        )
    if no_disco == "arquivo":
        return (
            f"o link `{alvo}` aponta para `{destino}`, que existe no disco, mas fica fora do "
            "repositório: o git o ignora ou ele é um link simbólico",
            "aponte para um arquivo versionado ou tire o link",
        )
    return (
        f"o link `{alvo}` aponta para `{destino}`, que não existe no repositório",
        "corrija o caminho, crie o arquivo ou tire o link",
    )


def problemas_dos_links(
    arquivo: str, texto: str, mapa: Mapa, primeira_linha: int = 1
) -> list[tuple[int, str, str, str]]:
    """Links com problema num texto Markdown: (linha, alvo, mensagem, conserto).

    `arquivo` é o caminho do Markdown, relativo à raiz e com "/". `primeira_linha`
    é a linha do arquivo em que `texto` começa (para um corpo sem o cabeçalho).
    """
    pasta = posixpath.dirname(arquivo)
    problemas = []
    for linha, alvo in links_markdown(texto):
        problema = problema_do_alvo(alvo, pasta, mapa)
        if problema:
            problemas.append((linha + primeira_linha - 1, alvo, *problema))
    return problemas


def chave_da_excecao(arquivo: str, alvo: str) -> str:
    return f"{arquivo}:{alvo}"


def verificar(ctx: Contexto) -> list[Achado]:
    mapa = mapa_do_repositorio(ctx)
    pontes = pastas_de_ponte(ctx)
    excecoes = ctx.excecoes(NOME)
    achados = []
    for caminho in ctx.arquivos():
        if caminho.suffix.lower() != ".md" or dentro_de_ponte(caminho, pontes):
            continue
        texto = ctx.texto(caminho)
        if texto is None:
            continue
        arquivo = caminho.as_posix()
        for linha, alvo, mensagem, conserto in problemas_dos_links(arquivo, texto, mapa):
            if chave_da_excecao(arquivo, alvo) in excecoes:
                continue
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=arquivo,
                    linha=linha,
                    mensagem=mensagem,
                    conserto=f"{conserto} (chave de exceção: `{chave_da_excecao(arquivo, alvo)}`)",
                )
            )
    return achados
