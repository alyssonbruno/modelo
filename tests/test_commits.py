"""Testes da verificação `commits` (tools/verificacoes/commits.py).

Os commits de teste são feitos num repositório temporário (fixture `repo`).
"""

from __future__ import annotations

from pathlib import Path

from conftest import RAIZ, escrever, git

from tools import verificar
from tools.comum import REPROVOU, Contexto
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


def test_no_repositorio_de_verdade_as_excecoes_sao_validas() -> None:
    """Só leitura: com a base no próprio HEAD não há commits, e sobram só as chaves."""
    assert commits.verificar(Contexto(raiz=RAIZ, base="HEAD")) == []
