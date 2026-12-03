"""Existem os arquivos e as pastas que o modelo promete, e a configuração tem os tipos certos.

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

Confere também o tipo de cada chave de `[tool.modelo]` que tem valor de fábrica
em `PADROES` (tools/comum.py), no pyproject.toml: lista de textos, número inteiro
maior que zero ou texto, como o valor de fábrica. As ferramentas leem esses
valores para proteger o ramo principal e para medir os tetos. O valor no tipo
errado (`ramos_protegidos = 7`) é erro fácil de quem edita o arquivo, e não pode
passar calado. Nas chaves de `LISTAS_QUE_ACEITAM_TEXTO`, que as ferramentas leem
por `lista_de_textos`, um texto sozinho vale como lista de um item. Nas outras
listas, o texto é recusado: quem as lê espera a lista, e o texto viraria uma
letra por item. Chave que as ferramentas não conhecem não é conferida.

Confere ainda o nome de cada arquivo: nome que não é UTF-8 válido (vindo de um
pacote compactado em outro sistema, por exemplo) muda ou some em quem clona.

Exceções em tools/excecoes/estrutura.txt (chave: o caminho, como está aqui),
para o repositório que dispensou um desses arquivos de propósito. O tipo de uma
chave e o nome de um arquivo não têm exceção: o conserto é no arquivo.
"""

from __future__ import annotations

import json

from tools.comum import (
    ARQUIVO_ESTADO,
    ARQUIVO_INSTRUCOES,
    INDICE_ADR,
    INDICE_SESSOES,
    MODELO_ADR,
    MODELO_LOG,
    PADROES,
    PASTA_EXCECOES,
    PASTA_SKILLS,
    REPROVOU,
    Achado,
    Contexto,
    ErroDeUso,
    lista_de_textos,
)

NOME = "estrutura"
DESCRICAO = (
    "existem os arquivos e as pastas que o modelo promete, e a configuração tem os tipos certos"
)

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

ARQUIVO_DA_CONFIGURACAO = "pyproject.toml"

DISPENSA = (
    f"se o repositório dispensou este caminho de propósito, a pessoa responsável registra a "
    f"exceção em {PASTA_EXCECOES}/{NOME}.txt, com o motivo"
)


# As chaves de lista que as ferramentas leem por `lista_de_textos`, em que um texto sozinho vale
# como lista de um item. `dominios_de_exemplo` fica de fora: tools/dados_sensiveis.py a lê como
# lista. tests/test_verificacoes_formato.py confere este conjunto com o código das ferramentas.
LISTAS_QUE_ACEITAM_TEXTO = frozenset(
    {
        "ramos_protegidos",
        "tipos_de_commit",
        "marcas_que_desligam_a_ci",
        "pastas_descartaveis",
        "pastas_de_trabalho",
        "comandos_de_mesclar",
        "dominios_de_exemplo",
    }
)


def _tipo_esperado(padrao: object) -> tuple[str, str]:
    """O nome do tipo de uma chave e o valor de fábrica escrito em TOML, pelo valor de fábrica."""
    if isinstance(padrao, list | tuple):
        return "uma lista de textos", json.dumps(list(padrao), ensure_ascii=False)
    if isinstance(padrao, int) and not isinstance(padrao, bool):
        return "um número inteiro maior que zero", str(padrao)
    return "um texto", json.dumps(padrao, ensure_ascii=False)


def _tipo_certo(chave: str, valor: object, padrao: object) -> bool:
    if isinstance(padrao, list | tuple):
        if isinstance(valor, str):
            return chave in LISTAS_QUE_ACEITAM_TEXTO
        try:
            lista_de_textos({chave: valor}, chave)
        except ErroDeUso:
            return False
        return True
    if isinstance(padrao, int) and not isinstance(padrao, bool):
        return isinstance(valor, int) and not isinstance(valor, bool) and valor > 0
    return isinstance(valor, str)


def tipos_da_configuracao(ctx: Contexto) -> list[Achado]:
    """Um achado para cada chave conhecida de [tool.modelo] com o valor no tipo errado."""
    linhas = (ctx.texto(ARQUIVO_DA_CONFIGURACAO) or "").split("\n")
    achados = []
    for chave, padrao in PADROES.items():
        if chave not in ctx.config or _tipo_certo(chave, ctx.config[chave], padrao):
            continue
        esperado, exemplo = _tipo_esperado(padrao)
        linha = next(
            (
                numero
                for numero, texto in enumerate(linhas, start=1)
                if texto.split("=")[0].strip() == chave
            ),
            None,
        )
        achados.append(
            Achado(
                nivel=REPROVOU,
                verificacao=NOME,
                arquivo=ARQUIVO_DA_CONFIGURACAO,
                linha=linha,
                mensagem=(
                    f"`{chave}`, em [tool.modelo], precisa ser {esperado}, e está como "
                    f"`{ctx.config[chave]!r}`: as ferramentas não leem o valor como quem o "
                    "escreveu esperava"
                ),
                conserto=f"corrija o valor. O de fábrica é `{chave} = {exemplo}`",
            )
        )
    return achados


def nomes_fora_do_utf8(ctx: Contexto) -> list[Achado]:
    """Um achado para cada arquivo cujo nome não se escreve em UTF-8."""
    achados = []
    for caminho in ctx.arquivos():
        nome = caminho.as_posix()
        try:
            nome.encode("utf-8")
        except UnicodeEncodeError:
            visivel = nome.encode("utf-8", errors="replace").decode("utf-8")
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=visivel,
                    mensagem=(
                        "o nome do arquivo não é UTF-8 válido (os `?` estão no lugar do que não "
                        "se lê): em outro sistema ele muda ou some, e as verificações não o leem"
                    ),
                    conserto="renomeie o arquivo com `git mv`, escrevendo o nome de novo",
                )
            )
    return achados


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
    achados.extend(tipos_da_configuracao(ctx))
    achados.extend(nomes_fora_do_utf8(ctx))
    return achados
