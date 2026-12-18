"""Funções comuns das ferramentas de tools/.

O que mora aqui: a configuração lida do pyproject.toml, os auxiliares de git,
a leitura dos logs de sessão e das ADRs, e o contrato das verificações
(`Achado` e `Contexto`). As ferramentas e as verificações importam daqui para
que cada regra de formato exista num lugar só.

Roda só com a biblioteca padrão do Python, para as ferramentas de processo
funcionarem onde o uv não está disponível (docs/processo/contornos.md). Num
Python mais velho que o `requires-python` do pyproject.toml (sem o `tomllib`),
sai com uma linha que diz a versão exigida, e não com um rastro. Se o
PyYAML estiver instalado, é ele que lê os cabeçalhos YAML; senão, um leitor
simples cobre o que os cabeçalhos das skills usam.
"""

from __future__ import annotations

import contextlib
import datetime
import os
import re
import subprocess
import sys
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

try:
    import tomllib
except ModuleNotFoundError:  # o `tomllib` só existe a partir do Python 3.11
    _PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"
    _EXIGIDA = re.search(
        r'^requires-python\s*=\s*"([^"]+)"',
        _PYPROJECT.read_text(encoding="utf-8") if _PYPROJECT.is_file() else "",
        re.M,
    )
    _MENSAGEM = (
        f"erro: as ferramentas de tools/ pedem o Python "
        f"{_EXIGIDA[1] if _EXIGIDA else '>=3.11'} (`requires-python`, no pyproject.toml), e "
        f"este é o {sys.version.split()[0]}. Rode com um Python dessa versão (o uv instala um: "
        "`uv run python ...`) ou siga docs/processo/contornos.md\n"
    )
    # Em UTF-8, como o resto das ferramentas: a saída padrão do Windows usa outra codificação.
    sys.stderr.flush()
    sys.stderr.buffer.write(_MENSAGEM.encode("utf-8", "replace"))
    sys.stderr.buffer.flush()
    sys.exit(2)

RAIZ = Path(__file__).resolve().parent.parent

# Os valores de fábrica de [tool.modelo], num lugar só: usados quando o pyproject.toml não
# traz a chave. Os ganchos, as verificações e os testes leem daqui.
PADROES: dict[str, object] = {
    "ramos_protegidos": ["main"],
    "prefixo_do_ramo_de_sessao": "sessao/",
    "instrucoes_max_bytes": 8000,
    "instrucoes_max_colunas": 160,
    "estado_max_linhas": 150,
    "skill_max_linhas": 500,
    "adr_slug_max": 60,
    "commit_primeira_linha_max": 100,
    "marcas_que_desligam_a_ci": [
        "[skip ci]",
        "[ci skip]",
        "[no ci]",
        "[skip actions]",
        "[actions skip]",
        "skip-checks:",
    ],
    "arquivo_grande_max_kb": 500,
    "tipos_de_commit": [
        "feat",
        "fix",
        "docs",
        "chore",
        "refactor",
        "test",
        "ci",
        "build",
        "perf",
        "style",
        "revert",
    ],
    "dominios_de_exemplo": [
        "example.com",
        "example.org",
        "example.net",
        ".example",
        ".test",
        ".invalid",
    ],
    "pastas_descartaveis": [
        ".venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        ".tox",
        "htmlcov",
        "node_modules",
        "*.egg-info",
        "build",
        "dist",
        "saida",
    ],
    "pastas_de_trabalho": ["tmp"],
    "comandos_de_mesclar": ["gh pr merge", "glab mr merge", "glab mr accept"],
}

# Onde cada coisa mora (caminhos relativos à raiz, sempre com "/").
PASTA_ADR = "docs/adr"
PASTA_SESSOES = "docs/sessoes"
PASTA_SKILLS = ".agents/skills"
PASTA_EXCECOES = "tools/excecoes"
ARQUIVO_INSTRUCOES = "AGENTS.md"
ARQUIVO_ESTADO = "docs/sessoes/ESTADO.md"
MODELO_ADR = "docs/adr/template.md"
MODELO_LOG = "docs/sessoes/template.md"
INDICE_ADR = "docs/adr/README.md"
INDICE_SESSOES = "docs/sessoes/README.md"
# Arquivo que marca uma cópia das skills feita por `tools/pontes.py --copiar`.
ARQUIVO_PONTE = ".ponte"

# Marcador que os modelos deixam em cada campo por preencher.
MARCADOR = "<!-- preencher"
# Entre estas duas linhas fica a tabela que `tools/indices.py` gera.
INDICE_INICIO = "<!-- indice:inicio -->"
INDICE_FIM = "<!-- indice:fim -->"

# Seções obrigatórias, na ordem dos modelos.
SECOES_DO_LOG = [
    "Pedidos",
    "Objetivo",
    "Contexto herdado",
    "O que foi feito",
    "Em andamento",
    "Decisões e porquês",
    "Verificação",
    "Problemas e lições",
    "Pendências",
    "Como desfazer",
]
SECOES_DA_ADR = ["Contexto", "Opções consideradas", "Decisão", "Consequências", "Referências"]

SITUACOES_DO_LOG = ("aberta", "encerrada")
STATUS_PROPOSTA = "Proposta"
STATUS_ACEITA = "Aceita"

RE_ID_SESSAO = re.compile(r"\d{4}-\d{2}-\d{2}-\d{2}")
RE_ARQUIVO_LOG = re.compile(r"^(\d{4}-\d{2}-\d{2}-\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$")
RE_TITULO_LOG = re.compile(r"^# Sessão (\d{4}-\d{2}-\d{2}-\d{2}): (.+)$")
RE_ARQUIVO_ADR = re.compile(r"^(\d{4})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$")
RE_TITULO_ADR = re.compile(r"^# ADR (\d{4}): (.+)$")
RE_STATUS_REVOGADA = re.compile(r"^Revogada pela \[ADR (\d{4})\]\(([^)\s]+)\)$")
RE_CAMPO = re.compile(r"^- \*\*([^:*]+):\*\*\s*(.*)$")
RE_SECAO = re.compile(r"^## (.+?)\s*$")
RE_TEMA = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RE_NOME_SKILL = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# Palavras que não ficam no fim de um nome de arquivo cortado.
_LIGACOES = {
    "a",
    "o",
    "as",
    "os",
    "e",
    "ou",
    "de",
    "da",
    "do",
    "das",
    "dos",
    "em",
    "no",
    "na",
    "nos",
    "nas",
    "com",
    "sem",
    "por",
    "para",
    "que",
    "um",
    "uma",
}


class ErroDeUso(Exception):
    """Erro que a ferramenta mostra à pessoa e encerra com código 2."""


def saida_segura() -> None:
    """Ajusta a saída para ela não sair truncada nem com os acentos trocados.

    Fora do terminal (num gancho do git, num cano, na integração contínua), a
    saída vai em UTF-8, que é o que o git e as outras ferramentas esperam: em
    alguns sistemas o padrão seria a página de código antiga, e os acentos
    chegariam trocados. No terminal fica a codificação dele, e o caractere que
    ele não sabe mostrar vira "?", em vez de derrubar a ferramenta.
    """
    for fluxo in (sys.stdout, sys.stderr):
        if not hasattr(fluxo, "reconfigure"):
            continue
        with contextlib.suppress(OSError, ValueError):
            if fluxo.isatty():
                fluxo.reconfigure(errors="replace")
            else:
                fluxo.reconfigure(encoding="utf-8", errors="replace")


saida_segura()


# --------------------------------------------------------------------------
# Configuração e data
# --------------------------------------------------------------------------


def linhas_com_marcador(texto: str) -> list[tuple[int, str]]:
    """Linhas (número e conteúdo) que ainda têm o marcador de campo por preencher."""
    return [
        (numero, linha.strip())
        for numero, linha in enumerate(texto.split("\n"), start=1)
        if MARCADOR in linha
    ]


def nome_de_pacote(nome: str) -> str:
    """Nome de pacote Python na forma canônica: minúsculo, com "-" entre as partes."""
    return re.sub(r"[-_.]+", "-", nome).strip().lower()


def configuracao(raiz: Path = RAIZ) -> dict[str, object]:
    """Devolve os valores de [tool.modelo] do pyproject.toml sobre os padrões."""
    valores = dict(PADROES)
    arquivo = raiz / "pyproject.toml"
    if arquivo.is_file():
        dados = tomllib.loads(arquivo.read_text(encoding="utf-8"))
        valores.update(dados.get("tool", {}).get("modelo", {}))
    return valores


def lista_de_textos(
    config: Mapping[str, object], chave: str, padrao: tuple[str, ...] = ()
) -> list[str]:
    """Lista de textos de uma chave de [tool.modelo]; `padrao` se a chave faltar.

    Um texto sozinho vale como lista de um item (`ramos_protegidos = "main"`).
    Qualquer outro tipo é erro de uso: valor que a ferramenta não entende não
    pode desligar uma proteção calado. A guarda de comandos, os ganchos, a
    sessão e a verificação `estrutura` leem as listas por aqui.
    """
    valor = config.get(chave, list(padrao))
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, list | tuple) and all(isinstance(item, str) for item in valor):
        return list(valor)
    raise ErroDeUso(
        f"`{chave}`, em [tool.modelo] do pyproject.toml, precisa ser uma lista de textos, e "
        f'está como `{valor!r}`. Escreva, por exemplo, `{chave} = ["texto"]`. Até o '
        "conserto, a ferramenta recusa: a proteção não fica desligada sem ninguém ver"
    )


def hoje() -> datetime.date:
    """Data de hoje. A variável MODELO_HOJE (AAAA-MM-DD) a fixa nos testes."""
    fixa = os.environ.get("MODELO_HOJE")
    if fixa:
        return datetime.date.fromisoformat(fixa)
    return datetime.date.today()


# --------------------------------------------------------------------------
# Git
# --------------------------------------------------------------------------


SEM_GIT_PROBLEMA = "o git não está instalado ou não está no PATH"
SEM_GIT_CONSERTO = "instale o git e rode de novo"
SEM_GIT = f"{SEM_GIT_PROBLEMA}: instale-o e rode de novo"


class GitAusente(ErroDeUso):
    """O programa `git` não foi achado. Não se confunde com o comando do git que falhou."""


def git(*args: str, raiz: Path = RAIZ, conferir: bool = True) -> str:
    """Roda o git na raiz e devolve a saída, sem a quebra de linha final.

    Com `conferir`, um código de saída diferente de zero vira ErroDeUso. Sem o
    git instalado, levanta GitAusente (que é um ErroDeUso) nos dois casos.
    """
    try:
        resultado = subprocess.run(
            ["git", *args],
            cwd=raiz,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as erro:
        raise GitAusente(SEM_GIT) from erro
    if conferir and resultado.returncode != 0:
        comando = " ".join(["git", *args])
        detalhe = resultado.stderr.strip() or resultado.stdout.strip()
        raise ErroDeUso(f"`{comando}` falhou: {detalhe}")
    return resultado.stdout.rstrip("\n")


def base_existe(base: str, raiz: Path = RAIZ) -> bool:
    """Diz se `base` é um commit deste repositório. Sem o git instalado, levanta GitAusente.

    O `--end-of-options` impede que a base com cara de opção vire opção do git.
    """
    try:
        git("rev-parse", "--verify", "--quiet", "--end-of-options", f"{base}^{{commit}}", raiz=raiz)
    except GitAusente:
        raise
    except ErroDeUso:
        return False
    return True


def eh_repositorio_git(raiz: Path = RAIZ) -> bool:
    """Diz se a pasta está num repositório git. Sem o git instalado, não está."""
    try:
        resultado = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=raiz,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return False
    return resultado.returncode == 0 and resultado.stdout.strip() == "true"


def ramo_atual(raiz: Path = RAIZ) -> str:
    """Nome do ramo atual, ou "" com o HEAD solto ou fora de um repositório."""
    if not eh_repositorio_git(raiz):
        return ""
    return git("branch", "--show-current", raiz=raiz, conferir=False)


def arvore_limpa(raiz: Path = RAIZ) -> bool:
    return git("status", "--porcelain", raiz=raiz) == ""


def arquivos_do_repositorio(raiz: Path = RAIZ) -> list[Path]:
    """Arquivos versionados e os novos ainda não ignorados, como caminhos relativos.

    Links simbólicos ficam de fora: as pontes de `tools/pontes.py` apontam para
    pastas que já são verificadas no lugar de origem.

    A lista do git é lida em bytes e convertida como o sistema converte nomes de
    arquivo (`os.fsdecode`): o nome que não é UTF-8 válido continua abrindo no
    disco. Lido como texto, ele não seria achado e sumiria das verificações.
    """
    if eh_repositorio_git(raiz):
        comando = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
        resultado = subprocess.run(comando, cwd=raiz, capture_output=True, check=False)
        if resultado.returncode != 0:
            detalhe = resultado.stderr.decode("utf-8", errors="replace").strip()
            raise ErroDeUso(f"`{' '.join(comando)}` falhou: {detalhe}")
        nomes = [os.fsdecode(n) for n in resultado.stdout.split(b"\0") if n]
    else:
        ignoradas = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
        nomes = [
            p.relative_to(raiz).as_posix()
            for p in raiz.rglob("*")
            if p.is_file() and not ignoradas.intersection(p.relative_to(raiz).parts)
        ]
    arquivos = []
    for nome in sorted(set(nomes)):
        caminho = Path(nome)
        if not (raiz / caminho).is_file():
            continue
        # O último pai é "." (a própria raiz): se ela for um link, os arquivos continuam valendo.
        if any((raiz / parte).is_symlink() for parte in [caminho, *caminho.parents][:-1]):
            continue
        arquivos.append(caminho)
    return arquivos


def ler_texto(caminho: Path) -> str | None:
    """Conteúdo do arquivo em UTF-8, ou None se ele não for texto.

    A marca de ordem dos bytes (BOM) que alguns editores gravam no começo do
    arquivo sai: com ela, a primeira linha parece certa a quem olha e não casa
    com formato nenhum.
    """
    try:
        return caminho.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def gravar_texto(caminho: Path, texto: str) -> None:
    """Grava em UTF-8 com fim de linha LF, em qualquer sistema."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(texto)


# --------------------------------------------------------------------------
# Texto e Markdown
# --------------------------------------------------------------------------


def slug(texto: str, limite: int | None = None) -> str:
    """Nome de arquivo a partir de um título: sem acentos, minúsculo, com hífens.

    Com `limite`, corta em fronteira de palavra e não termina em palavra de
    ligação ("de", "com", "para"...). Levanta ErroDeUso se nada sobrar.
    """
    sem_acentos = unicodedata.normalize("NFKD", texto)
    sem_acentos = "".join(c for c in sem_acentos if not unicodedata.combining(c))
    partes = [p for p in re.split(r"[^a-z0-9]+", sem_acentos.lower()) if p]
    if not partes:
        raise ErroDeUso(f"o título {texto!r} não tem letra nem número para formar o nome")
    if limite is not None:
        escolhidas: list[str] = []
        for parte in partes:
            if len("-".join([*escolhidas, parte])) > limite:
                break
            escolhidas.append(parte)
        while len(escolhidas) > 1 and escolhidas[-1] in _LIGACOES:
            escolhidas.pop()
        partes = escolhidas or [partes[0][:limite]]
    return "-".join(partes)


def frontmatter(texto: str) -> tuple[dict[str, object] | None, str, int]:
    """Separa o cabeçalho YAML do corpo de um Markdown.

    Devolve (dados, corpo, linha em que o corpo começa). Sem cabeçalho, ou com
    um cabeçalho que não é um mapa YAML válido, `dados` é None.
    """
    linhas = texto.split("\n")
    if not linhas or linhas[0].strip() != "---":
        return None, texto, 1
    for indice in range(1, len(linhas)):
        if linhas[indice].strip() == "---":
            dados = ler_yaml("\n".join(linhas[1:indice]))
            return dados, "\n".join(linhas[indice + 1 :]), indice + 2
    return None, texto, 1


def ler_yaml(bruto: str) -> dict[str, object] | None:
    """Lê um mapa YAML. Devolve None se o texto não for um mapa válido.

    Usa o PyYAML quando ele está instalado. Sem ele, usa `yaml_simples`.
    """
    try:
        import yaml
    except ImportError:
        return yaml_simples(bruto)
    try:
        dados = yaml.safe_load(bruto)
    except (yaml.YAMLError, ValueError):
        # ValueError: o valor com forma de data que não é data ("2026-02-30").
        return None
    return dados if isinstance(dados, dict) else None


# A chave, espaços (não tabulação), os dois-pontos e, depois de um espaço, o valor.
_RE_CHAVE_YAML = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_-]*) *:(?: +(.*))?$")

# O que `_escalar_yaml` devolve quando a linha não é YAML que o leitor simples leia.
_INVALIDO = object()

# Valores sem aspas que o YAML não lê como texto, como o PyYAML os resolve.
_YAML_VERDADEIRO = frozenset({"yes", "Yes", "YES", "true", "True", "TRUE", "on", "On", "ON"})
_YAML_FALSO = frozenset({"no", "No", "NO", "false", "False", "FALSE", "off", "Off", "OFF"})
_YAML_NULO = frozenset({"~", "null", "Null", "NULL"})
_RE_YAML_INTEIRO = re.compile(r"^[-+]?(?:0b[01_]+|0x[0-9a-fA-F_]+|0[0-7_]+|0|[1-9][0-9_]*)$")
_RE_YAML_DECIMAL = re.compile(
    r"^(?:[-+]?[0-9][0-9_]*\.[0-9_]*(?:[eE][-+][0-9]+)?|\.[0-9_]+(?:[eE][-+][0-9]+)?"
    r"|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN))$"
)
_RE_YAML_DATA = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
# Data com hora e número em base sessenta: o PyYAML lê, e o leitor simples recusa.
_RE_YAML_FORA = re.compile(
    r"^(?:[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}(?:[Tt]|[ \t]+)[0-9]{1,2}:[0-9]{2}:[0-9]{2}.*"
    r"|[-+]?[0-9][0-9_]*(?::[0-5]?[0-9])+(?:\.[0-9_]*)?)$"
)


def _valor_sem_aspas(valor: str) -> object:
    """O valor de um texto sem aspas, com os tipos que o PyYAML daria."""
    if valor in _YAML_VERDADEIRO or valor in _YAML_FALSO:
        return valor in _YAML_VERDADEIRO
    if valor in _YAML_NULO:
        return None
    if _RE_YAML_FORA.match(valor):
        return _INVALIDO
    try:
        if _RE_YAML_INTEIRO.match(valor):
            numero = valor.replace("_", "").lstrip("+-")
            sinal = -1 if valor.startswith("-") else 1
            if numero[:2] in ("0b", "0x"):
                return sinal * int(numero[2:], 2 if numero[1] == "b" else 16)
            return sinal * int(numero, 8 if len(numero) > 1 and numero[0] == "0" else 10)
        if _RE_YAML_DECIMAL.match(valor):
            return float(
                valor.replace("_", "").lower().replace(".inf", "inf").replace(".nan", "nan")
            )
        if _RE_YAML_DATA.match(valor):
            return datetime.date.fromisoformat(valor)
    except ValueError:
        return _INVALIDO
    return valor


def _escalar_yaml(valor: str) -> object:
    """Valor de uma linha `chave: valor`. `_INVALIDO` se a linha não for YAML que se leia.

    A tabulação só passa dentro das aspas e do comentário, como no PyYAML: por isso o
    valor chega aqui sem que ninguém a tenha tirado.
    """
    valor = valor.strip(" ")
    if valor[:1] in ('"', "'"):
        aspa = valor[0]
        # O fim das aspas: nas duplas, a barra protege o caractere seguinte; nas simples,
        # duas aspas seguidas são uma aspa do texto.
        padrao = r'"((?:[^"\\]|\\.)*)"' if aspa == '"' else r"'((?:[^']|'')*)'"
        achou = re.match(padrao, valor)
        if not achou or not re.fullmatch(r"(?: +#.*)?", valor[achou.end() :]):
            return _INVALIDO  # aspas que não fecham, ou texto depois delas
        miolo = achou.group(1)
        return miolo.replace("''", "'") if aspa == "'" else miolo.replace('\\"', '"')
    if valor[:1] in ("[", "{", "]", "}", ",", "&", "*", "!", "%", "@", "`", ">", "|"):
        # Sequências, mapas em linha (e os sinais que os fecham), âncoras e sinal de bloco
        # colado ao texto: fora do leitor simples.
        return _INVALIDO
    valor = re.sub(r" +#.*$", "", valor)
    if "\t" in valor:
        return _INVALIDO  # tabulação fora das aspas e do comentário
    if valor in ("-", "?", "=", "<<") or valor.startswith(("- ", "? ")):
        return _INVALIDO  # item de lista, chave complexa ou sinal reservado no lugar do valor
    if ": " in valor or valor.endswith(":"):
        return _INVALIDO  # ": " num valor sem aspas é erro de YAML: o PyYAML também recusa
    return _valor_sem_aspas(valor)


def _valor_bruto_yaml(achou: re.Match[str]) -> tuple[str, bool]:
    """O valor de uma linha de chave, sem tirar a tabulação, e se a linha traz comentário.

    O valor que é só um comentário (`chave: # a fazer`) é vazio.
    """
    valor = (achou.group(2) or "").strip(" ")
    if valor.startswith("#"):
        return "", True
    return valor, re.search(r" #", valor) is not None


def yaml_simples(bruto: str) -> dict[str, object] | None:
    """Leitor de reserva para os cabeçalhos das skills, sem dependência externa.

    Cobre o que esses cabeçalhos usam: `chave: valor` (com ou sem aspas), texto em
    bloco (`>`, `>-`, `|`, `|-`), valor que continua nas linhas seguintes e um
    nível de mapa aninhado (`metadata:`). O que ele não entende devolve None, do
    mesmo jeito que um YAML inválido.
    """
    dados: dict[str, object] = {}
    linhas = bruto.replace("\r\n", "\n").split("\n")
    indice = 0
    while indice < len(linhas):
        linha = linhas[indice]
        indice += 1
        if not linha.strip(" "):
            continue
        if linha[0] == "#":
            continue
        if linha[0] in " \t":
            if linha.lstrip(" ").startswith("#"):
                continue  # comentário recuado só com espaços
            return None  # linha recuada sem chave que a abra
        achou = _RE_CHAVE_YAML.match(linha.rstrip(" "))
        if not achou:
            return None
        chave = achou.group(1)
        valor, com_comentario = _valor_bruto_yaml(achou)
        # As linhas recuadas que vêm a seguir pertencem a esta chave.
        bloco: list[str] = []
        while indice < len(linhas) and (
            not linhas[indice].strip(" ") or linhas[indice][0] in " \t"
        ):
            bloco.append(linhas[indice])
            indice += 1
        # O bloco que vai até o fim do texto, sem quebra de linha depois dele, não ganha uma.
        com_quebra_no_fim = indice < len(linhas)
        while bloco and not bloco[-1].strip(" "):
            bloco.pop()
            com_quebra_no_fim = True
        if any(x[0] == "\t" for x in bloco if x):
            return None  # tabulação no começo da linha recuada
        if re.fullmatch(r"[>|][+-]?(?: +#.*)?", valor):
            # No texto em bloco, a tabulação depois do recuo é parte do texto.
            valor = valor.split()[0]
            recuo = min((len(x) - len(x.lstrip(" ")) for x in bloco if x.strip(" ")), default=0)
            partes = [x[recuo:] if x.strip(" ") else "" for x in bloco]
            if valor[0] == "|":
                texto_do_bloco = "\n".join(partes)
            else:
                paragrafos = "\n".join(partes).split("\n\n")
                texto_do_bloco = "\n".join(" ".join(p.split("\n")) for p in paragrafos)
            if not valor.endswith("-") and com_quebra_no_fim and bloco:
                texto_do_bloco += "\n"
            dados[chave] = texto_do_bloco
        elif not valor and bloco:
            aninhado: dict[str, object] = {}
            recuos = {len(x) - len(x.lstrip(" ")) for x in bloco if x.strip(" ")}
            if len(recuos) > 1:
                return None  # mapa de dois níveis: fora do leitor simples
            for sub in bloco:
                if not sub.strip(" ") or sub.lstrip(" ").startswith("#"):
                    continue
                achou_sub = _RE_CHAVE_YAML.match(sub.strip(" "))
                if not achou_sub:
                    return None
                texto_sub, _ = _valor_bruto_yaml(achou_sub)
                valor_sub = _escalar_yaml(texto_sub) if texto_sub else None
                if valor_sub is _INVALIDO:
                    return None
                aninhado[achou_sub.group(1)] = valor_sub
            dados[chave] = aninhado
        else:
            continuacao = [x.strip(" ") for x in bloco if x.strip(" ")]
            if continuacao and (com_comentario or any("\t" in x for x in continuacao)):
                # O comentário fecha o valor, e a tabulação na continuação fica de fora do
                # leitor simples mesmo dentro das aspas.
                return None
            inteiro = " ".join([valor, *continuacao]) if continuacao else valor
            escalar = _escalar_yaml(inteiro) if inteiro else None
            if escalar is _INVALIDO:
                return None
            dados[chave] = escalar
    return dados or None


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


_RE_CERCA = re.compile(r"^\s{0,3}(```+|~~~+)")
_RE_CODIGO_EM_LINHA = re.compile(r"`[^`\n]*`")
_RE_LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"\n]*\")?\s*\)")


_RE_COMENTARIO = re.compile(r"<!--.*?-->", re.DOTALL)


def sem_comentarios(texto: str) -> str:
    """Troca os comentários HTML por espaços, mantendo o número de cada linha."""
    return _RE_COMENTARIO.sub(lambda achou: re.sub(r"[^\n]", " ", achou.group(0)), texto)


def _linhas_com_cerca(texto: str) -> list[tuple[int, str, bool]]:
    """Cada linha com o número e se ela está num bloco de código cercado.

    As linhas da cerca contam como dentro do bloco. A cerca que fecha usa o
    mesmo caractere da que abriu, com pelo menos o mesmo comprimento e nada
    depois: assim um bloco de quatro crases pode trazer um de três dentro.
    """
    saida = []
    cerca = ""
    for numero, linha in enumerate(texto.split("\n"), start=1):
        achou = _RE_CERCA.match(linha)
        if achou:
            marca = achou.group(1)
            if not cerca:
                cerca = marca
                saida.append((numero, linha, True))
                continue
            if marca[0] == cerca[0] and len(marca) >= len(cerca) and linha.strip() == marca:
                cerca = ""
                saida.append((numero, linha, True))
                continue
        saida.append((numero, linha, bool(cerca)))
    return saida


def linhas_fora_de_codigo(texto: str) -> list[tuple[int, str]]:
    """Linhas do Markdown fora de bloco de código, sem código em linha nem comentário HTML.

    O código em linha sai antes dos comentários: um `<!--` escrito entre crases
    é texto, e não o começo de um comentário.
    """
    fora = [
        (numero, _RE_CODIGO_EM_LINHA.sub("``", linha))
        for numero, linha, dentro in _linhas_com_cerca(texto)
        if not dentro
    ]
    if not fora:
        return []
    limpas = sem_comentarios("\n".join(linha for _, linha in fora)).split("\n")
    return [(numero, limpa) for (numero, _), limpa in zip(fora, limpas, strict=True)]


def links_markdown(texto: str) -> list[tuple[int, str]]:
    """Alvos dos links `[texto](alvo)` e das imagens, com a linha, fora de código."""
    achados = []
    for numero, linha in linhas_fora_de_codigo(texto):
        for achou in _RE_LINK.finditer(linha):
            achados.append((numero, achou.group(1)))
    return achados


def alvo_local(alvo: str) -> str | None:
    """Caminho de um link para arquivo do repositório, ou None se ele for externo.

    Tira a âncora e a consulta. Um link só com âncora ("#secao") devolve "".
    """
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", alvo) or alvo.startswith("//"):
        return None
    caminho = alvo.split("#", 1)[0].split("?", 1)[0]
    return unquote(caminho)


def secoes(texto: str) -> dict[str, str]:
    """Mapa das seções `## Título` de um Markdown para o conteúdo de cada uma."""
    mapa: dict[str, str] = {}
    atual: str | None = None
    acumulado: list[str] = []
    for _, linha, dentro in _linhas_com_cerca(texto):
        achou = None if dentro else RE_SECAO.match(linha)
        if achou:
            if atual is not None:
                mapa[atual] = "\n".join(acumulado).strip()
            atual = achou.group(1)
            acumulado = []
        elif atual is not None:
            acumulado.append(linha)
    if atual is not None:
        mapa[atual] = "\n".join(acumulado).strip()
    return mapa


def _linhas_dos_campos(texto: str) -> list[tuple[int, str, str]]:
    """(número da linha, nome, valor) de cada campo do cabeçalho, até a primeira seção `##`."""
    achados = []
    for numero, linha in enumerate(texto.split("\n"), start=1):
        if linha.startswith("## "):
            break
        achou = RE_CAMPO.match(linha)
        if achou:
            achados.append((numero, achou.group(1).strip(), achou.group(2).strip()))
    return achados


def campos(texto: str) -> dict[str, str]:
    """Campos `- **Nome:** valor` do cabeçalho, até a primeira seção `##`.

    Campo repetido vale pela primeira linha, a mesma que `trocar_campo` troca.
    A verificação `adrs` reprova a repetição (`campos_repetidos`).
    """
    mapa: dict[str, str] = {}
    for _numero, nome, valor in _linhas_dos_campos(texto):
        mapa.setdefault(nome, valor)
    return mapa


def campos_repetidos(texto: str) -> dict[str, list[int]]:
    """Os campos que aparecem mais de uma vez no cabeçalho, com os números das linhas."""
    linhas: dict[str, list[int]] = {}
    for numero, nome, _valor in _linhas_dos_campos(texto):
        linhas.setdefault(nome, []).append(numero)
    return {nome: numeros for nome, numeros in linhas.items() if len(numeros) > 1}


def trocar_campo(texto: str, nome: str, valor: str) -> str:
    """Troca o valor do campo `- **Nome:**` do cabeçalho. ErroDeUso se não existir.

    Campo repetido: troca a primeira linha, a que `campos` lê.
    """
    linhas = texto.split("\n")
    for indice, linha in enumerate(linhas):
        if linha.startswith("## "):
            break
        achou = RE_CAMPO.match(linha)
        if achou and achou.group(1).strip() == nome:
            linhas[indice] = f"- **{nome}:** {valor}"
            return "\n".join(linhas)
    raise ErroDeUso(f"o campo '{nome}' não está no cabeçalho do arquivo")


# --------------------------------------------------------------------------
# Logs de sessão e ADRs
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Log:
    """Um log de sessão de docs/sessoes/."""

    id: str
    tema: str
    caminho: Path  # relativo à raiz
    titulo: str  # "" se a linha de título estiver fora do formato
    campos: dict[str, str]
    texto: str

    @property
    def situacao(self) -> str:
        return self.campos.get("Situação", "")

    @property
    def encerrado(self) -> bool:
        return self.situacao == "encerrada"


@dataclass(frozen=True)
class Adr:
    """Uma ADR de docs/adr/."""

    numero: int
    slug: str
    caminho: Path  # relativo à raiz
    titulo: str  # "" se a linha de título estiver fora do formato
    campos: dict[str, str]
    texto: str

    @property
    def status(self) -> str:
        return self.campos.get("Status", "")

    @property
    def data(self) -> str:
        return self.campos.get("Data", "")

    @property
    def aceita(self) -> bool:
        return self.status == STATUS_ACEITA

    @property
    def revogada_pela(self) -> int | None:
        achou = RE_STATUS_REVOGADA.match(self.status)
        return int(achou.group(1)) if achou else None


def _primeira_linha(texto: str) -> str:
    return texto.split("\n", 1)[0].rstrip()


def logs_de_sessao(raiz: Path = RAIZ) -> list[Log]:
    """Logs de docs/sessoes/ cujo nome segue AAAA-MM-DD-NN-tema.md, em ordem."""
    pasta = raiz / PASTA_SESSOES
    logs = []
    if not pasta.is_dir():
        return logs
    for arquivo in sorted(pasta.iterdir()):
        achou = RE_ARQUIVO_LOG.match(arquivo.name)
        if not achou or not arquivo.is_file():
            continue
        texto = ler_texto(arquivo) or ""
        titulo = RE_TITULO_LOG.match(_primeira_linha(texto))
        logs.append(
            Log(
                id=achou.group(1),
                tema=achou.group(2),
                caminho=arquivo.relative_to(raiz),
                titulo=titulo.group(2) if titulo and titulo.group(1) == achou.group(1) else "",
                campos=campos(texto),
                texto=texto,
            )
        )
    return logs


def adrs(raiz: Path = RAIZ) -> list[Adr]:
    """ADRs de docs/adr/ cujo nome segue NNNN-titulo.md, em ordem de número."""
    pasta = raiz / PASTA_ADR
    lista = []
    if not pasta.is_dir():
        return lista
    for arquivo in sorted(pasta.iterdir()):
        achou = RE_ARQUIVO_ADR.match(arquivo.name)
        if not achou or not arquivo.is_file():
            continue
        texto = ler_texto(arquivo) or ""
        titulo = RE_TITULO_ADR.match(_primeira_linha(texto))
        lista.append(
            Adr(
                numero=int(achou.group(1)),
                slug=achou.group(2),
                caminho=arquivo.relative_to(raiz),
                titulo=titulo.group(2) if titulo and titulo.group(1) == achou.group(1) else "",
                campos=campos(texto),
                texto=texto,
            )
        )
    return lista


def sessao_aberta(raiz: Path = RAIZ) -> Log | None:
    """O log aberto desta sessão: o que cita o ramo atual, ou o único aberto."""
    abertos = [log for log in logs_de_sessao(raiz) if log.situacao == "aberta"]
    ramo = ramo_atual(raiz)
    if ramo:
        do_ramo = [log for log in abertos if log.campos.get("Ramo", "").strip("`") == ramo]
        if len(do_ramo) == 1:
            return do_ramo[0]
    if len(abertos) == 1:
        return abertos[0]
    return None


# --------------------------------------------------------------------------
# Contrato das verificações
# --------------------------------------------------------------------------

REPROVOU = "reprovou"
AVISO = "aviso"


@dataclass(frozen=True)
class Achado:
    """Um problema que uma verificação encontrou.

    `nivel` é REPROVOU (régua objetiva: a verificação falha) ou AVISO (pede
    julgamento de uma pessoa: não falha, a não ser com --estrito). `conserto`
    diz o que fazer, de preferência com o comando.
    """

    nivel: str
    verificacao: str
    arquivo: str
    mensagem: str
    linha: int | None = None
    conserto: str = ""

    def onde(self) -> str:
        if self.arquivo and self.linha:
            return f"{self.arquivo}:{self.linha}"
        return self.arquivo or "(repositório)"


@dataclass
class Contexto:
    """O que cada verificação recebe: a raiz, a configuração e a base de comparação.

    `base` é a referência do git com que o trabalho se compara (por exemplo
    "origin/main"), ou None quando a verificação roda sem base.
    """

    raiz: Path = RAIZ
    base: str | None = None
    config: dict[str, object] = field(default_factory=dict)
    _arquivos: list[Path] | None = field(default=None, repr=False)
    _todos: list[Path] | None = field(default=None, repr=False)
    _textos: dict[Path, str | None] = field(default_factory=dict, repr=False)
    _le_as_copias: bool = field(default=False, repr=False)
    _visao_com_as_copias: Contexto | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not self.config:
            self.config = configuracao(self.raiz)

    def arquivos(self, com_copias: bool = False) -> list[Path]:
        """Arquivos do repositório (relativos à raiz) que as verificações conferem.

        Os links simbólicos ficam sempre de fora. Sem `com_copias`, ficam de fora
        também as pastas que trazem um arquivo `.ponte`: são cópias das skills
        feitas por `tools/pontes.py --copiar`, e o formato do original já é
        conferido no lugar dele.

        Com `com_copias`, a lista traz tudo. É o que as verificações de proteção
        (`privacidade`, `segredos`, `termos`) pedem: um `.ponte` criado à mão não
        pode esconder delas uma pasta de dados.
        """
        if self._todos is None:
            self._todos = arquivos_do_repositorio(self.raiz)
        if com_copias or self._le_as_copias:
            return self._todos
        if self._arquivos is None:
            copias = {caminho.parent for caminho in self._todos if caminho.name == ARQUIVO_PONTE}
            self._arquivos = [
                caminho
                for caminho in self._todos
                if not any(pai in copias for pai in caminho.parents)
            ]
        return self._arquivos

    def com_as_copias(self) -> Contexto:
        """Este contexto visto por quem lê tudo: nele, `arquivos()` traz também as cópias.

        Serve para entregar o contexto a uma função que chama `arquivos()` sem
        argumento e precisa ler as pastas com `.ponte`. A visão é uma só por
        contexto e divide com ele a lista de arquivos e os textos já lidos.
        """
        if self._le_as_copias:
            return self
        if self._visao_com_as_copias is None:
            self.arquivos(com_copias=True)
            self._visao_com_as_copias = Contexto(
                raiz=self.raiz,
                base=self.base,
                config=self.config,
                _todos=self._todos,
                _textos=self._textos,
                _le_as_copias=True,
            )
        return self._visao_com_as_copias

    def texto(self, caminho: Path | str) -> str | None:
        """Conteúdo de um arquivo de texto, ou None se faltar ou for binário."""
        caminho = Path(caminho)
        if caminho not in self._textos:
            absoluto = self.raiz / caminho
            self._textos[caminho] = ler_texto(absoluto) if absoluto.is_file() else None
        return self._textos[caminho]

    def excecoes(self, nome: str) -> dict[str, str]:
        """Exceções válidas (chave -> motivo) de tools/excecoes/<nome>.txt."""
        validas, _ = ler_excecoes(self.raiz / PASTA_EXCECOES / f"{nome}.txt")
        return validas


def ler_excecoes(arquivo: Path) -> tuple[dict[str, str], list[int]]:
    """Lê um arquivo de exceções.

    Cada linha útil é `chave | motivo`. Linhas vazias e as que começam com "#"
    são ignoradas. Devolve as exceções válidas e os números das linhas sem
    motivo, que não valem: exceção sem motivo é exceção que ninguém ousa apagar.
    """
    validas: dict[str, str] = {}
    sem_motivo: list[int] = []
    if not arquivo.is_file():
        return validas, sem_motivo
    texto = ler_texto(arquivo) or ""
    for numero, linha in enumerate(texto.split("\n"), start=1):
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        chave, separador, motivo = linha.partition("|")
        if not separador or not chave.strip() or not motivo.strip():
            sem_motivo.append(numero)
            continue
        validas[chave.strip()] = motivo.strip()
    return validas, sem_motivo
