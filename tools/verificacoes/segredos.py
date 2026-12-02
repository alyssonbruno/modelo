"""Segredos fora do repositório: chaves privadas, valores com cara de senha e arquivos .env.

O que confere:

- cabeçalho de chave privada (`-----BEGIN ... PRIVATE KEY-----`) em qualquer
  arquivo de texto;
- valor entre aspas atribuído a um nome que contém `senha`, `password`,
  `token`, `secret`, `segredo` ou `api_key`, quando o valor parece segredo;
- arquivo `.env` ou `.env.<algo>` no repositório. O `.env.example` pode: ele
  leva só nomes e valores fictícios.

Um valor parece segredo quando tem pelo menos TAMANHO_MINIMO caracteres, não
tem espaço, mistura letras e dígitos e não é exemplo óbvio. É exemplo óbvio o
valor que traz uma das MARCAS_DE_EXEMPLO, o que repete poucos caracteres e o
que é referência em vez de valor (`${NOME}`, `<nome>`, `{nome}`, um endereço).

É cinto de segurança, não varredor completo. Pega o descuido mais comum e
deixa passar o segredo sem aspas, o que só tem letras e o que está em arquivo
binário. O que protege de verdade é não gravar segredo em arquivo: a regra
está em docs/processo/guard-rails.md. O achado nunca mostra o valor.

Exceções em tools/excecoes/segredos.txt, com a chave `arquivo:linha` (para um
arquivo `.env`, só o caminho dele).
"""

from __future__ import annotations

import re
from pathlib import Path

from tools.comum import REPROVOU, Achado, Contexto

NOME = "segredos"
DESCRICAO = "nenhuma chave privada, valor com cara de senha ou arquivo .env no repositório"

# Abaixo disto o valor é curto demais para ser chave ou token de serviço.
TAMANHO_MINIMO = 12
# Pedaços que denunciam um valor de exemplo (comparados em minúsculas).
MARCAS_DE_EXEMPLO = (
    "exemplo",
    "example",
    "placeholder",
    "troque",
    "changeme",
    "ficticio",
    "fictício",
    "fake",
    "dummy",
    "test",
    "xxxx",
    "****",
    "....",
    "seu-",
    "sua-",
    "seu_",
    "sua_",
    "your-",
    "your_",
)
# Com menos caracteres diferentes que isto, o valor é enchimento ("000000000000").
VARIEDADE_MINIMA = 4
# Quanto do nome cabe na mensagem do achado.
NOME_NA_MENSAGEM = 60

ARQUIVO_DE_AMBIENTE = ".env"
ARQUIVO_DE_AMBIENTE_DE_EXEMPLO = ".env.example"

_RE_CHAVE_PRIVADA = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")

# nome = "valor", nome: "valor", "nome": "valor", ["nome"] = "valor" e nome: tipo = "valor",
# tudo na mesma linha. O nome começa em início de palavra e é lido de uma vez só (`++`), para
# a busca seguir linear num arquivo de uma linha só, como os gerados e os minificados.
_RE_ATRIBUICAO = re.compile(
    r"""
    (?<![A-Za-z0-9_-])
    (?= [A-Za-z0-9_-]*? (?:senha|password|passwd|token|secret|segredo|api[_-]?key) )
    (?P<nome> [A-Za-z0-9_-]++ )
    ["']? [ \t]* (?: \] [ \t]* )?
    (?: : [ \t]* [A-Za-z_][A-Za-z0-9_.\[\]|, ]* = | [:=] )
    [ \t]*
    (?P<aspa>["']) (?P<valor> [^"'\s]++ ) (?P=aspa)
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Referência a um valor guardado em outro lugar, em vez do valor.
_RE_REFERENCIA = re.compile(
    r"^\$|\{[^{}]*\}|<[^<>]*>|%\([^()]*\)|^[A-Za-z][A-Za-z0-9+.-]*://",
)

_TROCAR = (
    "Se o valor já foi enviado ao servidor, considere-o vazado e troque-o na origem: "
    "apagar o arquivo não o tira do histórico."
)


def parece_segredo(valor: str) -> bool:
    """Diz se um valor entre aspas tem cara de segredo de verdade."""
    if len(valor) < TAMANHO_MINIMO or len(set(valor)) < VARIEDADE_MINIMA:
        return False
    if _RE_REFERENCIA.search(valor):
        return False
    minusculo = valor.lower()
    if any(marca in minusculo for marca in MARCAS_DE_EXEMPLO):
        return False
    return any(c.isalpha() for c in valor) and any(c.isdigit() for c in valor)


def arquivo_de_ambiente(arquivo: Path) -> bool:
    """Diz se o nome é de arquivo `.env` que não deve estar no repositório."""
    nome = arquivo.name
    if nome == ARQUIVO_DE_AMBIENTE_DE_EXEMPLO:
        return False
    return nome == ARQUIVO_DE_AMBIENTE or nome.startswith(ARQUIVO_DE_AMBIENTE + ".")


def no_texto(texto: str) -> list[tuple[int, str]]:
    """Achados de um texto, como pares (linha, o que foi encontrado)."""
    encontrados = []
    if "PRIVATE KEY" in texto:
        for achou in _RE_CHAVE_PRIVADA.finditer(texto):
            encontrados.append((achou.start(), "cabeçalho de chave privada"))
    for achou in _RE_ATRIBUICAO.finditer(texto):
        if parece_segredo(achou.group("valor")):
            nome = achou.group("nome")[:NOME_NA_MENSAGEM]
            encontrados.append(
                (achou.start(), f"`{nome}` recebe um valor que parece segredo (valor omitido)")
            )
    # A linha de cada achado se conta a partir do achado anterior: uma passada só pelo texto.
    com_linha = []
    linha, contado = 1, 0
    for posicao, o_que in sorted(encontrados):
        linha += texto.count("\n", contado, posicao)
        contado = posicao
        com_linha.append((linha, o_que))
    return com_linha


def _arquivos_de_conteudo(ctx: Contexto) -> list[Path]:
    """Arquivos do repositório, menos as cópias de skills feitas por tools/pontes.py."""
    arquivos = ctx.arquivos()
    pontes = {arquivo.parent for arquivo in arquivos if arquivo.name == ".ponte"}
    return [arquivo for arquivo in arquivos if not pontes.intersection(arquivo.parents)]


def _excecao(chave: str) -> str:
    return (
        "Se é falso positivo, proponha à pessoa responsável a linha "
        f"`{chave} | motivo` em tools/excecoes/segredos.txt."
    )


def verificar(ctx: Contexto) -> list[Achado]:
    excecoes = ctx.excecoes(NOME)
    achados = []
    for arquivo in _arquivos_de_conteudo(ctx):
        nome = arquivo.as_posix()
        if arquivo_de_ambiente(arquivo):
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=nome,
                    mensagem="arquivo de ambiente no repositório: ele costuma guardar segredos",
                    conserto=(
                        f"tire-o do git com `git rm --cached {nome}`, confira que o .gitignore "
                        f"o cobre e versione só um `{ARQUIVO_DE_AMBIENTE_DE_EXEMPLO}`, com nomes "
                        f"e valores fictícios. {_TROCAR} Se o arquivo não guarda segredo e "
                        "precisa ficar, proponha à pessoa responsável a linha "
                        f"`{nome} | motivo` em tools/excecoes/segredos.txt."
                    ),
                )
            )
            continue
        texto = ctx.texto(arquivo)
        if not texto:
            continue
        for linha, o_que in no_texto(texto):
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=nome,
                    linha=linha,
                    mensagem=o_que,
                    conserto=(
                        "tire o valor do arquivo: guarde-o fora do repositório e leia-o de uma "
                        "variável de ambiente. Num exemplo, escreva um valor que se veja que é "
                        f'falso, como "<seu-token>". {_TROCAR} {_excecao(f"{nome}:{linha}")}'
                    ),
                )
            )
    return [achado for achado in achados if achado.onde() not in excecoes]
