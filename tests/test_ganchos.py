"""Testes dos ganchos do git (tools/ganchos.py): as regras, o instalador e o lançador.

As regras são chamadas pela função. O instalador e o lançador são testados com o
git de verdade, num repositório temporário: é o git que chama os ganchos. Nada
aqui usa a rede nem mexe no repositório de verdade.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import RAIZ, escrever, git

from tools import ganchos
from tools.comum import PADROES, REPROVOU, Achado, ErroDeUso
from tools.ganchos import (
    EXEMPLO,
    GANCHOS,
    MARCA_DO_LANCADOR,
    MARCAS_QUE_DESLIGAM_A_CI,
    PRIMEIRA_LINHA_MAX,
    linhas_da_mensagem,
    lista_de_textos,
    problema_do_merge,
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
REVERSAO = 'Revert "docs: ajusta o texto"\n\nThis reverts commit 0123abc0123abc0123abc0123abc0123abc0123a.\n'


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


def test_ramo_protegido_escrito_como_texto_continua_protegido() -> None:
    """`ramos_protegidos = "main"` é erro fácil de quem edita o pyproject.toml."""
    config = CONFIG | {"ramos_protegidos": "main"}
    assert problema_do_ramo("main", config, tem_commits=True) is not None
    assert problemas_do_push(["refs/heads/main"], config)
    assert problema_do_merge("main", config) is not None
    assert problema_do_ramo(SESSAO, config, tem_commits=True) is None


@pytest.mark.parametrize("valor", [7, True, {"main": 1}, ["main", 7], None])
def test_chave_com_o_tipo_errado_e_erro_e_nao_protecao_desligada(valor: object) -> None:
    config = CONFIG | {"ramos_protegidos": valor}
    for chamada in (
        lambda: problema_do_ramo("main", config, tem_commits=True),
        lambda: problemas_do_push(["refs/heads/main"], config),
        lambda: problema_do_merge("main", config),
    ):
        with pytest.raises(ErroDeUso, match="lista de textos"):
            chamada()


def test_lista_de_textos_usa_o_padrao_so_quando_a_chave_falta() -> None:
    assert lista_de_textos({}, "x", ("a", "b")) == ["a", "b"]
    assert lista_de_textos({"x": []}, "x", ("a",)) == []
    assert lista_de_textos({"x": ("a",)}, "x") == ["a"]


def test_merge_em_ramo_protegido_e_recusado_com_o_conserto() -> None:
    problema = problema_do_merge("main", CONFIG)
    assert problema is not None
    assert "`main`" in problema and "git merge --abort" in problema
    assert "git pull --ff-only" in problema  # o caminho legítimo de atualizar o ramo
    assert problema_do_merge(SESSAO, CONFIG) is None
    assert problema_do_merge("", CONFIG) is None  # HEAD solto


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


def test_refs_do_envio_le_todas_as_referencias_da_entrada() -> None:
    entrada = io.StringIO(
        "refs/heads/sessao/x 1111 refs/heads/sessao/x 0000\n"
        "(delete) 0000 refs/heads/main 3333\n"
        "linha fora do formato\n"
        "refs/tags/v1 4444 refs/tags/v1 0000\n"
    )
    assert refs_do_envio(entrada) == ["refs/heads/sessao/x", "refs/heads/main", "refs/tags/v1"]


def test_refs_do_envio_sem_nada_a_ler() -> None:
    class Terminal(io.StringIO):
        def isatty(self) -> bool:
            return True

    assert refs_do_envio(None) == []
    assert refs_do_envio(Terminal("refs/heads/a 1 refs/heads/main 2\n")) == []
    assert refs_do_envio(io.StringIO("")) == []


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
    # A reversão que o próprio git escreve passa sem o formato, e a reversão da reversão também.
    REVERSAO,
    REVERSAO.replace("Revert", "Reapply"),
    "Revert \"Merge branch 'x'\"\n\nThis reverts commit 0123abc, reversing\nchanges made to 89ab.\n",
    # Falar da integração contínua sem a marca não é desligá-la.
    f"ci: explica quando pular a ci (skip ci, sem colchetes)\n\n{RODAPE}\n",
    f"docs: cita o rodapé\n\nO serviço lê o rodapé skip-checks: true no fim.\n\n{RODAPE}\n",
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
    # Só começar como as mensagens do git não dispensa o formato.
    ("Merge das mudanças de hoje, sem sessão\n", "não segue o formato"),
    ("Merge branch 'main' into sessao/x\n", "não segue o formato"),  # fora de um merge
    ('Revert "nada" e de quebra muda tudo\n', "não segue o formato"),
    ('Revert "docs: ajusta o texto"\n\nSem a linha que o git escreve.\n', "não segue o formato"),
    ('Reapply "docs: ajusta o texto"\n', "falta o rodapé `Sessao:"),
    ("fixup! docs: ajusta o texto\n", "não segue o formato"),
    ("squash! docs: ajusta o texto\n", "não segue o formato"),
    ("amend! docs: ajusta o texto\n", "não segue o formato"),
]


@pytest.mark.parametrize(("mensagem", "trecho"), MENSAGENS_INVALIDAS)
def test_mensagem_invalida_diz_o_problema_e_mostra_exemplo(mensagem: str, trecho: str) -> None:
    problemas = problemas_da_mensagem(mensagem, CONFIG)
    assert any(trecho in problema for problema in problemas), problemas
    for problema in problemas:
        assert "Exemplo" in problema, f"o problema não mostra um exemplo válido: {problema}"


@pytest.mark.parametrize("marca", MARCAS_QUE_DESLIGAM_A_CI)
def test_marca_que_desliga_a_integracao_continua_e_recusada(marca: str) -> None:
    """A marca é montada aqui, a partir da lista: nenhuma mensagem deste arquivo a traz inteira."""
    rodape = marca.endswith(":")
    mensagens = (
        [f"docs: ajusta o texto\n\n{marca} true\n{RODAPE}\n", f"docs: x\n\n{RODAPE}\n{marca}true"]
        if rodape
        else [
            f"docs: ajusta o texto {marca}\n\n{RODAPE}\n",
            f"docs: ajusta o texto\n\nCorpo. {marca.upper()}\n\n{RODAPE}\n",
        ]
    )
    for mensagem in mensagens:
        (problema,) = problemas_da_mensagem(mensagem, CONFIG)
        assert f"`{marca}`" in problema and "Tire a marca" in problema
        assert "desliga a integração contínua" in problema


def test_a_marca_e_recusada_tambem_na_mensagem_que_o_git_escreve() -> None:
    marca = MARCAS_QUE_DESLIGAM_A_CI[0]
    (problema,) = problemas_da_mensagem(f"{REVERSAO}\n{marca}\n", CONFIG)
    assert "Tire a marca" in problema
    merge = f"Merge branch 'main' into sessao/x {marca}\n"
    assert len(problemas_da_mensagem(merge, CONFIG, em_merge=True)) == 1


def test_as_marcas_vem_da_configuracao() -> None:
    config = CONFIG | {"marcas_que_desligam_a_ci": ["***SEM-CI***"]}
    com_a_nova = f"docs: ajusta o texto ***sem-ci***\n\n{RODAPE}\n"
    assert len(problemas_da_mensagem(com_a_nova, config)) == 1
    assert problemas_da_mensagem(com_a_nova, CONFIG) == []
    with pytest.raises(ErroDeUso, match="lista de textos"):
        problemas_da_mensagem(BOA, CONFIG | {"marcas_que_desligam_a_ci": 0})


def test_mensagem_de_merge_do_git_so_passa_durante_um_merge() -> None:
    for mensagem in (
        "Merge branch 'main' into sessao/2026-01-15-01-exemplo\n",
        "Merge remote-tracking branch 'origin/main' into sessao/x\n\n# Conflicts:\n#\tx\n",
        "Merge branches 'a' and 'b'\n",
        "Merge tag 'v1' into sessao/x\n",
        "Merge commit '0123abc'\n",
        "Merge pull request #7 from exemplo/sessao\n\nTexto livre.\n",
    ):
        assert problemas_da_mensagem(mensagem, CONFIG, em_merge=True) == []
        assert problemas_da_mensagem(mensagem, CONFIG), mensagem
    escrita_a_mao = "Merge das mudanças de hoje, sem sessão\n"
    assert problemas_da_mensagem(escrita_a_mao, CONFIG, em_merge=True)


def test_linha_com_cerquilha_e_comentario_no_editor_e_texto_fora_dele() -> None:
    """Com `-m`, o git grava a linha que começa por `#`: ela vira o assunto do commit."""
    mensagem = f"# WIP qualquer coisa.\n\nfeat: x\n\n{RODAPE}\n"
    assert problemas_da_mensagem(mensagem, CONFIG) == []  # veio do editor: o git tira a linha
    for opcoes in ({"com_comentarios": False}, {"do_historico": True}):
        problemas = problemas_da_mensagem(mensagem, CONFIG, **opcoes)
        assert any("não segue o formato" in problema for problema in problemas), opcoes
    # No corpo, a linha com `#` é texto livre e não reprova.
    no_corpo = f"docs: ajusta o texto\n\n# título\n\n{RODAPE}\n"
    assert problemas_da_mensagem(no_corpo, CONFIG, do_historico=True) == []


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
    assert linhas_da_mensagem("\n# c\ndocs: x\n", com_comentarios=False) == ["# c", "docs: x"]


# --------------------------------------------------------------------------
# A linha de comando
# --------------------------------------------------------------------------


@pytest.fixture
def sem_conferencias(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[str]]:
    """Troca o ruff e as verificações do gancho por respostas que o teste escolhe."""
    respostas: dict[str, list[str]] = {"ruff": [], "verificacoes": []}
    monkeypatch.setattr(ganchos, "_falhas_do_ruff", lambda _raiz: respostas["ruff"])
    monkeypatch.setattr(
        ganchos, "_falhas_das_verificacoes", lambda _raiz: respostas["verificacoes"]
    )
    return respostas


def test_main_pre_commit_no_ramo_protegido(
    repo: Path, sem_conferencias: dict[str, list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    sem_conferencias["ruff"] = ["não era para rodar"]
    assert ganchos.main(["pre-commit"], raiz=repo) == 1  # a fixture nasce no ramo main
    erro = capsys.readouterr().err
    assert "`main` é protegido" in erro
    assert "não era para rodar" not in erro, "o ramo protegido para antes das outras conferências"
    sem_conferencias["ruff"] = []
    git(repo, "switch", "--quiet", "-c", SESSAO)
    assert ganchos.main(["pre-commit"], raiz=repo) == 0
    assert capsys.readouterr().err == ""


def test_main_pre_commit_aceita_o_primeiro_commit(
    tmp_path: Path, sem_conferencias: dict[str, list[str]]
) -> None:
    git(tmp_path, "init", "--quiet", "--initial-branch=main")
    assert ganchos.main(["pre-commit"], raiz=tmp_path) == 0


def test_main_pre_commit_recusa_e_junta_as_falhas_do_ruff_e_das_verificacoes(
    repo: Path, sem_conferencias: dict[str, list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "switch", "--quiet", "-c", SESSAO)
    sem_conferencias["ruff"] = ["o ruff reprovou"]
    sem_conferencias["verificacoes"] = ["as verificações reprovaram"]
    assert ganchos.main(["pre-commit"], raiz=repo) == 1
    erro = capsys.readouterr().err
    assert "o ruff reprovou" in erro and "as verificações reprovaram" in erro
    assert "o commit foi recusado" in erro


def test_main_com_a_configuracao_no_tipo_errado_sai_com_erro(
    repo: Path, sem_conferencias: dict[str, list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    escrever(repo, "pyproject.toml", "[tool.modelo]\nramos_protegidos = 7\n")
    for gancho in ("pre-commit", "pre-merge-commit"):
        assert ganchos.main([gancho], raiz=repo) == 2, gancho
        assert "lista de textos" in capsys.readouterr().err
    escrever(repo, "pyproject.toml", '[tool.modelo]\nramos_protegidos = "main"\n')
    assert ganchos.main(["pre-commit"], raiz=repo) == 1
    assert "`main` é protegido" in capsys.readouterr().err


def test_sem_o_ruff_a_conferencia_e_pulada_com_aviso(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(ganchos.importlib.util, "find_spec", lambda _nome: None)
    assert ganchos._falhas_do_ruff(repo) == []
    erro = capsys.readouterr().err
    assert "foi pulada" in erro and "docs/processo/contornos.md" in erro


def test_o_ruff_do_gancho_acusa_e_nao_conserta(repo: Path) -> None:
    pytest.importorskip("ruff", reason="o ruff não está instalado neste Python")
    assert ganchos._falhas_do_ruff(repo) == [], "repositório sem código Python passa"
    torto = "import os\nx = {  'a':1 }\n"
    arquivo = escrever(repo, "torto.py", torto)
    falhas = ganchos._falhas_do_ruff(repo)
    assert len(falhas) == 2, "o `ruff check` e o `ruff format --check` reprovam, cada um na sua"
    assert "`ruff check .` reprovou" in falhas[0] and "torto.py" in falhas[0]
    assert "`ruff format --check .` reprovou" in falhas[1]
    assert "ruff check --fix" in falhas[0], "a falha diz o conserto"
    assert arquivo.read_text(encoding="utf-8") == torto, "o gancho não altera o arquivo"


def test_as_verificacoes_do_gancho_reprovam_com_o_relatorio(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tools import verificar

    achados: list[Achado] = []
    monkeypatch.setattr(verificar, "rodar", lambda raiz: ([("falsa", "de teste", achados)], []))
    assert ganchos._falhas_das_verificacoes(repo) == []
    achados.append(Achado(nivel="aviso", verificacao="falsa", arquivo="x", mensagem="só aviso"))
    assert ganchos._falhas_das_verificacoes(repo) == [], "aviso não recusa o commit"
    achados.append(
        Achado(nivel=REPROVOU, verificacao="falsa", arquivo="x", mensagem="quebrou a régua")
    )
    (falha,) = ganchos._falhas_das_verificacoes(repo)
    assert "quebrou a régua" in falha and "tools/verificar.py" in falha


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


def test_main_commit_msg_recusa_a_cerquilha_quando_nao_houve_editor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    arquivo = escrever(tmp_path, "m.txt", f"# WIP qualquer coisa.\n\nfeat: x\n\n{RODAPE}\n")
    monkeypatch.setenv("GIT_EDITOR", ":")  # o git faz isso quando a mensagem vem de `-m`
    assert ganchos.main(["commit-msg", str(arquivo)], raiz=tmp_path) == 1
    assert "não segue o formato" in capsys.readouterr().err
    monkeypatch.setenv("GIT_EDITOR", "vi")
    assert ganchos.main(["commit-msg", str(arquivo)], raiz=tmp_path) == 0


def test_main_pre_push_le_todas_as_referencias(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # O ramo protegido vem na segunda linha: ler só a primeira o deixaria passar.
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            f"refs/heads/{SESSAO} 1111 refs/heads/{SESSAO} 0000\n"
            f"refs/heads/{SESSAO} 1111 refs/heads/main 2222\n"
        ),
    )
    assert ganchos.main(["pre-push", "origin", "https://example.com/repo.git"], raiz=tmp_path) == 1
    assert "o envio foi recusado" in capsys.readouterr().err
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"refs/heads/x 1111 refs/heads/{SESSAO} 0\n"))
    assert ganchos.main(["pre-push"], raiz=tmp_path) == 0
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert ganchos.main(["pre-push"], raiz=tmp_path) == 0


def test_main_pre_merge_commit(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert ganchos.main(["pre-merge-commit"], raiz=repo) == 1  # a fixture nasce no ramo main
    assert "o merge foi recusado" in capsys.readouterr().err
    git(repo, "switch", "--quiet", "-c", SESSAO)
    assert ganchos.main(["pre-merge-commit"], raiz=repo) == 0
