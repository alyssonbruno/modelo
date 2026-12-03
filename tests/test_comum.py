"""Testes de tools/comum.py: a biblioteca que as ferramentas e as verificações usam.

Um defeito novo da biblioteca entra aqui primeiro como teste marcado com
`xfail(strict=True)`. Quando o defeito é corrigido, o teste passa a falhar por
"passou sem esperar": é a hora de tirar a marca.
"""

from __future__ import annotations

import datetime
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import PYPROJECT_DE_TESTE, RAIZ, escrever, git
from tools import comum
from tools.comum import (
    AVISO,
    REPROVOU,
    Achado,
    Contexto,
    ErroDeUso,
)

# --------------------------------------------------------------------------
# Configuração e data
# --------------------------------------------------------------------------


def test_configuracao_sem_pyproject_devolve_os_padroes(tmp_path: Path) -> None:
    valores = comum.configuracao(tmp_path)
    assert valores == comum.PADROES
    valores["chave_nova"] = 1
    assert "chave_nova" not in comum.PADROES  # devolve uma cópia


def test_configuracao_poe_o_pyproject_sobre_os_padroes(tmp_path: Path) -> None:
    escrever(
        tmp_path,
        "pyproject.toml",
        '[project]\nname = "x"\n\n[tool.modelo]\nramos_protegidos = ["principal"]\nextra = 7\n',
    )
    valores = comum.configuracao(tmp_path)
    assert valores["ramos_protegidos"] == ["principal"]
    assert valores["extra"] == 7
    assert valores["skill_max_linhas"] == comum.PADROES["skill_max_linhas"]


def test_copia_de_teste_tem_configuracao_propria(modelo: Path) -> None:
    """Os testes não dependem dos valores que cada repositório põe em [tool.modelo]."""
    assert (modelo / "pyproject.toml").read_text(encoding="utf-8") == PYPROJECT_DE_TESTE
    assert comum.configuracao(modelo) == comum.PADROES, (
        "PYPROJECT_DE_TESTE (tests/conftest.py) e PADROES (tools/comum.py) trazem os valores "
        "de fábrica e mudam juntos"
    )


def test_configuracao_aceita_pyproject_sem_a_tabela(tmp_path: Path) -> None:
    escrever(tmp_path, "pyproject.toml", '[project]\nname = "x"\n')
    assert comum.configuracao(tmp_path) == comum.PADROES


def test_configuracao_do_repositorio_tem_os_tipos_dos_padroes() -> None:
    """Um valor de tipo trocado no pyproject.toml quebraria as ferramentas longe daqui."""
    valores = comum.configuracao(RAIZ)
    for chave, padrao in comum.PADROES.items():
        assert type(valores[chave]) is type(padrao), chave


def test_padroes_trazem_as_chaves_do_pyproject_de_fabrica() -> None:
    """Toda chave que o pyproject.toml de fábrica traz tem valor de fábrica em `PADROES`."""
    assert "tmp" not in comum.PADROES["pastas_descartaveis"]
    assert comum.PADROES["pastas_de_trabalho"] == ["tmp"]
    assert "glab mr accept" in comum.PADROES["comandos_de_mesclar"]
    assert "[skip ci]" in comum.PADROES["marcas_que_desligam_a_ci"]
    assert comum.PADROES["arquivo_grande_max_kb"] == 500


def test_padroes_e_as_constantes_dos_modulos_nao_divergem() -> None:
    """O gancho e a verificação `formato` guardam o mesmo valor de fábrica que `PADROES`."""
    from tools import ganchos
    from tools.verificacoes import formato

    assert comum.PADROES["marcas_que_desligam_a_ci"] == list(ganchos.MARCAS_QUE_DESLIGAM_A_CI)
    assert comum.PADROES["arquivo_grande_max_kb"] == formato.ARQUIVO_GRANDE_MAX_KB


def test_lista_de_textos_usa_o_padrao_so_quando_a_chave_falta() -> None:
    assert comum.lista_de_textos({}, "x", ("a", "b")) == ["a", "b"]
    assert comum.lista_de_textos({}, "x") == []
    assert comum.lista_de_textos({"x": []}, "x", ("a",)) == []
    assert comum.lista_de_textos({"x": ("a",)}, "x") == ["a"]
    assert comum.lista_de_textos({"x": ["a", "b"]}, "x") == ["a", "b"]


def test_lista_de_textos_aceita_um_texto_como_lista_de_um_item() -> None:
    """`ramos_protegidos = "main"` é erro fácil de quem edita o pyproject.toml."""
    assert comum.lista_de_textos({"ramos_protegidos": "main"}, "ramos_protegidos") == ["main"]


@pytest.mark.parametrize("valor", [7, True, None, 1.5, {"main": 1}, ["main", 7], [["main"]]])
def test_lista_de_textos_com_outro_tipo_e_erro_de_uso(valor: object) -> None:
    with pytest.raises(ErroDeUso, match="ramos_protegidos") as erro:
        comum.lista_de_textos({"ramos_protegidos": valor}, "ramos_protegidos", ("main",))
    assert "lista de textos" in str(erro.value)
    assert 'ramos_protegidos = ["' in str(erro.value), "a mensagem mostra o conserto"


def test_python_sem_tomllib_sai_com_uma_linha_que_diz_o_que_fazer() -> None:
    """Antes do 3.11 não há `tomllib`: em vez do rastro, a versão exigida e onde ler."""
    simula_python_antigo = "import sys; sys.modules['tomllib'] = None; import tools.comum"
    resultado = subprocess.run(
        [sys.executable, "-c", simula_python_antigo],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert resultado.returncode == 2
    assert resultado.stdout == ""
    linhas = resultado.stderr.strip().splitlines()
    assert len(linhas) == 1, resultado.stderr
    assert "Traceback" not in resultado.stderr
    assert ">=3.11" in linhas[0] and "requires-python" in linhas[0]
    assert "docs/processo/contornos.md" in linhas[0]
    assert sys.version.split()[0] in linhas[0], "diz também a versão que está rodando"


def test_hoje_usa_a_data_fixada(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODELO_HOJE", "2026-01-15")
    assert comum.hoje() == datetime.date(2026, 1, 15)


@pytest.mark.parametrize("valor", [None, ""])
def test_hoje_sem_data_fixada_e_a_data_do_sistema(
    monkeypatch: pytest.MonkeyPatch, valor: str | None
) -> None:
    if valor is None:
        monkeypatch.delenv("MODELO_HOJE", raising=False)
    else:
        monkeypatch.setenv("MODELO_HOJE", valor)
    antes = datetime.date.today()
    assert antes <= comum.hoje() <= datetime.date.today()


# --------------------------------------------------------------------------
# slug
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "limite", "esperado"),
    [
        ("Título da decisão", None, "titulo-da-decisao"),
        ("  Ação & Reação: o quê?  ", None, "acao-reacao-o-que"),
        ("a/b_c.d", None, "a-b-c-d"),
        ("Python 3.11 ou mais novo", None, "python-3-11-ou-mais-novo"),
        ("JÁ-TEM--HÍFENS", None, "ja-tem-hifens"),
        ("termina em de", None, "termina-em-de"),  # sem limite, nada é cortado
        ("Registrar decisões com ADRs", 60, "registrar-decisoes-com-adrs"),
        ("Um título muito comprido que passa do limite", 30, "um-titulo-muito-comprido"),
        ("Um título muito comprido que passa do limite", 24, "um-titulo-muito-comprido"),
        ("Um título muito comprido que passa do limite", 23, "um-titulo-muito"),
        ("Guia de uso para a pessoa", 12, "guia-de-uso"),
        ("Guia de uso para a pessoa", 17, "guia-de-uso"),  # não termina em "para a"
        ("Contornos sem o uv", 15, "contornos"),  # nem em "sem o"
        ("supercalifragilistico", 5, "super"),  # palavra maior que o limite: corta
        ("de", 60, "de"),  # a única palavra fica, mesmo sendo de ligação
    ],
)
def test_slug(texto: str, limite: int | None, esperado: str) -> None:
    resultado = comum.slug(texto, limite)
    assert resultado == esperado
    assert comum.RE_TEMA.match(resultado)
    if limite is not None:
        assert len(resultado) <= limite


@pytest.mark.parametrize("texto", ["", "   ", "!!!", "ß"])
def test_slug_recusa_titulo_sem_letra_nem_numero(texto: str) -> None:
    with pytest.raises(ErroDeUso, match="não tem letra nem número"):
        comum.slug(texto)


# --------------------------------------------------------------------------
# Cabeçalho YAML
# --------------------------------------------------------------------------


def test_frontmatter_separa_cabecalho_e_corpo() -> None:
    texto = "---\nname: uv\ndescription: Faz X. Use quando Y.\n---\n\n# Título\n\nCorpo.\n"
    dados, corpo, linha = comum.frontmatter(texto)
    assert dados == {"name": "uv", "description": "Faz X. Use quando Y."}
    assert corpo == "\n# Título\n\nCorpo.\n"
    assert linha == 5
    assert texto.split("\n")[linha - 1 :] == corpo.split("\n")  # a linha é a do arquivo


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("# Sem cabeçalho\n", (None, "# Sem cabeçalho\n", 1)),
        ("", (None, "", 1)),
        ("---\nname: a\n# não fecha\n", (None, "---\nname: a\n# não fecha\n", 1)),
        ("texto\n---\nname: a\n---\n", (None, "texto\n---\nname: a\n---\n", 1)),
        # Cabeçalho que fecha, mas não é um mapa: o corpo e a linha dele vêm certos.
        ("---\n---\ncorpo\n", (None, "corpo\n", 3)),
        ("---\n- a\n- b\n---\ncorpo\n", (None, "corpo\n", 5)),
        ("---\nname: a\ndescription: um: dois\n---\ncorpo\n", (None, "corpo\n", 5)),
    ],
)
def test_frontmatter_sem_cabecalho_valido(texto: str, esperado: tuple[None, str, int]) -> None:
    assert comum.frontmatter(texto) == esperado


def test_frontmatter_aceita_espaco_depois_dos_tracos_e_fim_de_linha_crlf() -> None:
    assert comum.frontmatter("--- \nname: a\n---  \ncorpo\n") == ({"name": "a"}, "corpo\n", 4)
    assert comum.frontmatter("---\r\nname: a\r\n---\r\ncorpo\r\n") == (
        {"name": "a"},
        "corpo\r\n",
        4,
    )


def test_frontmatter_so_fecha_no_primeiro_separador() -> None:
    dados, corpo, linha = comum.frontmatter("---\nname: a\n---\ntexto\n\n---\n\nmais\n")
    assert (dados, corpo, linha) == ({"name": "a"}, "texto\n\n---\n\nmais\n", 4)


# Cabeçalhos no jeito que as skills usam: os dois leitores têm de dar o mesmo resultado.
CABECALHOS = {
    "simples": "name: ler-pdf\ndescription: Lê um PDF. Use quando houver um PDF.\n",
    "com license": (
        "name: uv\ndescription: Gerencia o ambiente. Use quando instalar algo.\n"
        "license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.\n"
    ),
    "aspas duplas": 'name: a\ndescription: "Faz: isto. Use quando: aquilo."\n',
    "aspas simples": "name: a\ndescription: 'Faz: isto. Use quando ''citar'' algo.'\n",
    "aspas dentro do texto": 'name: a\ndescription: Diz "olá". Use quando cumprimentar.\n',
    "cerquilha no texto": "name: a\ndescription: Use quando o item for o nº#1 da lista.\n",
    "comentário no fim": "name: a  # o nome da pasta\ndescription: Faz. Use quando X.\n",
    "comentário entre os campos": "# cabeçalho\nname: a\n\n# outro\ndescription: Faz.\n",
    "bloco dobrado sem fim": "name: a\ndescription: >-\n  Faz isto\n  e aquilo.\n\n  Use quando X.",
    "bloco dobrado": "name: a\ndescription: >\n  Faz isto\n  e aquilo.\nlicense: MIT\n",
    "bloco literal": "name: a\ndescription: |\n  Faz isto.\n  Use quando X.\n",
    "bloco literal sem fim": "name: a\ndescription: |-\n  Faz isto.\n  Use quando X.\n",
    "bloco com dois-pontos": "name: a\ndescription: >-\n  Faz: isto. Use quando: aquilo.\n",
    "valor que continua": "name: a\ndescription: Faz isto\n  e continua aqui.\nlicense: MIT\n",
    "aspas que continuam": 'name: a\ndescription: "Faz isto\n  e continua aqui."\n',
    "mapa aninhado": 'name: a\nmetadata:\n  origem: modelo\n  versao: "1.0"\nlicense: MIT\n',
    "mapa aninhado com comentário": "name: a\nmetadata:\n  # de onde veio\n  origem: modelo\n",
    "allowed-tools": "name: a\nallowed-tools: ler escrever\ncompatibility: Precisa do git.\n",
    "valor vazio": "name:\ndescription: Faz.\n",
    "chave repetida": "name: a\nname: b\n",
    "acentos": "name: a\ndescription: Lê, extrai e resume. Use quando houver ação, à mão.\n",
    "texto vazio": "",
    "só comentário": "# nada\n",
    # O que não é um mapa válido dá None nos dois.
    "dois-pontos sem aspas": "name: a\ndescription: Faz isto. Use quando: aquilo.\n",
    "lista no topo": "- a\n- b\n",
    "texto solto": "só uma frase\n",
    "linha sem chave": "name: a\nlinha solta\n",
    "sem espaço depois dos dois-pontos": "name:a\n",
    "aspas que não fecham": 'name: a\ndescription: "Faz isto.\n',
    # Onde o leitor de reserva e o PyYAML divergiam: o gancho roda sem o PyYAML, e a
    # integração contínua com ele.
    "valor que começa por traço e espaço": "name: a\ndescription: - Use quando X.\n",
    "valor que é só um traço": "name: a\ndescription: -\n",
    "sinais reservados": "name: =\ndescription: <<\n",
    "valor que começa por traço colado": "name: a\ndescription: -Use quando X.\n",
    "valor que começa por interrogação": "name: a\ndescription: ? Use quando X.\n",
    "sinal de bloco colado ao texto": "name: a\ndescription: >Use quando X.\n",
    "barra de bloco colada ao texto": "name: a\ndescription: |Use quando X.\n",
    "tabulação depois dos dois-pontos": "name:\ta\n",
    "tabulação antes dos dois-pontos": "name\t: a\n",
    "aspas duplas e comentário": 'name: "a" # o nome\ndescription: Faz.\n',
    "aspas simples e comentário": "name: 'a'   # o nome\ndescription: Faz.\n",
    "aspas e texto depois": 'name: "a" b\n',
    "cerquilha dentro das aspas": 'name: "a # b"\n',
    "espaço antes dos dois-pontos": "name : a\ndescription : Faz.\n",
    "booleano": "name: true\n",
    "booleano por extenso": "name: yes\nlicense: No\ncompatibility: ON\n",
    "booleano entre aspas": 'name: "true"\n',
    "quase booleano": "name: tRue\ndescription: y\n",
    "nulo": "name: null\ndescription: ~\n",
    "inteiro": "name: 42\ndescription: -7\nlicense: +5\ncompatibility: 0\n",
    "inteiro com sublinhado": "name: 1_000\n",
    "octal": "name: 0123\n",
    "quase octal": "name: 008\n",
    "hexadecimal e binário": "name: 0x1F\ndescription: 0b101\n",
    "decimal": "name: 1.0\ndescription: .5\nlicense: 1.\n",
    "quase decimal": "name: 1e3\ndescription: 1.2.3\n",
    "infinito": "name: .inf\ndescription: -.INF\n",
    "data": "name: 2026-01-15\n",
    "número no mapa aninhado": "name: a\nmetadata:\n  versao: 1.0\n  n: 3\n  ok: true\n",
    "vazio no mapa aninhado": "name: a\nmetadata:\n  a:\n  b: x\n",
    # A tabulação fora das aspas e do comentário: o PyYAML recusa em qualquer lugar da linha.
    "tabulação antes do valor": "name: \ta\n",
    "tabulação antes do valor, com espaço na chave": "name : \ta\n",
    "tabulação no fim do valor": "name: a\t\n",
    "tabulação no meio do valor": "name: a\tb\n",
    "tabulação antes do comentário": "name: a\t# o nome\n",
    "tabulação dentro do comentário": "name: a #\to nome\n",
    "tabulação dentro das aspas": "name: \"a\tb\"\ndescription: 'c\td'\n",
    "tabulação antes das aspas": 'name: \t"a"\n',
    "tabulação depois das aspas": 'name: "a"\t\n',
    "tabulação entre as aspas e o comentário": "name: 'a'\t# o nome\n",
    "tabulação depois de um número": "name: 1\t\n",
    "tabulação depois do sinal de bloco": "name: >-\t\n  a\n",
    "tabulação no recuo do bloco": "name: >-\n  a\n\tb\n",
    "tabulação no texto do bloco": "name: |-\n  a\tb\n  \tc\n",
    "linha só de tabulação no bloco": "name: >-\n  a\n\t\n",
    "tabulação na linha que continua": "name: a\n  b\tc\n",
    "tabulação no recuo da linha que continua": "name: a\n\tb\n",
    "tabulação antes do valor no mapa aninhado": "name: a\nmetadata:\n  v: \t1\n",
    "tabulação no fim do valor no mapa aninhado": "name: a\nmetadata:\n  v: a\t\n",
    "tabulação no recuo do mapa aninhado": "name: a\nmetadata:\n\tv: a\n",
    "tabulação depois do recuo do mapa aninhado": "name: a\nmetadata:\n  \tv: a\n",
    "bloco vazio": "name: >\nb: 1\n",
    "bloco só com linha em branco": "name: |\n  \n",
    "tabulação depois dos dois-pontos no mapa aninhado": "name: a\nmetadata:\n  v:\ta\n",
    "tabulação antes de um comentário solto": "name: a\n\t# nota\ndescription: b\n",
    # O valor que é só um comentário é vazio, e o que começa por sinal de fecho é erro.
    "valor que é só comentário": "name: a\ndescription: # a fazer\n",
    "valor que é só comentário, colado": "name: a\ndescription: #x\n",
    "comentário no mapa aninhado": "name: a\nmetadata:\n  v: # a fazer\n  w: 1\n",
    "valor que começa por colchete de fecho": "name: ]\n",
    "valor que começa por chave de fecho": "name: }a\n",
    "valor que começa por vírgula": "name: , a\n",
    "sinal de fecho no mapa aninhado": "name: a\nmetadata:\n  v: ]\n",
    "sinal de fecho no meio do valor": "name: a] b} c, d\n",
    "comentário e depois o valor continua": "name: a # nota\n  mais\n",
    "aspas, comentário e depois continua": "name: 'a' # nota\n  mais\n",
    "bloco dobrado na última linha, sem quebra": "name: a\ndescription: >\n  Faz isto.",
    "bloco literal na última linha, sem quebra": "name: a\ndescription: |\n  Faz isto.",
    "fim de linha do Windows": "name: a\r\ndescription: Faz.\r\n",
}

# Fora do leitor de reserva: ele devolve None (a skill reprova e a pessoa põe aspas), e o
# PyYAML lê. Ficam aqui para a diferença ser sabida e não crescer.
SO_O_PYYAML_LE = {
    "bloco com recuo declarado": "description: >2\n   a\n",
    "data e hora": "name: 2026-01-15 10:00:00\n",
    "base sessenta": "name: 12:30\n",
    "comentário colado às aspas": "name: 'a'#nota\n",
    "valor que começa na linha seguinte": "name:\n  a\n",
    "comentário e o valor na linha seguinte": "name: # nota\n  a\n",
    "tabulação nas aspas que continuam": 'name: "a\n  \tb"\n',
}


@pytest.mark.parametrize("bruto", SO_O_PYYAML_LE.values(), ids=SO_O_PYYAML_LE.keys())
def test_yaml_simples_recusa_o_que_nao_sabe_ler(bruto: str) -> None:
    assert comum.yaml_simples(bruto) is None
    assert _com_pyyaml(bruto) is not None


def test_ler_yaml_nao_quebra_com_data_que_nao_existe(monkeypatch: pytest.MonkeyPatch) -> None:
    """O PyYAML levanta ValueError, e não erro de YAML, para a data impossível."""
    assert comum.ler_yaml("name: 2026-02-30\n") is None
    monkeypatch.setitem(sys.modules, "yaml", None)
    assert comum.ler_yaml("name: 2026-02-30\n") is None


def _com_pyyaml(bruto: str) -> dict[str, object] | None:
    yaml = pytest.importorskip("yaml")
    try:
        dados = yaml.safe_load(bruto)
    except yaml.YAMLError:
        return None
    return dados if isinstance(dados, dict) else None


@pytest.mark.parametrize("bruto", CABECALHOS.values(), ids=CABECALHOS.keys())
def test_yaml_simples_da_o_mesmo_resultado_do_pyyaml(bruto: str) -> None:
    assert comum.yaml_simples(bruto) == _com_pyyaml(bruto)


@pytest.mark.parametrize("bruto", CABECALHOS.values(), ids=CABECALHOS.keys())
def test_ler_yaml_da_o_mesmo_resultado_com_e_sem_o_pyyaml(
    bruto: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    esperado = _com_pyyaml(bruto)
    assert comum.ler_yaml(bruto) == esperado
    monkeypatch.setitem(sys.modules, "yaml", None)  # faz `import yaml` falhar
    assert comum.ler_yaml(bruto) == esperado


def test_ler_yaml_sem_o_pyyaml_usa_o_leitor_de_reserva(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "yaml", None)
    chamadas = []
    monkeypatch.setattr(comum, "yaml_simples", lambda bruto: chamadas.append(bruto) or {"k": "v"})
    assert comum.ler_yaml("name: a\n") == {"k": "v"}
    assert chamadas == ["name: a\n"]


def test_yaml_simples_le_os_valores_do_cabecalho() -> None:
    bruto = (
        "name: a\n"
        "description: >-\n"
        "  Faz isto\n"
        "  e aquilo.\n"
        "\n"
        "  Use quando X.\n"
        "metadata:\n"
        "  origem: modelo\n"
        '  versao: "1.0"\n'
        "license: MIT\n"
    )
    assert comum.yaml_simples(bruto) == {
        "name": "a",
        "description": "Faz isto e aquilo.\nUse quando X.",
        "metadata": {"origem": "modelo", "versao": "1.0"},
        "license": "MIT",
    }


@pytest.mark.parametrize(
    "bruto",
    [
        "name: a\nallowed-tools: [ler, escrever]\n",  # lista em linha
        "name: a\nmetadata: {origem: modelo}\n",  # mapa em linha
        "name: a\nmetadata:\n  - um\n  - dois\n",  # lista em bloco
        "name: &ancora a\n",
        "  name: a\n",  # recuo no topo
    ],
)
def test_yaml_simples_devolve_none_para_o_que_nao_entende(bruto: str) -> None:
    """O leitor de reserva é mais estreito que o PyYAML, e avisa em vez de adivinhar."""
    assert comum.yaml_simples(bruto) is None


def test_yaml_simples_nao_achata_mapa_de_dois_niveis() -> None:
    bruto = "name: a\nmetadata:\n  autor:\n    nome: Pessoa de Teste\n"
    assert comum.yaml_simples(bruto) in (None, _com_pyyaml(bruto))


# --------------------------------------------------------------------------
# Markdown: comentários, código, links
# --------------------------------------------------------------------------


def test_sem_comentarios_mantem_o_numero_das_linhas() -> None:
    texto = "a <!-- b --> c\n<!-- d\ne\n-->f\n<!-- aberto\n"
    limpo = comum.sem_comentarios(texto)
    assert limpo == "a            c\n      \n \n   f\n<!-- aberto\n"
    assert len(limpo) == len(texto)


def test_linhas_fora_de_codigo() -> None:
    texto = (
        "um `código` aqui\n"  # 1
        "```python\n"  # 2
        "dentro = 1\n"  # 3
        "```\n"  # 4
        "dois <!-- some --> fim\n"  # 5
        "   ~~~\n"  # 6
        "```\n"  # 7: crase dentro de bloco de til não fecha
        "~~~\n"  # 8
        "três\n"  # 9
    )
    assert comum.linhas_fora_de_codigo(texto) == [
        (1, "um `` aqui"),
        (5, "dois               fim"),
        (9, "três"),
        (10, ""),
    ]


def test_linhas_fora_de_codigo_com_bloco_que_nao_fecha() -> None:
    assert comum.linhas_fora_de_codigo("antes\n```text\ndentro\nainda dentro") == [(1, "antes")]


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("[a](a.md)", [(1, "a.md")]),
        ("x\n\nveja [a](a.md) e [b](../b.md#parte).", [(3, "a.md"), (3, "../b.md#parte")]),
        ("![figura](figuras/f.png)", [(1, "figuras/f.png")]),
        ('[a](a.md "título")', [(1, "a.md")]),
        ("[a]( a.md )", [(1, "a.md")]),
        ("[a](<a.md>)", [(1, "a.md")]),
        ("[`código`](a.md)", [(1, "a.md")]),
        ("[a](#secao) [b](https://example.com/x) [c](mailto:pessoa@example.com)", None),
        ("`[a](a.md)`", []),
        ("```markdown\n[a](a.md)\n```\nfim", []),
        ("`<!--` não abre comentário: [a](a.md) -->", [(1, "a.md")]),
        ("~~~\n[a](a.md)\n~~~\n[b](b.md)", [(4, "b.md")]),
        ("<!-- [a](a.md) -->", []),
        ("<!--\n[a](a.md)\n-->\n[b](b.md)", [(4, "b.md")]),
        ("[sem alvo]() e [referência][ref]", []),
        ("texto com (parênteses) e [colchetes] soltos", []),
    ],
)
def test_links_markdown(texto: str, esperado: list[tuple[int, str]] | None) -> None:
    if esperado is None:  # o alvo vem como está escrito: quem separa o externo é `alvo_local`
        esperado = [(1, "#secao"), (1, "https://example.com/x"), (1, "mailto:pessoa@example.com")]
    assert comum.links_markdown(texto) == esperado


BLOCO_DENTRO_DE_BLOCO = """\
[antes](antes.md)

````markdown
## Dentro do exemplo

```bash
uv run python tools/exemplo.py  # [no exemplo](exemplo.md)
```
````

## Depois

[depois](depois.md)
"""


def test_links_markdown_ignora_bloco_dentro_de_bloco() -> None:
    assert comum.links_markdown(BLOCO_DENTRO_DE_BLOCO) == [(1, "antes.md"), (13, "depois.md")]
    assert list(comum.secoes(BLOCO_DENTRO_DE_BLOCO)) == ["Depois"]


def test_cerca_com_texto_depois_nao_fecha_o_bloco() -> None:
    texto = "```text\ndentro\n```bash\n[ainda dentro](a.md)\n```\n[fora](b.md)\n"
    assert comum.links_markdown(texto) == [(6, "b.md")]


@pytest.mark.parametrize("texto", ["```text\n[a](a.md)\n```", "```text\nbloco que não fecha\n"])
def test_linhas_fora_de_codigo_com_o_texto_todo_em_bloco(texto: str) -> None:
    assert comum.linhas_fora_de_codigo(texto) == []
    assert comum.links_markdown(texto) == []


@pytest.mark.parametrize(
    ("alvo", "esperado"),
    [
        ("arquivo.md", "arquivo.md"),
        ("../pasta/arquivo.md#secao", "../pasta/arquivo.md"),
        ("arquivo.md?consulta=1#secao", "arquivo.md"),
        ("um%20nome.md", "um nome.md"),
        ("docs/a:b.md", "docs/a:b.md"),
        ("/da/raiz.md", "/da/raiz.md"),
        ("#so-ancora", ""),
        ("https://example.com/a.md", None),
        ("mailto:pessoa@example.com", None),
        ("file:///home/pessoa/a.md", None),
        ("//example.com/a.md", None),
    ],
)
def test_alvo_local(alvo: str, esperado: str | None) -> None:
    assert comum.alvo_local(alvo) == esperado


# --------------------------------------------------------------------------
# Seções e campos
# --------------------------------------------------------------------------

DOCUMENTO = """\
# ADR 0001: Título

- **Status:** Proposta
- **Data:** 2026-01-15
- **Sessão:** [2026-01-15-01](../sessoes/2026-01-15-01-tema.md)
- **Vazio:**
-  **Torto:** dois espaços não contam

Texto antes da primeira seção.

## Contexto

Primeiro parágrafo.

### Subtítulo fica dentro

- **Status:** dentro de seção não é campo

## Decisão  \n
```text
## isto é código
```

## Vazia
"""


def test_secoes() -> None:
    assert comum.secoes(DOCUMENTO) == {
        "Contexto": (
            "Primeiro parágrafo.\n\n### Subtítulo fica dentro\n\n"
            "- **Status:** dentro de seção não é campo"
        ),
        "Decisão": "```text\n## isto é código\n```",
        "Vazia": "",
    }


def test_secoes_sem_secao_e_com_titulo_repetido() -> None:
    assert comum.secoes("# Só o título\n\ntexto\n") == {}
    assert comum.secoes("## A\num\n## A\ndois\n") == {"A": "dois"}  # vale a última


def test_campos_le_so_o_cabecalho() -> None:
    assert comum.campos(DOCUMENTO) == {
        "Status": "Proposta",
        "Data": "2026-01-15",
        "Sessão": "[2026-01-15-01](../sessoes/2026-01-15-01-tema.md)",
        "Vazio": "",
    }


def test_trocar_campo_muda_so_a_linha_do_campo() -> None:
    novo = comum.trocar_campo(DOCUMENTO, "Status", "Aceita")
    antes, depois = DOCUMENTO.split("\n"), novo.split("\n")
    assert [n for n, (a, d) in enumerate(zip(antes, depois, strict=True), start=1) if a != d] == [3]
    assert depois[2] == "- **Status:** Aceita"
    assert comum.campos(novo)["Status"] == "Aceita"
    assert comum.trocar_campo(DOCUMENTO, "Vazio", "cheio").split("\n")[5] == "- **Vazio:** cheio"


def test_campo_repetido_le_e_troca_a_mesma_linha() -> None:
    """Com duas linhas `Status`, `campos` e `trocar_campo` valem para a primeira."""
    texto = "# T\n\n- **Status:** Proposta\n- **Status:** Aceita\n\n## Seção\n"
    assert comum.campos(texto)["Status"] == "Proposta"
    novo = comum.trocar_campo(texto, "Status", "Revogada")
    assert novo.split("\n")[2:4] == ["- **Status:** Revogada", "- **Status:** Aceita"]
    assert comum.campos(novo)["Status"] == "Revogada"


def test_campos_repetidos_aponta_as_linhas() -> None:
    texto = (
        "# T\n\n- **Status:** Proposta\n- **Data:** 2026-01-15\n- **Status:** Aceita\n"
        "\n## Seção\n\n- **Data:** depois da seção não conta\n"
    )
    assert comum.campos_repetidos(texto) == {"Status": [3, 5]}
    assert comum.campos_repetidos(DOCUMENTO) == {}


@pytest.mark.parametrize("nome", ["Inexistente", "Torto", "status"])
def test_trocar_campo_recusa_campo_que_nao_esta_no_cabecalho(nome: str) -> None:
    with pytest.raises(ErroDeUso, match=f"o campo '{nome}' não está no cabeçalho"):
        comum.trocar_campo(DOCUMENTO, nome, "x")


def test_trocar_campo_nao_mexe_depois_da_primeira_secao() -> None:
    texto = "# T\n\n## Seção\n\n- **Status:** dentro\n"
    with pytest.raises(ErroDeUso):
        comum.trocar_campo(texto, "Status", "x")


# --------------------------------------------------------------------------
# Os modelos e as constantes andam juntos
# --------------------------------------------------------------------------


def test_modelo_do_log_tem_as_secoes_e_os_campos_esperados() -> None:
    texto = (RAIZ / comum.MODELO_LOG).read_text(encoding="utf-8")
    assert list(comum.secoes(texto)) == comum.SECOES_DO_LOG
    assert comum.campos(texto)["Situação"] == "aberta"
    assert set(comum.campos(texto)) >= {"Data", "Ramo", "Commit base", "Log anterior"}
    assert comum.MARCADOR in texto
    titulo = texto.split("\n", 1)[0].replace("{{ID}}", "2026-01-15-01").replace("{{TITULO}}", "T")
    assert comum.RE_TITULO_LOG.match(titulo)


def test_modelo_da_adr_tem_as_secoes_e_os_campos_esperados() -> None:
    texto = (RAIZ / comum.MODELO_ADR).read_text(encoding="utf-8")
    assert list(comum.secoes(texto)) == comum.SECOES_DA_ADR
    assert comum.campos(texto)["Status"] == comum.STATUS_PROPOSTA
    assert comum.MARCADOR in texto
    assert comum.RE_TITULO_ADR.match(texto.split("\n", 1)[0].replace("NNNN", "0001"))


@pytest.mark.parametrize("indice", [comum.INDICE_ADR, comum.INDICE_SESSOES])
def test_indices_tem_os_marcadores_da_tabela_gerada(indice: str) -> None:
    linhas = (RAIZ / indice).read_text(encoding="utf-8").split("\n")
    assert linhas.count(comum.INDICE_INICIO) == linhas.count(comum.INDICE_FIM) == 1
    assert linhas.index(comum.INDICE_INICIO) < linhas.index(comum.INDICE_FIM)


@pytest.mark.parametrize(
    ("expressao", "aceita", "recusa"),
    [
        (
            comum.RE_ARQUIVO_LOG,
            ["2026-01-15-01-tema.md", "2026-12-31-10-um-tema-2.md"],
            ["2026-01-15-tema.md", "2026-01-15-01.md", "2026-01-15-01-Tema.md", "ESTADO.md"],
        ),
        (
            comum.RE_ARQUIVO_ADR,
            ["0001-registrar-decisoes.md", "0123-a.md"],
            ["1-a.md", "00001-a.md", "0001-A.md", "0001-a_b.md", "0001-.md", "template.md"],
        ),
        (
            comum.RE_STATUS_REVOGADA,
            ["Revogada pela [ADR 0009](0009-nova.md)"],
            ["Revogada", "Revogada pela ADR 0009", "Revogada pela [ADR 9](0009-nova.md)"],
        ),
        (comum.RE_TEMA, ["tema", "um-tema-2"], ["Tema", "um_tema", "-tema", "tema-", "a--b", ""]),
        (comum.RE_NOME_SKILL, ["ler-pdf", "uv"], ["Ler-PDF", "ler_pdf", "-pdf", "pdf-", "a--b"]),
    ],
)
def test_expressoes_de_formato(expressao, aceita: list[str], recusa: list[str]) -> None:
    assert all(expressao.match(texto) for texto in aceita)
    assert not any(expressao.match(texto) for texto in recusa)


# --------------------------------------------------------------------------
# Logs de sessão e ADRs
# --------------------------------------------------------------------------


def escrever_log(
    raiz: Path, nome: str, situacao: str = "encerrada", ramo: str = "sessao/x", titulo_id: str = ""
) -> None:
    identificador = titulo_id or nome[:13]
    escrever(
        raiz,
        f"{comum.PASTA_SESSOES}/{nome}",
        f"# Sessão {identificador}: Título de {nome[14:-3]}\n\n- **Data:** {nome[:10]}\n"
        f"- **Situação:** {situacao}\n- **Ramo:** `{ramo}`\n\n## Pedidos\n\n- **Dentro:** não\n",
    )


def test_logs_de_sessao_sem_a_pasta(tmp_path: Path) -> None:
    assert comum.logs_de_sessao(tmp_path) == []
    assert comum.adrs(tmp_path) == []
    assert comum.sessao_aberta(tmp_path) is None


def test_logs_de_sessao_le_os_arquivos_com_nome_de_log(tmp_path: Path) -> None:
    escrever_log(tmp_path, "2026-01-16-01-segundo.md", situacao="aberta", ramo="sessao/b")
    escrever_log(tmp_path, "2026-01-15-02-primeiro-tema.md")
    escrever_log(tmp_path, "2026-01-15-10-id-trocado.md", titulo_id="2026-01-15-11")
    for nome in (
        "README.md",
        "ESTADO.md",
        "template.md",
        "2026-01-15-03-Maiuscula.md",
        "notas.txt",
    ):
        escrever(tmp_path, f"{comum.PASTA_SESSOES}/{nome}", "# Outro arquivo\n")
    (tmp_path / comum.PASTA_SESSOES / "2026-01-17-01-pasta.md").mkdir()

    logs = comum.logs_de_sessao(tmp_path)

    assert [(log.id, log.tema, log.titulo) for log in logs] == [
        ("2026-01-15-02", "primeiro-tema", "Título de primeiro-tema"),
        ("2026-01-15-10", "id-trocado", ""),  # o título só vale com o ID do nome
        ("2026-01-16-01", "segundo", "Título de segundo"),
    ]
    assert [(log.situacao, log.encerrado) for log in logs] == [
        ("encerrada", True),
        ("encerrada", True),
        ("aberta", False),
    ]
    assert logs[0].caminho == Path("docs/sessoes/2026-01-15-02-primeiro-tema.md")
    assert logs[0].campos == {"Data": "2026-01-15", "Situação": "encerrada", "Ramo": "`sessao/x`"}
    assert logs[0].texto.startswith("# Sessão 2026-01-15-02: ")


def test_adrs_le_os_arquivos_com_nome_de_adr(tmp_path: Path) -> None:
    pasta = comum.PASTA_ADR
    escrever(
        tmp_path,
        f"{pasta}/0002-nova.md",
        "# ADR 0002: Nova\n\n- **Status:** Aceita\n- **Data:** 2026-01-15\n\n## Contexto\n",
    )
    escrever(
        tmp_path,
        f"{pasta}/0001-antiga.md",
        "# ADR 0001: Antiga\n\n- **Status:** Revogada pela [ADR 0002](0002-nova.md)\n",
    )
    escrever(
        tmp_path, f"{pasta}/0003-titulo-trocado.md", "# ADR 0007: Outra\n\n- **Status:** Proposta\n"
    )
    for nome in ("README.md", "template.md", "3-curto.md", "0004-Maiuscula.md"):
        escrever(tmp_path, f"{pasta}/{nome}", "# ADR 0004: Não conta\n")

    lista = comum.adrs(tmp_path)

    assert [(adr.numero, adr.slug, adr.titulo) for adr in lista] == [
        (1, "antiga", "Antiga"),
        (2, "nova", "Nova"),
        (3, "titulo-trocado", ""),  # o título só vale com o número do nome
    ]
    assert [(adr.status, adr.aceita, adr.revogada_pela) for adr in lista] == [
        ("Revogada pela [ADR 0002](0002-nova.md)", False, 2),
        ("Aceita", True, None),
        ("Proposta", False, None),
    ]
    assert [adr.data for adr in lista] == ["", "2026-01-15", ""]
    assert lista[1].caminho == Path("docs/adr/0002-nova.md")


def test_sessao_aberta_e_o_unico_log_aberto(tmp_path: Path) -> None:
    escrever_log(tmp_path, "2026-01-15-01-fechada.md")
    assert comum.sessao_aberta(tmp_path) is None
    escrever_log(tmp_path, "2026-01-16-01-aberta.md", situacao="aberta", ramo="sessao/outro")
    assert comum.sessao_aberta(tmp_path).id == "2026-01-16-01"


def test_sessao_aberta_escolhe_o_log_do_ramo_atual(repo: Path) -> None:
    escrever_log(repo, "2026-01-15-01-um.md", situacao="aberta", ramo="sessao/um")
    escrever_log(repo, "2026-01-15-02-dois.md", situacao="aberta", ramo="sessao/dois")
    assert comum.sessao_aberta(repo) is None  # dois abertos e nenhum é do ramo main

    git(repo, "switch", "--quiet", "-c", "sessao/dois")
    assert comum.sessao_aberta(repo).id == "2026-01-15-02"

    escrever_log(repo, "2026-01-15-03-tres.md", situacao="aberta", ramo="sessao/dois")
    assert comum.sessao_aberta(repo) is None  # dois logs abertos citam o mesmo ramo


def test_sessao_aberta_nao_escolhe_log_encerrado_do_ramo(repo: Path) -> None:
    escrever_log(repo, "2026-01-15-01-um.md", situacao="encerrada", ramo="main")
    escrever_log(repo, "2026-01-15-02-dois.md", situacao="aberta", ramo="sessao/dois")
    assert comum.sessao_aberta(repo).id == "2026-01-15-02"


# --------------------------------------------------------------------------
# Git e arquivos
# --------------------------------------------------------------------------


def test_git_devolve_a_saida_e_transforma_falha_em_erro_de_uso(repo: Path) -> None:
    assert comum.git("branch", "--show-current", raiz=repo) == "main"
    with pytest.raises(ErroDeUso, match="`git rev-parse ramo-que-nao-existe` falhou"):
        comum.git("rev-parse", "ramo-que-nao-existe", raiz=repo)
    assert comum.git("rev-parse", "--verify", "--quiet", "nada", raiz=repo, conferir=False) == ""


def test_ramo_atual_e_arvore_limpa(repo: Path, tmp_path: Path) -> None:
    assert comum.eh_repositorio_git(repo)
    assert comum.ramo_atual(repo) == "main"
    assert comum.arvore_limpa(repo)
    escrever(repo, "novo.md", "x\n")
    assert not comum.arvore_limpa(repo)

    git(repo, "switch", "--quiet", "--detach")
    assert comum.ramo_atual(repo) == ""  # HEAD solto

    fora = tmp_path / "sem-git"
    fora.mkdir()
    assert not comum.eh_repositorio_git(fora)
    assert comum.ramo_atual(fora) == ""


def criar_link(link: Path, destino: Path | str, pasta: bool = False) -> None:
    try:
        link.symlink_to(destino, target_is_directory=pasta)
    except (OSError, NotImplementedError):
        pytest.skip("o sistema não deixa criar link simbólico")


def test_arquivos_do_repositorio_com_git(repo: Path) -> None:
    for caminho in ("b.md", "pasta/sub/a.md", "ação.md", "apagado.md", ".oculto/c.md"):
        escrever(repo, caminho, "x\n")
    escrever(repo, ".gitignore", "ignorada/\n*.log\n")
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", "chore: arquivos de teste")
    escrever(repo, "novo.md", "ainda sem commit\n")
    escrever(repo, "ignorada/x.md", "x\n")
    escrever(repo, "saida.log", "x\n")
    (repo / "apagado.md").unlink()  # apagado do disco, ainda no índice do git
    (repo / "pasta/vazia").mkdir()

    arquivos = comum.arquivos_do_repositorio(repo)

    assert [caminho.as_posix() for caminho in arquivos] == [
        ".gitignore",
        ".oculto/c.md",
        "ação.md",
        "b.md",
        "novo.md",
        "pasta/sub/a.md",
    ]
    assert not any(caminho.is_absolute() for caminho in arquivos)


def test_arquivos_do_repositorio_sem_links_simbolicos(repo: Path) -> None:
    escrever(repo, "pasta/a.md", "x\n")
    escrever(repo, "b.md", "x\n")
    criar_link(repo / "atalho-de-pasta", "pasta", pasta=True)
    criar_link(repo / "atalho.md", "b.md")
    criar_link(repo / "pasta/atalho-interno.md", "a.md")
    esperado = ["b.md", "pasta/a.md"]
    assert [p.as_posix() for p in comum.arquivos_do_repositorio(repo)] == esperado
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", "chore: links de teste")
    assert [p.as_posix() for p in comum.arquivos_do_repositorio(repo)] == esperado


def test_arquivos_do_repositorio_sem_git(tmp_path: Path) -> None:
    raiz = tmp_path / "sem-git"
    for caminho in (
        "a.md",
        "pasta/b.md",
        ".agents/skills/x/SKILL.md",
        ".venv/lib/x.py",
        "pasta/__pycache__/x.pyc",
        ".pytest_cache/x",
        ".ruff_cache/x",
        ".git/config",
    ):
        escrever(raiz, caminho, "x\n")
    (raiz / "vazia").mkdir()
    assert [p.as_posix() for p in comum.arquivos_do_repositorio(raiz)] == [
        ".agents/skills/x/SKILL.md",
        "a.md",
        "pasta/b.md",
    ]
    criar_link(raiz / "atalho", "pasta", pasta=True)
    criar_link(raiz / "atalho.md", "a.md")
    assert len(comum.arquivos_do_repositorio(raiz)) == 3


def test_arquivos_do_repositorio_com_a_raiz_por_link_simbolico(tmp_path: Path) -> None:
    escrever(tmp_path, "de-verdade/a.md", "x\n")
    criar_link(tmp_path / "atalho", "de-verdade", pasta=True)
    assert [p.as_posix() for p in comum.arquivos_do_repositorio(tmp_path / "atalho")] == ["a.md"]


def arquivo_de_nome_fora_do_utf8(raiz: Path) -> bytes:
    """Cria docs/relat<ó em Latin-1>rio.md e devolve o nome em bytes, relativo à raiz.

    Pula o teste no sistema de arquivos que não aceita nome fora do UTF-8.
    """
    relativo = b"docs/relat\xf3rio.md"
    (raiz / "docs").mkdir(exist_ok=True)
    try:
        with open(os.path.join(os.fsencode(raiz), relativo), "wb") as arquivo:
            arquivo.write(b"x\n")
    except (OSError, UnicodeError):
        pytest.skip("este sistema de arquivos não aceita nome fora do UTF-8")
    return relativo


@pytest.mark.parametrize("com_git", [True, False], ids=["com-git", "sem-git"])
def test_arquivos_do_repositorio_traz_o_nome_que_nao_e_utf8(tmp_path: Path, com_git: bool) -> None:
    """O arquivo de nome em outra codificação não some das verificações."""
    raiz = tmp_path / "raiz"
    raiz.mkdir()
    if com_git:
        git(raiz, "init", "--quiet")
    escrever(raiz, "docs/ação.md", "x\n")
    relativo = arquivo_de_nome_fora_do_utf8(raiz)

    arquivos = comum.arquivos_do_repositorio(raiz)

    assert sorted(os.fsencode(caminho.as_posix()) for caminho in arquivos) == sorted(
        [relativo, "docs/ação.md".encode()]
    )
    assert all((raiz / caminho).is_file() for caminho in arquivos)
    ctx = Contexto(raiz=raiz)
    assert [ctx.texto(caminho) for caminho in ctx.arquivos()] == ["x\n", "x\n"]


def test_ler_texto_tira_a_marca_de_ordem_dos_bytes(tmp_path: Path) -> None:
    """O arquivo gravado com a marca (BOM) no começo é lido como os outros."""
    marca = b"\xef\xbb\xbf"
    skill = tmp_path / "SKILL.md"
    skill.write_bytes(marca + "---\nname: a\n---\n\n# Título\n".encode())
    assert comum.ler_texto(skill) == "---\nname: a\n---\n\n# Título\n"
    assert comum.frontmatter(comum.ler_texto(skill) or "")[0] == {"name": "a"}

    adr = tmp_path / "docs/adr/0001-guardar-em-texto.md"
    adr.parent.mkdir(parents=True)
    adr.write_bytes(marca + b"# ADR 0001: Guardar em texto\n\n- **Status:** Aceita\n")
    [lida] = comum.adrs(tmp_path)
    assert (lida.titulo, lida.status) == ("Guardar em texto", "Aceita")

    sem_marca = tmp_path / "a.md"
    sem_marca.write_bytes("ação\n".encode())
    assert comum.ler_texto(sem_marca) == "ação\n"


def test_sem_o_git_instalado_as_ferramentas_dizem_o_que_falta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    escrever(tmp_path, "raiz/docs/a.md", "x\n")
    vazia = tmp_path / "sem-programas"
    vazia.mkdir()
    monkeypatch.setenv("PATH", str(vazia))
    raiz = tmp_path / "raiz"

    assert comum.eh_repositorio_git(raiz) is False
    assert comum.ramo_atual(raiz) == ""
    assert [p.as_posix() for p in comum.arquivos_do_repositorio(raiz)] == ["docs/a.md"]
    with pytest.raises(ErroDeUso, match="o git não está instalado"):
        comum.git("status", raiz=raiz)
    with pytest.raises(ErroDeUso, match="o git não está instalado"):
        comum.git("status", raiz=raiz, conferir=False)


def test_base_existe_separa_a_base_que_falta_do_git_que_falta(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert comum.base_existe("main", repo) is True
    assert comum.base_existe("origin/nao-existe", repo) is False
    alvo = tmp_path / "injetado"
    assert comum.base_existe(f"--output={alvo}", repo) is False
    assert not list(tmp_path.glob("injetado*"))
    vazia = tmp_path / "sem-programas"
    vazia.mkdir()
    monkeypatch.setenv("PATH", str(vazia))
    with pytest.raises(comum.GitAusente, match="o git não está instalado"):
        comum.base_existe("main", repo)


def test_ler_texto_e_gravar_texto(tmp_path: Path) -> None:
    arquivo = tmp_path / "pasta" / "nova" / "texto.md"
    comum.gravar_texto(arquivo, "ação\nlinha 2\n")
    assert arquivo.read_bytes() == "ação\nlinha 2\n".encode()  # UTF-8 e LF em qualquer sistema
    assert comum.ler_texto(arquivo) == "ação\nlinha 2\n"

    binario = tmp_path / "figura.png"
    binario.write_bytes(b"\x89PNG\r\n\xff\xfe")
    assert comum.ler_texto(binario) is None

    com_crlf = tmp_path / "crlf.md"
    com_crlf.write_bytes(b"a\r\nb\r\n")
    assert comum.ler_texto(com_crlf) == "a\r\nb\r\n"  # lê como está, sem converter


# --------------------------------------------------------------------------
# Contrato das verificações
# --------------------------------------------------------------------------


def test_achado_diz_onde() -> None:
    assert Achado(REPROVOU, "links", "docs/a.md", "m", 12).onde() == "docs/a.md:12"
    assert Achado(AVISO, "links", "docs/a.md", "m").onde() == "docs/a.md"
    assert Achado(REPROVOU, "estrutura", "", "m").onde() == "(repositório)"
    assert Achado(REPROVOU, "x", "a.md", "m").conserto == ""
    with pytest.raises(AttributeError):
        Achado(REPROVOU, "x", "a.md", "m").nivel = AVISO  # type: ignore[misc]


def test_ler_excecoes(tmp_path: Path) -> None:
    arquivo = escrever(
        tmp_path,
        "excecoes.txt",
        "# comentário | com barra\n"  # 1
        "\n"  # 2
        "docs/a.md:b.md | o link vale depois de copiado\n"  # 3
        "sem motivo\n"  # 4
        "com barra e sem motivo |   \n"  # 5
        "  | motivo sem chave\n"  # 6
        "   chave com espaços   |   motivo com | barra   \n"  # 7
        "docs/a.md:b.md | o último motivo vale\n",  # 8
    )
    assert comum.ler_excecoes(arquivo) == (
        {"docs/a.md:b.md": "o último motivo vale", "chave com espaços": "motivo com | barra"},
        [4, 5, 6],
    )


def test_ler_excecoes_sem_o_arquivo(tmp_path: Path) -> None:
    assert comum.ler_excecoes(tmp_path / "nao-existe.txt") == ({}, [])


def test_contexto_le_a_configuracao_os_arquivos_e_as_excecoes(tmp_path: Path) -> None:
    escrever(tmp_path, "pyproject.toml", "[tool.modelo]\nskill_max_linhas = 3\n")
    escrever(tmp_path, "docs/a.md", "texto\n")
    escrever(tmp_path, "tools/excecoes/links.txt", "docs/a.md:b.md | motivo\nsem motivo\n")
    (tmp_path / "figura.png").write_bytes(b"\xff\xfe")

    ctx = Contexto(raiz=tmp_path, base="origin/main")

    assert (ctx.base, ctx.config["skill_max_linhas"]) == ("origin/main", 3)
    assert Contexto(raiz=tmp_path, config={"minha": 1}).config == {"minha": 1}
    assert Contexto(raiz=tmp_path).base is None
    assert [p.as_posix() for p in ctx.arquivos()] == [
        "docs/a.md",
        "figura.png",
        "pyproject.toml",
        "tools/excecoes/links.txt",
    ]
    assert ctx.texto("docs/a.md") == ctx.texto(Path("docs/a.md")) == "texto\n"
    assert ctx.texto("figura.png") is None  # binário
    assert ctx.texto("nao-existe.md") is None
    assert ctx.excecoes("links") == {"docs/a.md:b.md": "motivo"}
    assert ctx.excecoes("sem-arquivo") == {}


def test_contexto_le_cada_arquivo_e_a_lista_uma_vez_so(tmp_path: Path) -> None:
    arquivo = escrever(tmp_path, "a.md", "antes\n")
    ctx = Contexto(raiz=tmp_path)
    assert (ctx.texto("a.md"), len(ctx.arquivos())) == ("antes\n", 1)
    arquivo.write_text("depois\n", encoding="utf-8")
    escrever(tmp_path, "b.md", "novo\n")
    assert (ctx.texto("a.md"), len(ctx.arquivos())) == ("antes\n", 1)
    assert ctx.arquivos() is ctx.arquivos()


def test_contexto_separa_as_copias_das_pontes(tmp_path: Path) -> None:
    """A pasta com `.ponte` fica fora da lista comum e dentro da lista com as cópias."""
    for caminho in ("docs/a.md", ".ferramenta/skills/x/SKILL.md", ".ferramenta/fora.md"):
        escrever(tmp_path, caminho, "texto\n")
    escrever(tmp_path, ".ferramenta/skills/.ponte", "cópia de .agents/skills\n")
    ctx = Contexto(raiz=tmp_path)

    sem_copias = [".ferramenta/fora.md", "docs/a.md"]
    todos = [
        ".ferramenta/fora.md",
        ".ferramenta/skills/.ponte",
        ".ferramenta/skills/x/SKILL.md",
        "docs/a.md",
    ]
    assert [p.as_posix() for p in ctx.arquivos()] == sem_copias
    assert [p.as_posix() for p in ctx.arquivos(com_copias=True)] == todos
    assert [p.as_posix() for p in ctx.arquivos()] == sem_copias  # um pedido não muda o outro

    visao = ctx.com_as_copias()
    assert [p.as_posix() for p in visao.arquivos()] == todos
    assert visao is ctx.com_as_copias(), "a visão é uma só: quem a recebe guarda nela o que leu"
    assert (visao.raiz, visao.base, visao.config) == (ctx.raiz, ctx.base, ctx.config)
    assert visao.com_as_copias() is visao
    # Os textos lidos por um servem ao outro.
    assert visao.texto("docs/a.md") == "texto\n"
    (tmp_path / "docs/a.md").write_text("depois\n", encoding="utf-8")
    assert ctx.texto("docs/a.md") == "texto\n"
