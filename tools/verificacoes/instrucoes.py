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

Um trecho entre crases parece caminho do repositório quando não tem espaço,
curinga nem marcador de preenchimento (`<nome>`, `*`, `AAAA`, `NNNN`) e termina
numa das `EXTENSOES` ou começa por uma pasta que existe na raiz. Um nome sem
pasta (`ESTADO.md`) vale se algum arquivo do repositório tem esse nome. Não são
conferidos: comandos, blocos de código, comentários HTML, caminhos dentro de
`pastas_descartaveis` e de `pastas_de_trabalho` (ficam fora do git) e nomes com
"/" que não começam por uma pasta do repositório (`origin/main`, o prefixo do
ramo de sessão).

Chave de `[tool.modelo]` com o tipo errado vale aqui o valor de fábrica
(`PADROES`): a verificação `estrutura` reprova a chave e diz o conserto, e esta
segue conferindo o arquivo.

Exceções em tools/excecoes/instrucoes.txt (chave: o caminho, como está entre as
crases), para o arquivo que só nasce no primeiro uso.
"""

from __future__ import annotations

import posixpath
import re
from pathlib import PurePosixPath

from tools.comum import (
    ARQUIVO_INSTRUCOES,
    PADROES,
    PASTA_SKILLS,
    REPROVOU,
    Achado,
    Contexto,
    ErroDeUso,
    alvo_local,
    linhas_fora_de_codigo,
    links_markdown,
    lista_de_textos,
    sem_comentarios,
)
from tools.verificacoes.skills import ARQUIVO_DA_SKILL, pastas_de_skill

NOME = "instrucoes"
DESCRICAO = "o AGENTS.md cabe no teto, aponta todas as skills e só cita caminhos que existem"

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


def _trechos_entre_crases(texto: str) -> list[tuple[int, str]]:
    """(linha, trecho) de cada código em linha, fora de bloco de código e de comentário.

    Segue a ordem de `tools.comum.linhas_fora_de_codigo`: o código em linha vale
    antes do comentário HTML. Um `<!--` entre crases é texto e não abre comentário.
    """
    linhas = texto.split("\n")
    numeros = [numero for numero, _ in linhas_fora_de_codigo(texto)]
    fora = "\n".join(linhas[numero - 1] for numero in numeros)
    # Cobre o miolo de cada trecho para os comentários serem achados só fora das crases.
    coberto = _RE_TRECHO.sub(lambda achou: "`" + "x" * len(achou.group(1)) + "`", fora)
    sem_comentario = sem_comentarios(coberto)
    trechos = []
    for achou in _RE_TRECHO.finditer(fora):
        if sem_comentario[achou.start()] == "`":  # o comentário trocaria a crase por espaço
            linha = numeros[fora.count("\n", 0, achou.start())]
            trechos.append((linha, achou.group(1).strip()))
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


def _lista(config: dict[str, object], chave: str) -> list[str]:
    """A lista de textos da chave; no tipo errado, a de fábrica (a `estrutura` aponta a chave)."""
    try:
        return lista_de_textos(config, chave)
    except ErroDeUso:
        return lista_de_textos(PADROES, chave)


def _teto(config: dict[str, object], chave: str) -> int:
    """O inteiro maior que zero da chave; no tipo errado, o de fábrica (a `estrutura` aponta)."""
    valor = config.get(chave)
    if isinstance(valor, int) and not isinstance(valor, bool) and valor > 0:
        return valor
    return int(str(PADROES[chave]))


def _tamanho(texto: str, config: dict[str, object]) -> list[Achado]:
    achados = []
    max_bytes = _teto(config, "instrucoes_max_bytes")
    max_colunas = _teto(config, "instrucoes_max_colunas")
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


def _skills(ctx: Contexto, texto: str, arquivos: set[str]) -> list[Achado]:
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
    for nome, da_skill in sorted(pastas_de_skill(ctx).items()):
        arquivo = f"{PASTA_SKILLS}/{nome}/{ARQUIVO_DA_SKILL}"
        if ARQUIVO_DA_SKILL in da_skill and arquivo not in apontadas:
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
    fora_do_git = {
        *_lista(ctx.config, "pastas_descartaveis"),
        *_lista(ctx.config, "pastas_de_trabalho"),
    }
    excecoes = ctx.excecoes(NOME)
    achados = []
    for linha, trecho in _trechos_entre_crases(texto):
        citado = caminho_citado(trecho, na_raiz)
        if citado is None or trecho in excecoes:
            continue
        caminho, com_pasta = citado
        if caminho.split("/", 1)[0] in fora_do_git:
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
        *_skills(ctx, texto, arquivos),
        *_caminhos(ctx, texto, arquivos),
    ]
