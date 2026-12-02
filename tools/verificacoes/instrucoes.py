"""O AGENTS.md cabe no teto, aponta todas as skills e só cita caminhos que existem.

Uso:
    uv run python tools/verificar.py --so instrucoes

O que confere no arquivo de instruções (`tools.comum.ARQUIVO_INSTRUCOES`):

- o tamanho fica dentro de `instrucoes_max_bytes` e cada linha dentro de
  `instrucoes_max_colunas` (campos de `[tool.modelo]` do pyproject.toml). O
  arquivo é lido inteiro a cada sessão: ele é índice, e o detalhe mora nas
  skills, nas ADRs e nos documentos;
- cada skill de `.agents/skills/` tem ao menos um link para o `SKILL.md` dela,
  e todo link para um `SKILL.md` aponta para um arquivo que existe. Skill sem
  link é skill que o agente não acha;
- todo caminho entre crases que pareça caminho do repositório existe.

"Parece caminho do repositório" o trecho entre crases sem espaço, sem curinga e
sem marcador de preenchimento (`<nome>`, `*`, `AAAA`, `NNNN`) que termina numa
das `EXTENSOES` ou que começa por uma pasta que existe na raiz. Um nome sem
pasta (`ESTADO.md`) vale se algum arquivo do repositório tem esse nome. Não são
conferidos: comandos, blocos de código, comentários HTML, caminhos dentro de
`pastas_descartaveis` (ficam fora do git) e nomes com "/" que não começam por
uma pasta do repositório (`origin/main`, o prefixo do ramo de sessão).

Exceções em tools/excecoes/instrucoes.txt (chave: o caminho, como está entre as
crases), para o arquivo que só nasce no primeiro uso.
"""

from __future__ import annotations

import posixpath
import re
from pathlib import PurePosixPath

from tools.comum import (
    ARQUIVO_INSTRUCOES,
    PASTA_SKILLS,
    REPROVOU,
    Achado,
    Contexto,
    alvo_local,
    linhas_fora_de_codigo,
    links_markdown,
    sem_comentarios,
)

NOME = "instrucoes"
DESCRICAO = "o AGENTS.md cabe no teto, aponta todas as skills e só cita caminhos que existem"

ARQUIVO_DA_SKILL = "SKILL.md"

# Terminações que fazem um trecho entre crases parecer nome de arquivo.
EXTENSOES = frozenset(
    {
        ".cfg",
        ".css",
        ".csv",
        ".html",
        ".ini",
        ".js",
        ".json",
        ".lock",
        ".md",
        ".pdf",
        ".png",
        ".py",
        ".sh",
        ".svg",
        ".toml",
        ".txt",
        ".yaml",
        ".yml",
    }
)

_RE_TRECHO = re.compile(r"`([^`\n]+)`")
# Espaço, curinga, marcador `<...>` ou `{{...}}`, aspas e sinais de comando.
_RE_NAO_E_CAMINHO = re.compile(r"[\s*?<>{}|$\[\]()=,;\"'\\]")
# Letras que os modelos usam no lugar de data e de número: AAAA-MM-DD-NN, NNNN.
_RE_MARCADOR = re.compile(r"(?<![A-Za-z])(?:A{4}|N{2,}|M{2,4}|D{2})(?![A-Za-z])")
_RE_LINHA_NO_FIM = re.compile(r":\d+(?:-\d+)?$")


def caminho_citado(trecho: str, na_raiz: set[str]) -> tuple[str, bool] | None:
    """O caminho que um trecho entre crases cita, se ele parece caminho do repositório.

    Devolve (caminho normalizado, com pasta?) ou None. `na_raiz` são os nomes dos
    arquivos e das pastas que ficam na raiz do repositório.
    """
    trecho = trecho.strip()
    if not trecho or _RE_NAO_E_CAMINHO.search(trecho) or _RE_MARCADOR.search(trecho):
        return None
    if trecho.startswith(("-", "/", "~", "#", "@")) or "://" in trecho:
        return None  # opção de comando, caminho de fora do repositório ou endereço
    trecho = _RE_LINHA_NO_FIM.sub("", trecho).split("#", 1)[0]
    if not trecho or ":" in trecho:
        return None
    caminho = posixpath.normpath(trecho)
    if caminho in (".", "..") or caminho.startswith("../"):
        return None
    tem_extensao = PurePosixPath(caminho).suffix.lower() in EXTENSOES
    if "/" not in trecho:
        return (caminho, False) if tem_extensao else None
    if tem_extensao or caminho.split("/", 1)[0] in na_raiz:
        return (caminho, True)
    return None


def skills_do_repositorio(arquivos: set[str]) -> list[str]:
    """Nomes das pastas de `.agents/skills/` que têm um SKILL.md, em ordem."""
    prefixo = f"{PASTA_SKILLS}/"
    nomes = set()
    for arquivo in arquivos:
        if arquivo.startswith(prefixo):
            partes = arquivo[len(prefixo) :].split("/")
            if len(partes) == 2 and partes[1] == ARQUIVO_DA_SKILL:
                nomes.add(partes[0])
    return sorted(nomes)


def _trechos_entre_crases(texto: str) -> list[tuple[int, str]]:
    """(linha, trecho) de cada código em linha, fora de bloco de código e de comentário."""
    linhas = sem_comentarios(texto).split("\n")
    trechos = []
    for numero, _ in linhas_fora_de_codigo(texto):
        for achou in _RE_TRECHO.finditer(linhas[numero - 1]):
            trechos.append((numero, achou.group(1).strip()))
    return trechos


def _reprovou(mensagem: str, conserto: str, linha: int | None = None) -> Achado:
    return Achado(
        nivel=REPROVOU,
        verificacao=NOME,
        arquivo=ARQUIVO_INSTRUCOES,
        linha=linha,
        mensagem=mensagem,
        conserto=conserto,
    )


def _tamanho(texto: str, config: dict[str, object]) -> list[Achado]:
    achados = []
    max_bytes = int(str(config["instrucoes_max_bytes"]))
    max_colunas = int(str(config["instrucoes_max_colunas"]))
    tamanho = len(texto.encode("utf-8"))
    if tamanho > max_bytes:
        achados.append(
            _reprovou(
                f"o arquivo tem {tamanho} bytes e o teto é {max_bytes} "
                "(`instrucoes_max_bytes` do pyproject.toml)",
                "mova o detalhe para uma skill, uma ADR ou um documento de docs/ e deixe aqui "
                "o link",
            )
        )
    for numero, linha in enumerate(texto.split("\n"), start=1):
        colunas = len(linha.rstrip("\r"))
        if colunas > max_colunas:
            achados.append(
                _reprovou(
                    f"a linha tem {colunas} colunas e o teto é {max_colunas} "
                    "(`instrucoes_max_colunas` do pyproject.toml)",
                    "quebre a linha ou encurte o texto; o detalhe vai para o arquivo apontado",
                    linha=numero,
                )
            )
    return achados


def _skills(texto: str, arquivos: set[str]) -> list[Achado]:
    """Os dois sentidos: toda skill tem link, e todo link para skill existe."""
    achados = []
    apontadas = set()
    for linha, alvo in links_markdown(texto):
        local = alvo_local(alvo)
        if not local:
            continue
        destino = posixpath.normpath(local)
        if posixpath.basename(destino) != ARQUIVO_DA_SKILL:
            continue
        if destino in arquivos:
            apontadas.add(destino)
        else:
            achados.append(
                _reprovou(
                    f"o link `{alvo}` aponta para uma skill que não existe no repositório",
                    "corrija o caminho ou tire a skill da tabela",
                    linha=linha,
                )
            )
    for nome in skills_do_repositorio(arquivos):
        arquivo = f"{PASTA_SKILLS}/{nome}/{ARQUIVO_DA_SKILL}"
        if arquivo not in apontadas:
            achados.append(
                _reprovou(
                    f"a skill `{nome}` não tem link neste arquivo: o agente não fica sabendo "
                    "que ela existe",
                    f"acrescente à tabela de skills a linha da tarefa, com o link "
                    f"[`{nome}`]({arquivo})",
                )
            )
    return achados


def _caminhos(ctx: Contexto, texto: str, arquivos: set[str]) -> list[Achado]:
    pastas = {pai.as_posix() for caminho in ctx.arquivos() for pai in caminho.parents}
    nomes = {posixpath.basename(arquivo) for arquivo in arquivos}
    na_raiz = {arquivo.split("/", 1)[0] for arquivo in arquivos}
    descartaveis = set(ctx.config["pastas_descartaveis"])
    excecoes = ctx.excecoes(NOME)
    achados = []
    for linha, trecho in _trechos_entre_crases(texto):
        citado = caminho_citado(trecho, na_raiz)
        if citado is None or trecho in excecoes:
            continue
        caminho, com_pasta = citado
        if caminho.split("/", 1)[0] in descartaveis:
            continue
        existe = (caminho in arquivos or caminho in pastas) if com_pasta else caminho in nomes
        if existe:
            continue
        achados.append(
            _reprovou(
                f"o caminho `{trecho}` não existe no repositório",
                f"corrija o caminho ou tire a menção (chave de exceção: `{trecho}`)",
                linha=linha,
            )
        )
    return achados


def verificar(ctx: Contexto) -> list[Achado]:
    texto = ctx.texto(ARQUIVO_INSTRUCOES)
    if texto is None:
        return [
            _reprovou(
                "o arquivo de instruções não existe ou não é texto em UTF-8",
                "recupere o arquivo do histórico do git ou do modelo de origem",
            )
        ]
    arquivos = {caminho.as_posix() for caminho in ctx.arquivos()}
    return [
        *_tamanho(texto, ctx.config),
        *_skills(texto, arquivos),
        *_caminhos(ctx, texto, arquivos),
    ]
