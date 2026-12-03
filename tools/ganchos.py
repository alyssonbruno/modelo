"""Ganchos do git: protegem o ramo principal e conferem a mensagem do commit.

Uso:
    uv run python tools/ganchos.py pre-commit              recusa commit em ramo protegido
    uv run python tools/ganchos.py commit-msg <arquivo>    confere a mensagem do commit
    uv run python tools/ganchos.py pre-push                recusa enviar para ramo protegido

O que faz: quem chama é o git, pelos ganchos que o pre-commit instala a partir
do .pre-commit-config.yaml. Cada gancho só lê (o ramo atual, o arquivo da
mensagem, as referências do envio) e responde pelo código de saída. Não altera
nenhum arquivo.

Códigos de saída: 0 = pode seguir; 1 = recusado, com o motivo e o conserto em
stderr; 2 = erro de uso.

Os ramos protegidos e os tipos de commit moram em [tool.modelo] do
pyproject.toml. A verificação `commits` (tools/verificacoes/commits.py) aplica
as mesmas regras de mensagem aos commits de um ramo, na integração contínua.

Limites: gancho local só vale no clone em que foi instalado, e quem faz o commit com
`--no-verify` o pula. Chamado pelo pre-commit, o gancho de envio só recebe a
primeira referência do envio e não é chamado quando o envio só remove ramos. A
fronteira é a regra do servidor (docs/processo/proteger-o-ramo-principal.md).
"""

from __future__ import annotations

import argparse
import datetime
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.comum import RAIZ, RE_ID_SESSAO, ErroDeUso, configuracao, git, ramo_atual

# Teto da primeira linha quando o pyproject.toml não traz `commit_primeira_linha_max`.
PRIMEIRA_LINHA_MAX = 100

# Mensagens que o próprio git escreve passam sem conferência.
PREFIXOS_DO_GIT = ("Merge ", 'Revert "', "fixup! ", "squash! ", "amend! ")

EXEMPLO_DE_PRIMEIRA_LINHA = "docs(adr): registra a decisão sobre os ramos"
EXEMPLO_DE_RODAPE = "Sessao: 2026-01-15-01"
EXEMPLO = f"""{EXEMPLO_DE_PRIMEIRA_LINHA}

Explica por que só o ramo principal é protegido.

{EXEMPLO_DE_RODAPE}
ADR: 0004"""

# Variável em que o pre-commit entrega a referência remota do envio.
VARIAVEL_DA_REFERENCIA = "PRE_COMMIT_REMOTE_BRANCH"

_RE_PRIMEIRA_LINHA = re.compile(
    r"^(?P<tipo>[^\s(:!]+)(?:\((?P<escopo>[^)]*)\))?(?P<quebra>!)?:(?P<resto>.*)$"
)
_RE_ESCOPO = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_RE_RODAPE = re.compile(r"^(?P<chave>[^\W\d_]+):\s*(?P<valor>.*)$")
_RE_NUMEROS_DE_ADR = re.compile(r"^\d{4}(?:\s*,\s*\d{4})*$")
# Linha que o git põe antes do diff em `git commit --verbose`.
_RE_TESOURA = re.compile(r"^# -+ >8 -+$")


# --------------------------------------------------------------------------
# Ramo protegido (pre-commit e pre-push)
# --------------------------------------------------------------------------


def _lista(config: Mapping[str, object], chave: str) -> list[str]:
    """Lista de textos de uma chave de [tool.modelo]; vazia se a chave faltar."""
    valor = config.get(chave, [])
    return [str(item) for item in valor] if isinstance(valor, list | tuple) else []


def problema_do_ramo(ramo: str, config: Mapping[str, object], tem_commits: bool) -> str | None:
    """Diz por que o ramo não recebe o commit, ou None se o commit pode seguir.

    Num repositório ainda sem commits o ramo protegido aceita o primeiro: é o
    commit de quem acabou de criar o repositório.
    """
    if ramo not in _lista(config, "ramos_protegidos") or not tem_commits:
        return None
    return (
        f"o commit foi recusado: o ramo `{ramo}` é protegido e só muda por PR mesclado pela "
        "pessoa responsável. Leve as alterações para um ramo próprio com "
        "`git switch -c <ramo>` (elas vão junto) e faça o commit nele. Para abrir uma sessão "
        "com o ramo e o log, siga a skill `sessao`."
    )


def problemas_do_push(refs_remotas: list[str], config: Mapping[str, object]) -> list[str]:
    """Um problema para cada referência remota que é um ramo protegido.

    Vale para o envio e para a remoção do ramo: as duas mudam `refs/heads/<ramo>`.
    """
    protegidos = _lista(config, "ramos_protegidos")
    problemas = []
    for referencia in refs_remotas:
        if referencia.startswith("refs/") and not referencia.startswith("refs/heads/"):
            continue  # etiqueta ou outra referência: não é ramo
        ramo = referencia.removeprefix("refs/heads/")
        if ramo in protegidos:
            problemas.append(
                f"o envio foi recusado: o ramo `{ramo}` é protegido e só muda por PR mesclado "
                "pela pessoa responsável. Envie o ramo da sessão com "
                "`git push -u origin <ramo da sessão>` e abra o PR."
            )
    return problemas


def refs_do_envio(ambiente: Mapping[str, str], entrada: TextIO | None) -> list[str]:
    """Referências remotas que o envio vai mudar.

    O pre-commit entrega a referência numa variável de ambiente. Sem ela, o
    gancho lê a entrada padrão no formato do git, uma linha por referência:
    `<ref local> <sha local> <ref remota> <sha remoto>`.
    """
    da_variavel = ambiente.get(VARIAVEL_DA_REFERENCIA, "").strip()
    if da_variavel:
        return [da_variavel]
    if entrada is None or entrada.isatty():
        return []
    referencias = []
    for linha in entrada.read().splitlines():
        partes = linha.split()
        if len(partes) == 4 and partes[2].startswith("refs/"):
            referencias.append(partes[2])
    return referencias


# --------------------------------------------------------------------------
# Mensagem do commit (commit-msg)
# --------------------------------------------------------------------------


def linhas_da_mensagem(mensagem: str) -> list[str]:
    """Linhas que contam: sem os comentários do git e sem o que vem depois da tesoura."""
    linhas = []
    for linha in mensagem.replace("\r\n", "\n").split("\n"):
        if _RE_TESOURA.match(linha):
            break
        if not linha.startswith("#"):
            linhas.append(linha.rstrip())
    while linhas and not linhas[0]:
        linhas.pop(0)
    while linhas and not linhas[-1]:
        linhas.pop()
    return linhas


def _problemas_da_primeira_linha(primeira: str, config: Mapping[str, object]) -> list[str]:
    tipos = _lista(config, "tipos_de_commit")
    exemplo = f"Exemplo: `{EXEMPLO_DE_PRIMEIRA_LINHA}`"
    achou = _RE_PRIMEIRA_LINHA.match(primeira)
    if not achou:
        return [
            f"a primeira linha (`{primeira}`) não segue o formato `tipo(escopo): descrição`. "
            f"Comece por um destes tipos: {', '.join(tipos)}. {exemplo}"
        ]
    problemas = []
    tipo, escopo, resto = achou.group("tipo"), achou.group("escopo"), achou.group("resto")
    if tipo not in tipos:
        problemas.append(
            f"o tipo `{tipo}` não é aceito. Use um destes: {', '.join(tipos)} "
            f"(a lista é `tipos_de_commit`, no pyproject.toml). {exemplo}"
        )
    if escopo is not None and not _RE_ESCOPO.match(escopo):
        problemas.append(
            f"o escopo `{escopo}` está fora do formato. Use só minúsculas, números e hífens, "
            f"ou tire os parênteses. {exemplo}"
        )
    descricao = resto.strip()
    if not descricao:
        problemas.append(
            f"falta a descrição depois dos dois-pontos. Diga o que o commit faz. {exemplo}"
        )
    elif resto != f" {descricao}":
        problemas.append(
            f"depois dos dois-pontos vem um espaço, e só um, antes da descrição. {exemplo}"
        )
    if descricao.endswith("."):
        problemas.append(f"a descrição não leva ponto final. Apague o ponto. {exemplo}")
    teto = config.get("commit_primeira_linha_max", PRIMEIRA_LINHA_MAX)
    teto = teto if isinstance(teto, int) and not isinstance(teto, bool) else PRIMEIRA_LINHA_MAX
    if len(primeira) > teto:
        problemas.append(
            f"a primeira linha tem {len(primeira)} caracteres, e o teto é {teto} "
            f"(`commit_primeira_linha_max`, no pyproject.toml). "
            f"Encurte a descrição e leve o detalhe para o corpo da mensagem. {exemplo}"
        )
    return problemas


def _id_de_sessao_valido(valor: str) -> bool:
    if not RE_ID_SESSAO.fullmatch(valor):
        return False
    try:
        datetime.date.fromisoformat(valor[:10])
    except ValueError:
        return False
    return True


def _problemas_dos_rodapes(corpo: list[str]) -> list[str]:
    problemas = []
    tem_sessao = False
    chave_parecida = ""
    for linha in corpo:
        achou = _RE_RODAPE.match(linha)
        if not achou:
            continue
        chave, valor = achou.group("chave"), achou.group("valor").strip()
        if chave == "Sessao":
            tem_sessao = True
            if not _id_de_sessao_valido(valor):
                problemas.append(
                    f"o rodapé `{linha}` não traz um ID de sessão válido. O formato é "
                    f"`AAAA-MM-DD-NN`: copie o ID do log da sessão. Exemplo: `{EXEMPLO_DE_RODAPE}`"
                )
        elif chave.lower() in ("sessao", "sessão"):
            chave_parecida = chave
        elif chave == "ADR":
            if not _RE_NUMEROS_DE_ADR.match(valor):
                problemas.append(
                    f"o rodapé `{linha}` está fora do formato. Escreva os números das ADRs com "
                    "quatro algarismos, separados por vírgula. Exemplo: `ADR: 0004, 0009`"
                )
        elif chave.lower() == "adr":
            problemas.append(
                f"o rodapé `{linha}` tem a chave fora do formato. Escreva `ADR`, em maiúsculas. "
                "Exemplo: `ADR: 0004`"
            )
    if not tem_sessao:
        dica = (
            f" A linha que começa por `{chave_parecida}:` não conta: a chave se escreve "
            "`Sessao`, sem acento e com a inicial maiúscula."
            if chave_parecida
            else ""
        )
        problemas.append(
            "falta o rodapé `Sessao: AAAA-MM-DD-NN`, que liga o commit ao log da sessão."
            f"{dica} Acrescente-o numa linha própria, no fim da mensagem. "
            f"Exemplo: `{EXEMPLO_DE_RODAPE}`"
        )
    return problemas


def problemas_da_mensagem(mensagem: str, config: Mapping[str, object]) -> list[str]:
    """Problemas da mensagem de commit, cada um com o conserto e um exemplo válido.

    Confere a primeira linha (`tipo(escopo)!: descrição`), a linha em branco
    antes do corpo e os rodapés `Sessao:` (obrigatório) e `ADR:` (opcional).
    Outros rodapés, antes ou depois desses, são aceitos como estão.
    """
    linhas = linhas_da_mensagem(mensagem)
    if not linhas:
        return [
            "a mensagem está vazia. Escreva a primeira linha no formato "
            f"`tipo(escopo): descrição`. Exemplo: `{EXEMPLO_DE_PRIMEIRA_LINHA}`"
        ]
    if linhas[0].startswith(PREFIXOS_DO_GIT):
        return []
    problemas = _problemas_da_primeira_linha(linhas[0], config)
    if len(linhas) > 1 and linhas[1]:
        problemas.append(
            "a segunda linha tem de ficar em branco: ela separa a primeira linha do corpo. "
            f"Exemplo:\n{EXEMPLO}"
        )
    problemas.extend(_problemas_dos_rodapes(linhas[1:]))
    return problemas


# --------------------------------------------------------------------------
# Linha de comando
# --------------------------------------------------------------------------


def _tem_commits(raiz: Path) -> bool:
    return bool(git("rev-parse", "--verify", "--quiet", "HEAD", raiz=raiz, conferir=False))


def _ler_mensagem(nome: str, raiz: Path) -> str:
    candidatos = [Path(nome)] if Path(nome).is_absolute() else [Path.cwd() / nome, raiz / nome]
    for arquivo in candidatos:
        if arquivo.is_file():
            return arquivo.read_bytes().decode("utf-8", errors="replace")
    raise ErroDeUso(
        f"não achei o arquivo da mensagem ({nome}). O git passa esse caminho ao gancho "
        "commit-msg; para conferir uma mensagem à mão, grave-a num arquivo e passe o caminho."
    )


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    analisador = argparse.ArgumentParser(
        description="Ganchos do git: ramo protegido e mensagem de commit.",
        epilog="Códigos de saída: 0 pode seguir, 1 recusado, 2 erro de uso.",
    )
    ganchos = analisador.add_subparsers(dest="gancho", required=True, metavar="gancho")
    antes_do_commit = ganchos.add_parser("pre-commit", help="recusa commit em ramo protegido")
    antes_do_commit.add_argument("sobra", nargs="*", help=argparse.SUPPRESS)
    da_mensagem = ganchos.add_parser("commit-msg", help="confere a mensagem do commit")
    da_mensagem.add_argument("arquivo", help="arquivo com a mensagem (o git o informa)")
    antes_do_envio = ganchos.add_parser("pre-push", help="recusa enviar para ramo protegido")
    antes_do_envio.add_argument("sobra", nargs="*", help=argparse.SUPPRESS)
    opcoes = analisador.parse_args(argv)

    try:
        config = configuracao(raiz)
        if opcoes.gancho == "pre-commit":
            problema = problema_do_ramo(ramo_atual(raiz), config, _tem_commits(raiz))
            if problema:
                print(problema, file=sys.stderr)
                return 1
        elif opcoes.gancho == "commit-msg":
            problemas = problemas_da_mensagem(_ler_mensagem(opcoes.arquivo, raiz), config)
            if problemas:
                print("a mensagem do commit foi recusada:", file=sys.stderr)
                for problema in problemas:
                    print(f"  - {problema}", file=sys.stderr)
                print("\nMensagem válida, para comparar:\n", file=sys.stderr)
                for linha in EXEMPLO.split("\n"):
                    print(f"    {linha}".rstrip(), file=sys.stderr)
                print("\nO git guarda a mensagem recusada em .git/COMMIT_EDITMSG.", file=sys.stderr)
                return 1
        else:
            problemas = problemas_do_push(refs_do_envio(os.environ, sys.stdin), config)
            for problema in problemas:
                print(problema, file=sys.stderr)
            if problemas:
                return 1
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
