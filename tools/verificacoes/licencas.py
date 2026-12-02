"""Nenhuma dependência instalada declara licença GPL, AGPL ou LGPL.

O que confere: lê, com `importlib.metadata`, os metadados de cada distribuição
instalada no ambiente em que a verificação roda. A licença é procurada em três
lugares, nesta ordem:

1. `License-Expression`, a expressão de licença com `AND`, `OR` e `WITH`.
   Quando existe, só ela vale.
2. `License`, um texto livre. De um texto longo, só o começo é lido.
3. Os classificadores `License :: ...`.

Resultado de cada distribuição:

- declara licença da família GPL: reprova;
- oferece escolha com `OR`, e uma das opções fica fora da família: aviso, para
  uma pessoa confirmar sob qual licença o repositório usa o pacote;
- não declara licença em nenhum dos três lugares: aviso, para uma pessoa
  conferir na fonte do pacote.

O que não confere: programas externos ao Python, arquivos embutidos dentro de
um pacote e o que não está instalado. Fora de um ambiente virtual, os pacotes
visíveis são os do sistema, que não são dependências deste repositório: a
verificação não os julga e devolve um aviso de que nada foi conferido.

O resultado vale para o ambiente em uso. As dependências do repositório são
conferidas quando a verificação roda no ambiente dele: com
`uv run python tools/verificar.py`, no encerramento da sessão e na integração
contínua. No gancho do git, o ambiente é o do próprio gancho, que não traz
essas dependências.

A regra é a da ADR 0007 (docs/adr/). Exceções em tools/excecoes/licencas.txt,
com o nome da distribuição como chave.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable
from importlib import metadata

from tools.comum import AVISO, PASTA_EXCECOES, REPROVOU, Achado, Contexto

NOME = "licencas"
DESCRICAO = "nenhuma distribuição instalada declara licença GPL, AGPL ou LGPL"

# Os achados apontam o arquivo em que as dependências são declaradas: é ali que se age.
ARQUIVO = "pyproject.toml"
ARQUIVO_DE_EXCECOES = f"{PASTA_EXCECOES}/{NOME}.txt"

# Do campo `License`, que às vezes traz a licença inteira, só este começo é lido:
# o corpo de licenças permissivas cita a GPL ao tratar de compatibilidade.
COMECO_DO_TEXTO = 300
# Quanto do texto declarado cabe na mensagem do achado.
TEXTO_NA_MENSAGEM = 120

# As siglas GPL, AGPL e LGPL e os nomes por extenso das três.
_RE_FAMILIA = re.compile(r"\b[AL]?GPL|General\s+Public\s+Licen[sc]e", re.IGNORECASE)
# A licença que se diz "compatível com a GPL" é outra licença: o trecho sai antes da busca.
_RE_COMPATIVEL = re.compile(
    r"[AL]?GPL[-\s]compatible"
    r"|compatible\s+with\s+(?:the\s+)?(?:GNU\s+)?"
    r"(?:[AL]?GPL|(?:\w+\s+)?General\s+Public\s+Licen[sc]e)",
    re.IGNORECASE,
)
# "or later" faz parte do nome da versão da licença. Sai antes da leitura do operador `OR`.
_RE_OU_POSTERIOR = re.compile(
    r"\bor[\s-]+(?:any[\s-]+)?(?:later|newer)(?:[\s-]+versions?)?\b", re.IGNORECASE
)
# Classificadores que não dizem qual é a licença.
_CLASSIFICADORES_VAGOS = frozenset({"OSI Approved", "DFSG approved"})


def normalizar(nome: str) -> str:
    """Nome de distribuição na forma canônica: minúsculo, com "-" entre as partes."""
    return re.sub(r"[-_.]+", "-", nome).strip().lower()


def da_familia(texto: str) -> bool:
    """Diz se o texto nomeia uma licença GPL, AGPL ou LGPL."""
    return bool(_RE_FAMILIA.search(_RE_COMPATIVEL.sub(" ", texto)))


def tem_alternativa(expressao: str) -> bool:
    """Diz se a expressão pode ser cumprida sem nenhuma licença da família GPL.

    Lê `AND`, `OR`, `WITH` e parênteses, em maiúsculas, como os metadados os
    gravam. `OR` oferece escolha; `AND` exige as duas partes. Duas licenças lado
    a lado, sem operador, contam como `AND`. Parêntese sem par não interrompe a
    leitura: na dúvida, a resposta é "não".
    """
    limpa = _RE_OU_POSTERIOR.sub("+", _RE_COMPATIVEL.sub(" ", expressao))
    simbolos = re.findall(r"[()]|[^\s()]+", limpa)
    posicao = 0

    def atual() -> str:
        return simbolos[posicao] if posicao < len(simbolos) else ""

    def escolha() -> bool:  # parte OR parte OR ...
        nonlocal posicao
        livre = conjunto()
        while atual() == "OR":
            posicao += 1
            livre = conjunto() or livre
        return livre

    def conjunto() -> bool:  # parte AND parte ...
        nonlocal posicao
        livre = parte()
        while atual() not in ("", "OR", ")"):
            if atual() == "AND":
                posicao += 1
            livre = parte() and livre
        return livre

    def parte() -> bool:  # (expressão) ou o nome de uma licença
        nonlocal posicao
        if atual() == "(":
            posicao += 1
            livre = escolha()
            if atual() == ")":
                posicao += 1
            return livre
        palavras = []
        while atual() not in ("", "(", ")", "AND", "OR"):
            palavras.append(atual())
            posicao += 1
        licenca = " ".join(palavras).split(" WITH ")[0]
        return bool(palavras) and not da_familia(licenca)

    livre = escolha()
    while posicao < len(simbolos):  # sobrou um ")" sem par: o resto conta como AND
        posicao += 1
        livre = escolha() and livre
    return livre


def _campo(metadados, nome: str) -> str:
    valor = (metadados.get(nome) or "").strip()
    return "" if valor.upper() == "UNKNOWN" else valor


def _classificadores(metadados) -> list[str]:
    """Nomes de licença dos classificadores `License :: ...`."""
    nomes = []
    for classificador in metadados.get_all("Classifier") or []:
        partes = [parte.strip() for parte in classificador.split("::")]
        if partes[0] == "License" and len(partes) > 1 and partes[-1] not in _CLASSIFICADORES_VAGOS:
            nomes.append(partes[-1])
    return nomes


def _expressao(texto: str, campo: str) -> tuple[str, str] | None:
    if not da_familia(texto):
        return None
    mostrado = texto if len(texto) <= TEXTO_NA_MENSAGEM else texto[:TEXTO_NA_MENSAGEM] + "..."
    try:
        alternativa = tem_alternativa(texto)
    except RecursionError:  # parênteses demais para ler: na dúvida, não há alternativa
        alternativa = False
    if alternativa:
        return AVISO, (
            "oferece escolha de licença, e uma das opções é da família GPL: "
            f"`{mostrado}` (campo {campo})"
        )
    return REPROVOU, f"declara licença da família GPL: `{mostrado}` (campo {campo})"


def julgar(metadados) -> tuple[str, str] | None:
    """Nível e explicação do achado de uma distribuição, ou None se ela passa.

    `metadados` é o que `importlib.metadata` devolve em `Distribution.metadata`:
    basta ter `get` e `get_all`.
    """
    expressao = _campo(metadados, "License-Expression")
    if expressao:
        return _expressao(expressao, "License-Expression")
    licenca = " ".join(_campo(metadados, "License").split())[:COMECO_DO_TEXTO]
    achado = _expressao(licenca, "License") if licenca else None
    if achado:
        return achado
    classificadores = _classificadores(metadados)
    for classificador in classificadores:
        if da_familia(classificador):
            return REPROVOU, f"declara licença da família GPL no classificador `{classificador}`"
    if not licenca and not classificadores:
        return AVISO, "não declara licença nos metadados"
    return None


def avaliar(distribuicoes: Iterable, excecoes: dict[str, str] | None = None) -> list[Achado]:
    """Achados de um conjunto de distribuições (objetos com o atributo `metadata`).

    Recebe as distribuições por parâmetro para os testes entregarem uma lista
    de mentira, sem depender do que está instalado.
    """
    aceitas = {normalizar(nome) for nome in excecoes or {}}
    vistas: set[str] = set()
    julgadas: dict[str, tuple[str, str, str]] = {}
    for distribuicao in distribuicoes:
        metadados = distribuicao.metadata
        nome = (metadados.get("Name") or "").strip() if metadados is not None else ""
        chave = normalizar(nome)
        # Instalada em dois lugares, vale a primeira: é a que o Python importa.
        if not chave or chave in vistas or chave in aceitas:
            continue
        vistas.add(chave)
        resultado = julgar(metadados)
        if resultado:
            rotulo = f"{nome} {(metadados.get('Version') or '').strip()}".strip()
            julgadas[chave] = (rotulo, *resultado)

    achados = []
    for chave in sorted(julgadas):
        rotulo, nivel, explicacao = julgadas[chave]
        excecao = (
            f"proponha à pessoa responsável a linha `{chave} | motivo` em {ARQUIVO_DE_EXCECOES}"
        )
        if nivel == REPROVOU:
            conserto = (
                "troque a dependência por outra de licença permissiva. Para saber quem a "
                f"trouxe, rode `uv tree --invert --package {chave}`. Se os metadados estão "
                f"errados, confira a licença na fonte do pacote e {excecao}"
            )
        else:
            conserto = (
                "leia a licença na fonte do pacote. Se ela serve, "
                f"{excecao}, dizendo no motivo qual licença vale e onde foi conferida. "
                "Se for da família GPL, troque a dependência"
            )
        achados.append(
            Achado(
                nivel=nivel,
                verificacao=NOME,
                arquivo=ARQUIVO,
                mensagem=f"a distribuição {rotulo} {explicacao}",
                conserto=conserto,
            )
        )
    return achados


def em_ambiente_virtual() -> bool:
    """Diz se o Python em uso é o de um ambiente virtual."""
    return sys.prefix != sys.base_prefix


def verificar(ctx: Contexto) -> list[Achado]:
    if not em_ambiente_virtual():
        return [
            Achado(
                nivel=AVISO,
                verificacao=NOME,
                arquivo=ARQUIVO,
                mensagem=(
                    "as licenças não foram conferidas: o Python em uso não é o de um ambiente "
                    "virtual, e os pacotes do sistema não são dependências deste repositório"
                ),
                conserto=(
                    "rode `uv run python tools/verificar.py --so licencas`. Sem o uv, crie o "
                    "ambiente virtual como em docs/processo/contornos.md e rode de dentro dele"
                ),
            )
        ]
    return avaliar(metadata.distributions(), ctx.excecoes(NOME))
