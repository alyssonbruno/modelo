"""Verificação `historico`: nenhum commit do ramo acrescentou dado pessoal ou segredo.

Só roda com base:
    uv run python tools/verificar.py --base origin/main --so historico

O que confere: as verificações `privacidade` e `segredos` leem os arquivos como
estão agora. O dado gravado num commit e apagado no seguinte passa por elas e
entra no histórico do ramo principal quando o ramo é mesclado. Esta verificação
olha cada commit de `<base>..HEAD` e passa pelo motor do varredor
(tools/dados_sensiveis.py), no nível achado, a versão de cada arquivo que o
commit gravou. Reprova o que o commit ACRESCENTOU: o identificador pessoal ou a
credencial que a versão nova traz e a anterior não trazia. No commit de merge,
conta o que nenhum dos pais trazia.

O que conta como acrescentado:

- e-mail, CPF e cartão: o valor que a versão anterior do arquivo não tinha;
- credencial: a linha com o achado, quando a versão anterior não tinha uma
  linha igual. A linha que só mudou de lugar não conta de novo. A credencial
  trocada por outra conta: é um valor novo no histórico;
- arquivo `.env`: o commit que o criou.

O achado diz o commit, o arquivo e o tipo. Nunca mostra o valor.

Não há conserto que o agente faça sozinho: o dado já está no histórico. O
achado manda avisar a pessoa responsável e tratar a credencial como exposta.
Reescrever o histórico é decisão dela.

O que fica de fora, como em `privacidade` e `segredos`: os arquivos de
`FORA_DA_CONFERENCIA` e os identificadores dos arquivos gerados (`uv.lock`,
`requirements*.txt`), os links simbólicos e os submódulos. A versão que o
varredor não conseguiu ler vira aviso, a não ser que seja a que está no HEAD
(dessa, quem avisa é a `privacidade`).

Exceções:

- as de tools/excecoes/privacidade.txt (`arquivo:trecho`) valem aqui: o que a
  pessoa responsável já aceitou no arquivo não reprova de novo no histórico;
- as de tools/excecoes/segredos.txt (`arquivo:linha`) valem pelo conteúdo: a
  linha aceita é a que está hoje nesse lugar do arquivo, e ela é aceita em
  qualquer versão. O número da linha não vale para versões antigas, em que
  outra coisa podia estar ali;
- tools/excecoes/historico.txt, com a chave `hash:arquivo` (o começo do hash
  do commit e o caminho do arquivo), para o caso que a pessoa responsável já
  tratou. A exceção que não casa com nenhum achado vira aviso.

A regra inteira está em docs/processo/guard-rails.md.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from collections import Counter
from collections.abc import Iterator
from fnmatch import fnmatch
from pathlib import Path
from typing import NamedTuple

from tools import dados_sensiveis
from tools.comum import (
    AVISO,
    PASTA_EXCECOES,
    REPROVOU,
    SEM_GIT,
    SEM_GIT_CONSERTO,
    SEM_GIT_PROBLEMA,
    Achado,
    Contexto,
    ErroDeUso,
    GitAusente,
    base_existe,
)
from tools.dados_sensiveis import (
    ACHADO,
    ARQUIVOS_GERADOS,
    CREDENCIAL,
    FORMATO_NAO_LIDO,
    IDENTIFICADOR,
    Excecoes,
    Regras,
)

NOME = "historico"
DESCRICAO = "nenhum commit do ramo acrescentou dado pessoal ou segredo, mesmo já apagado"
PRECISA_DE_BASE = True

ARQUIVO_DE_EXCECOES = f"{PASTA_EXCECOES}/{NOME}.txt"

# Quantos caracteres do hash o achado mostra (os mesmos da verificação `commits`).
_HASH_CURTO = 10
# A chave de uma exceção: o começo do hash (curto demais, casaria com vários commits),
# dois-pontos e o caminho do arquivo.
_RE_CHAVE = re.compile(r"^([0-9a-fA-F]{7,64}):(.+)$")
_RE_HASH = re.compile(rb"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
# Modos do git que não são arquivo comum: link simbólico e submódulo.
_MODOS_FORA = (b"120000", b"160000")

CONSERTO = (
    "avise a pessoa responsável antes de seguir: o dado está no histórico do ramo, e apagar "
    "o arquivo num commit novo não o tira de lá. Se é credencial, trate-a como exposta: "
    "quem a emitiu troca o valor na origem. Não reescreva o histórico por conta própria "
    "(`git rebase`, `git commit --amend`, envio forçado): quem decide é a pessoa responsável. "
    "Depois de tratar o caso, ela registra a linha `{chave} | motivo` em "
    f"{ARQUIVO_DE_EXCECOES}"
)


class Mudanca(NamedTuple):
    """Um arquivo que um commit gravou: a versão nova e as dos pais (vazia se ele não existia)."""

    commit: str
    arquivo: str
    anteriores: tuple[str, ...]
    nova: str


class Leitura(NamedTuple):
    """O que o varredor achou numa versão de um arquivo.

    As chaves são (categoria, tipo, marca). A marca é o trecho do identificador
    ou a linha da credencial: serve para comparar versões e nunca vai para a
    saída.
    """

    chaves: Counter[tuple[str, str, str]]
    motivo: str | None


def _achado(nivel: str, arquivo: str, mensagem: str, conserto: str) -> Achado:
    return Achado(
        nivel=nivel, verificacao=NOME, arquivo=arquivo, mensagem=mensagem, conserto=conserto
    )


# --------------------------------------------------------------------------
# Git: os commits do ramo e o conteúdo de cada versão
# --------------------------------------------------------------------------


def _rodar(raiz: Path, *args: str, entrada: bytes | None = None) -> bytes:
    """Roda o git e devolve a saída em bytes (os nomes de arquivo podem não ser UTF-8)."""
    try:
        resultado = subprocess.run(
            ["git", *args], cwd=raiz, input=entrada, capture_output=True, check=False
        )
    except FileNotFoundError as erro:
        raise GitAusente(SEM_GIT) from erro
    if resultado.returncode != 0:
        detalhe = resultado.stderr.decode("utf-8", errors="replace").strip()
        raise ErroDeUso(f"`git {' '.join(args)}` falhou: {detalhe}")
    return resultado.stdout


def mudancas_desde(base: str, raiz: Path) -> list[Mudanca]:
    """Os arquivos que cada commit de `base..HEAD` gravou, do commit mais antigo ao mais novo.

    Dois processos do git servem ao ramo inteiro. No commit de merge entram só
    os arquivos que diferem de todos os pais (o que o merge mesmo escreveu).
    """
    commits = _rodar(raiz, "rev-list", "--reverse", "--end-of-options", f"{base}..HEAD")
    if not commits.strip():
        return []
    saida = _rodar(
        raiz,
        "diff-tree",
        "--stdin",
        "-r",
        "-c",
        "--root",
        "--no-renames",
        "--raw",
        "--no-abbrev",
        "-z",
        entrada=commits,
    )
    mudancas = []
    commit = ""
    partes = iter(saida.split(b"\0"))
    for parte in partes:
        if _RE_HASH.match(parte):
            commit = parte.decode("ascii")
            continue
        if not parte.startswith(b":"):
            continue
        pais = len(parte) - len(parte.lstrip(b":"))
        campos = parte[pais:].split(b" ")
        caminho = next(partes, b"")
        # campos: um modo por pai, o modo novo, um hash por pai, o hash novo e o estado.
        if len(campos) != 2 * pais + 3 or not caminho:
            continue
        modo_novo = campos[pais]
        hashes = [campo.decode("ascii") for campo in campos[pais + 1 : 2 * pais + 2]]
        nova = hashes[-1]
        if modo_novo in _MODOS_FORA or not nova.strip("0"):
            continue  # link, submódulo ou arquivo apagado: o commit não gravou conteúdo
        anteriores = tuple(
            anterior
            for modo, anterior in zip(campos[:pais], hashes[:-1], strict=True)
            if modo not in _MODOS_FORA and anterior.strip("0")
        )
        mudancas.append(Mudanca(commit, os.fsdecode(caminho), anteriores, nova))
    return mudancas


def _tamanhos(raiz: Path, objetos: list[str]) -> dict[str, int]:
    """O tamanho de cada objeto, para não trazer à memória o que o varredor não lê."""
    pedido = "".join(f"{objeto}\n" for objeto in objetos).encode("ascii")
    saida = _rodar(raiz, "cat-file", "--batch-check", entrada=pedido)
    tamanhos = {}
    for linha in saida.decode("ascii", errors="replace").splitlines():
        campos = linha.split(" ")
        if len(campos) == 3 and campos[2].isdigit():
            tamanhos[campos[0]] = int(campos[2])
    return tamanhos


def _conteudos(raiz: Path, objetos: list[str]) -> Iterator[tuple[str, bytes]]:
    """O conteúdo de cada objeto, um por vez, com um processo só do git."""
    if not objetos:
        return
    with tempfile.TemporaryFile() as pedido:
        pedido.write("".join(f"{objeto}\n" for objeto in objetos).encode("ascii"))
        pedido.seek(0)
        with subprocess.Popen(
            ["git", "cat-file", "--batch"], cwd=raiz, stdin=pedido, stdout=subprocess.PIPE
        ) as processo:
            assert processo.stdout is not None
            while True:
                cabecalho = processo.stdout.readline().split()
                if not cabecalho:
                    break
                if len(cabecalho) != 3 or not cabecalho[2].isdigit():
                    continue  # "<objeto> missing": fica sem conteúdo
                dados = processo.stdout.read(int(cabecalho[2]))
                processo.stdout.read(1)  # a quebra de linha que fecha o objeto
                yield cabecalho[0].decode("ascii"), dados


# --------------------------------------------------------------------------
# O que cada versão traz
# --------------------------------------------------------------------------


def linhas_aceitas(ctx: Contexto, excecoes: Excecoes) -> dict[str, set[str]]:
    """Por arquivo, o texto das linhas que tools/excecoes/segredos.txt aceita hoje.

    A chave de lá é `arquivo:linha`. No histórico, o número não serve: vale a
    linha que hoje está nesse lugar, em qualquer versão em que ela apareça.
    """
    aceitas: dict[str, set[str]] = {}
    for chave in excecoes.segredos:
        nome, separador, numero = chave.rpartition(":")
        if not separador or not numero.isdigit():
            continue
        linhas = (ctx.texto(nome) or "").split("\n")
        if 0 < int(numero) <= len(linhas):
            aceitas.setdefault(nome, set()).add(linhas[int(numero) - 1].strip())
    return aceitas


def ler_versao(
    nome: str, dados: bytes, regras: Regras, excecoes: Excecoes, aceitas: set[str]
) -> Leitura:
    """Passa uma versão de um arquivo pelo varredor e tira o que tem exceção registrada."""
    deteccoes, motivo, _lido = dados_sensiveis.examinar_bytes(dados, nome, regras, indicios=False)
    gerado = any(fnmatch(Path(nome).name, padrao) for padrao in ARQUIVOS_GERADOS)
    try:
        linhas = dados.decode("utf-8").split("\n")
    except UnicodeDecodeError:
        linhas = []
    chaves: Counter[tuple[str, str, str]] = Counter()
    for deteccao in deteccoes:
        if deteccao.categoria == IDENTIFICADOR and deteccao.nivel == ACHADO:
            if gerado or f"{nome}:{deteccao.trecho}" in excecoes.privacidade:
                continue
            marca = deteccao.trecho
        elif deteccao.categoria == CREDENCIAL and deteccao.nivel == ACHADO:
            local = deteccao.local
            if local is None:
                if nome in excecoes.segredos:
                    continue
                marca = ""
            elif isinstance(local, int) and 0 < local <= len(linhas):
                marca = linhas[local - 1].strip()
                if marca in aceitas:
                    continue
            else:
                if f"{nome}:{local}" in excecoes.segredos:
                    continue
                marca = str(local)
        else:
            continue
        chaves[(deteccao.categoria, deteccao.tipo, marca)] += 1
    if motivo == FORMATO_NAO_LIDO or (motivo and nome in excecoes.privacidade):
        motivo = None
    return Leitura(chaves, motivo)


def _versoes_do_head(raiz: Path) -> dict[str, str]:
    """O hash da versão de cada arquivo no HEAD."""
    saida = _rodar(raiz, "ls-tree", "-r", "-z", "HEAD")
    versoes = {}
    for entrada in saida.split(b"\0"):
        dados, separador, caminho = entrada.partition(b"\t")
        campos = dados.split(b" ")
        if separador and len(campos) == 3:
            versoes[os.fsdecode(caminho)] = campos[2].decode("ascii")
    return versoes


# --------------------------------------------------------------------------
# A verificação
# --------------------------------------------------------------------------


def _excecoes_do_historico(ctx: Contexto) -> tuple[dict[tuple[str, str], str], list[Achado]]:
    """As exceções desta verificação como (começo do hash, arquivo) -> chave escrita."""
    validas: dict[tuple[str, str], str] = {}
    achados = []
    for chave in ctx.excecoes(NOME):
        achou = _RE_CHAVE.match(chave)
        if achou:
            validas[(achou.group(1).lower(), achou.group(2).strip())] = chave
            continue
        achados.append(
            _achado(
                REPROVOU,
                ARQUIVO_DE_EXCECOES,
                f"a chave `{chave}` não tem a forma `hash:arquivo`",
                "escreva o começo do hash do commit (7 caracteres ou mais), dois-pontos e o "
                "caminho do arquivo, como o achado mostra",
            )
        )
    return validas, achados


def _da_base(ctx: Contexto) -> Achado | None:
    """O achado de quando não há base com que comparar, ou None."""
    base = ctx.base or ""
    if not base:
        return _achado(
            REPROVOU,
            "",
            "a verificação lê os commits desde uma base, e nenhuma foi informada",
            f"rode `uv run python tools/verificar.py --base origin/main --so {NOME}`",
        )
    try:
        existe = base_existe(base, ctx.raiz)
    except GitAusente:
        return _achado(REPROVOU, "", SEM_GIT_PROBLEMA, SEM_GIT_CONSERTO)
    if not existe:
        return _achado(
            REPROVOU,
            "",
            f"a base `{base}` não existe neste repositório",
            "confira o nome dado em --base e traga a referência com `git fetch`",
        )
    return None


def verificar(ctx: Contexto) -> list[Achado]:
    sem_base = _da_base(ctx)
    if sem_base:
        return [sem_base]
    do_historico, achados = _excecoes_do_historico(ctx)
    try:
        mudancas = mudancas_desde(ctx.base or "", ctx.raiz)
    except ErroDeUso as erro:
        achados.append(
            _achado(
                REPROVOU,
                "",
                f"não consegui listar os commits desde `{ctx.base}`: {erro}",
                "confira o nome da base e traga-a com `git fetch origin`",
            )
        )
        return achados
    mudancas = [m for m in mudancas if not dados_sensiveis.fora_da_conferencia(m.arquivo)]

    regras = dados_sensiveis.carregar_regras(ctx.raiz, ctx.config)
    excecoes = Excecoes(ctx.excecoes("privacidade"), ctx.excecoes("segredos"))
    aceitas = linhas_aceitas(ctx, excecoes)

    # Cada versão é lida uma vez por nome de arquivo: a anterior de um commit costuma ser
    # a nova do commit de antes.
    nomes_de: dict[str, set[str]] = {}
    for mudanca in mudancas:
        for objeto in (mudanca.nova, *mudanca.anteriores):
            nomes_de.setdefault(objeto, set()).add(mudanca.arquivo)
    megabytes = dados_sensiveis.TAMANHO_MAXIMO // (1024 * 1024)
    grande = f"arquivo grande demais para o varredor (mais de {megabytes} MB)"
    leituras: dict[tuple[str, str], Leitura] = {}
    if nomes_de:
        tamanhos = _tamanhos(ctx.raiz, sorted(nomes_de))
        cabem = [
            o for o in sorted(nomes_de) if tamanhos.get(o, 0) <= dados_sensiveis.TAMANHO_MAXIMO
        ]
        for objeto, dados in _conteudos(ctx.raiz, cabem):
            for nome in nomes_de.get(objeto, ()):
                leituras[(objeto, nome)] = ler_versao(
                    nome, dados, regras, excecoes, aceitas.get(nome, set())
                )
    nao_lida = Leitura(Counter(), grande)
    no_head = _versoes_do_head(ctx.raiz) if mudancas else {}

    usadas: set[tuple[str, str]] = set()

    def excecao_de(mudanca: Mudanca) -> tuple[str, str] | None:
        for comeco, arquivo in do_historico:
            if arquivo == mudanca.arquivo and mudanca.commit.startswith(comeco):
                return (comeco, arquivo)
        return None

    for mudanca in mudancas:
        nova = leituras.get((mudanca.nova, mudanca.arquivo), nao_lida)
        ja_havia: Counter[tuple[str, str, str]] = Counter()
        for anterior in mudanca.anteriores:
            ja_havia |= leituras.get((anterior, mudanca.arquivo), nao_lida).chaves
        acrescentou = nova.chaves - ja_havia
        sem_ler = nova.motivo if no_head.get(mudanca.arquivo) != mudanca.nova else None
        if not acrescentou and not sem_ler:
            continue
        aceita = excecao_de(mudanca)
        if aceita:
            usadas.add(aceita)
            continue
        curto = mudanca.commit[:_HASH_CURTO]
        chave = f"{curto}:{mudanca.arquivo}"
        por_tipo = Counter(tipo for (_categoria, tipo, _marca) in acrescentou.elements())
        for tipo, vezes in por_tipo.items():
            quantas = f" ({vezes} vezes)" if vezes > 1 else ""
            achados.append(
                _achado(
                    REPROVOU,
                    mudanca.arquivo,
                    f"o commit {curto} acrescentou a este arquivo: {tipo}{quantas}. O dado "
                    "fica no histórico do ramo, mesmo que um commit seguinte o tenha apagado, "
                    "e o valor não é mostrado aqui",
                    CONSERTO.format(chave=chave),
                )
            )
        if sem_ler:
            achados.append(
                _achado(
                    AVISO,
                    mudanca.arquivo,
                    f"o commit {curto} gravou uma versão deste arquivo que não foi conferida: "
                    f"{sem_ler}",
                    "confira essa versão à mão (`git show "
                    f"{curto}:{mudanca.arquivo}`). Depois que a pessoa responsável conferir, a "
                    f"linha `{chave} | motivo` em {ARQUIVO_DE_EXCECOES} registra a conferência",
                )
            )

    for sobra in sorted(set(do_historico) - usadas):
        achados.append(
            _achado(
                AVISO,
                ARQUIVO_DE_EXCECOES,
                f"a exceção `{do_historico[sobra]}` não está em uso: nenhum commit do ramo "
                "com esse começo de hash acrescentou dado a esse arquivo",
                "apague a linha: a exceção vale para o ramo em que o commit está e sai depois "
                "do merge",
            )
        )
    return achados
