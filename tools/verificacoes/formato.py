"""Os arquivos têm o formato básico: fim de linha, sintaxe, sem conflito e sem arquivo grande.

Uso:
    uv run python tools/verificar.py --so formato

O que confere em cada arquivo do repositório:

- a marca BOM no começo do arquivo de texto: com ela, a primeira linha parece
  certa a quem lê, e as ferramentas não a reconhecem;
- espaço ou tabulação no fim da linha, menos em `.md` (em Markdown, dois espaços
  no fim da linha são uma quebra de linha);
- arquivo de texto que não termina com uma quebra de linha;
- marcas de conflito de merge no começo da linha. Em `.md`, só fora de bloco de
  código: os documentos ensinam a resolver conflito e mostram as marcas;
- sintaxe de TOML (`.toml`) e de JSON (`.json`);
- sintaxe de YAML (`.yml` e `.yaml`), quando o PyYAML está instalado. Sem ele, o
  YAML não é conferido aqui, e a integração contínua o confere;
- arquivo maior que o teto de `arquivo_grande_max_kb`, em [tool.modelo] do
  pyproject.toml. Vale também para o arquivo que não é texto.

Só usa a biblioteca padrão. São as conferências básicas dos ganchos, repetidas
na integração contínua (tools/ganchos.py roda todas as verificações antes do
commit). Não altera nenhum arquivo: o achado diz o conserto.

Exceções em tools/excecoes/formato.txt (chave: o caminho do arquivo), para o
arquivo que tem de ficar como está. A exceção dispensa todas as regras daqui
para aquele arquivo.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from tools.comum import (
    PADROES,
    PASTA_EXCECOES,
    REPROVOU,
    Achado,
    Contexto,
    linhas_fora_de_codigo,
)

NOME = "formato"
DESCRICAO = "os arquivos têm o formato básico (fim de linha, sintaxe, sem conflito, tamanho)"

# Teto usado quando o pyproject.toml não traz `arquivo_grande_max_kb`, ou o traz torto.
ARQUIVO_GRANDE_MAX_KB = int(str(PADROES["arquivo_grande_max_kb"]))
# A marca de ordem de bytes que alguns editores gravam no começo do arquivo.
BOM = "\ufeff"
BOM_EM_BYTES = BOM.encode("utf-8")
# Quantas linhas a mensagem do espaço no fim da linha lista antes de resumir.
LINHAS_NA_MENSAGEM = 10

# Marcas que o git escreve num conflito: sete sinais no começo da linha, e depois
# um espaço ou o fim da linha. A linha de sinais de igual é escrita à parte porque,
# sozinha, é o sublinhado de um título: só conta junto com outra marca.
_RE_MARCA_DE_CONFLITO = re.compile(r"^(?:<{7}|>{7}|\|{7})(?: |$)")
_RE_MEIO_DO_CONFLITO = re.compile(r"^={7}$")

DISPENSA = (
    f"se o arquivo tem de ficar assim, a pessoa responsável registra a exceção em "
    f"{PASTA_EXCECOES}/{NOME}.txt, com o motivo"
)


def _achado(arquivo: str, mensagem: str, conserto: str, linha: int | None = None) -> Achado:
    return Achado(
        nivel=REPROVOU,
        verificacao=NOME,
        arquivo=arquivo,
        linha=linha,
        mensagem=mensagem,
        conserto=f"{conserto}; {DISPENSA}",
    )


def teto_em_kb(config: dict[str, object]) -> int:
    """O teto do tamanho de um arquivo. Valor que não é inteiro positivo dá o padrão."""
    teto = config.get("arquivo_grande_max_kb", ARQUIVO_GRANDE_MAX_KB)
    if isinstance(teto, int) and not isinstance(teto, bool) and teto > 0:
        return teto
    return ARQUIVO_GRANDE_MAX_KB


def _comeca_por_bom(arquivo: Path) -> bool:
    """Lê os primeiros bytes do disco: quem entrega o texto pode já ter tirado a marca."""
    try:
        with arquivo.open("rb") as entrada:
            return entrada.read(len(BOM_EM_BYTES)) == BOM_EM_BYTES
    except OSError:
        return False


def _tamanho(raiz: Path, arquivo: str, teto: int) -> list[Achado]:
    try:
        tamanho = (raiz / arquivo).stat().st_size
    except OSError:
        return []
    if tamanho <= teto * 1024:
        return []
    return [
        _achado(
            arquivo,
            f"o arquivo tem {-(-tamanho // 1024)} KB, e o teto é {teto} KB "
            "(`arquivo_grande_max_kb`, no pyproject.toml): arquivo grande pesa em todo clone, "
            "para sempre",
            "guarde o arquivo fora do repositório e deixe aqui o endereço dele, ou reduza-o",
        )
    ]


def _fim_de_linha(arquivo: str, linhas: list[str], markdown: bool) -> list[Achado]:
    achados = []
    if not markdown:
        # Comparação direta: procurar `[ \t]+$` com expressão regular recomeça em cada
        # espaço de uma sequência longa, e o custo cresce com o quadrado da linha.
        com_espaco = [n for n, linha in enumerate(linhas, start=1) if linha != linha.rstrip(" \t")]
        if com_espaco:
            lista = ", ".join(str(numero) for numero in com_espaco[:LINHAS_NA_MENSAGEM])
            sobra = len(com_espaco) - LINHAS_NA_MENSAGEM
            resto = f" e mais {sobra}" if sobra > 0 else ""
            achados.append(
                _achado(
                    arquivo,
                    f"há espaço no fim da linha (linhas {lista}{resto})",
                    "apague os espaços e as tabulações do fim dessas linhas (o editor que lê o "
                    ".editorconfig faz isso ao salvar)",
                    com_espaco[0],
                )
            )
    if linhas[-1] != "":
        achados.append(
            _achado(
                arquivo,
                "o arquivo não termina com uma quebra de linha",
                "acrescente uma quebra de linha depois da última linha",
                len(linhas),
            )
        )
    return achados


def _conflito(arquivo: str, texto: str, markdown: bool) -> list[Achado]:
    if markdown:
        numeradas = linhas_fora_de_codigo(texto)
    else:
        numeradas = list(enumerate(texto.split("\n"), start=1))
    numeradas = [(numero, linha.rstrip("\r")) for numero, linha in numeradas]
    if not any(_RE_MARCA_DE_CONFLITO.match(linha) for _, linha in numeradas):
        return []
    return [
        _achado(
            arquivo,
            f"marca de conflito de merge (`{linha[:7]}`): o arquivo ficou com as duas versões",
            "resolva o conflito: fique com o texto certo e apague as linhas das marcas",
            numero,
        )
        for numero, linha in numeradas
        if _RE_MARCA_DE_CONFLITO.match(linha) or _RE_MEIO_DO_CONFLITO.match(linha)
    ]


def _sintaxe(arquivo: str, sufixo: str, texto: str) -> list[Achado]:
    """Confere a sintaxe pelo sufixo do nome. O YAML só é conferido com o PyYAML instalado."""
    if sufixo == ".toml":
        try:
            tomllib.loads(texto)
        except tomllib.TOMLDecodeError as erro:
            return [_achado(arquivo, f"não é TOML válido: {erro}", "corrija a sintaxe do arquivo")]
    elif sufixo == ".json":
        try:
            json.loads(texto)
        except json.JSONDecodeError as erro:
            return [
                _achado(
                    arquivo,
                    f"não é JSON válido: {erro.msg}",
                    "corrija a sintaxe do arquivo",
                    erro.lineno,
                )
            ]
    elif sufixo in (".yml", ".yaml"):
        try:
            import yaml
        except ImportError:
            return []
        try:
            for _documento in yaml.safe_load_all(texto):
                pass
        except yaml.YAMLError as erro:
            marca = getattr(erro, "problem_mark", None)
            problema = getattr(erro, "problem", None) or str(erro).splitlines()[0]
            return [
                _achado(
                    arquivo,
                    f"não é YAML válido: {problema}",
                    "corrija a sintaxe do arquivo",
                    marca.line + 1 if marca is not None else None,
                )
            ]
    return []


def verificar(ctx: Contexto) -> list[Achado]:
    dispensados = set(ctx.excecoes(NOME))
    teto = teto_em_kb(ctx.config)
    achados = []
    for caminho in ctx.arquivos():
        arquivo = caminho.as_posix()
        if arquivo in dispensados:
            continue
        achados.extend(_tamanho(ctx.raiz, arquivo, teto))
        texto = ctx.texto(caminho)
        if texto is None:
            continue  # não é texto: só o tamanho vale
        if _comeca_por_bom(ctx.raiz / caminho):
            achados.append(
                _achado(
                    arquivo,
                    "o arquivo começa pela marca BOM: a primeira linha parece certa, mas as "
                    "ferramentas que leem o começo do arquivo não a reconhecem",
                    "grave o arquivo em UTF-8 sem BOM (é uma opção do editor, ao salvar)",
                    1,
                )
            )
            texto = texto.removeprefix(BOM)  # as outras regras leem o texto sem a marca
        sufixo = caminho.suffix.lower()
        markdown = sufixo == ".md"
        if texto:
            linhas = [linha.rstrip("\r") for linha in texto.split("\n")]
            achados.extend(_fim_de_linha(arquivo, linhas, markdown))
            achados.extend(_conflito(arquivo, texto, markdown))
        achados.extend(_sintaxe(arquivo, sufixo, texto))
    return achados
