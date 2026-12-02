"""Existem os arquivos e as pastas que o modelo promete.

Uso:
    uv run python tools/verificar.py --so estrutura

O que confere: cada arquivo de `ARQUIVOS` e cada pasta de `PASTAS` faz parte do
repositório, com o nome escrito do mesmo jeito (maiúsculas e minúsculas contam:
`Readme.md` funciona num sistema e some em outro). As outras ferramentas, as
skills e o `AGENTS.md` apontam para esses caminhos. Se um deles some, o agente
segue um ponteiro quebrado.

"Faz parte do repositório" quer dizer: está na lista de `Contexto.arquivos()`.
Um arquivo que só existe no disco de uma pessoa (ignorado pelo git) ou que é
link simbólico não chega a quem clona, e por isso conta como ausente.

Exceções em tools/excecoes/estrutura.txt (chave: o caminho, como está aqui),
para o repositório que dispensou um desses arquivos de propósito.
"""

from __future__ import annotations

from tools.comum import (
    ARQUIVO_ESTADO,
    ARQUIVO_INSTRUCOES,
    INDICE_ADR,
    INDICE_SESSOES,
    MODELO_ADR,
    MODELO_LOG,
    PASTA_EXCECOES,
    PASTA_SKILLS,
    REPROVOU,
    Achado,
    Contexto,
)

NOME = "estrutura"
DESCRICAO = "existem os arquivos e as pastas que o modelo promete"

RECUPERAR = "recupere o arquivo do histórico do git ou do modelo de origem"

# (caminho, papel, conserto). O papel entra na mensagem: quem lê o achado fica
# sabendo o que o repositório perdeu.
ARQUIVOS: list[tuple[str, str, str]] = [
    (ARQUIVO_INSTRUCOES, "as instruções que o agente lê ao começar", RECUPERAR),
    ("README.md", "a apresentação do repositório para pessoas", RECUPERAR),
    ("LICENSE", "a licença do código", RECUPERAR),
    ("CREDITOS.md", "os autores das ideias e dos programas usados", RECUPERAR),
    ("pyproject.toml", "as dependências e a configuração das ferramentas", RECUPERAR),
    ("uv.lock", "as versões exatas das dependências", "uv lock"),
    (
        "requirements.txt",
        "as dependências de uso, para quem não tem o uv",
        "uv run python tools/requisitos.py",
    ),
    (
        "requirements-dev.txt",
        "as dependências de desenvolvimento, para quem não tem o uv",
        "uv run python tools/requisitos.py",
    ),
    (MODELO_ADR, "o modelo de uma ADR nova", RECUPERAR),
    (INDICE_ADR, "o índice das ADRs", RECUPERAR),
    (MODELO_LOG, "o modelo de um log de sessão", RECUPERAR),
    (INDICE_SESSOES, "o índice das sessões", RECUPERAR),
    (ARQUIVO_ESTADO, "o painel de estado", RECUPERAR),
    ("docs/processo/guard-rails.md", "as regras de proteção", RECUPERAR),
    ("docs/processo/contornos.md", "o caminho de quem não tem o uv ou o terminal", RECUPERAR),
]

# (caminho, papel, conserto). O git não guarda pasta vazia: a pasta existe para
# quem clona quando tem ao menos um arquivo.
PASTAS: list[tuple[str, str, str]] = [
    (
        PASTA_SKILLS,
        "as skills, uma por pasta",
        "recupere as skills do modelo de origem ou crie a primeira em "
        f"{PASTA_SKILLS}/<nome>/SKILL.md",
    ),
]

DISPENSA = (
    f"se o repositório dispensou este caminho de propósito, a pessoa responsável registra a "
    f"exceção em {PASTA_EXCECOES}/{NOME}.txt, com o motivo"
)


def verificar(ctx: Contexto) -> list[Achado]:
    existentes = {caminho.as_posix() for caminho in ctx.arquivos()}
    por_nome_minusculo = {nome.lower(): nome for nome in existentes}
    pastas = {pai.as_posix() for caminho in ctx.arquivos() for pai in caminho.parents}
    dispensados = {chave.rstrip("/") for chave in ctx.excecoes(NOME)}

    achados = []
    for caminho, papel, conserto in ARQUIVOS:
        if caminho in existentes or caminho in dispensados:
            continue
        parecido = por_nome_minusculo.get(caminho.lower())
        if parecido:
            mensagem = (
                f"falta `{caminho}` ({papel}): o repositório tem `{parecido}`, "
                "com outras maiúsculas e minúsculas"
            )
            conserto = f"git mv {parecido} {caminho}"
        elif (ctx.raiz / caminho).exists():
            mensagem = (
                f"`{caminho}` ({papel}) existe no disco, mas fica fora do repositório: "
                "o git o ignora ou ele é um link simbólico"
            )
            conserto = (
                f"`git check-ignore -v {caminho}` mostra a regra que o ignora; "
                "tire a regra, ou troque o link pelo arquivo"
            )
        else:
            mensagem = f"falta `{caminho}` ({papel})"
            conserto = f"{conserto}; {DISPENSA}"
        achados.append(
            Achado(
                nivel=REPROVOU,
                verificacao=NOME,
                arquivo=caminho,
                mensagem=mensagem,
                conserto=conserto,
            )
        )
    for caminho, papel, conserto in PASTAS:
        if caminho in pastas or caminho in dispensados:
            continue
        achados.append(
            Achado(
                nivel=REPROVOU,
                verificacao=NOME,
                arquivo=caminho,
                mensagem=f"a pasta `{caminho}/` ({papel}) não tem nenhum arquivo no repositório",
                conserto=f"{conserto}; {DISPENSA}",
            )
        )
    return achados
