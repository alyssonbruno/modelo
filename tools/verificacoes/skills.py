"""Cada skill de .agents/skills/ segue a especificação aberta de skills.

Uso:
    uv run python tools/verificar.py --so skills

O que confere em cada pasta de `.agents/skills/`:

- existe o `SKILL.md`, com este nome exato;
- ele abre com um cabeçalho YAML válido, entre duas linhas `---`;
- `name` é igual ao nome da pasta, e o nome tem até `NOME_MAX` caracteres, só
  minúsculas, números e hífens, sem hífen no começo, no fim ou dobrado;
- `description` tem até `DESCRICAO_MAX` caracteres e diz quando usar a skill
  (a frase "Use quando"): é por ela que o agente decide carregar a skill;
- só aparecem os campos de `CAMPOS`, e os opcionais têm a forma que a
  especificação pede;
- o corpo fica dentro de `skill_max_linhas` (campo de `[tool.modelo]` do
  pyproject.toml): o agente carrega o corpo inteiro ao ativar a skill;
- todo link do `SKILL.md` aponta para o que existe no repositório. A regra e as
  exceções são as da verificação `links` (tools/excecoes/links.txt).

`NOME_MAX`, `DESCRICAO_MAX` e `COMPATIBILIDADE_MAX` são limites da especificação
aberta. Este repositório não os escolhe: por isso ficam aqui, fora do
pyproject.toml. Os autores da especificação estão no CREDITOS.md.

O cabeçalho é lido por `tools.comum.frontmatter`, que usa o PyYAML se ele
estiver instalado e um leitor de reserva se não estiver. Para a skill passar
nos dois, escreva um campo por linha, na forma `chave: valor`, e o texto longo
em bloco (`>-`).
"""

from __future__ import annotations

from tools.comum import (
    PASTA_SKILLS,
    RE_NOME_SKILL,
    REPROVOU,
    Achado,
    Contexto,
    ErroDeUso,
    frontmatter,
    slug,
)
from tools.verificacoes.links import NOME as NOME_DOS_LINKS
from tools.verificacoes.links import (
    Mapa,
    chave_da_excecao,
    mapa_do_repositorio,
    problemas_dos_links,
)

NOME = "skills"
DESCRICAO = "cada skill tem SKILL.md com cabeçalho válido, nome igual ao da pasta e links certos"

ARQUIVO_DA_SKILL = "SKILL.md"
CAMPOS = ("name", "description", "license", "compatibility", "metadata", "allowed-tools")
NOME_MAX = 64
DESCRICAO_MAX = 1024
COMPATIBILIDADE_MAX = 500
# A frase que diz ao agente quando carregar a skill (sem diferenciar maiúsculas).
GATILHO = "use quando"

REGRA_DO_NOME = (
    f"de 1 a {NOME_MAX} caracteres, só minúsculas sem acento, números e hífens, "
    "sem hífen no começo, no fim ou dobrado"
)
FORMA_DO_CABECALHO = (
    "comece o arquivo com uma linha `---`, os campos `name` e `description` (um por linha, "
    "na forma `chave: valor`) e outra linha `---`"
)
QUANDO_USAR = (
    'uma frase que comece por "Use quando", com as situações em que o agente deve carregar a skill'
)

# Problema de um campo do cabeçalho: (campo, mensagem, conserto).
DoCampo = tuple[str, str, str]
# Problema do arquivo: (linha, mensagem, conserto).
DoArquivo = tuple[int | None, str, str]


def pastas_de_skill(ctx: Contexto) -> dict[str, set[str]]:
    """Mapa de cada pasta de skill para os arquivos dela (relativos à pasta, com "/")."""
    prefixo = tuple(PASTA_SKILLS.split("/"))
    pastas: dict[str, set[str]] = {}
    for caminho in ctx.arquivos():
        partes = caminho.parts
        if partes[: len(prefixo)] == prefixo and len(partes) > len(prefixo) + 1:
            dentro = "/".join(partes[len(prefixo) + 1 :])
            pastas.setdefault(partes[len(prefixo)], set()).add(dentro)
    return pastas


def _escalar(valor: object) -> str | None:
    """Texto de um valor simples do cabeçalho. None se for vazio, lista ou mapa.

    Número, data e booleano contam como texto: o PyYAML os converte e o leitor
    de reserva não, e a verificação tem de dar o mesmo resultado com os dois.
    """
    if valor is None or isinstance(valor, list | dict):
        return None
    return str(valor).strip() or None


def _linha_do_campo(texto: str, campo: str) -> int:
    """Linha do cabeçalho em que o campo aparece, ou 1 se ele não está lá."""
    for numero, linha in enumerate(texto.split("\n")[1:], start=2):
        if linha.strip() == "---":
            break
        if linha.startswith(f"{campo}:"):
            return numero
    return 1


def _do_nome(pasta: str, dados: dict[str, object]) -> list[DoCampo]:
    problemas: list[DoCampo] = []
    nome = _escalar(dados.get("name"))
    if nome is None:
        problemas.append(
            (
                "name",
                "falta o campo `name`, ou ele está vazio",
                f"escreva `name: {pasta}` no cabeçalho",
            )
        )
    elif nome != pasta:
        problemas.append(
            (
                "name",
                f"`name` é `{nome}` e a pasta se chama `{pasta}`: os dois têm de ser iguais",
                f"troque para `name: {pasta}` ou renomeie a pasta com `git mv`",
            )
        )
    if len(pasta) > NOME_MAX or not RE_NOME_SKILL.match(pasta):
        try:
            sugestao = slug(pasta, NOME_MAX)
        except ErroDeUso:
            sugestao = "<nome>"
        problemas.append(
            (
                "name",
                f"o nome `{pasta}` está fora da regra: {REGRA_DO_NOME}",
                f"git mv {PASTA_SKILLS}/{pasta} {PASTA_SKILLS}/{sugestao} e, no cabeçalho, "
                f"`name: {sugestao}`",
            )
        )
    return problemas


def _da_descricao(dados: dict[str, object]) -> list[DoCampo]:
    descricao = _escalar(dados.get("description"))
    if descricao is None:
        return [
            (
                "description",
                "falta o campo `description`, ou ele está vazio",
                f"escreva uma frase que diga o que a skill faz e {QUANDO_USAR}",
            )
        ]
    problemas: list[DoCampo] = []
    if len(descricao) > DESCRICAO_MAX:
        problemas.append(
            (
                "description",
                f"`description` tem {len(descricao)} caracteres e o teto da especificação é "
                f"{DESCRICAO_MAX}",
                "deixe uma frase do que a skill faz e uma de quando usar; o resto vai para o corpo",
            )
        )
    if GATILHO not in descricao.lower():
        problemas.append(
            (
                "description",
                "`description` não diz quando usar a skill",
                f"acrescente {QUANDO_USAR}",
            )
        )
    return problemas


def _dos_opcionais(dados: dict[str, object]) -> list[DoCampo]:
    problemas: list[DoCampo] = []
    for campo in sorted(str(chave) for chave in dados if chave not in CAMPOS):
        problemas.append(
            (
                campo,
                f"o campo `{campo}` não é da especificação de skills",
                f"tire o campo ou ponha-o em `metadata`; os aceitos são: {', '.join(CAMPOS)}",
            )
        )
    for campo in ("license", "compatibility", "allowed-tools"):
        if campo in dados and _escalar(dados[campo]) is None:
            problemas.append(
                (
                    campo,
                    f"`{campo}` precisa ser um texto, e está vazio ou é lista ou mapa",
                    f"escreva `{campo}: <texto>` numa linha, ou tire o campo",
                )
            )
    compatibilidade = _escalar(dados.get("compatibility"))
    if compatibilidade and len(compatibilidade) > COMPATIBILIDADE_MAX:
        problemas.append(
            (
                "compatibility",
                f"`compatibility` tem {len(compatibilidade)} caracteres e o teto da "
                f"especificação é {COMPATIBILIDADE_MAX}",
                "diga só o que o ambiente precisa ter; o resto vai para o corpo",
            )
        )
    if "metadata" in dados:
        extras = dados["metadata"]
        de_um_nivel = isinstance(extras, dict) and not any(
            isinstance(valor, list | dict) for valor in extras.values()
        )
        if not de_um_nivel:
            problemas.append(
                (
                    "metadata",
                    "`metadata` precisa ser um mapa de um nível, de chave para texto",
                    "escreva cada item numa linha recuada, na forma `chave: valor`",
                )
            )
    return problemas


def _do_cabecalho(texto: str, linha_do_corpo: int) -> DoArquivo:
    """O que há de errado num cabeçalho que `frontmatter` não conseguiu ler."""
    if texto.split("\n", 1)[0].strip() != "---":
        return (1, "o arquivo não abre com o cabeçalho YAML", FORMA_DO_CABECALHO)
    if linha_do_corpo == 1:
        return (
            1,
            "o cabeçalho não fecha: falta a segunda linha `---`",
            "ponha uma linha só com `---` depois do último campo",
        )
    return (
        1,
        "o cabeçalho não é um mapa YAML válido",
        "escreva um campo por linha, na forma `chave: valor`; o valor que tem `: ` ou ` #` "
        "vai entre aspas, e o texto longo vai em bloco, com `>-`",
    )


def problemas_da_skill(
    ctx: Contexto, pasta: str, arquivos: set[str], mapa: Mapa, excecoes_de_links: dict[str, str]
) -> list[DoArquivo]:
    """Os problemas de uma skill, cada um com a linha do SKILL.md quando houver."""
    caminho = f"{PASTA_SKILLS}/{pasta}/{ARQUIVO_DA_SKILL}"
    if ARQUIVO_DA_SKILL not in arquivos:
        parecido = next((a for a in sorted(arquivos) if a.lower() == "skill.md"), None)
        if parecido:
            return [
                (
                    None,
                    f"a pasta tem `{parecido}`, e o nome precisa ser `{ARQUIVO_DA_SKILL}`",
                    f"git mv {PASTA_SKILLS}/{pasta}/{parecido} {caminho}",
                )
            ]
        return [
            (
                None,
                f"a pasta `{PASTA_SKILLS}/{pasta}/` não tem `{ARQUIVO_DA_SKILL}`",
                f"crie o arquivo ou apague a pasta; para criar, {FORMA_DO_CABECALHO}",
            )
        ]
    texto = ctx.texto(caminho)
    if texto is None:
        return [(None, "o arquivo não é texto em UTF-8", "grave o arquivo de novo em UTF-8")]

    problemas: list[DoArquivo] = []
    dados, corpo, linha_do_corpo = frontmatter(texto)
    if dados is None:
        problemas.append(_do_cabecalho(texto, linha_do_corpo))
    else:
        for campo, mensagem, conserto in [
            *_do_nome(pasta, dados),
            *_da_descricao(dados),
            *_dos_opcionais(dados),
        ]:
            problemas.append((_linha_do_campo(texto, campo), mensagem, conserto))

    tamanho = len(corpo.strip("\n").split("\n")) if corpo.strip() else 0
    teto = int(str(ctx.config["skill_max_linhas"]))
    if tamanho > teto:
        problemas.append(
            (
                linha_do_corpo,
                f"o corpo tem {tamanho} linhas e o teto é {teto} "
                "(`skill_max_linhas` do pyproject.toml)",
                "mova o material de consulta para `references/<assunto>.md` e diga no SKILL.md "
                "quando ler cada arquivo",
            )
        )
    for linha, alvo, mensagem, conserto in problemas_dos_links(
        caminho, corpo, mapa, primeira_linha=linha_do_corpo
    ):
        if chave_da_excecao(caminho, alvo) not in excecoes_de_links:
            problemas.append((linha, mensagem, conserto))
    return problemas


def verificar(ctx: Contexto) -> list[Achado]:
    mapa = mapa_do_repositorio(ctx)
    excecoes_de_links = ctx.excecoes(NOME_DOS_LINKS)
    achados = []
    for pasta, arquivos in sorted(pastas_de_skill(ctx).items()):
        for linha, mensagem, conserto in problemas_da_skill(
            ctx, pasta, arquivos, mapa, excecoes_de_links
        ):
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=f"{PASTA_SKILLS}/{pasta}/{ARQUIVO_DA_SKILL}",
                    linha=linha,
                    mensagem=mensagem,
                    conserto=conserto,
                )
            )
    return achados
