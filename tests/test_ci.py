"""Testes dos arquivos de .github/: o fluxo de integração contínua, a atualização
automática de dependências e o modelo de PR.

Os arquivos são conferidos por leitura. Os invariantes daqui são os que protegem
o repositório: permissão só de leitura, ações fixadas por hash e nada que venha
de fora escrito dentro de um comando.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest
from conftest import RAIZ

from tools import verificar
from tools.comum import PASTA_SESSOES, configuracao

yaml = pytest.importorskip("yaml", reason="o PyYAML lê os arquivos de .github/ nestes testes")

FLUXO = RAIZ / ".github" / "workflows" / "verificar.yml"
ATUALIZACOES = RAIZ / ".github" / "dependabot.yml"
MODELO_DE_PR = RAIZ / ".github" / "pull_request_template.md"
SISTEMAS = ["ubuntu-latest", "windows-latest", "macos-latest"]
VERIFICACOES_SEM_INSTALAR = "adrs,sessoes,indices,skills,links,estrutura,instrucoes,formato"


def _ler(arquivo: Path) -> dict:
    return yaml.safe_load(arquivo.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def fluxo() -> dict:
    dados = _ler(FLUXO)
    # No YAML 1.1, a chave `on` vira o booleano True.
    dados["gatilhos"] = dados.pop(True) if True in dados else dados.pop("on")
    return dados


def _passos(trabalho: dict) -> list[dict]:
    return trabalho["steps"]


def _comandos(trabalho: dict) -> list[str]:
    return [passo["run"].strip() for passo in _passos(trabalho) if "run" in passo]


def _todos_os_passos(fluxo: dict) -> list[tuple[str, dict]]:
    return [(nome, passo) for nome, t in fluxo["jobs"].items() for passo in _passos(t)]


# --------------------------------------------------------------------------
# O fluxo inteiro
# --------------------------------------------------------------------------


def test_roda_em_pr_em_envio_para_o_ramo_principal_e_a_mao(fluxo: dict) -> None:
    gatilhos = fluxo["gatilhos"]
    assert set(gatilhos) == {"pull_request", "push", "workflow_dispatch"}
    protegidos = configuracao(RAIZ)["ramos_protegidos"]
    assert gatilhos["push"] == {"branches": protegidos}, (
        "os ramos de `on.push.branches`, em .github/workflows/verificar.yml, têm de ser os de "
        f"`ramos_protegidos`, no pyproject.toml ({protegidos}). Quem mudou `ramos_protegidos` "
        "muda também o `branches:` do fluxo e a regra do servidor "
        "(docs/processo/proteger-o-ramo-principal.md)"
    )


def test_a_permissao_e_so_de_leitura(fluxo: dict) -> None:
    assert fluxo["permissions"] == {"contents": "read"}
    for nome, trabalho in fluxo["jobs"].items():
        assert "permissions" not in trabalho, f"o trabalho {nome} não pode ampliar a permissão"


def test_um_envio_novo_cancela_a_execucao_anterior(fluxo: dict) -> None:
    assert fluxo["concurrency"]["cancel-in-progress"] is True
    assert "github.ref" in fluxo["concurrency"]["group"]


def test_o_shell_padrao_e_o_bash(fluxo: dict) -> None:
    assert fluxo["defaults"] == {"run": {"shell": "bash"}}


def test_todo_trabalho_tem_tempo_maximo(fluxo: dict) -> None:
    for nome, trabalho in fluxo["jobs"].items():
        assert isinstance(trabalho.get("timeout-minutes"), int), f"{nome} sem timeout-minutes"


def test_toda_acao_e_fixada_por_hash_com_a_versao_no_comentario(fluxo: dict) -> None:
    usadas = [passo["uses"] for _, passo in _todos_os_passos(fluxo) if "uses" in passo]
    assert usadas, "o fluxo devia baixar o repositório com uma ação"
    for acao in usadas:
        assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", acao), f"{acao}: fixe pelo hash"
    linhas = [
        linha.strip()
        for linha in FLUXO.read_text(encoding="utf-8").split("\n")
        if linha.strip().startswith("uses:")
    ]
    assert len(linhas) == len(usadas)
    for linha in linhas:
        assert re.search(r"@[0-9a-f]{40}  # v\d+(\.\d+)*$", linha), f"falta a versão: {linha}"


def test_o_repositorio_e_baixado_sem_guardar_a_credencial(fluxo: dict) -> None:
    baixar = [
        p for _, p in _todos_os_passos(fluxo) if p.get("uses", "").startswith("actions/checkout@")
    ]
    assert len(baixar) == 2
    # Qualquer hash serve (a atualização automática troca o hash a cada versão nova). O
    # que importa é ser um hash, conferido em test_toda_acao_e_fixada_por_hash..., e o
    # mesmo nos dois trabalhos.
    assert len({passo["uses"] for passo in baixar}) == 1, "os dois trabalhos usam o mesmo hash"
    for passo in baixar:
        assert passo["with"]["persist-credentials"] is False
        assert passo["with"]["fetch-depth"] == 0, "as verificações com --base pedem o histórico"


def test_nenhuma_expressao_dentro_de_um_comando(fluxo: dict) -> None:
    """O que vem de fora (nome de ramo, título do PR) entra por variável de ambiente."""
    for nome, passo in _todos_os_passos(fluxo):
        assert "${{" not in passo.get("run", ""), (
            f"o trabalho {nome} tem uma expressão dentro de `run:` ({passo.get('name')}). "
            "Passe o valor por `env:` e use a variável no comando."
        )


def test_nenhum_segredo_e_usado(fluxo: dict) -> None:
    assert "secrets." not in FLUXO.read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# O trabalho principal: com o uv, em três sistemas
# --------------------------------------------------------------------------


def test_a_matriz_cobre_os_tres_sistemas_sem_parar_na_primeira_falha(fluxo: dict) -> None:
    trabalho = fluxo["jobs"]["verificar"]
    assert trabalho["strategy"]["fail-fast"] is False
    (sistemas,) = trabalho["strategy"]["matrix"].values()
    assert sistemas == SISTEMAS
    assert "matrix." in trabalho["runs-on"]


def test_a_versao_do_uv_mora_num_lugar_so(fluxo: dict) -> None:
    versao = fluxo["env"]["UV_VERSAO"]
    assert isinstance(versao, str) and re.fullmatch(r"\d+\.\d+\.\d+", versao)
    texto = FLUXO.read_text(encoding="utf-8")
    assert texto.count(versao) == 1, "a versão do uv só aparece em UV_VERSAO"
    assert 'pipx install "uv==${UV_VERSAO}"' in _comandos(fluxo["jobs"]["verificar"])


def test_a_versao_do_uv_atende_ao_pyproject(fluxo: dict) -> None:
    exigida = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["uv"]
    achou = re.fullmatch(r">=\s*(\d+(?:\.\d+)*)", exigida["required-version"])
    if not achou:
        pytest.skip(f"`required-version` não é um mínimo simples: {exigida['required-version']}")
    minimo = tuple(int(parte) for parte in achou.group(1).split("."))
    usada = tuple(int(parte) for parte in fluxo["env"]["UV_VERSAO"].split("."))
    assert usada >= minimo, "o uv do fluxo é mais velho que o `required-version` do pyproject.toml"


def test_os_passos_do_trabalho_principal(fluxo: dict) -> None:
    trabalho = fluxo["jobs"]["verificar"]
    assert _comandos(trabalho) == [
        'pipx install "uv==${UV_VERSAO}"',
        "uv sync --locked --all-groups",
        "uv run ruff check .",
        "uv run ruff format --check .",
        "uv run pytest",
        'uv run python tools/verificar.py --base "origin/${BASE}"',
        "uv run python tools/verificar.py",
    ]


def test_a_base_do_pr_entra_por_variavel_e_so_em_pr(fluxo: dict) -> None:
    passos = {p["run"].strip(): p for p in _passos(fluxo["jobs"]["verificar"]) if "run" in p}
    com_base = passos['uv run python tools/verificar.py --base "origin/${BASE}"']
    assert com_base["env"] == {"BASE": "${{ github.base_ref }}"}
    assert "github.event_name == 'pull_request'" in com_base["if"]
    sem_base = passos["uv run python tools/verificar.py"]
    assert "github.event_name != 'pull_request'" in sem_base["if"]


@pytest.mark.parametrize("trabalho", ["verificar", "sem-uv"])
def test_cada_conferencia_roda_mesmo_que_a_anterior_falhe(fluxo: dict, trabalho: str) -> None:
    conferencias = [
        passo
        for passo in _passos(fluxo["jobs"][trabalho])
        if re.search(r"ruff|pytest|verificar\.py", passo.get("run", ""))
    ]
    assert len(conferencias) >= 4
    for passo in conferencias:
        assert "!cancelled()" in passo.get("if", ""), f"{passo['name']}: falta `!cancelled()`"


# --------------------------------------------------------------------------
# O trabalho sem o uv
# --------------------------------------------------------------------------


def test_o_trabalho_sem_o_uv_nao_instala_nem_chama_o_uv(fluxo: dict) -> None:
    trabalho = fluxo["jobs"]["sem-uv"]
    assert trabalho["runs-on"] == "ubuntu-latest"
    for comando in _comandos(trabalho):
        assert not re.search(r"\buv\b", comando), f"o trabalho sem-uv chama o uv: {comando}"
        assert "pipx" not in comando


def test_os_passos_do_trabalho_sem_o_uv(fluxo: dict) -> None:
    comandos = _comandos(fluxo["jobs"]["sem-uv"])
    assert comandos == [
        "python3 tools/indices.py --conferir",
        f"python3 tools/verificar.py --so {VERIFICACOES_SEM_INSTALAR}",
        "python3 tools/ganchos.py instalar\npython3 tools/ganchos.py instalar --conferir",
        "python3 -m venv .venv\n.venv/bin/python -m pip install -r requirements-dev.txt",
        ".venv/bin/python -m ruff check .",
        ".venv/bin/python -m ruff format --check .",
        ".venv/bin/python -m pytest",
        ".venv/bin/python tools/verificar.py",
    ]


def test_as_verificacoes_do_trabalho_sem_o_uv_existem() -> None:
    existentes = {modulo.NOME for modulo in verificar.modulos()}
    faltam = sorted(set(VERIFICACOES_SEM_INSTALAR.split(",")) - existentes)
    arquivos = [RAIZ / "tools" / "verificacoes" / f"{nome}.py" for nome in faltam]
    if faltam and not all(arquivo.is_file() for arquivo in arquivos):
        pytest.skip(f"verificações ainda não escritas: {', '.join(faltam)}")
    assert not faltam, f"o fluxo pede verificações que não existem: {', '.join(faltam)}"


def test_o_arquivo_de_requisitos_do_trabalho_sem_o_uv_existe() -> None:
    assert (RAIZ / "requirements-dev.txt").is_file()


# --------------------------------------------------------------------------
# O portão
# --------------------------------------------------------------------------


def test_o_portao_espera_os_outros_trabalhos_e_roda_sempre(fluxo: dict) -> None:
    portao = fluxo["jobs"]["portao"]
    outros = sorted(set(fluxo["jobs"]) - {"portao"})
    assert sorted(portao["needs"]) == outros
    assert "always()" in portao["if"]
    (passo,) = _passos(portao)
    assert passo["env"] == {"RESULTADOS": "${{ join(needs.*.result, ' ') }}"}
    assert '!= "success"' in passo["run"] and "exit 1" in passo["run"]


def test_o_documento_da_regra_do_servidor_cita_o_nome_do_portao(fluxo: dict) -> None:
    """A pessoa marca esse resultado como obrigatório: o nome tem de ser o do fluxo."""
    documento = RAIZ / "docs" / "processo" / "proteger-o-ramo-principal.md"
    nome = fluxo["jobs"]["portao"]["name"]
    assert f"`{nome}`" in documento.read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# Atualização automática de dependências e modelo de PR
# --------------------------------------------------------------------------


def test_as_dependencias_sao_atualizadas_por_semana_e_em_grupo() -> None:
    dados = _ler(ATUALIZACOES)
    assert dados["version"] == 2
    por_ecossistema = {item["package-ecosystem"]: item for item in dados["updates"]}
    assert set(por_ecossistema) == {"uv", "github-actions"}
    tipos = configuracao(RAIZ)["tipos_de_commit"]
    for nome, item in por_ecossistema.items():
        assert item["directory"] == "/"
        assert item["schedule"] == {"interval": "weekly"}
        assert item["groups"], f"{nome}: as atualizações saem agrupadas num PR"
        prefixo = item["commit-message"]["prefix"]
        assert prefixo in tipos, (
            f"o `prefix` de `{nome}`, em .github/dependabot.yml, é `{prefixo}`, que não está em "
            f"`tipos_de_commit`, no pyproject.toml ({', '.join(tipos)}). Quem tirou o tipo da "
            "lista troca também o `prefix` por um tipo que ficou, ou devolve o tipo à lista"
        )


def test_o_modelo_de_pr_tem_as_secoes_e_as_instrucoes_em_comentario() -> None:
    texto = MODELO_DE_PR.read_text(encoding="utf-8")
    titulos = re.findall(r"^## (.+)$", texto, flags=re.MULTILINE)
    assert titulos == [
        "Objetivo",
        "O que foi feito",
        "O que ficou de fora",
        "Decisões",
        "Como verificar",
        "Log da sessão",
    ]
    assert not re.search(r"^# ", texto, flags=re.MULTILINE), "o título do PR já é o título"
    assert texto.count("<!--") == texto.count("-->") >= len(titulos)
    assert "**Verificado pela sessão**" in texto and "**Não verificado**" in texto
    assert PASTA_SESSOES in texto, "o modelo diz onde fica o log da sessão"
    for linha in texto.split("\n"):
        assert len(linha) <= 100, f"linha com mais de 100 colunas: {linha[:40]}..."
