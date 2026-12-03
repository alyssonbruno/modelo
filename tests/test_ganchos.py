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
REVERSAO = 'Revert "docs: ajusta o texto"\n\nThis reverts commit 0123abc.\n'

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
    "Revert \"Merge branch 'x'\"\n\nThis reverts commit 0123abc, reversing\nchanges made to 89a.\n",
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
    # O que vem depois da tesoura é o diff, e não a mensagem: o rodapé de lá não conta.
    (
        "docs: ajusta o texto\n\n# ------------------------ >8 ------------------------\n"
        f"{RODAPE}\n",
        "falta o rodapé `Sessao:",
    ),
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


def test_main_commit_msg_so_dispensa_a_mensagem_de_merge_durante_um_merge(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Achado a14: quem diz se há merge é o repositório (`MERGE_HEAD`), e não a mensagem."""
    arquivo = escrever(repo, "m.txt", "Merge branch 'x'\n")
    assert ganchos.main(["commit-msg", str(arquivo)], raiz=repo) == 1
    assert "não segue o formato" in capsys.readouterr().err
    # Um merge de verdade, parado antes do commit, deixa o `MERGE_HEAD`. Gravá-lo com
    # `git update-ref` não serve: o git 2.56 recusa atualizar essa referência assim.
    git(repo, "switch", "--quiet", "-c", "outro")
    escrever(repo, "outro.txt", "outro\n")
    git(repo, "add", "outro.txt")
    git(repo, "commit", "--quiet", "--no-verify", "-m", "docs: outro")
    git(repo, "switch", "--quiet", "-")
    git(repo, "merge", "--no-ff", "--no-commit", "--quiet", "outro")
    assert ganchos.main(["commit-msg", str(arquivo)], raiz=repo) == 0


def test_a_marca_em_linha_com_cerquilha_e_recusada_no_editor() -> None:
    """Com `--cleanup=whitespace` ou `verbatim`, o git grava as linhas que começam por `#`."""
    marca = MARCAS_QUE_DESLIGAM_A_CI[0]
    (problema,) = problemas_da_mensagem(f"{BOA}#{marca}\n", CONFIG)
    assert "Tire a marca" in problema
    (problema,) = problemas_da_mensagem(f"# {marca.upper()}\n{BOA}", CONFIG)
    assert "Tire a marca" in problema
    # Os vizinhos: o comentário comum do git, e a marca que só aparece no diff, depois da tesoura.
    assert problemas_da_mensagem(f"{BOA}# No ramo sessao/x\n#\tmodified: ci.md\n", CONFIG) == []
    com_diff = f"{BOA}# ------------------------ >8 ------------------------\n+{marca}\n"
    assert problemas_da_mensagem(com_diff, CONFIG) == []


def _reverter(raiz: Path, *opcoes: str) -> str:
    git(raiz, "revert", "--no-edit", *opcoes, "HEAD")
    return git(raiz, "log", "-1", "--format=%B")


def test_reversao_so_dispensa_o_formato_se_o_commit_revertido_existe(repo: Path) -> None:
    """Achado a14: `Revert "..."` com um hash qualquer no corpo era aceito sem formato."""
    git(repo, "switch", "--quiet", "-c", SESSAO)
    escrever(repo, "a.txt", "a\n")
    git(repo, "add", "a.txt")
    git(repo, "commit", "--quiet", "-m", f"docs: ajusta o texto\n\nsegunda linha\n\n{RODAPE}\n")
    revertido = git(repo, "rev-parse", "HEAD")
    reversao = _reverter(repo)
    assert reversao.startswith('Revert "docs: ajusta o texto"')
    assert problemas_da_mensagem(reversao, CONFIG, raiz=repo) == []
    reaplicacao = _reverter(repo)
    assert problemas_da_mensagem(reaplicacao, CONFIG, raiz=repo) == []

    def a_mao(assunto: str, hash_citado: str) -> list[str]:
        mensagem = f'Revert "{assunto}"\n\nThis reverts commit {hash_citado}.\n'
        return problemas_da_mensagem(mensagem, CONFIG, raiz=repo)

    assert a_mao("docs: ajusta o texto", revertido) == []
    assert a_mao("docs: ajusta o texto", "0" * 7), "hash que não existe"
    assert a_mao("qualquer coisa, sem sessão e sem formato", revertido), "assunto de outro commit"
    arvore = git(repo, "rev-parse", "HEAD^{tree}")
    assert a_mao("docs: ajusta o texto", arvore), "o hash existe, e não é de um commit"
    # O commit citado tem de estar no histórico do commit conferido.
    git(repo, "switch", "--quiet", "main")
    assert a_mao("docs: ajusta o texto", revertido), "commit de outro ramo"
    assert problemas_da_mensagem(reversao, CONFIG, raiz=repo, commit=SESSAO) == []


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


# --------------------------------------------------------------------------
# O instalador
# --------------------------------------------------------------------------


def _git_solto(
    raiz: Path, *args: str, ambiente: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Roda o git sem exigir sucesso, para o teste olhar o código e a saída."""
    return subprocess.run(
        ["git", *args],
        cwd=raiz,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        env=ambiente,
    )


def _pasta(raiz: Path) -> Path:
    return raiz / ".git" / "hooks"


@pytest.fixture
def clone(repo: Path) -> Path:
    """Repositório vazio em que a pasta de ganchos é a do próprio clone."""
    # Uma configuração global de ganchos não pode desviar o teste.
    git(repo, "config", "core.hooksPath", _pasta(repo).as_posix())
    return repo


def test_instalar_grava_os_quatro_ganchos_com_a_marca(
    clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert ganchos.main(["instalar", "--conferir"], raiz=clone) == 1
    assert "falta" in capsys.readouterr().out
    assert not any((_pasta(clone) / gancho).exists() for gancho in GANCHOS), "--conferir não grava"

    assert ganchos.main(["instalar"], raiz=clone) == 0
    saida = capsys.readouterr().out
    assert "Ganchos do git instalados" in saida
    assert set(GANCHOS) == {"pre-commit", "commit-msg", "pre-push", "pre-merge-commit"}
    for gancho in GANCHOS:
        arquivo = _pasta(clone) / gancho
        texto = arquivo.read_text(encoding="utf-8")
        assert texto.startswith("#!/bin/sh\n") and MARCA_DO_LANCADOR in texto
        assert f"{gancho} " in texto and "\r" not in texto
        assert texto.isascii(), "o lançador é lido pelo sh de qualquer sistema: só ASCII"
        assert os.name == "nt" or os.access(arquivo, os.X_OK), f"{gancho} não é executável"
    assert ganchos.main(["instalar", "--conferir"], raiz=clone) == 0
    assert "em dia" in capsys.readouterr().out


def test_instalar_de_novo_nao_muda_nada(clone: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert ganchos.instalar(clone)
    antes = {g: (_pasta(clone) / g).stat().st_mtime_ns for g in GANCHOS}
    assert ganchos.instalar(clone) == {}, "a segunda instalação não grava nada"
    assert ganchos.main(["instalar"], raiz=clone) == 0
    assert "já estavam instalados" in capsys.readouterr().out
    assert antes == {g: (_pasta(clone) / g).stat().st_mtime_ns for g in GANCHOS}


def test_instalar_regrava_o_gancho_proprio_que_ficou_para_tras(clone: Path) -> None:
    ganchos.instalar(clone)
    velho = _pasta(clone) / "commit-msg"
    velho.write_text(f"#!/bin/sh\n# {MARCA_DO_LANCADOR}: versão antiga\nexit 0\n", encoding="utf-8")
    assert ganchos.situacao_dos_ganchos(clone)["commit-msg"] == "desatualizado"
    assert ganchos.main(["instalar", "--conferir"], raiz=clone) == 1
    assert list(ganchos.instalar(clone)) == [velho]
    assert ganchos.main(["instalar", "--conferir"], raiz=clone) == 0


def test_instalar_nao_sobrescreve_gancho_alheio(
    clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    alheio = "#!/bin/sh\necho gancho de outra ferramenta\n"
    arquivo = escrever(clone, ".git/hooks/pre-push", alheio)
    assert ganchos.main(["instalar"], raiz=clone) == 1
    erro = capsys.readouterr().err
    assert "pre-push" in erro and "--forcar" in erro and "Nenhum gancho foi gravado" in erro
    assert arquivo.read_text(encoding="utf-8") == alheio
    assert not (_pasta(clone) / "pre-commit").exists(), "ou grava todos, ou não grava nenhum"
    assert ganchos.main(["instalar", "--conferir"], raiz=clone) == 1
    assert "alheio" in capsys.readouterr().out

    assert ganchos.main(["instalar", "--forcar"], raiz=clone) == 0
    assert MARCA_DO_LANCADOR in arquivo.read_text(encoding="utf-8")
    assert ganchos.main(["instalar", "--conferir"], raiz=clone) == 0


def test_os_exemplos_que_o_git_traz_nao_sao_gancho_alheio(clone: Path) -> None:
    escrever(clone, ".git/hooks/pre-commit.sample", "#!/bin/sh\nexit 1\n")
    assert ganchos.main(["instalar"], raiz=clone) == 0


def test_desfazer_instalacao_devolve_o_que_havia(clone: Path) -> None:
    alheio = escrever(clone, ".git/hooks/pre-push", "#!/bin/sh\nexit 0\n")
    anteriores = ganchos.instalar(clone, forcar=True)
    assert len(anteriores) == len(GANCHOS)
    ganchos.desfazer_instalacao(anteriores)
    assert alheio.read_text(encoding="utf-8") == "#!/bin/sh\nexit 0\n"
    assert sorted(p.name for p in _pasta(clone).iterdir() if p.suffix != ".sample") == ["pre-push"]


def test_pasta_de_ganchos_fora_do_clone_nao_recebe_os_ganchos_sem_pedido(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A pasta de `core.hooksPath` costuma ser partilhada por todos os repositórios da pessoa."""
    outra = tmp_path / "pasta com espaço" / "ganchos"
    git(repo, "config", "core.hooksPath", outra.as_posix())
    assert ganchos.main(["instalar"], raiz=repo) == 1
    erro = capsys.readouterr().err
    assert "core.hooksPath" in erro and outra.as_posix() in erro
    assert "Nenhum gancho foi gravado" in erro and "--forcar" in erro
    assert f'git config --local core.hooksPath "{_pasta(repo).as_posix()}"' in erro
    assert not outra.exists(), "a recusa não grava nem cria a pasta"
    with pytest.raises(ganchos.PastaPartilhada):
        ganchos.instalar(repo)

    assert ganchos.main(["instalar", "--conferir"], raiz=repo) == 1
    saida = capsys.readouterr()
    assert "falta" in saida.out and "core.hooksPath" in saida.err
    assert not outra.exists(), "--conferir não grava nada"

    # O pedido expresso grava onde o git procura (o git é quem diz a pasta).
    assert ganchos.main(["instalar", "--forcar"], raiz=repo) == 0
    assert sorted(p.name for p in outra.iterdir()) == sorted(GANCHOS)
    assert ganchos.main(["instalar", "--conferir"], raiz=repo) == 0
    assert "core.hooksPath" in capsys.readouterr().err, "em dia, e o aviso continua"


def test_pasta_de_ganchos_relativa_nao_poe_os_ganchos_na_arvore_de_trabalho(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "config", "core.hooksPath", ".meus-ganchos")
    assert ganchos.main(["instalar"], raiz=repo) == 1
    assert ".meus-ganchos" in capsys.readouterr().err
    assert git(repo, "status", "--short") == ""


def test_a_pasta_padrao_e_a_do_worktree_continuam_instalando(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O vizinho legítimo: sem `core.hooksPath`, a pasta é a do clone (no worktree, a comum)."""
    # Sem a configuração global nem a do sistema, para o teste ver a pasta padrão do git.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    assert ganchos.problema_da_pasta(repo) is None
    assert ganchos.main(["instalar"], raiz=repo) == 0
    assert sorted(p.name for p in _pasta(repo).iterdir() if p.suffix != ".sample") == sorted(
        GANCHOS
    )
    for gancho in GANCHOS:
        (_pasta(repo) / gancho).unlink()
    arvore = tmp_path / "outra árvore"
    git(repo, "worktree", "add", "--quiet", "-b", "outro", arvore.as_posix())
    assert ganchos.main(["instalar"], raiz=arvore) == 0
    assert (_pasta(repo) / "pre-commit").is_file(), "o worktree usa a pasta comum do clone"
    assert ganchos.main(["instalar", "--conferir"], raiz=arvore) == 0


def test_forcar_sobre_link_simbolico_nao_escreve_no_arquivo_de_fora(
    clone: Path, tmp_path: Path
) -> None:
    de_fora = escrever(tmp_path, "de-fora.sh", "#!/bin/sh\necho gancho de outra ferramenta\n")
    try:
        (_pasta(clone) / "pre-push").symlink_to(de_fora)
    except OSError:
        pytest.skip("este sistema não deixa criar link simbólico")
    with pytest.raises(ganchos.GanchoAlheio):
        ganchos.instalar(clone)
    anteriores = ganchos.instalar(clone, forcar=True)
    assert de_fora.read_text(encoding="utf-8") == "#!/bin/sh\necho gancho de outra ferramenta\n"
    gravado = _pasta(clone) / "pre-push"
    assert not gravado.is_symlink() and MARCA_DO_LANCADOR in gravado.read_text(encoding="utf-8")
    assert len(anteriores) == len(GANCHOS)


def test_instalar_fora_de_repositorio_e_erro_de_uso(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    for argumentos in (["instalar"], ["instalar", "--conferir"]):
        assert ganchos.main(argumentos, raiz=tmp_path) == 2
        assert "não é um repositório git" in capsys.readouterr().err


def test_nao_ha_comando_para_tirar_os_ganchos() -> None:
    """Tirar os ganchos é decisão da pessoa responsável: a ferramenta não oferece o atalho."""
    for comando in ("desinstalar", "remover", "uninstall"):
        with pytest.raises(SystemExit) as saida:
            ganchos.main([comando])
        assert saida.value.code == 2, comando


# --------------------------------------------------------------------------
# O lançador: acha o Python e repassa os argumentos e a entrada
# --------------------------------------------------------------------------

precisa_de_sh = pytest.mark.skipif(
    os.name == "nt" or shutil.which("sh") is None,
    reason="o teste monta comandos de mentira em sh e depende das permissões do POSIX",
)

# Python de mentira: grava os argumentos e a entrada padrão num arquivo e sai com 0.
PYTHON_DE_MENTIRA = """#!/bin/sh
if [ "$1" = "-c" ]; then exit {versao_serve}; fi
{{ for argumento in "$@"; do echo "$argumento"; done; cat; }} > "{registro}"
"""


def _comando_de_mentira(arquivo: Path, registro: Path, serve: bool = True) -> None:
    escrever(
        arquivo.parent,
        arquivo.name,
        PYTHON_DE_MENTIRA.format(versao_serve=0 if serve else 1, registro=registro.as_posix()),
    )
    arquivo.chmod(0o755)


def _so_o_git_no_caminho(tmp_path: Path) -> Path:
    """Pasta para o PATH com o git e os programas do sh, e sem nenhum Python."""
    pasta = tmp_path / "caminho sem python"
    pasta.mkdir()
    for programa in ("git", "sh", "cat"):
        (pasta / programa).symlink_to(shutil.which(programa))
    return pasta


def _rodar_gancho(
    raiz: Path, gancho: str, caminho: Path, *args: str, entrada: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["sh", (_pasta(raiz) / gancho).as_posix(), *args],
        cwd=raiz,
        input=entrada,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        env={"PATH": caminho.as_posix(), "HOME": raiz.as_posix()},
    )


@pytest.fixture
def clone_com_espaco(tmp_path: Path) -> Path:
    """Cópia das ferramentas num repositório cuja pasta tem espaço no nome."""
    raiz = tmp_path / "meu repositório"
    (raiz / "tools").mkdir(parents=True)
    shutil.copy2(RAIZ / "tools" / "ganchos.py", raiz / "tools" / "ganchos.py")
    git(raiz, "init", "--quiet", "--initial-branch=main")
    git(raiz, "config", "core.hooksPath", _pasta(raiz).as_posix())
    ganchos.instalar(raiz)
    return raiz


@precisa_de_sh
def test_sem_python_o_lancador_recusa_e_diz_o_porque(
    clone_com_espaco: Path, tmp_path: Path
) -> None:
    caminho = _so_o_git_no_caminho(tmp_path)
    for gancho in GANCHOS:
        resultado = _rodar_gancho(clone_com_espaco, gancho, caminho)
        assert resultado.returncode == 1, gancho
        assert "nao achei um Python" in resultado.stderr and gancho in resultado.stderr
        assert "docs/processo/contornos.md" in resultado.stderr, "a recusa diz onde ler o conserto"


@precisa_de_sh
def test_o_lancador_prefere_o_python_do_venv_e_repassa_tudo(
    clone_com_espaco: Path, tmp_path: Path
) -> None:
    caminho = _so_o_git_no_caminho(tmp_path)
    do_caminho, do_venv = tmp_path / "do-caminho.txt", tmp_path / "do venv.txt"
    _comando_de_mentira(caminho / "python3", do_caminho)
    resultado = _rodar_gancho(
        clone_com_espaco, "pre-push", caminho, "origin", "um endereço", entrada="linha do git\n"
    )
    assert resultado.returncode == 0, resultado.stderr
    ferramenta = (clone_com_espaco / "tools" / "ganchos.py").as_posix()
    assert do_caminho.read_text(encoding="utf-8").split("\n") == [
        ferramenta,
        "pre-push",
        "origin",
        "um endereço",  # argumento com espaço chega inteiro
        "linha do git",  # a entrada padrão é repassada
        "",
    ]

    do_caminho.unlink()
    _comando_de_mentira(clone_com_espaco / ".venv" / "bin" / "python", do_venv)
    assert _rodar_gancho(clone_com_espaco, "commit-msg", caminho, "m.txt").returncode == 0
    chamada = do_venv.read_text(encoding="utf-8").split("\n")
    assert chamada[:3] == [ferramenta, "commit-msg", "m.txt"]
    assert not do_caminho.exists(), "com o .venv, o Python do caminho não é chamado"


@precisa_de_sh
def test_o_lancador_pula_o_python_velho_demais(clone_com_espaco: Path, tmp_path: Path) -> None:
    caminho = _so_o_git_no_caminho(tmp_path)
    velho, novo = tmp_path / "velho.txt", tmp_path / "novo.txt"
    _comando_de_mentira(caminho / "python3", velho, serve=False)
    resultado = _rodar_gancho(clone_com_espaco, "pre-commit", caminho)
    assert resultado.returncode == 1 and "nao achei um Python" in resultado.stderr
    _comando_de_mentira(caminho / "python", novo)
    assert _rodar_gancho(clone_com_espaco, "pre-commit", caminho).returncode == 0
    assert novo.exists() and not velho.exists()


@precisa_de_sh
def test_o_lancador_pula_o_python_velho_do_venv(clone_com_espaco: Path, tmp_path: Path) -> None:
    """O `.venv` criado com um Python antigo não roda as ferramentas: vale o candidato seguinte."""
    caminho = _so_o_git_no_caminho(tmp_path)
    do_venv, do_caminho = tmp_path / "do-venv.txt", tmp_path / "do-caminho.txt"
    _comando_de_mentira(clone_com_espaco / ".venv" / "bin" / "python", do_venv, serve=False)
    resultado = _rodar_gancho(clone_com_espaco, "pre-commit", caminho)
    assert resultado.returncode == 1 and "nao achei um Python" in resultado.stderr
    _comando_de_mentira(caminho / "python3", do_caminho)
    assert _rodar_gancho(clone_com_espaco, "pre-commit", caminho).returncode == 0
    assert do_caminho.exists() and not do_venv.exists()


@precisa_de_sh
def test_o_lancador_recusa_se_a_ferramenta_sumiu(clone_com_espaco: Path, tmp_path: Path) -> None:
    caminho = _so_o_git_no_caminho(tmp_path)
    _comando_de_mentira(caminho / "python3", tmp_path / "registro.txt")
    (clone_com_espaco / "tools" / "ganchos.py").unlink()
    resultado = _rodar_gancho(clone_com_espaco, "pre-commit", caminho)
    assert resultado.returncode == 1 and "tools/ganchos.py" in resultado.stderr


def test_a_versao_minima_do_lancador_e_a_do_pyproject() -> None:
    import tomllib

    exigida = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "requires-python"
    ]
    minima = ".".join(str(parte) for parte in ganchos.PYTHON_MINIMO)
    assert exigida == f">={minima}", (
        f"o pyproject.toml exige o Python {exigida}, e o lançador dos ganchos aceita a partir "
        f"do {minima}: acerte `PYTHON_MINIMO` em tools/ganchos.py e rode "
        "`tools/ganchos.py instalar` de novo"
    )


# --------------------------------------------------------------------------
# De ponta a ponta: o git chama os ganchos instalados num repositório temporário
# --------------------------------------------------------------------------

VERIFICACAO_DE_TESTE = '''"""Verificação de teste: reprova enquanto existir `reprova.txt`."""

from tools.comum import REPROVOU, Achado

NOME = "de-teste"
DESCRICAO = "reprova enquanto existir o arquivo reprova.txt"


def verificar(ctx):
    if not (ctx.raiz / "reprova.txt").exists():
        return []
    return [
        Achado(
            nivel=REPROVOU,
            verificacao=NOME,
            arquivo="reprova.txt",
            mensagem="o arquivo de teste existe",
            conserto="apague-o",
        )
    ]
'''


@pytest.fixture
def instalado(modelo: Path, tmp_path: Path) -> Path:
    """Cópia do modelo com os ganchos instalados, pronta para o git os chamar.

    Para o teste não depender do estado do repositório de verdade, a cópia troca
    as verificações por uma só, de teste, e o ruff só olha o que o teste cria. O
    lançador acha, no `.venv` da cópia, um atalho para o Python que roda os testes.
    """
    for modulo in (modelo / "tools" / "verificacoes").glob("*.py"):
        if modulo.name != "__init__.py":
            modulo.unlink()
    escrever(modelo, "tools/verificacoes/de_teste.py", VERIFICACAO_DE_TESTE)
    escrever(modelo, "ruff.toml", 'exclude = ["tools"]\n')
    # O atalho é um script de sh, também no Windows: quem o executa é o sh que o git traz.
    python = Path(sys.executable).as_posix()
    atalho = escrever(modelo, ".venv/bin/python", f'#!/bin/sh\nexec "{python}" "$@"\n')
    atalho.chmod(0o755)
    git(modelo, "add", "-A")
    git(modelo, "commit", "--quiet", "-m", "chore: prepara a cópia de teste")
    git(modelo, "config", "core.hooksPath", _pasta(modelo).as_posix())
    assert ganchos.main(["instalar"], raiz=modelo) == 0
    return modelo


def _commit(raiz: Path, mensagem: str = BOA, *opcoes: str) -> subprocess.CompletedProcess[str]:
    return _git_solto(raiz, "commit", "--allow-empty", *opcoes, "-m", mensagem)


def test_commit_no_ramo_protegido_e_recusado_pelo_git(instalado: Path) -> None:
    antes = git(instalado, "rev-parse", "HEAD")
    recusado = _commit(instalado)
    assert recusado.returncode != 0
    assert "protegido" in recusado.stderr  # sem acento: a saída do gancho pode não vir em UTF-8
    assert git(instalado, "rev-parse", "HEAD") == antes

    git(instalado, "switch", "--quiet", "-c", SESSAO)
    aceito = _commit(instalado)
    assert aceito.returncode == 0, aceito.stderr


def test_ramo_protegido_escrito_como_texto_ainda_recusa_o_commit(instalado: Path) -> None:
    """Achado f4: `ramos_protegidos = "main"` liberava o commit no main, calado."""
    arquivo = instalado / "pyproject.toml"
    texto = arquivo.read_text(encoding="utf-8")
    assert 'ramos_protegidos = ["main"]' in texto
    arquivo.write_text(
        texto.replace('ramos_protegidos = ["main"]', 'ramos_protegidos = "main"'), encoding="utf-8"
    )
    recusado = _commit(instalado)
    assert recusado.returncode != 0 and "protegido" in recusado.stderr
    arquivo.write_text(
        texto.replace('ramos_protegidos = ["main"]', "ramos_protegidos = 7"), encoding="utf-8"
    )
    recusado = _commit(instalado)
    assert recusado.returncode != 0 and "lista de textos" in recusado.stderr


def test_mensagem_fora_do_formato_e_recusada_e_a_certa_passa(instalado: Path) -> None:
    git(instalado, "switch", "--quiet", "-c", SESSAO)
    recusado = _commit(instalado, "ajustes diversos")
    assert recusado.returncode != 0
    assert "a mensagem do commit foi recusada" in recusado.stderr
    for marca in MARCAS_QUE_DESLIGAM_A_CI[:1]:
        recusado = _commit(instalado, f"docs: ajusta o texto {marca}\n\n{RODAPE}\n")
        assert recusado.returncode != 0 and "Tire a marca" in recusado.stderr
    # Só começar como as mensagens do git não basta (achado a14).
    assert _commit(instalado, "Merge das mudanças de hoje, sem sessão").returncode != 0
    com_cerquilha = _git_solto(
        instalado,
        "commit",
        "--allow-empty",
        "-m",
        "# WIP qualquer coisa.",
        "-m",
        "feat: x",
        "-m",
        RODAPE,
    )
    assert com_cerquilha.returncode != 0, "com -m, a linha com # vira o assunto do commit"
    aceito = _commit(instalado)
    assert aceito.returncode == 0, aceito.stderr
    assert git(instalado, "log", "-1", "--format=%s") == "docs: ajusta o texto"


def test_o_gancho_roda_o_ruff_e_as_verificacoes_antes_do_commit(instalado: Path) -> None:
    pytest.importorskip("ruff", reason="o ruff não está instalado neste Python")
    git(instalado, "switch", "--quiet", "-c", SESSAO)
    torto = escrever(instalado, "torto.py", "import os\n")
    git(instalado, "add", "torto.py")
    recusado = _commit(instalado)
    assert recusado.returncode != 0
    assert "ruff check" in recusado.stderr and "torto.py" in recusado.stderr
    assert torto.read_text(encoding="utf-8") == "import os\n", "o gancho não conserta sozinho"
    torto.write_text('"""Arquivo de teste."""\n', encoding="utf-8")
    git(instalado, "add", "torto.py")

    escrever(instalado, "reprova.txt", "x\n")
    recusado = _commit(instalado)
    assert recusado.returncode != 0
    assert "de-teste" in recusado.stderr and "apague-o" in recusado.stderr
    (instalado / "reprova.txt").unlink()
    aceito = _commit(instalado)
    assert aceito.returncode == 0, aceito.stderr


def test_merge_que_cria_commit_no_ramo_protegido_e_recusado(instalado: Path) -> None:
    git(instalado, "switch", "--quiet", "-c", SESSAO)
    assert _commit(instalado).returncode == 0
    git(instalado, "switch", "--quiet", "main")
    antes = git(instalado, "rev-parse", "main")
    recusado = _git_solto(instalado, "merge", "--no-ff", "--no-edit", SESSAO)
    assert recusado.returncode != 0
    assert "o merge foi recusado" in recusado.stderr
    assert git(instalado, "rev-parse", "main") == antes
    _git_solto(instalado, "merge", "--abort")

    # O vizinho legítimo: avançar o ramo protegido sem criar commit, como no `git pull --ff-only`.
    avancou = _git_solto(instalado, "merge", "--ff-only", SESSAO)
    assert avancou.returncode == 0, avancou.stderr
    assert git(instalado, "rev-parse", "main") == git(instalado, "rev-parse", SESSAO)


def test_merge_do_ramo_principal_no_ramo_da_sessao_passa(instalado: Path) -> None:
    """A mensagem de merge que o git escreve não tem rodapé de sessão, e vale durante o merge."""
    git(instalado, "switch", "--quiet", "-c", "outro")
    assert _commit(instalado, f"docs: muda outra coisa\n\n{RODAPE}\n").returncode == 0
    git(instalado, "switch", "--quiet", "-c", SESSAO, "main")
    assert _commit(instalado).returncode == 0
    juntou = _git_solto(instalado, "merge", "--no-ff", "--no-edit", "outro")
    assert juntou.returncode == 0, juntou.stderr
    assert git(instalado, "log", "-1", "--format=%s").startswith("Merge branch 'outro'")


def test_envio_para_o_ramo_protegido_de_um_remoto_local_e_recusado(
    instalado: Path, tmp_path: Path
) -> None:
    git(instalado, "switch", "--quiet", "-c", SESSAO)
    assert _commit(instalado).returncode == 0
    servidor = tmp_path / "servidor.git"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(servidor))
    git(instalado, "remote", "add", "origin", servidor.as_posix())
    # O servidor nasce com o ramo principal (enviado sem o gancho, como quem cria o repositório).
    git(instalado, "push", "--quiet", "--no-verify", "origin", "main")
    no_servidor = git(servidor, "rev-parse", "main")
    enviado = _git_solto(instalado, "push", "--quiet", "origin", SESSAO)
    assert enviado.returncode == 0, enviado.stderr

    # O ramo protegido vem depois de outra referência (o gancho lê todas), ou escrito de
    # outro jeito, que o git resolve antes de chamar o gancho.
    for destino in ([f"{SESSAO}:refs/heads/outro", f"{SESSAO}:main"], [f"{SESSAO}:heads/main"]):
        recusado = _git_solto(instalado, "push", "--quiet", "origin", *destino)
        assert recusado.returncode != 0, destino
        assert "o envio foi recusado" in recusado.stderr
    assert git(servidor, "rev-parse", "main") == no_servidor, "o ramo protegido não mudou"
    assert git(servidor, "branch", "--list", "outro") == "", "nada do envio recusado chegou"
    removido = _git_solto(instalado, "push", "--quiet", "origin", "--delete", "main")
    assert removido.returncode != 0 and "o envio foi recusado" in removido.stderr


def test_mensagem_de_merge_num_commit_comum_e_recusada_pelo_git(instalado: Path) -> None:
    """Achado a14: o gancho de verdade pergunta ao repositório se há um merge em curso."""
    git(instalado, "switch", "--quiet", "-c", "outro")
    assert _commit(instalado, f"docs: muda outra coisa\n\n{RODAPE}\n").returncode == 0
    git(instalado, "switch", "--quiet", "-c", SESSAO, "main")
    recusado = _commit(instalado, "Merge branch 'x'")
    assert recusado.returncode == 1 and "a mensagem do commit foi recusada" in recusado.stderr
    assert _commit(instalado).returncode == 0
    juntou = _git_solto(instalado, "merge", "--no-ff", "--no-edit", "outro")
    assert juntou.returncode == 0, juntou.stderr


def _commit_pelo_editor(raiz: Path, mensagem: str, limpeza: str) -> subprocess.CompletedProcess:
    """Commit com a mensagem de um arquivo, passada por um editor que não muda nada."""
    arquivo = escrever(raiz.parent, "mensagem.txt", mensagem)
    return _git_solto(
        raiz,
        "commit",
        "--allow-empty",
        f"--cleanup={limpeza}",
        "-e",
        "-F",
        arquivo.as_posix(),
        ambiente=os.environ | {"GIT_EDITOR": "true"},
    )


@precisa_de_sh
def test_marca_em_linha_com_cerquilha_que_o_git_grava_e_recusada(instalado: Path) -> None:
    """Achado a10: com editor e `--cleanup=whitespace`, a linha com `#` entra no histórico."""
    git(instalado, "switch", "--quiet", "-c", SESSAO)
    marca = MARCAS_QUE_DESLIGAM_A_CI[0]
    antes = git(instalado, "rev-parse", "HEAD")
    for limpeza in ("whitespace", "verbatim", "strip"):
        recusado = _commit_pelo_editor(instalado, f"{BOA}#{marca}\n", limpeza)
        assert recusado.returncode == 1, limpeza
        assert "Tire a marca" in recusado.stderr
    assert git(instalado, "rev-parse", "HEAD") == antes
    # O vizinho legítimo: o comentário sem a marca, com a limpeza padrão do editor.
    aceito = _commit_pelo_editor(instalado, f"# Escreva a mensagem\n{BOA}# No ramo x\n", "strip")
    assert aceito.returncode == 0, aceito.stderr
    assert git(instalado, "log", "-1", "--format=%s") == "docs: ajusta o texto"


@pytest.fixture
def com_servidor(instalado: Path, tmp_path: Path) -> Path:
    """O clone com os ganchos, no ramo da sessão, e um remoto local que já tem o ramo principal."""
    servidor = tmp_path / "servidor.git"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(servidor))
    git(instalado, "remote", "add", "origin", servidor.as_posix())
    git(instalado, "push", "--quiet", "--no-verify", "origin", "main")
    git(instalado, "switch", "--quiet", "-c", SESSAO)
    return instalado


def _enviar(raiz: Path, *destino: str) -> subprocess.CompletedProcess[str]:
    return _git_solto(raiz, "push", "--quiet", "origin", *(destino or (SESSAO,)))


@precisa_de_sh
def test_primeira_linha_com_cerquilha_que_o_git_gravou_para_no_envio(com_servidor: Path) -> None:
    """Achado a14: o gancho de mensagem não sabe a limpeza que o git vai aplicar.

    Com editor e `--cleanup=verbatim`, a linha com `#` vira o assunto do commit. O
    gancho pre-push confere a mensagem que ficou gravada.
    """
    assert _commit(com_servidor).returncode == 0
    torto = _commit_pelo_editor(com_servidor, f"#qualquer coisa sem formato\n\n{BOA}", "verbatim")
    assert torto.returncode == 0, "o gancho de mensagem lê a linha como comentário"
    assert git(com_servidor, "log", "-1", "--format=%s") == "#qualquer coisa sem formato"
    recusado = _enviar(com_servidor)
    assert recusado.returncode != 0
    assert "o envio foi recusado" in recusado.stderr
    assert git(com_servidor, "rev-parse", "--short=10", "HEAD") in recusado.stderr
    assert "git commit --amend" in recusado.stderr
    assert _git_solto(com_servidor, "ls-remote", "--heads", "origin", SESSAO).stdout == ""

    # Corrigida a mensagem do último commit, que não foi enviado, o envio passa.
    git(com_servidor, "commit", "--quiet", "--amend", "--allow-empty", "--no-verify", "-m", BOA)
    enviado = _enviar(com_servidor)
    assert enviado.returncode == 0, enviado.stderr


def test_commit_feito_sem_o_gancho_com_a_marca_para_no_envio(com_servidor: Path) -> None:
    """A marca desliga a integração contínua: no envio é a última chance de alguém a ver.

    O git não chama o gancho de mensagem em `cherry-pick`, `revert` e `am`.
    """
    marca = MARCAS_QUE_DESLIGAM_A_CI[0]
    git(com_servidor, "switch", "--quiet", "-c", "de-fora", "main")
    com_marca = f"docs: traz de fora {marca}\n\n{RODAPE}\n"
    escrever(com_servidor, "de-fora.txt", "x\n")
    git(com_servidor, "add", "de-fora.txt")
    git(com_servidor, "commit", "--quiet", "--no-verify", "-m", com_marca)
    git(com_servidor, "switch", "--quiet", SESSAO)
    assert _commit(com_servidor).returncode == 0
    git(com_servidor, "cherry-pick", "de-fora")
    assert _commit(com_servidor).returncode == 0  # a marca não está no último commit
    recusado = _enviar(com_servidor)
    assert recusado.returncode != 0 and "Tire a marca" in recusado.stderr
    com_etiqueta = _enviar(com_servidor, "HEAD:refs/tags/v1")
    assert com_etiqueta.returncode != 0, "a etiqueta leva os mesmos commits"

    # A exceção registrada pela pessoa responsável (a mesma da verificação `commits`) libera.
    do_commit = git(com_servidor, "rev-parse", "--short=10", "HEAD~1")
    escrever(com_servidor, "tools/excecoes/commits.txt", f"{do_commit} | já está noutro ramo\n")
    enviado = _enviar(com_servidor)
    assert enviado.returncode == 0, enviado.stderr


def test_o_envio_so_confere_os_commits_que_o_remoto_ainda_nao_tem(com_servidor: Path) -> None:
    """Os vizinhos legítimos: o que já está no servidor, o merge, a reversão e a remoção."""
    # Commit fora do formato que já está no ramo principal do servidor: não é deste envio.
    git(com_servidor, "switch", "--quiet", "main")
    git(com_servidor, "commit", "--quiet", "--allow-empty", "--no-verify", "-m", "antigo, torto")
    git(com_servidor, "push", "--quiet", "--no-verify", "origin", "main")
    git(com_servidor, "switch", "--quiet", "-c", "outro")
    escrever(com_servidor, "a.txt", "a\n")
    git(com_servidor, "add", "a.txt")
    assert _commit(com_servidor, f"docs: muda outra coisa\n\n{RODAPE}\n").returncode == 0
    git(com_servidor, "switch", "--quiet", SESSAO)
    assert _commit(com_servidor).returncode == 0
    juntou = _git_solto(com_servidor, "merge", "--no-ff", "--no-edit", "outro")
    assert juntou.returncode == 0, juntou.stderr
    git(com_servidor, "revert", "--no-edit", "outro")  # o git não chama o gancho de mensagem
    enviado = _enviar(com_servidor)
    assert enviado.returncode == 0, enviado.stderr
    # Segundo envio do mesmo ramo: só o commit novo é conferido.
    assert _commit(com_servidor).returncode == 0
    assert _enviar(com_servidor).returncode == 0
    removido = _enviar(com_servidor, "--delete", SESSAO)
    assert removido.returncode == 0, removido.stderr


def test_primeiro_envio_a_um_remoto_novo_nao_confere_o_historico_antigo(
    com_servidor: Path, tmp_path: Path
) -> None:
    """O histórico do ramo protegido, de antes das regras, não trava o envio do ramo novo."""
    assuntos = git(com_servidor, "log", "--format=%B", "main")
    assert RODAPE not in assuntos, "o histórico da cópia de teste é anterior às regras"
    assert _commit(com_servidor).returncode == 0
    novo = tmp_path / "novo.git"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(novo))
    pelo_endereco = _git_solto(com_servidor, "push", "--quiet", novo.as_posix(), SESSAO)
    assert pelo_endereco.returncode == 0, pelo_endereco.stderr
    # Segundo envio pelo endereço: o que a referência já tinha no remoto fica de fora.
    git(com_servidor, "commit", "--quiet", "--allow-empty", "--no-verify", "-m", "torto")
    recusado = _git_solto(com_servidor, "push", "--quiet", novo.as_posix(), SESSAO)
    assert recusado.returncode != 0 and "(`torto`)" in recusado.stderr
    assert recusado.stderr.count("commit ") >= 1 and "docs: ajusta o texto" not in recusado.stderr


def test_reversao_escrita_a_mao_com_hash_inventado_e_recusada_pelo_git(instalado: Path) -> None:
    """Achado a14: a dispensa da reversão confere o commit citado."""
    git(instalado, "switch", "--quiet", "-c", SESSAO)
    escrever(instalado, "a.txt", "a\n")
    git(instalado, "add", "a.txt")
    assert _commit(instalado).returncode == 0
    recusado = _git_solto(
        instalado,
        "commit",
        "--allow-empty",
        "-m",
        'Revert "qualquer coisa, sem sessão e sem formato"',
        "-m",
        "This reverts commit 0000000 (não existe).",
    )
    assert recusado.returncode == 1 and "falta o rodap" in recusado.stderr
    # A reversão que o git escreve, confirmada num `git commit`, passa pelo gancho.
    git(instalado, "revert", "--no-commit", "HEAD")
    aceito = _git_solto(instalado, "commit", "--no-edit")
    assert aceito.returncode == 0, aceito.stderr
    assert git(instalado, "log", "-1", "--format=%s") == 'Revert "docs: ajusta o texto"'


def test_o_que_ja_passou_pelo_envio_nao_e_conferido_de_novo(
    instalado: Path, tmp_path: Path
) -> None:
    """Cada jeito de saber que o commit não é novo: ramo protegido, referência e remoto."""
    novo = tmp_path / "novo.git"
    git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(novo))
    endereco = novo.as_posix()
    git(instalado, "switch", "--quiet", "-c", SESSAO)
    assert _commit(instalado).returncode == 0
    # Clone sem remoto nenhum: o histórico antigo só é reconhecido pelo ramo protegido local.
    primeiro = _git_solto(instalado, "push", "--quiet", endereco, SESSAO)
    assert primeiro.returncode == 0, primeiro.stderr

    # O commit torto que a referência já tem no remoto não é deste envio.
    git(instalado, "commit", "--quiet", "--allow-empty", "--no-verify", "-m", "torto")
    git(instalado, "push", "--quiet", "--no-verify", endereco, SESSAO)
    assert _commit(instalado).returncode == 0
    segundo = _git_solto(instalado, "push", "--quiet", endereco, SESSAO)
    assert segundo.returncode == 0, segundo.stderr

    # Ramo novo, feito sobre o que o clone sabe que o remoto já tem em outro ramo.
    git(instalado, "remote", "add", "origin", endereco)
    git(instalado, "fetch", "--quiet", "origin")
    git(instalado, "switch", "--quiet", "-c", "sessao/2026-01-15-02-outra")
    assert _commit(instalado).returncode == 0
    terceiro = _git_solto(instalado, "push", "--quiet", "origin", "sessao/2026-01-15-02-outra")
    assert terceiro.returncode == 0, terceiro.stderr
