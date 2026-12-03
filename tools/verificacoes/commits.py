"""Verificação `commits`: as mensagens dos commits do ramo seguem o formato.

Só roda com base (`uv run python tools/verificar.py --base origin/main`). Cada
commit de `<base>..HEAD`, fora os de merge, passa pelas mesmas regras do gancho
commit-msg (`problemas_da_mensagem`, em tools/ganchos.py). Assim, o commit feito
num clone sem os ganchos instalados aparece na integração contínua.

Aqui a mensagem é a que o git gravou: a linha que começa por `#` é texto, e não
comentário, e nenhuma mensagem é de merge (o `git log --no-merges` já os tirou).
Só a reversão que o próprio git escreve dispensa o formato.

Exceções em tools/excecoes/commits.txt. A chave é o começo do hash do commit.
Elas existem para o commit que já foi enviado: o histórico não se reescreve.
"""

from __future__ import annotations

import re
from pathlib import Path

from tools import ganchos
from tools.comum import PASTA_EXCECOES, REPROVOU, Achado, Contexto, ErroDeUso, git

NOME = "commits"
DESCRICAO = "as mensagens dos commits do ramo seguem o formato (tipo, descrição, rodapé de sessão)"
PRECISA_DE_BASE = True

# A chave de uma exceção é o começo do hash: curta demais, casaria com vários commits.
_RE_CHAVE = re.compile(r"^[0-9a-f]{7,40}$")


def commits_desde(base: str, raiz: Path) -> list[tuple[str, str]]:
    """Pares (hash, mensagem) dos commits de `base..HEAD`, do mais antigo ao mais novo.

    Os commits de merge ficam de fora: quem escreve a mensagem deles é o git.

    A base é conferida antes: um valor que não é commit (ou que começa por `-`,
    e o git leria como opção) vira ErroDeUso, sem chegar ao `git log`.
    """
    if base.startswith("-"):
        raise ErroDeUso(f"`{base}` começa por hífen e não é uma referência do git")
    git("rev-parse", "--verify", "--quiet", "--end-of-options", f"{base}^{{commit}}", raiz=raiz)
    saida = git(
        "log",
        "--no-merges",
        "--reverse",
        "--format=%H%x1f%B%x1e",
        "--end-of-options",
        f"{base}..HEAD",
        raiz=raiz,
    )
    commits = []
    for registro in saida.split("\x1e"):
        hash_do_commit, separador, mensagem = registro.strip("\n").partition("\x1f")
        if separador:
            commits.append((hash_do_commit, mensagem))
    return commits


def verificar(ctx: Contexto) -> list[Achado]:
    if not ctx.base:
        return []
    arquivo_de_excecoes = f"{PASTA_EXCECOES}/{NOME}.txt"
    achados = []
    chaves = []
    for chave in ctx.excecoes(NOME):
        if _RE_CHAVE.match(chave.lower()):
            chaves.append(chave.lower())
        else:
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=arquivo_de_excecoes,
                    mensagem=f"a chave `{chave}` não é o começo de um hash de commit",
                    conserto="use os 7 primeiros caracteres do hash, ou mais (`git log --oneline`)",
                )
            )
    try:
        commits = commits_desde(ctx.base, ctx.raiz)
    except ErroDeUso as erro:
        achados.append(
            Achado(
                nivel=REPROVOU,
                verificacao=NOME,
                arquivo="",
                mensagem=f"não consegui listar os commits desde `{ctx.base}`: {erro}",
                conserto="confira o nome da base e traga-a com `git fetch origin`",
            )
        )
        return achados
    for hash_do_commit, mensagem in commits:
        if any(hash_do_commit.startswith(chave) for chave in chaves):
            continue
        problemas = ganchos.problemas_da_mensagem(mensagem, ctx.config, do_historico=True)
        primeira = (ganchos.linhas_da_mensagem(mensagem, com_comentarios=False) or [""])[0]
        for problema in problemas:
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo="",
                    mensagem=f"commit {hash_do_commit[:10]} (`{primeira[:60]}`): {problema}",
                    conserto=(
                        "se é o último commit e ainda não foi enviado, corrija a mensagem com "
                        "`git commit --amend`. Se já foi enviado, não reescreva o histórico: "
                        f"proponha à pessoa responsável uma linha em {arquivo_de_excecoes} "
                        f"(`{hash_do_commit[:10]} | motivo`)"
                    ),
                )
            )
    return achados
