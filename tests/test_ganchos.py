"""Testes dos ganchos do git (tools/ganchos.py) e do .pre-commit-config.yaml.

O pre-commit nunca é executado aqui: ele baixa da rede e mexe em .git. O arquivo
de configuração é conferido por leitura. Os ganchos são chamados pela função e,
num teste de ponta a ponta, pelo próprio git num repositório temporário.
"""

from __future__ import annotations

import io
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from conftest import RAIZ, escrever, git

from tools import ganchos
from tools.comum import PADROES
from tools.ganchos import (
    EXEMPLO,
    PRIMEIRA_LINHA_MAX,
    VARIAVEL_DA_REFERENCIA,
    linhas_da_mensagem,
    problema_do_ramo,
    problemas_da_mensagem,
    problemas_do_push,
    refs_do_envio,
)

CONFIG: dict[str, object] = {
    "ramos_protegidos": ["main"],
    "tipos_de_commit": ["feat", "fix", "docs", "chore", "test", "ci", "build"],
}
SESSAO = "sessao/2026-01-15-01-exemplo"
RODAPE = "Sessao: 2026-01-15-01"
BOA = f"docs: ajusta o texto\n\n{RODAPE}\n"
ARQUIVO_DE_GANCHOS = RAIZ / ".pre-commit-config.yaml"


# --------------------------------------------------------------------------
# Ramo protegido
# --------------------------------------------------------------------------


def test_commit_em_ramo_protegido_e_recusado_com_o_conserto() -> None:
    problema = problema_do_ramo("main", CONFIG, tem_commits=True)
    assert problema is not None
    assert "`main`" in problema
    assert "git switch -c" in problema


@pytest.mark.parametrize(
    ("ramo", "tem_commits"),
    [
        ("main", False),  # o primeiro commit de um repositório novo
        (SESSAO, True),
        ("principal", True),
        ("", True),  # HEAD solto
    ],
)
def test_commit_que_pode_seguir(ramo: str, tem_commits: bool) -> None:
    assert problema_do_ramo(ramo, CONFIG, tem_commits) is None


def test_os_ramos_protegidos_vem_da_configuracao() -> None:
    config = CONFIG | {"ramos_protegidos": ["producao", "homologacao"]}
    assert problema_do_ramo("main", config, tem_commits=True) is None
    assert problema_do_ramo("homologacao", config, tem_commits=True) is not None
    assert problemas_do_push(["refs/heads/producao"], config)


@pytest.mark.parametrize(
    ("referencias", "recusados"),
    [
        (["refs/heads/main"], 1),
        (["main"], 1),
        (["refs/heads/sessao/x", "refs/heads/main"], 1),
        (["refs/heads/sessao/x"], 0),
        (["refs/heads/main-antigo"], 0),
        (["refs/tags/main"], 0),  # etiqueta com o nome do ramo não é o ramo
        ([], 0),
    ],
)
def test_envio_para_ramo_protegido(referencias: list[str], recusados: int) -> None:
    problemas = problemas_do_push(referencias, CONFIG)
    assert len(problemas) == recusados
    for problema in problemas:
        assert "`main`" in problema and "git push -u origin" in problema


def test_refs_do_envio_prefere_a_variavel_do_pre_commit() -> None:
    entrada = io.StringIO("refs/heads/x 1111 refs/heads/outro 2222\n")
    assert refs_do_envio({VARIAVEL_DA_REFERENCIA: "refs/heads/main"}, entrada) == [
        "refs/heads/main"
    ]


def test_refs_do_envio_le_o_formato_do_git_na_entrada() -> None:
    entrada = io.StringIO(
        "refs/heads/sessao/x 1111 refs/heads/sessao/x 0000\n"
        "(delete) 0000 refs/heads/main 3333\n"
        "linha fora do formato\n"
    )
    assert refs_do_envio({}, entrada) == ["refs/heads/sessao/x", "refs/heads/main"]


def test_refs_do_envio_sem_nada_a_ler() -> None:
    class Terminal(io.StringIO):
        def isatty(self) -> bool:
            return True

    assert refs_do_envio({}, None) == []
    assert refs_do_envio({}, Terminal("refs/heads/a 1 refs/heads/main 2\n")) == []
    assert refs_do_envio({VARIAVEL_DA_REFERENCIA: "  "}, io.StringIO("")) == []


# --------------------------------------------------------------------------
# Mensagem do commit
# --------------------------------------------------------------------------

MENSAGENS_VALIDAS = [
    BOA,
    f"feat(tools): cria a guarda de comandos\n\nExplica o porquê.\n\n{RODAPE}\nADR: 0009\n",
    f"fix!: muda o formato do log\n\n{RODAPE}\n",
    f"feat(ci-leve)!: troca o fluxo\n\n{RODAPE}\nADR: 0001, 0002\n",
    f"docs: ajusta o texto\n\n{RODAPE}\nADR: 0003,0004\n",
    # Outros rodapés, depois do rodapé de sessão ou em parágrafo próprio, são aceitos.
    f"docs: ajusta o texto\n\n{RODAPE}\nADR: 0003\n"
    "Co-Authored-By: Pessoa de Teste <pessoa@example.com>\nOutro-Rodape: https://example.com/x\n",
    f"docs: ajusta o texto\n\n{RODAPE}\n\nCo-Authored-By: Pessoa de Teste <pessoa@example.com>\n",
    f"docs: ajusta o texto\n\nRevisado-por: Pessoa de Teste\n{RODAPE}\n",
    # Comentários do git e o que vem depois da tesoura não contam.
    f"# Escreva a mensagem\n\ndocs: ajusta o texto\n\n{RODAPE}\n# No ramo sessao/x\n",
    f"docs: ajusta o texto\n\n{RODAPE}\n"
    "# ------------------------ >8 ------------------------\n"
    "diff --git a/x b/x\n+Sessao: isto é do diff\n+ADR: nada\n",
    f"docs: ajusta o texto\r\n\r\n{RODAPE}\r\n",
    f"docs: {'x' * (PRIMEIRA_LINHA_MAX - len('docs: '))}\n\n{RODAPE}\n",
    EXEMPLO,
    # Mensagens que o próprio git escreve passam sem conferência.
    "Merge branch 'main' into sessao/2026-01-15-01-exemplo\n",
    "Merge pull request #7 from exemplo/sessao\n\nTexto livre.\n",
    'Revert "docs: ajusta o texto"\n\nThis reverts commit abc1234.\n',
    "fixup! docs: ajusta o texto\n",
    "squash! docs: ajusta o texto\n",
]


@pytest.mark.parametrize("mensagem", MENSAGENS_VALIDAS)
def test_mensagem_valida(mensagem: str) -> None:
    assert problemas_da_mensagem(mensagem, CONFIG) == []


MENSAGENS_INVALIDAS = [
    ("", "está vazia"),
    ("# só comentário\n", "está vazia"),
    (f"ajusta o texto\n\n{RODAPE}", "não segue o formato"),
    (f"docs ajusta o texto\n\n{RODAPE}", "não segue o formato"),
    (f"novidade: ajusta o texto\n\n{RODAPE}", "o tipo `novidade` não é aceito"),
    (f"Docs: ajusta o texto\n\n{RODAPE}", "o tipo `Docs` não é aceito"),
    (f"docs(Tools): ajusta o texto\n\n{RODAPE}", "o escopo `Tools`"),
    (f"docs(duas palavras): ajusta o texto\n\n{RODAPE}", "o escopo `duas palavras`"),
    (f"docs(): ajusta o texto\n\n{RODAPE}", "o escopo ``"),
    (f"docs:ajusta o texto\n\n{RODAPE}", "um espaço"),
    (f"docs:  ajusta o texto\n\n{RODAPE}", "um espaço"),
    (f"docs:\n\n{RODAPE}", "falta a descrição"),
    (f"docs: ajusta o texto.\n\n{RODAPE}", "ponto final"),
    (f"docs: {'x' * PRIMEIRA_LINHA_MAX}\n\n{RODAPE}", "o teto é"),
    (f"docs: ajusta o texto\n{RODAPE}", "segunda linha"),
    ("docs: ajusta o texto", "falta o rodapé `Sessao:"),
    ("docs: ajusta o texto\n\nCorpo sem rodapé.\n", "falta o rodapé `Sessao:"),
    ("docs: ajusta o texto\n\nSessão: 2026-01-15-01", "sem acento"),
    ("docs: ajusta o texto\n\nsessao: 2026-01-15-01", "sem acento"),
    ("docs: ajusta o texto\n\nSessao: 2026-1-5-1", "ID de sessão válido"),
    ("docs: ajusta o texto\n\nSessao: 2026-13-45-01", "ID de sessão válido"),
    ("docs: ajusta o texto\n\nSessao:", "ID de sessão válido"),
    ("docs: ajusta o texto\n\nSessao: 2026-01-15-01 e mais", "ID de sessão válido"),
    (f"docs: ajusta o texto\n\n{RODAPE}\nADR: 9", "`ADR: 9` está fora do formato"),
    (f"docs: ajusta o texto\n\n{RODAPE}\nADR: 0001; 0002", "está fora do formato"),
    (f"docs: ajusta o texto\n\n{RODAPE}\nADR: ADR 0001", "está fora do formato"),
    (f"docs: ajusta o texto\n\n{RODAPE}\nadr: 0001", "em maiúsculas"),
]


@pytest.mark.parametrize(("mensagem", "trecho"), MENSAGENS_INVALIDAS)
def test_mensagem_invalida_diz_o_problema_e_mostra_exemplo(mensagem: str, trecho: str) -> None:
    problemas = problemas_da_mensagem(mensagem, CONFIG)
    assert any(trecho in problema for problema in problemas), problemas
    for problema in problemas:
        assert "Exemplo" in problema, f"o problema não mostra um exemplo válido: {problema}"


def test_mensagem_com_varios_problemas_lista_todos() -> None:
    problemas = problemas_da_mensagem("Novidade: Muda tudo.\nsem linha em branco\n", CONFIG)
    assert len(problemas) == 4
    for trecho in ("não é aceito", "ponto final", "segunda linha", "falta o rodapé"):
        assert any(trecho in problema for problema in problemas)


def test_os_tipos_vem_da_configuracao() -> None:
    config = CONFIG | {"tipos_de_commit": ["docs"]}
    (problema,) = problemas_da_mensagem(f"feat: cria a guarda\n\n{RODAPE}", config)
    assert "o tipo `feat` não é aceito" in problema and "docs" in problema
    assert problemas_da_mensagem(f"perf: acelera\n\n{RODAPE}", PADROES) == []


def test_o_exemplo_do_modulo_e_valido_com_a_configuracao_do_repositorio() -> None:
    assert problemas_da_mensagem(EXEMPLO, ganchos.configuracao(RAIZ)) == []


def test_linhas_da_mensagem_tira_comentarios_e_bordas_em_branco() -> None:
    assert linhas_da_mensagem("\n\n# c\ndocs: x  \n\n# c\ncorpo\n\n\n") == ["docs: x", "", "corpo"]


# --------------------------------------------------------------------------
# A linha de comando
# --------------------------------------------------------------------------


def test_main_pre_commit_no_ramo_protegido(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert ganchos.main(["pre-commit"], raiz=repo) == 1  # a fixture nasce no ramo main
    assert "`main` é protegido" in capsys.readouterr().err
    git(repo, "switch", "--quiet", "-c", SESSAO)
    assert ganchos.main(["pre-commit"], raiz=repo) == 0
    assert capsys.readouterr().err == ""


def test_main_pre_commit_aceita_o_primeiro_commit(tmp_path: Path) -> None:
    git(tmp_path, "init", "--quiet", "--initial-branch=main")
    assert ganchos.main(["pre-commit"], raiz=tmp_path) == 0


def test_main_commit_msg(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    boa = escrever(tmp_path, "boa.txt", BOA)
    assert ganchos.main(["commit-msg", str(boa)], raiz=tmp_path) == 0
    assert capsys.readouterr().err == ""
    ruim = escrever(tmp_path, "ruim.txt", "ajustes\n")
    assert ganchos.main(["commit-msg", str(ruim)], raiz=tmp_path) == 1
    erro = capsys.readouterr().err
    assert "a mensagem do commit foi recusada" in erro
    assert "não segue o formato" in erro and "falta o rodapé" in erro
    assert EXEMPLO.split("\n")[0] in erro


def test_main_commit_msg_sem_o_arquivo_e_erro_de_uso(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert ganchos.main(["commit-msg", str(tmp_path / "nao-existe.txt")], raiz=tmp_path) == 2
    assert capsys.readouterr().err.startswith("erro:")


def test_main_pre_push_pela_variavel_do_pre_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(VARIAVEL_DA_REFERENCIA, "refs/heads/main")
    assert ganchos.main(["pre-push"], raiz=tmp_path) == 1
    assert "o envio foi recusado" in capsys.readouterr().err
    monkeypatch.setenv(VARIAVEL_DA_REFERENCIA, f"refs/heads/{SESSAO}")
    assert ganchos.main(["pre-push"], raiz=tmp_path) == 0


def test_main_pre_push_pela_entrada_do_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VARIAVEL_DA_REFERENCIA, raising=False)
    monkeypatch.setattr(
        sys, "stdin", io.StringIO(f"refs/heads/{SESSAO} 1111 refs/heads/main 2222\n")
    )
    assert ganchos.main(["pre-push", "origin", "https://example.com/repo.git"], raiz=tmp_path) == 1
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"refs/heads/x 1111 refs/heads/{SESSAO} 0\n"))
    assert ganchos.main(["pre-push"], raiz=tmp_path) == 0
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert ganchos.main(["pre-push"], raiz=tmp_path) == 0


# --------------------------------------------------------------------------
# De ponta a ponta: o git chama os ganchos num repositório temporário
# --------------------------------------------------------------------------


def _git_solto(raiz: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Roda o git sem exigir sucesso, para o teste olhar o código e a saída."""
    return subprocess.run(
        ["git", *args],
        cwd=raiz,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _instalar_ganchos_do_git(raiz: Path) -> None:
    """Grava ganchos que chamam tools/ganchos.py direto, sem o pre-commit no meio."""
    pasta = raiz / ".git" / "hooks"
    python = Path(sys.executable).as_posix()
    for gancho in ("pre-commit", "commit-msg", "pre-push"):
        arquivo = escrever(
            raiz,
            f".git/hooks/{gancho}",
            f'#!/bin/sh\nexec "{python}" tools/ganchos.py {gancho} "$@"\n',
        )
        arquivo.chmod(0o755)
    # Uma configuração global de ganchos não pode desviar o teste.
    git(raiz, "config", "core.hooksPath", pasta.as_posix())


def test_o_git_chama_os_ganchos_de_verdade(modelo: Path, tmp_path: Path) -> None:
    _instalar_ganchos_do_git(modelo)

    recusado = _git_solto(modelo, "commit", "--allow-empty", "-m", BOA)
    assert recusado.returncode != 0
    assert "protegido" in recusado.stderr  # sem acento: a saída do gancho pode não vir em UTF-8

    git(modelo, "switch", "--quiet", "-c", SESSAO)
    recusado = _git_solto(modelo, "commit", "--allow-empty", "-m", "ajustes diversos")
    assert recusado.returncode != 0
    assert "a mensagem do commit foi recusada" in recusado.stderr
    aceito = _git_solto(modelo, "commit", "--allow-empty", "-m", BOA)
    assert aceito.returncode == 0, aceito.stderr

    servidor = tmp_path / "servidor.git"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(servidor))
    git(modelo, "remote", "add", "origin", servidor.as_posix())
    enviado = _git_solto(modelo, "push", "--quiet", "origin", SESSAO)
    assert enviado.returncode == 0, enviado.stderr
    recusado = _git_solto(modelo, "push", "--quiet", "origin", f"{SESSAO}:main")
    assert recusado.returncode != 0
    assert "o envio foi recusado" in recusado.stderr
    assert git(servidor, "branch", "--list", "main") == ""  # nada chegou ao ramo protegido


# --------------------------------------------------------------------------
# O .pre-commit-config.yaml, conferido por leitura
# --------------------------------------------------------------------------

GANCHOS_DE_FORMATO = [
    "trailing-whitespace",
    "end-of-file-fixer",
    "check-yaml",
    "check-toml",
    "check-json",
    "check-merge-conflict",
    "check-added-large-files",
    "detect-private-key",
]
GANCHOS_LOCAIS = {
    "python tools/ganchos.py pre-commit": ["pre-commit"],
    "python tools/verificar.py": ["pre-commit"],
    "python tools/ganchos.py commit-msg": ["commit-msg"],
    "python tools/ganchos.py pre-push": ["pre-push"],
}


@pytest.fixture(scope="module")
def configuracao_dos_ganchos() -> dict:
    yaml = pytest.importorskip("yaml", reason="o PyYAML lê o arquivo neste teste")
    return yaml.safe_load(ARQUIVO_DE_GANCHOS.read_text(encoding="utf-8"))


def _repositorio(config: dict, trecho_do_endereco: str) -> dict:
    achados = [r for r in config["repos"] if trecho_do_endereco in r["repo"]]
    assert len(achados) == 1, f"esperava um repositório com {trecho_do_endereco!r}"
    return achados[0]


def test_os_tres_ganchos_sao_instalados_por_padrao(configuracao_dos_ganchos: dict) -> None:
    tipos = configuracao_dos_ganchos["default_install_hook_types"]
    assert tipos == ["pre-commit", "commit-msg", "pre-push"]


def test_os_ganchos_de_formato_estao_la(configuracao_dos_ganchos: dict) -> None:
    repositorio = _repositorio(configuracao_dos_ganchos, "pre-commit/pre-commit-hooks")
    assert [g["id"] for g in repositorio["hooks"]] == GANCHOS_DE_FORMATO
    espacos = repositorio["hooks"][0]
    assert re.search(espacos["exclude"], "docs/texto.md"), "o Markdown fica fora: dois espaços"
    assert not re.search(espacos["exclude"], "tools/ganchos.py")


def test_cada_revisao_e_um_hash_com_a_versao_no_comentario() -> None:
    linhas = [
        linha.strip()
        for linha in ARQUIVO_DE_GANCHOS.read_text(encoding="utf-8").split("\n")
        if linha.strip().startswith("rev:")
    ]
    assert len(linhas) == 2
    for linha in linhas:
        assert re.fullmatch(r"rev: [0-9a-f]{40}  # frozen: v\d+(\.\d+)+", linha), linha


def test_cada_exclusao_tem_o_motivo_no_comentario() -> None:
    linhas = ARQUIVO_DE_GANCHOS.read_text(encoding="utf-8").split("\n")
    exclusoes = [i for i, linha in enumerate(linhas) if linha.strip().startswith("exclude:")]
    assert exclusoes, "o arquivo devia ter ao menos a exclusão do Markdown"
    for indice in exclusoes:
        anterior = linhas[indice - 1].strip()
        assert anterior.startswith("#") and len(anterior) > 10, (
            f"linha {indice + 1}: a exclusão pede um comentário com o motivo, na linha de cima"
        )


def test_o_ruff_do_gancho_e_o_mesmo_do_uv_lock(configuracao_dos_ganchos: dict) -> None:
    repositorio = _repositorio(configuracao_dos_ganchos, "astral-sh/ruff-pre-commit")
    ganchos_do_ruff = {g["id"]: g for g in repositorio["hooks"]}
    assert list(ganchos_do_ruff) == ["ruff-check", "ruff-format"]
    assert "--fix" in ganchos_do_ruff["ruff-check"]["args"]

    texto = ARQUIVO_DE_GANCHOS.read_text(encoding="utf-8")
    achou = re.search(r"ruff-pre-commit\n\s+rev: [0-9a-f]{40}  # frozen: v(\S+)", texto)
    assert achou, "não achei a linha `rev: <hash>  # frozen: vX.Y.Z` do ruff"
    do_gancho = achou.group(1)
    travas = tomllib.loads((RAIZ / "uv.lock").read_text(encoding="utf-8"))
    (do_ambiente,) = [p["version"] for p in travas["package"] if p["name"] == "ruff"]
    assert do_gancho == do_ambiente, (
        f"o gancho usa o ruff {do_gancho} e o uv.lock trava o ruff {do_ambiente}: com versões "
        "diferentes, o gancho e a integração contínua formatam de jeitos diferentes. Para "
        "acertar, leve o gancho à versão do uv.lock: troque o `rev` e o comentário `frozen` do "
        "ruff no .pre-commit-config.yaml (`uv run pre-commit autoupdate --freeze --repo "
        "https://github.com/astral-sh/ruff-pre-commit` busca a mais nova). Ou leve o uv.lock à "
        "versão do gancho: `uv lock --upgrade-package ruff` e `uv sync`."
    )


def test_os_ganchos_locais_nao_dependem_do_uv(configuracao_dos_ganchos: dict) -> None:
    locais = [
        g for r in configuracao_dos_ganchos["repos"] if r["repo"] == "local" for g in r["hooks"]
    ]
    assert {g["entry"]: g["stages"] for g in locais} == GANCHOS_LOCAIS
    for gancho in locais:
        assert gancho["language"] == "python", "o ambiente é o do próprio pre-commit"
        assert "uv" not in gancho["entry"].split()
        script = gancho["entry"].split()[1]
        assert (RAIZ / script).is_file(), f"{script} não existe"
        if "commit-msg" not in gancho["stages"]:  # este recebe o arquivo da mensagem
            assert gancho["pass_filenames"] is False and gancho["always_run"] is True


def test_o_gancho_do_ramo_protegido_roda_antes_dos_outros(configuracao_dos_ganchos: dict) -> None:
    primeiro = configuracao_dos_ganchos["repos"][0]
    assert primeiro["repo"] == "local"
    assert primeiro["hooks"][0]["entry"] == "python tools/ganchos.py pre-commit"


def test_o_arquivo_passa_no_esquema_do_pre_commit() -> None:
    clientlib = pytest.importorskip(
        "pre_commit.clientlib", reason="o pre-commit não está instalado"
    )
    config = clientlib.load_config(str(ARQUIVO_DE_GANCHOS))  # só lê e valida; não instala nada
    assert len(config["repos"]) == 4
