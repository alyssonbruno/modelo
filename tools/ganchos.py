"""Ganchos do git: protegem o ramo principal e conferem o commit e a mensagem.

Uso:
    uv run python tools/ganchos.py instalar                grava os ganchos neste clone
    uv run python tools/ganchos.py instalar --conferir     só diz se estão instalados e em dia
    uv run python tools/ganchos.py instalar --forcar       sobrescreve gancho que não é daqui
    uv run python tools/ganchos.py pre-commit              ramo, ruff e verificações
    uv run python tools/ganchos.py commit-msg <arquivo>    confere a mensagem do commit
    uv run python tools/ganchos.py pre-push                recusa enviar para ramo protegido
    uv run python tools/ganchos.py pre-merge-commit        recusa o merge em ramo protegido

O que faz: `instalar` grava quatro ganchos na pasta de ganchos do git (a que
`git rev-parse --git-path hooks` informa). Cada um é um lançador curto em sh que
acha o Python (o do `.venv` do repositório; depois `python3`, `python` e `py`)
e chama este arquivo. Não precisa de rede, do uv nem de pacote instalado.
`instalar` pode ser repetido, e não sobrescreve gancho que não é dele: para e
diz o que fazer. Os outros comandos são os ganchos. Quem os chama é o git, e
cada um só lê e responde pelo código de saída:

    pre-commit        recusa o commit em ramo protegido; roda o `ruff check .` e o
                      `ruff format --check .` se o ruff estiver instalado no Python
                      que roda o gancho (sem consertar nada sozinho); roda as
                      verificações (tools/verificar.py).
    commit-msg        confere a primeira linha, o rodapé de sessão e as marcas que
                      desligam a integração contínua.
    pre-push          recusa o envio (ou a remoção) de um ramo protegido. Lê todas
                      as referências do envio.
    pre-merge-commit  recusa o merge que criaria um commit num ramo protegido.

Códigos de saída: 0 = pode seguir (ou, em `instalar`, feito ou em dia);
1 = recusado, com o motivo e o conserto em stderr (ou, em `instalar`, gancho
alheio no lugar ou gancho que falta); 2 = erro de uso.

Como desfazer: `instalar` só grava os quatro arquivos, que levam a linha de
marca `modelo-ganchos`. Não há comando para tirá-los: tirar os ganchos é
decisão da pessoa responsável.

Os ramos protegidos, os tipos de commit e as marcas recusadas moram em
[tool.modelo] do pyproject.toml. A verificação `commits`
(tools/verificacoes/commits.py) aplica as mesmas regras de mensagem aos commits
de um ramo, e a verificação `formato` repete as conferências de formato, as duas
na integração contínua.

Limites: gancho local só vale no clone em que foi instalado, e quem faz o commit
com `--no-verify` o pula. O pre-commit confere os arquivos como estão no disco, e
não só a parte preparada para o commit. O git não chama esses ganchos em
`cherry-pick`, `revert` e `am`, nem no merge que só avança o ramo: o commit
criado assim num ramo protegido para no envio (pre-push). A fronteira é a regra
do servidor (docs/processo/proteger-o-ramo-principal.md).
"""

from __future__ import annotations

import argparse
import datetime
import importlib.util
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.comum import (
    RAIZ,
    RE_ID_SESSAO,
    REPROVOU,
    ErroDeUso,
    configuracao,
    eh_repositorio_git,
    git,
    ramo_atual,
)

# Teto da primeira linha quando o pyproject.toml não traz `commit_primeira_linha_max`.
PRIMEIRA_LINHA_MAX = 100

# Marcas que fazem o serviço de hospedagem não rodar a integração contínua, usadas
# quando o pyproject.toml não traz `marcas_que_desligam_a_ci`. A que termina em
# dois-pontos é rodapé e só conta no começo da linha. As outras contam em qualquer
# lugar da mensagem. Maiúsculas e minúsculas não fazem diferença.
MARCAS_QUE_DESLIGAM_A_CI = (
    "[skip ci]",
    "[ci skip]",
    "[no ci]",
    "[skip actions]",
    "[actions skip]",
    "skip-checks:",
)

# Os ganchos que `instalar` grava, na ordem em que o git os chama.
GANCHOS = ("pre-commit", "commit-msg", "pre-push", "pre-merge-commit")
# Linha que o lançador leva, para a ferramenta reconhecer o que é dela.
MARCA_DO_LANCADOR = "modelo-ganchos"
# Versão mínima do Python que roda as ferramentas (`requires-python` do pyproject.toml).
PYTHON_MINIMO = (3, 11)
# Onde ler o que fazer quando falta um programa.
CONTORNOS = "docs/processo/contornos.md"

# O que o gancho pre-commit roda do ruff: (como se chama, argumentos).
RUFF: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ruff check .", ("check", ".")),
    ("ruff format --check .", ("format", "--check", ".")),
)

EXEMPLO_DE_PRIMEIRA_LINHA = "docs(adr): registra a decisão sobre os ramos"
EXEMPLO_DE_RODAPE = "Sessao: 2026-01-15-01"
EXEMPLO = f"""{EXEMPLO_DE_PRIMEIRA_LINHA}

Explica por que só o ramo principal é protegido.

{EXEMPLO_DE_RODAPE}
ADR: 0004"""

# Mensagens que o próprio git escreve. A de merge só é aceita durante um merge, e
# a de reversão tem de trazer no corpo a linha que o git põe.
_RE_MERGE_DO_GIT = re.compile(
    r"^Merge (?:branch(?:es)?|remote-tracking branch(?:es)?|tags?|commits?) '"
    r"|^Merge pull request #\d+ "
)
_RE_REVERSAO_DO_GIT = re.compile(r'^(?:Revert|Reapply) ".+"$')
_RE_CORPO_DA_REVERSAO = re.compile(r"^This reverts commit [0-9a-f]{7,64}\b")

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


def lista_de_textos(
    config: Mapping[str, object], chave: str, padrao: tuple[str, ...] = ()
) -> list[str]:
    """Lista de textos de uma chave de [tool.modelo]; `padrao` se a chave faltar.

    Um texto sozinho vale como lista de um item. Qualquer outro tipo é erro de
    uso: valor que a ferramenta não entende não pode desligar a proteção calado.
    """
    valor = config.get(chave, list(padrao))
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, list | tuple) and all(isinstance(item, str) for item in valor):
        return list(valor)
    raise ErroDeUso(
        f"`{chave}`, em [tool.modelo] do pyproject.toml, precisa ser uma lista de textos, e "
        f'está como `{valor!r}`. Escreva, por exemplo, `{chave} = ["texto"]`. Até o '
        "conserto, o gancho recusa: a proteção não fica desligada sem ninguém ver"
    )


def problema_do_ramo(ramo: str, config: Mapping[str, object], tem_commits: bool) -> str | None:
    """Diz por que o ramo não recebe o commit, ou None se o commit pode seguir.

    Num repositório ainda sem commits o ramo protegido aceita o primeiro: é o
    commit de quem acabou de criar o repositório.
    """
    if ramo not in lista_de_textos(config, "ramos_protegidos") or not tem_commits:
        return None
    return (
        f"o commit foi recusado: o ramo `{ramo}` é protegido e só muda por PR mesclado pela "
        "pessoa responsável. Leve as alterações para um ramo próprio com "
        "`git switch -c <ramo>` (elas vão junto) e faça o commit nele. Para abrir uma sessão "
        "com o ramo e o log, siga a skill `sessao`."
    )


def problema_do_merge(ramo: str, config: Mapping[str, object]) -> str | None:
    """Diz por que o ramo não recebe o commit de merge, ou None se o merge pode seguir.

    O git só chama o gancho quando o merge cria um commit. O merge que só avança
    o ramo (`git pull --ff-only`) não passa por aqui e continua valendo: é como o
    ramo protegido se atualiza no clone.
    """
    if ramo not in lista_de_textos(config, "ramos_protegidos"):
        return None
    return (
        f"o merge foi recusado: ele criaria um commit no ramo `{ramo}`, que é protegido e só "
        "muda por PR mesclado pela pessoa responsável. Desfaça com `git merge --abort`. Para "
        f"trazer o que já está no servidor, use `git pull --ff-only`. Para juntar o trabalho, "
        "envie o ramo da sessão e abra o PR."
    )


def problemas_do_push(refs_remotas: list[str], config: Mapping[str, object]) -> list[str]:
    """Um problema para cada referência remota que é um ramo protegido.

    Vale para o envio e para a remoção do ramo: as duas mudam `refs/heads/<ramo>`.
    """
    protegidos = lista_de_textos(config, "ramos_protegidos")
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


def refs_do_envio(entrada: TextIO | None) -> list[str]:
    """Referências remotas que o envio vai mudar: todas as que o git informa.

    O git as entrega ao gancho pre-push na entrada padrão, uma linha por
    referência: `<ref local> <sha local> <ref remota> <sha remoto>`.
    """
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


def linhas_da_mensagem(mensagem: str, com_comentarios: bool = True) -> list[str]:
    """Linhas que contam na mensagem, sem as bordas em branco.

    Com `com_comentarios`, a mensagem veio do editor: saem as linhas que começam
    por `#` e o que vem depois da tesoura, que o git também tira. Sem ele, a
    mensagem já é a que o git grava (a do histórico, ou a que veio de `-m`), e a
    linha que começa por `#` é texto como qualquer outra.
    """
    linhas = []
    for linha in mensagem.replace("\r\n", "\n").split("\n"):
        if com_comentarios and _RE_TESOURA.match(linha):
            break
        if not (com_comentarios and linha.startswith("#")):
            linhas.append(linha.rstrip())
    while linhas and not linhas[0]:
        linhas.pop(0)
    while linhas and not linhas[-1]:
        linhas.pop()
    return linhas


def _problemas_da_primeira_linha(primeira: str, config: Mapping[str, object]) -> list[str]:
    tipos = lista_de_textos(config, "tipos_de_commit")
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


def _problemas_das_marcas(linhas: list[str], config: Mapping[str, object]) -> list[str]:
    """Um problema para cada marca que desliga a integração contínua."""
    marcas = lista_de_textos(config, "marcas_que_desligam_a_ci", MARCAS_QUE_DESLIGAM_A_CI)
    minusculas = [linha.lower() for linha in linhas]
    problemas = []
    for marca in marcas:
        procurada = marca.strip().lower()
        if not procurada:
            continue
        if procurada.endswith(":"):
            achou = any(linha.lstrip().startswith(procurada) for linha in minusculas)
        else:
            achou = any(procurada in linha for linha in minusculas)
        if achou:
            problemas.append(
                f"a mensagem traz a marca `{marca}`, que desliga a integração contínua deste "
                "envio: o commit chegaria ao servidor sem conferência nenhuma. Tire a marca "
                "(a lista é `marcas_que_desligam_a_ci`, no pyproject.toml)."
            )
    return problemas


def _eh_reversao_do_git(linhas: list[str]) -> bool:
    return bool(_RE_REVERSAO_DO_GIT.match(linhas[0])) and any(
        _RE_CORPO_DA_REVERSAO.match(linha) for linha in linhas[1:]
    )


def problemas_da_mensagem(
    mensagem: str,
    config: Mapping[str, object],
    *,
    do_historico: bool = False,
    com_comentarios: bool = True,
    em_merge: bool = False,
) -> list[str]:
    """Problemas da mensagem de commit, cada um com o conserto e um exemplo válido.

    Confere a primeira linha (`tipo(escopo)!: descrição`), a linha em branco
    antes do corpo, os rodapés `Sessao:` (obrigatório) e `ADR:` (opcional) e as
    marcas que desligam a integração contínua. Outros rodapés, antes ou depois
    desses, são aceitos como estão.

    Só as mensagens que o git escreve dispensam o formato: a de reversão
    (`Revert "..."` ou `Reapply "..."`, com a linha `This reverts commit <hash>`
    no corpo) e, com `em_merge`, a de merge (`Merge branch '...'`). Começar como
    elas não basta. As marcas são conferidas mesmo nessas.

    `do_historico` diz que a mensagem veio do `git log`: ela não tem comentários
    a tirar. `com_comentarios` diz o mesmo de quem lê o arquivo do gancho: é
    False quando a mensagem não passou pelo editor.
    """
    linhas = linhas_da_mensagem(mensagem, com_comentarios and not do_historico)
    if not linhas:
        return [
            "a mensagem está vazia. Escreva a primeira linha no formato "
            f"`tipo(escopo): descrição`. Exemplo: `{EXEMPLO_DE_PRIMEIRA_LINHA}`"
        ]
    marcas = _problemas_das_marcas(linhas, config)
    if _eh_reversao_do_git(linhas) or (em_merge and _RE_MERGE_DO_GIT.match(linhas[0])):
        return marcas
    problemas = _problemas_da_primeira_linha(linhas[0], config)
    if len(linhas) > 1 and linhas[1]:
        problemas.append(
            "a segunda linha tem de ficar em branco: ela separa a primeira linha do corpo. "
            f"Exemplo:\n{EXEMPLO}"
        )
    problemas.extend(_problemas_dos_rodapes(linhas[1:]))
    problemas.extend(marcas)
    return problemas


# --------------------------------------------------------------------------
# Instalação dos ganchos
# --------------------------------------------------------------------------

_LANCADOR = """#!/bin/sh
# {marca}: gancho {gancho}, gravado por `tools/ganchos.py instalar`. Não edite:
# a ferramenta regrava este arquivo. O que o gancho faz está em tools/ganchos.py.
raiz=$(git rev-parse --show-toplevel) || exit 1
ferramenta="$raiz/tools/ganchos.py"
if [ ! -f "$ferramenta" ]; then
    echo "gancho {gancho}: falta $ferramenta, e a conferencia nao rodou." >&2
    echo "Recupere o arquivo do historico do git e tente de novo." >&2
    exit 1
fi
serve='import sys; sys.exit(sys.version_info < ({maior}, {menor}))'
for candidato in "$raiz/.venv/bin/python" "$raiz/.venv/Scripts/python.exe"; do
    if [ -x "$candidato" ] && "$candidato" -c "$serve" >/dev/null 2>&1; then
        exec "$candidato" "$ferramenta" {gancho} "$@"
    fi
done
for candidato in python3 python py; do
    if command -v "$candidato" >/dev/null 2>&1 && "$candidato" -c "$serve" >/dev/null 2>&1; then
        exec "$candidato" "$ferramenta" {gancho} "$@"
    fi
done
echo "gancho {gancho}: nao achei um Python {maior}.{menor} ou mais novo." >&2
echo "Procurei no .venv do repositorio e os comandos python3, python e py." >&2
echo "A operacao foi recusada porque a conferencia nao rodou." >&2
echo "Instale o Python ou crie o ambiente ({contornos}) e tente de novo." >&2
exit 1
"""


class GanchoAlheio(ErroDeUso):
    """Há, no lugar de um gancho, um arquivo que esta ferramenta não gravou."""


def texto_do_lancador(gancho: str) -> str:
    """O lançador em sh do gancho. As mensagens dele vão sem acento: o sh não escolhe a codificação.

    Ele não guarda nenhum caminho: pergunta a raiz ao git na hora, e cita todos
    os caminhos entre aspas. Por isso serve a qualquer clone e a pasta com espaço.
    """
    return _LANCADOR.format(
        marca=MARCA_DO_LANCADOR,
        gancho=gancho,
        maior=PYTHON_MINIMO[0],
        menor=PYTHON_MINIMO[1],
        contornos=CONTORNOS,
    )


def pasta_dos_ganchos(raiz: Path) -> Path:
    """A pasta em que o git procura os ganchos deste clone (o git é quem diz)."""
    if not eh_repositorio_git(raiz):
        raise ErroDeUso(
            f"`{raiz}` não é um repositório git, e só um repositório tem ganchos. "
            "Rode `git init` (ou clone o repositório) e tente de novo"
        )
    pasta = Path(git("rev-parse", "--git-path", "hooks", raiz=raiz))
    return pasta if pasta.is_absolute() else raiz / pasta


def situacao_dos_ganchos(raiz: Path) -> dict[str, str]:
    """A situação de cada gancho: "em dia", "falta", "desatualizado" ou "alheio"."""
    pasta = pasta_dos_ganchos(raiz)
    situacoes = {}
    for gancho in GANCHOS:
        arquivo = pasta / gancho
        if not arquivo.exists() and not arquivo.is_symlink():
            situacoes[gancho] = "falta"
            continue
        atual = arquivo.read_bytes() if arquivo.is_file() else b""
        if MARCA_DO_LANCADOR.encode() not in atual:
            situacoes[gancho] = "alheio"
        elif atual == texto_do_lancador(gancho).encode() and os.access(arquivo, os.X_OK):
            situacoes[gancho] = "em dia"
        else:
            situacoes[gancho] = "desatualizado"
    return situacoes


def instalar(raiz: Path, forcar: bool = False) -> dict[Path, bytes | None]:
    """Grava os ganchos que faltam ou estão desatualizados.

    Devolve o que havia em cada arquivo gravado (None se ele não existia), para
    `desfazer_instalacao`. Se algum gancho é alheio e não há `forcar`, levanta
    `GanchoAlheio` antes de gravar qualquer arquivo.
    """
    pasta = pasta_dos_ganchos(raiz)
    situacoes = situacao_dos_ganchos(raiz)
    alheios = [gancho for gancho, situacao in situacoes.items() if situacao == "alheio"]
    if alheios and not forcar:
        caminhos = ", ".join(f"`{(pasta / gancho).as_posix()}`" for gancho in alheios)
        raise GanchoAlheio(
            f"já existe gancho que esta ferramenta não gravou ({caminhos}), e ela não o "
            "sobrescreve. Nenhum gancho foi gravado. Leia o arquivo: se ele não faz falta, "
            "apague-o ou guarde-o com outro nome e rode de novo. Para sobrescrever, rode "
            "`tools/ganchos.py instalar --forcar`"
        )
    anteriores: dict[Path, bytes | None] = {}
    pasta.mkdir(parents=True, exist_ok=True)
    for gancho, situacao in situacoes.items():
        if situacao == "em dia":
            continue
        arquivo = pasta / gancho
        anteriores[arquivo] = arquivo.read_bytes() if arquivo.is_file() else None
        if arquivo.is_symlink():
            arquivo.unlink()  # gravar por cima alteraria o arquivo para onde o link aponta
        arquivo.write_bytes(texto_do_lancador(gancho).encode())
        arquivo.chmod(0o755)
    return anteriores


def desfazer_instalacao(anteriores: Mapping[Path, bytes | None]) -> None:
    """Devolve os arquivos ao que eram antes de `instalar` (o que ele devolveu)."""
    for arquivo, conteudo in anteriores.items():
        if conteudo is None:
            arquivo.unlink(missing_ok=True)
        else:
            arquivo.write_bytes(conteudo)


def _comando_instalar(raiz: Path, forcar: bool, conferir: bool) -> int:
    pasta = pasta_dos_ganchos(raiz)
    if conferir:
        situacoes = situacao_dos_ganchos(raiz)
        for gancho, situacao in situacoes.items():
            print(f"{situacao:13} {gancho}")
        if all(situacao == "em dia" for situacao in situacoes.values()):
            print(f"Os {len(GANCHOS)} ganchos estão instalados e em dia em {pasta.as_posix()}.")
            return 0
        print(
            "há gancho que falta, está desatualizado ou não é desta ferramenta. "
            "Para instalar: `uv run python tools/ganchos.py instalar`",
            file=sys.stderr,
        )
        return 1
    try:
        gravados = instalar(raiz, forcar=forcar)
    except GanchoAlheio as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 1
    for arquivo, anterior in gravados.items():
        print(f"{'instalado' if anterior is None else 'regravado':13} {arquivo.name}")
    if gravados:
        print(f"Ganchos do git instalados em {pasta.as_posix()}.")
    else:
        print(f"Os {len(GANCHOS)} ganchos já estavam instalados e em dia em {pasta.as_posix()}.")
    return 0


# --------------------------------------------------------------------------
# O gancho pre-commit: ramo, ruff e verificações
# --------------------------------------------------------------------------


def _falhas_do_ruff(raiz: Path) -> list[str]:
    """Roda o ruff, sem consertar nada. Devolve uma falha para cada conferência que reprovou."""
    if importlib.util.find_spec("ruff") is None:
        print(
            "aviso: o ruff não está instalado no Python que roda o gancho, e a conferência "
            f"do código foi pulada. A integração contínua a repete. Como instalar: {CONTORNOS}",
            file=sys.stderr,
        )
        return []
    falhas = []
    for nome, args in RUFF:
        resultado = subprocess.run(
            [sys.executable, "-m", "ruff", *args],
            cwd=raiz,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if resultado.returncode != 0:
            saida = (resultado.stdout + resultado.stderr).strip()
            falhas.append(
                f"`{nome}` reprovou:\n{saida}\n"
                "O gancho não conserta sozinho. Rode `uv run ruff check --fix .` e "
                "`uv run ruff format .` (sem o uv, `python -m ruff ...`), leia o que mudou e "
                "prepare os arquivos de novo com `git add`."
            )
    return falhas


def _falhas_das_verificacoes(raiz: Path) -> list[str]:
    """Roda as verificações. Devolve o relatório, se alguma reprovou ou quebrou."""
    # Importado aqui: a verificação `commits` importa este módulo.
    from tools import verificar

    resultados, puladas = verificar.rodar(raiz=raiz)
    if any(a.nivel == REPROVOU for _, _, achados in resultados for a in achados):
        return [
            "as verificações reprovaram:\n"
            f"{verificar.relatorio(resultados, puladas)}\n"
            "Para rodá-las de novo: `uv run python tools/verificar.py`"
        ]
    return []


def antes_do_commit(raiz: Path, config: Mapping[str, object]) -> list[str]:
    """O que impede o commit: o ramo protegido primeiro; depois, o ruff e as verificações."""
    problema = problema_do_ramo(ramo_atual(raiz), config, _tem_commits(raiz))
    if problema:
        return [problema]
    falhas = [*_falhas_do_ruff(raiz), *_falhas_das_verificacoes(raiz)]
    if falhas:
        falhas.append("o commit foi recusado. Conserte o que está acima e faça o commit de novo.")
    return falhas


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


def _em_merge(raiz: Path) -> bool:
    return bool(git("rev-parse", "--verify", "--quiet", "MERGE_HEAD", raiz=raiz, conferir=False))


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    analisador = argparse.ArgumentParser(
        description="Ganchos do git: ramo protegido, ruff, verificações e mensagem de commit.",
        epilog="Códigos de saída: 0 pode seguir, 1 recusado, 2 erro de uso.",
    )
    ganchos = analisador.add_subparsers(dest="gancho", required=True, metavar="comando")
    instalacao = ganchos.add_parser("instalar", help="grava os ganchos do git neste clone")
    instalacao.add_argument(
        "--forcar", action="store_true", help="sobrescreve gancho que não é desta ferramenta"
    )
    instalacao.add_argument(
        "--conferir",
        action="store_true",
        help="só diz se os ganchos estão instalados e em dia (0) ou não (1); não grava nada",
    )
    antes_do_commit_ = ganchos.add_parser(
        "pre-commit", help="recusa commit em ramo protegido e roda o ruff e as verificações"
    )
    antes_do_commit_.add_argument("sobra", nargs="*", help=argparse.SUPPRESS)
    da_mensagem = ganchos.add_parser("commit-msg", help="confere a mensagem do commit")
    da_mensagem.add_argument("arquivo", help="arquivo com a mensagem (o git o informa)")
    da_mensagem.add_argument("sobra", nargs="*", help=argparse.SUPPRESS)
    antes_do_envio = ganchos.add_parser("pre-push", help="recusa enviar para ramo protegido")
    antes_do_envio.add_argument("sobra", nargs="*", help=argparse.SUPPRESS)
    antes_do_merge = ganchos.add_parser(
        "pre-merge-commit", help="recusa o merge que cria commit em ramo protegido"
    )
    antes_do_merge.add_argument("sobra", nargs="*", help=argparse.SUPPRESS)
    opcoes = analisador.parse_args(argv)

    try:
        if opcoes.gancho == "instalar":
            return _comando_instalar(raiz, opcoes.forcar, opcoes.conferir)
        config = configuracao(raiz)
        if opcoes.gancho == "pre-commit":
            problemas = antes_do_commit(raiz, config)
            for problema in problemas:
                print(problema, file=sys.stderr)
            if problemas:
                return 1
        elif opcoes.gancho == "commit-msg":
            problemas = problemas_da_mensagem(
                _ler_mensagem(opcoes.arquivo, raiz),
                config,
                # Sem editor, o git põe `GIT_EDITOR=:` no ambiente do gancho e grava
                # a mensagem como veio: a linha com `#` não é comentário.
                com_comentarios=os.environ.get("GIT_EDITOR") != ":",
                em_merge=_em_merge(raiz),
            )
            if problemas:
                print("a mensagem do commit foi recusada:", file=sys.stderr)
                for problema in problemas:
                    print(f"  - {problema}", file=sys.stderr)
                print("\nMensagem válida, para comparar:\n", file=sys.stderr)
                for linha in EXEMPLO.split("\n"):
                    print(f"    {linha}".rstrip(), file=sys.stderr)
                print("\nO git guarda a mensagem recusada em .git/COMMIT_EDITMSG.", file=sys.stderr)
                return 1
        elif opcoes.gancho == "pre-merge-commit":
            problema = problema_do_merge(ramo_atual(raiz), config)
            if problema:
                print(problema, file=sys.stderr)
                return 1
        else:
            problemas = problemas_do_push(refs_do_envio(sys.stdin), config)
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
