"""Verificação `sessoes`: o formato dos logs de sessão e do painel de estado.

O que confere, em cada arquivo `.md` de docs/sessoes/ (fora o README, o modelo e o
painel):

- o nome `AAAA-MM-DD-NN-tema.md`, com data válida e sem ID repetido;
- a primeira linha `# Sessão ID: Título`, com o ID do nome;
- os campos do cabeçalho, com a `Situação` igual a `aberta` ou `encerrada`;
- as seções obrigatórias;
- no log encerrado: nenhum campo por preencher e "Em andamento" igual a "Nada.".

E, no painel (docs/sessoes/ESTADO.md): a linha `**Última atualização:**` e o
tamanho dentro do teto de `estado_max_linhas`.

As regras estão na ADR 0002
(docs/adr/0002-trabalhar-em-sessoes-com-log-e-painel-de-estado.md).
"""

from __future__ import annotations

import datetime
from pathlib import Path

from tools.comum import (
    ARQUIVO_ESTADO,
    PASTA_SESSOES,
    RE_ARQUIVO_LOG,
    RE_TITULO_LOG,
    REPROVOU,
    SECOES_DO_LOG,
    SITUACOES_DO_LOG,
    Achado,
    Contexto,
    campos,
    secoes,
)
from tools.sessao import (
    LINHA_DO_ESTADO,
    NADA_EM_ANDAMENTO,
    SECAO_EM_ANDAMENTO,
    em_andamento,
    linha_do_estado,
    linhas_com_marcador,
)

NOME = "sessoes"
DESCRICAO = "nome, cabeçalho e seções dos logs de sessão, e o painel de estado"

FORA = {"README.md", "template.md", Path(ARQUIVO_ESTADO).name}
CAMPOS_DO_LOG = ("Data", "Situação", "Ramo", "Commit base", "Log anterior", "Participantes")
ABRIR = "`uv run python tools/sessao.py abrir <tema>`"


def _achado(arquivo: str, mensagem: str, conserto: str, linha: int | None = None) -> Achado:
    return Achado(
        nivel=REPROVOU,
        verificacao=NOME,
        arquivo=arquivo,
        mensagem=mensagem,
        linha=linha,
        conserto=conserto,
    )


def _do_log(relativo: str, identificador: str, texto: str) -> list[Achado]:
    achados = []
    primeira = texto.split("\n", 1)[0].rstrip()
    titulo = RE_TITULO_LOG.match(primeira)
    if not titulo:
        achados.append(
            _achado(
                relativo,
                "a primeira linha não segue o formato `# Sessão AAAA-MM-DD-NN: Título`",
                f"escreva `# Sessão {identificador}: <título>` na primeira linha",
                1,
            )
        )
    elif titulo.group(1) != identificador:
        achados.append(
            _achado(
                relativo,
                f"a primeira linha diz sessão {titulo.group(1)}, e o nome do arquivo diz "
                f"{identificador}",
                f"use o ID do nome do arquivo: `# Sessão {identificador}: ...`",
                1,
            )
        )

    cabecalho = campos(texto)
    faltam = [nome for nome in CAMPOS_DO_LOG if not cabecalho.get(nome)]
    if faltam:
        achados.append(
            _achado(
                relativo,
                "faltam ou estão vazios os campos do cabeçalho: "
                + ", ".join(f"`{nome}`" for nome in faltam),
                "preencha-os como no modelo (docs/sessoes/template.md): `- **Nome:** valor`",
            )
        )
    situacao = cabecalho.get("Situação", "")
    if situacao and situacao not in SITUACOES_DO_LOG:
        achados.append(
            _achado(
                relativo,
                f"a situação `{situacao}` não é "
                + " nem ".join(f"`{s}`" for s in SITUACOES_DO_LOG),
                "use `aberta` durante a sessão. Quem escreve `encerrada` é "
                "`uv run python tools/sessao.py encerrar`",
            )
        )

    existentes = secoes(texto)
    sem_secao = [nome for nome in SECOES_DO_LOG if nome not in existentes]
    if sem_secao:
        achados.append(
            _achado(
                relativo,
                "faltam as seções: " + ", ".join(f"`## {nome}`" for nome in sem_secao),
                "acrescente-as na ordem do modelo (docs/sessoes/template.md)",
            )
        )

    if situacao == "encerrada":
        pendentes = linhas_com_marcador(texto)
        if pendentes:
            numeros = ", ".join(str(numero) for numero, _ in pendentes)
            achados.append(
                _achado(
                    relativo,
                    f"o log está encerrado e ainda tem campo por preencher (linhas {numeros})",
                    'preencha cada campo, ou escreva "Nenhum." onde não houver o que dizer, e '
                    "apague o comentário",
                    pendentes[0][0],
                )
            )
        andamento = em_andamento(texto)
        if andamento is not None and andamento != NADA_EM_ANDAMENTO:
            achados.append(
                _achado(
                    relativo,
                    f'o log está encerrado e a seção "{SECAO_EM_ANDAMENTO}" não é '
                    f'"{NADA_EM_ANDAMENTO}"',
                    f'passe o que sobrou para "Pendências" e deixe só "{NADA_EM_ANDAMENTO}"',
                )
            )
    return achados


def _do_painel(ctx: Contexto) -> list[Achado]:
    texto = ctx.texto(ARQUIVO_ESTADO)
    if texto is None:
        return [
            _achado(
                ARQUIVO_ESTADO,
                "o painel de estado não existe ou não é texto",
                f"recrie o arquivo com o título, a linha `{LINHA_DO_ESTADO}` e o estado de agora",
            )
        ]
    achados = []
    if linha_do_estado(texto) is None:
        achados.append(
            _achado(
                ARQUIVO_ESTADO,
                f"o painel não tem a linha `{LINHA_DO_ESTADO}`",
                f"acrescente, logo abaixo do título, `{LINHA_DO_ESTADO}` com a data e a sessão "
                "que o reescreveu por último",
            )
        )
    teto = int(str(ctx.config["estado_max_linhas"]))
    linhas = len(texto.splitlines())
    if linhas > teto:
        achados.append(
            _achado(
                ARQUIVO_ESTADO,
                f"o painel tem {linhas} linhas, e o teto de `estado_max_linhas` é {teto}",
                "o painel é o retrato de agora: tire dele o que virou histórico, que já está "
                "nos logs",
            )
        )
    return achados


def verificar(ctx: Contexto) -> list[Achado]:
    achados: list[Achado] = []
    por_id: dict[str, list[str]] = {}
    for caminho in ctx.arquivos():
        if caminho.parent != Path(PASTA_SESSOES) or caminho.suffix != ".md":
            continue
        if caminho.name in FORA:
            continue
        relativo = caminho.as_posix()
        nome = RE_ARQUIVO_LOG.match(caminho.name)
        if not nome:
            achados.append(
                _achado(
                    relativo,
                    "o nome do arquivo não segue o formato `AAAA-MM-DD-NN-tema.md` (tema em "
                    "minúsculas sem acento, números e hífens)",
                    f"renomeie o arquivo. Para criar um log já com o nome certo: {ABRIR}",
                )
            )
            continue
        identificador = nome.group(1)
        try:
            datetime.date.fromisoformat(identificador[:10])
        except ValueError:
            achados.append(
                _achado(
                    relativo,
                    f"a data `{identificador[:10]}` do nome do arquivo não existe",
                    "corrija a data no nome do arquivo e na primeira linha",
                )
            )
        por_id.setdefault(identificador, []).append(relativo)
        texto = ctx.texto(caminho)
        if texto is None:
            achados.append(
                _achado(relativo, "o arquivo não é texto em UTF-8", "grave-o de novo em UTF-8")
            )
            continue
        achados.extend(_do_log(relativo, identificador, texto.replace("\r\n", "\n")))

    for identificador, arquivos in sorted(por_id.items()):
        for relativo in arquivos[1:]:
            achados.append(
                _achado(
                    relativo,
                    f"o ID {identificador} está em mais de um log: "
                    + ", ".join(Path(a).name for a in arquivos),
                    "dê ao log mais novo o próximo número livre do dia, no nome, na primeira "
                    "linha e na linha do rodapé, e registre a troca no próprio log",
                )
            )
    achados.extend(_do_painel(ctx))
    return achados
