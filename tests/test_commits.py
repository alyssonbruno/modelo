"""Testes da verificação `commits` (tools/verificacoes/commits.py).

Os commits de teste são feitos num repositório temporário (fixture `repo`).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import RAIZ, escrever, git, so_se_ligada

from tools import verificar
from tools.comum import REPROVOU, Contexto, ErroDeUso, eh_repositorio_git
from tools.ganchos import MARCAS_QUE_DESLIGAM_A_CI
from tools.verificacoes import commits

SESSAO = "sessao/2026-01-15-01-exemplo"
BOA = "docs: ajusta o texto\n\nSessao: 2026-01-15-01\n"
COM_OUTROS_RODAPES = (
    "feat(tools): cria a guarda\n\nExplica o porquê.\n\n"
    "Sessao: 2026-01-15-01\nADR: 0009\nCo-Authored-By: Pessoa de Teste <pessoa@example.com>\n"
)
RUIM = "ajustes diversos\n"


def _commit(raiz: Path, mensagem: str) -> str:
    git(raiz, "commit", "--quiet", "--allow-empty", "-m", mensagem)
    return git(raiz, "rev-parse", "HEAD")


def _ramo_da_sessao(raiz: Path) -> None:
    git(raiz, "switch", "--quiet", "-c", SESSAO)


def _verificar(raiz: Path, base: str | None = "main") -> list:
    return commits.verificar(Contexto(raiz=raiz, base=base))


def test_contrato_do_modulo() -> None:
    assert commits.NOME == "commits"
    assert commits.DESCRICAO
    assert commits.PRECISA_DE_BASE is True


def test_commits_no_formato_passam(repo: Path) -> None:
    _ramo_da_sessao(repo)
    _commit(repo, BOA)
    _commit(repo, COM_OUTROS_RODAPES)
    assert _verificar(repo) == []


def test_commit_fora_do_formato_reprova_e_diz_o_conserto(repo: Path) -> None:
    _ramo_da_sessao(repo)
    _commit(repo, BOA)
    ruim = _commit(repo, RUIM)
    achados = _verificar(repo)
    assert len(achados) == 2  # a primeira linha fora do formato e a falta do rodapé
    for achado in achados:
        assert achado.nivel == REPROVOU
        assert achado.verificacao == "commits"
        assert ruim[:10] in achado.mensagem
        assert "ajustes diversos" in achado.mensagem
        assert "tools/excecoes/commits.txt" in achado.conserto
        assert "não reescreva o histórico" in achado.conserto
    assert any("não segue o formato" in achado.mensagem for achado in achados)
    assert any("falta o rodapé" in achado.mensagem for achado in achados)


def test_so_olha_os_commits_depois_da_base(repo: Path) -> None:
    _commit(repo, RUIM)  # fica no ramo main: está na base e não é conferido
    _ramo_da_sessao(repo)
    _commit(repo, BOA)
    assert _verificar(repo) == []


def test_commit_de_merge_fica_de_fora(repo: Path) -> None:
    _ramo_da_sessao(repo)
    _commit(repo, BOA)
    git(repo, "switch", "--quiet", "main")
    _commit(repo, "docs: muda o ramo principal\n\nSessao: 2026-01-14-01\n")
    git(repo, "switch", "--quiet", SESSAO)
    git(repo, "merge", "--quiet", "--no-ff", "-m", "juntando o ramo principal", "main")
    assert git(repo, "rev-list", "--merges", "--count", "main..HEAD") == "1"
    assert _verificar(repo) == []


def test_excecao_pelo_comeco_do_hash(repo: Path) -> None:
    _ramo_da_sessao(repo)
    ruim = _commit(repo, RUIM)
    assert _verificar(repo)
    escrever(
        repo,
        "tools/excecoes/commits.txt",
        f"# cabeçalho\n{ruim[:8]} | enviado antes de os ganchos estarem instalados\n",
    )
    assert _verificar(repo) == []


def test_chave_de_excecao_que_nao_e_hash_reprova(repo: Path) -> None:
    _ramo_da_sessao(repo)
    _commit(repo, BOA)
    escrever(repo, "tools/excecoes/commits.txt", "abc | curta demais\ntodos | não é um hash\n")
    achados = _verificar(repo)
    assert len(achados) == 2
    assert {achado.nivel for achado in achados} == {REPROVOU}
    assert {achado.arquivo for achado in achados} == {"tools/excecoes/commits.txt"}


def test_base_que_nao_existe_reprova_com_o_conserto(repo: Path) -> None:
    (achado,) = _verificar(repo, base="origin/nao-existe")
    assert achado.nivel == REPROVOU
    assert "não consegui listar os commits" in achado.mensagem
    assert "git fetch" in achado.conserto


def test_sem_base_nao_confere_nada(repo: Path) -> None:
    _ramo_da_sessao(repo)
    _commit(repo, RUIM)
    assert _verificar(repo, base=None) == []


def test_o_executor_pula_sem_base_e_roda_com_base(repo: Path) -> None:
    _ramo_da_sessao(repo)
    _commit(repo, RUIM)
    resultados, puladas = verificar.rodar(raiz=repo, so=["commits"])
    assert resultados == [] and puladas == ["commits"]
    resultados, puladas = verificar.rodar(raiz=repo, base="main", so=["commits"])
    assert puladas == []
    ((nome, _, achados),) = resultados
    assert nome == "commits" and achados
    assert verificar.veredito(achados) == REPROVOU


def test_mensagem_que_so_comeca_como_as_do_git_reprova(repo: Path) -> None:
    """Achado a14: o `git log --no-merges` já tira os merges; o que sobra é commit comum."""
    _ramo_da_sessao(repo)
    de_merge = _commit(repo, "Merge das mudanças de hoje, sem sessão")
    com_cerquilha = _commit(repo, "# WIP qualquer coisa.\n\nfeat: x\n\nSessao: 2026-01-15-01\n")
    assert git(repo, "log", "-1", "--format=%s") == "# WIP qualquer coisa."
    de_rebase = _commit(repo, "fixup! docs: ajusta o texto")
    achados = _verificar(repo)
    for commit in (de_merge, com_cerquilha, de_rebase):
        assert any(commit[:10] in achado.mensagem for achado in achados), commit
    assert any("# WIP qualquer coisa." in achado.mensagem for achado in achados)


def test_reversao_e_reversao_da_reversao_que_o_git_escreve_passam(repo: Path) -> None:
    _ramo_da_sessao(repo)
    escrever(repo, "a.txt", "a\n")
    git(repo, "add", "a.txt")
    _commit(repo, BOA)
    git(repo, "revert", "--no-edit", "HEAD")
    git(repo, "revert", "--no-edit", "HEAD")
    assuntos = git(repo, "log", "--format=%s", "main..HEAD").split("\n")
    assert assuntos[0].startswith(("Reapply ", "Revert ")) and assuntos[1].startswith("Revert ")
    assert _verificar(repo) == []


def test_reversao_escrita_a_mao_reprova(repo: Path) -> None:
    """Achado a14: bastavam `Revert "..."` e um hash qualquer no corpo para dispensar o formato."""
    _ramo_da_sessao(repo)
    escrever(repo, "a.txt", "a\n")
    git(repo, "add", "a.txt")
    revertido = _commit(repo, BOA)
    inventado = _commit(
        repo, 'Revert "qualquer coisa, sem sessão e sem formato"\n\nThis reverts commit 0000000.\n'
    )
    outro_assunto = _commit(
        repo, f'Revert "qualquer coisa, sem formato"\n\nThis reverts commit {revertido}.\n'
    )
    # O commit citado existe e tem o assunto, mas não está no histórico do que o cita.
    git(repo, "switch", "--quiet", "-c", "outro", "main")
    de_outro_ramo = _commit(repo, "docs: fica noutro ramo\n\nSessao: 2026-01-15-01\n")
    git(repo, "switch", "--quiet", SESSAO)
    de_fora = _commit(
        repo, f'Revert "docs: fica noutro ramo"\n\nThis reverts commit {de_outro_ramo}.\n'
    )
    git(repo, "revert", "--no-edit", revertido)  # a de verdade, vizinha das escritas à mão
    achados = _verificar(repo)
    for commit in (inventado, outro_assunto, de_fora):
        assert any(commit[:10] in achado.mensagem for achado in achados), commit
    reprovados = {achado.mensagem.split()[1] for achado in achados}
    assert reprovados == {inventado[:10], outro_assunto[:10], de_fora[:10]}


def test_commit_com_marca_que_desliga_a_integracao_continua_reprova(repo: Path) -> None:
    _ramo_da_sessao(repo)
    marca = MARCAS_QUE_DESLIGAM_A_CI[0]
    marcado = _commit(repo, f"docs: ajusta o texto {marca}\n\nSessao: 2026-01-15-01\n")
    (achado,) = _verificar(repo)
    assert marcado[:10] in achado.mensagem and "Tire a marca" in achado.mensagem
    # O commit já enviado não se reescreve: a exceção, com o motivo, o deixa passar.
    escrever(repo, "tools/excecoes/commits.txt", f"{marcado[:8]} | feito antes da regra\n")
    assert _verificar(repo) == []


def test_base_que_comeca_por_hifen_nao_vira_opcao_do_git(repo: Path) -> None:
    """Achado f8: `--base=--output=x` fazia o `git log` gravar um arquivo e não conferir nada."""
    _ramo_da_sessao(repo)
    _commit(repo, RUIM)
    alvo = repo / "injetado"
    base = f"--output={alvo.as_posix()}"
    (achado,) = _verificar(repo, base=base)
    assert achado.nivel == REPROVOU and "não consegui listar os commits" in achado.mensagem
    with pytest.raises(ErroDeUso, match="--base"):
        verificar.rodar(raiz=repo, base=base, so=["commits"])
    assert verificar.main(["--so", "commits", f"--base={base}"], raiz=repo) == 2
    assert list(repo.glob("injetado*")) == [], "o valor de --base virou opção do git"
    # O vizinho legítimo: a base pode ser um hash, um ramo ou uma referência com barra.
    assert verificar.main(["--so", "commits", "--base", "main"], raiz=repo) == 1
    assert _verificar(repo, base=git(repo, "rev-parse", "HEAD")) == []


def test_no_repositorio_de_verdade_as_excecoes_sao_validas() -> None:
    """Só leitura: com a base no próprio HEAD não há commits, e sobram só as chaves."""
    so_se_ligada("commits")
    if not eh_repositorio_git(RAIZ):
        pytest.skip("esta cópia do modelo não é um repositório git")
    assert commits.verificar(Contexto(raiz=RAIZ, base="HEAD")) == []
