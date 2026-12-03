"""Testes de tools/sessao.py: abrir, mostrar e encerrar a sessão, de ponta a ponta.

Tudo roda na cópia mínima do modelo (fixture `modelo`), num repositório git
temporário. O encerramento é sempre chamado com --rapido, salvo nos testes que
trocam `sessao._rodar_modulo`: sem isso, o pytest chamaria a si mesmo. A cópia
mínima não tem os arquivos que as outras verificações exigem, então
`verificar.rodar` é trocado por uma função de teste.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.conftest import escrever, git
from tools import ganchos, sessao
from tools.comum import (
    ARQUIVO_ESTADO,
    AVISO,
    INDICE_ADR,
    INDICE_SESSOES,
    MARCADOR,
    MODELO_LOG,
    REPROVOU,
    Achado,
    ErroDeUso,
    sessao_aberta,
)

HOJE = "2026-01-15"
ID = f"{HOJE}-01"
TEMA = "tema-de-teste"
RAMO = f"sessao/{ID}-{TEMA}"
LOG = f"docs/sessoes/{ID}-{TEMA}.md"
DO_ENCERRAMENTO = (LOG, ARQUIVO_ESTADO, INDICE_ADR, INDICE_SESSOES)


@pytest.fixture(autouse=True)
def _data_fixa(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODELO_HOJE", HOJE)


@pytest.fixture
def verificacoes(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Troca `verificar.rodar`. O teste põe em `resultados` o que ele deve devolver.

    Guarda em `log` e em `indice` o que as verificações enxergaram ao rodar.
    """
    estado = SimpleNamespace(resultados=[], chamadas=0, log="", indice="")

    def rodar(raiz: Path, base: str | None = None, so: list[str] | None = None):
        estado.chamadas += 1
        estado.log = (raiz / LOG).read_text(encoding="utf-8")
        estado.indice = (raiz / INDICE_SESSOES).read_text(encoding="utf-8")
        return estado.resultados, []

    monkeypatch.setattr(sessao.verificar, "rodar", rodar)
    return estado


def abrir(raiz: Path, capsys: pytest.CaptureFixture[str], *opcoes: str, tema: str = TEMA) -> str:
    """Abre a sessão pela linha de comando e devolve o que ela imprimiu."""
    assert sessao.main(["abrir", tema, "--sem-ganchos", *opcoes], raiz=raiz) == 0
    saida = capsys.readouterr()
    return saida.out + saida.err


def preencher_log(raiz: Path, em_andamento: str = "Nada.", caminho: str = LOG) -> None:
    """Preenche todos os campos do log, como o agente faz ao longo da sessão."""
    texto = (raiz / caminho).read_text(encoding="utf-8")
    texto = re.sub(r"<!-- preencher.*?-->", "Preenchido no teste.", texto, flags=re.DOTALL)
    texto = texto.replace(
        "## Em andamento\n\nPreenchido no teste.", f"## Em andamento\n\n{em_andamento}"
    )
    assert MARCADOR not in texto
    escrever(raiz, caminho, texto)


def atualizar_estado(raiz: Path, identificador: str = ID) -> None:
    escrever(
        raiz,
        ARQUIVO_ESTADO,
        "# Estado do projeto\n\n"
        f"**Última atualização:** {HOJE}, na sessão [{identificador} ({TEMA})]"
        f"({identificador}-{TEMA}.md)\n\n## Resumo\n\nTudo pronto.\n",
    )


def pronta_para_encerrar(raiz: Path, capsys: pytest.CaptureFixture[str]) -> None:
    abrir(raiz, capsys)
    preencher_log(raiz)
    atualizar_estado(raiz)


def retrato(raiz: Path) -> dict[str, object]:
    """O que não pode mudar quando a ferramenta recusa."""
    arquivos = {nome: (raiz / nome).read_bytes() for nome in DO_ENCERRAMENTO}
    return {
        **arquivos,
        "HEAD": git(raiz, "rev-parse", "HEAD"),
        "ramo": git(raiz, "branch", "--show-current"),
        "status": git(raiz, "status", "--porcelain"),
    }


def campo(raiz: Path, nome: str, caminho: str = LOG) -> str:
    texto = (raiz / caminho).read_text(encoding="utf-8")
    achou = re.search(rf"^- \*\*{re.escape(nome)}:\*\* (.*)$", texto, re.M)
    assert achou, f"o log não tem o campo {nome}"
    return achou.group(1)


def arquivos_do_commit(raiz: Path, commit: str = "HEAD") -> set[str]:
    return set(git(raiz, "show", "--name-only", "--format=", commit).split())


# --------------------------------------------------------------------------
# abrir
# --------------------------------------------------------------------------


def test_abrir_cria_o_ramo_o_log_o_indice_e_o_commit(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = git(modelo, "rev-parse", "HEAD")
    saida = abrir(modelo, capsys)

    assert git(modelo, "branch", "--show-current") == RAMO
    assert git(modelo, "rev-parse", "HEAD~1") == base, "o ramo parte do commit em que se estava"

    texto = (modelo / LOG).read_text(encoding="utf-8")
    assert texto.split("\n")[0] == f"# Sessão {ID}: Tema de teste"
    assert campo(modelo, "Data") == HOJE
    assert campo(modelo, "Situação") == "aberta"
    assert campo(modelo, "Ramo") == f"`{RAMO}`"
    assert campo(modelo, "Commit base") == f"`{base[:12]}`"
    assert campo(modelo, "Log anterior") == "nenhum (primeira sessão)"
    assert f"rodapé `Sessao: {ID}`" in texto
    assert "{{" not in texto and "}}" not in texto, "sobrou campo do modelo sem trocar"
    assert b"\r" not in (modelo / LOG).read_bytes()

    indice = (modelo / INDICE_SESSOES).read_text(encoding="utf-8")
    assert f"| [{ID}]({ID}-{TEMA}.md) | Tema de teste | aberta |" in indice

    assert git(modelo, "log", "-1", "--format=%B") == (
        f"docs(sessao): abre a sessão {ID} ({TEMA})\n\nSessao: {ID}"
    )
    assert git(modelo, "log", "-1", "--format=%(trailers:key=Sessao,valueonly)") == ID
    assert arquivos_do_commit(modelo) == {LOG, INDICE_ADR, INDICE_SESSOES}
    assert git(modelo, "status", "--porcelain") == ""

    assert f"Log: {LOG}" in saida
    assert 'Preencha "Pedidos" e "Objetivo"' in saida
    assert f"git push -u origin {RAMO}" in saida and "PR em rascunho" in saida
    assert ".agents/skills/sessao/SKILL.md" in saida
    assert sessao_aberta(modelo).id == ID


def test_abrir_recusa_repositorio_sem_commit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(tmp_path, "init", "--quiet", "--initial-branch=main")
    assert sessao.main(["abrir", "tema", "--sem-ganchos"], raiz=tmp_path) == 2
    assert "o repositório ainda não tem commit" in capsys.readouterr().err


def test_abrir_com_titulo(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    abrir(modelo, capsys, "--titulo", "  Relatório do  primeiro trimestre ")
    primeira = (modelo / LOG).read_text(encoding="utf-8").split("\n")[0]
    assert primeira == f"# Sessão {ID}: Relatório do primeiro trimestre"
    assert "| Relatório do primeiro trimestre | aberta |" in (modelo / INDICE_SESSOES).read_text(
        encoding="utf-8"
    )
    assert sessao.main(["abrir", "outro", "--titulo", "  "], raiz=modelo) == 2
    assert "--titulo" in capsys.readouterr().err


def test_abrir_duas_vezes_no_mesmo_dia_sobe_o_numero(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    abrir(modelo, capsys)
    saida = abrir(modelo, capsys, tema="segundo-tema")
    segundo = f"docs/sessoes/{HOJE}-02-segundo-tema.md"
    assert git(modelo, "branch", "--show-current") == f"sessao/{HOJE}-02-segundo-tema"
    assert (modelo / segundo).is_file()
    assert campo(modelo, "Log anterior", segundo) == f"[{ID} ({TEMA})]({ID}-{TEMA}.md)"
    assert f"a sessão {ID} continua aberta" in saida
    assert "Em geral se parte do ramo principal atualizado" in saida
    assert git(modelo, "log", "-1", "--format=%s") == (
        f"docs(sessao): abre a sessão {HOJE}-02 (segundo-tema)"
    )


def test_numero_do_dia_olha_os_ramos_quando_o_log_nao_esta_a_vista(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    abrir(modelo, capsys)
    git(modelo, "switch", "--quiet", "main")  # no ramo principal, o log da primeira não existe
    assert not (modelo / LOG).exists()
    abrir(modelo, capsys, tema="segundo-tema")
    assert git(modelo, "branch", "--show-current") == f"sessao/{HOJE}-02-segundo-tema"


def test_numero_do_dia_olha_ramos_locais_e_remotos(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(modelo, "branch", f"sessao/{HOJE}-03-local")
    git(modelo, "update-ref", f"refs/remotes/origin/sessao/{HOJE}-07-remota", "HEAD")
    git(modelo, "branch", "sessao/2026-01-14-40-de-ontem")
    git(modelo, "branch", f"rascunho-{HOJE}-55")  # sem o prefixo: não é ramo de sessão
    abrir(modelo, capsys, tema="oitava")
    assert git(modelo, "branch", "--show-current") == f"sessao/{HOJE}-08-oitava"


def test_abrir_no_ramo_atual_fica_no_ramo(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    git(modelo, "switch", "--quiet", "-c", "ferramenta/nome-imposto")
    saida = abrir(modelo, capsys, "--ramo-atual")
    assert git(modelo, "branch", "--show-current") == "ferramenta/nome-imposto"
    assert campo(modelo, "Ramo") == "`ferramenta/nome-imposto`"
    assert git(modelo, "branch", "--list", "sessao/*") == ""
    assert "Em geral se parte" not in saida
    assert sessao_aberta(modelo).id == ID


def test_abrir_no_ramo_atual_recusa_ramo_protegido(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    antes = git(modelo, "rev-parse", "HEAD")
    assert sessao.main(["abrir", TEMA, "--ramo-atual", "--sem-ganchos"], raiz=modelo) == 2
    assert "ramo protegido" in capsys.readouterr().err
    assert not (modelo / LOG).exists()
    assert git(modelo, "rev-parse", "HEAD") == antes
    assert git(modelo, "status", "--porcelain") == ""


@pytest.mark.parametrize(
    ("tema", "sugestao"),
    [
        ("Tema Inválido", "tema-invalido"),
        ("com_sublinhado", "com-sublinhado"),
        ("-comeca-com-hifen", "comeca-com-hifen"),
        ("!!!", ""),
    ],
)
def test_abrir_recusa_tema_invalido_e_sugere(
    modelo: Path, capsys: pytest.CaptureFixture[str], tema: str, sugestao: str
) -> None:
    assert sessao.main(["abrir", "--sem-ganchos", "--", tema], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "fora do formato" in erro
    assert (f"Sugestão: {sugestao}" in erro) if sugestao else ("Sugestão" not in erro)
    assert git(modelo, "branch", "--show-current") == "main"
    assert git(modelo, "branch", "--list", "sessao/*") == ""
    assert git(modelo, "status", "--porcelain") == ""


def test_abrir_recusa_arvore_suja(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    escrever(modelo, "rascunho.txt", "sem commit\n")
    assert sessao.main(["abrir", TEMA, "--sem-ganchos"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "alterações sem commit" in erro and "rascunho.txt" in erro
    assert git(modelo, "branch", "--show-current") == "main"
    assert not (modelo / LOG).exists()


def test_abrir_recusa_fora_de_repositorio_git(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert sessao.main(["abrir", TEMA, "--sem-ganchos"], raiz=tmp_path) == 2
    assert "não é um repositório git" in capsys.readouterr().err


def test_abrir_sem_commit_deixa_o_log_e_o_indice_por_commitar(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    antes = git(modelo, "rev-parse", "HEAD")
    saida = abrir(modelo, capsys, "--sem-commit")
    assert git(modelo, "branch", "--show-current") == RAMO
    assert git(modelo, "rev-parse", "HEAD") == antes
    assert (modelo / LOG).is_file()
    assert LOG in git(modelo, "status", "--porcelain", "--untracked-files=all")
    assert f"Sessao: {ID}" in saida


def test_abrir_recusa_modelo_com_campo_desconhecido(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    texto = (modelo / MODELO_LOG).read_text(encoding="utf-8")
    escrever(modelo, MODELO_LOG, texto + "\n{{OUTRO_CAMPO}}\n")
    git(modelo, "commit", "--quiet", "-am", "docs: muda o modelo do log")
    assert sessao.main(["abrir", TEMA, "--sem-ganchos"], raiz=modelo) == 2
    assert "{{OUTRO_CAMPO}}" in capsys.readouterr().err
    assert git(modelo, "branch", "--show-current") == "main"
    assert git(modelo, "status", "--porcelain") == ""


def test_abrir_recusa_antes_de_criar_o_ramo_se_o_indice_nao_tem_marcadores(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    escrever(modelo, INDICE_SESSOES, "# Sessões\n")
    git(modelo, "commit", "--quiet", "-am", "docs: tira os marcadores")
    assert sessao.main(["abrir", TEMA, "--sem-ganchos"], raiz=modelo) == 2
    assert "marcadores" in capsys.readouterr().err
    assert git(modelo, "branch", "--show-current") == "main"
    assert git(modelo, "branch", "--list", "sessao/*") == ""
    assert not (modelo / LOG).exists()


def test_commit_de_abertura_que_falha_desfaz_a_abertura(
    modelo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    antes = git(modelo, "rev-parse", "HEAD")

    def commit_recusado(*args: object, **kwargs: object) -> None:
        raise ErroDeUso("`git commit` falhou: o gancho recusou a mensagem")

    monkeypatch.setattr(sessao, "_commit", commit_recusado)
    assert sessao.main(["abrir", TEMA, "--sem-ganchos"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "a abertura foi desfeita" in erro and "o gancho recusou" in erro
    assert "--sem-commit" in erro
    assert git(modelo, "branch", "--show-current") == "main"
    assert git(modelo, "branch", "--list", "sessao/*") == ""
    assert git(modelo, "rev-parse", "HEAD") == antes
    assert git(modelo, "status", "--porcelain", "--untracked-files=all") == ""


# --------------------------------------------------------------------------
# abrir: ganchos do git
# --------------------------------------------------------------------------


def _ganchos_no_clone(raiz: Path) -> list[str]:
    pasta = raiz / ".git" / "hooks"
    return (
        sorted(p.name for p in pasta.iterdir() if p.suffix != ".sample") if pasta.is_dir() else []
    )


@pytest.fixture
def clone(modelo: Path) -> Path:
    """A cópia do modelo, com a pasta de ganchos do próprio clone."""
    # Uma configuração global de ganchos não pode desviar o teste.
    git(modelo, "config", "core.hooksPath", (modelo / ".git" / "hooks").as_posix())
    return modelo


@pytest.fixture
def clone_que_passa(clone: Path) -> Path:
    """Clone em que os ganchos têm como passar, sem depender do repositório de verdade.

    Fica sem as verificações (a cópia mínima não tem tudo o que elas cobram), e o
    lançador acha no `.venv` da cópia um atalho para o Python que roda os testes.
    """
    for modulo in (clone / "tools" / "verificacoes").glob("*.py"):
        if modulo.name != "__init__.py":
            modulo.unlink()
    escrever(clone, "ruff.toml", 'exclude = ["tools"]\n')
    # O atalho é um script de sh, também no Windows: quem o executa é o sh que o git traz.
    python = Path(sys.executable).as_posix()
    atalho = escrever(clone, ".venv/bin/python", f'#!/bin/sh\nexec "{python}" "$@"\n')
    atalho.chmod(0o755)
    git(clone, "add", "-A")
    git(clone, "commit", "--quiet", "-m", "chore: prepara a cópia de teste")
    return clone


def test_abrir_instala_os_ganchos_e_o_commit_de_abertura_passa_por_eles_sem_rede(
    clone_que_passa: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Achado s1: com o gerenciador antigo, o primeiro commit baixava os ganchos da rede."""
    for variavel in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY"):
        monkeypatch.setenv(variavel, "http://127.0.0.1:9")  # porta morta: nada sai daqui
    assert sessao.main(["abrir", TEMA], raiz=clone_que_passa) == 0
    assert "Ganchos do git instalados." in capsys.readouterr().out
    assert _ganchos_no_clone(clone_que_passa) == sorted(ganchos.GANCHOS)
    assert ganchos.main(["instalar", "--conferir"], raiz=clone_que_passa) == 0
    capsys.readouterr()
    assert git(clone_que_passa, "log", "-1", "--format=%s").startswith("docs(sessao): abre")
    # Os ganchos ficaram valendo: o commit seguinte, fora do formato, é recusado pelo git.
    recusado = subprocess.run(
        ["git", "commit", "--allow-empty", "-m", "ajustes"],
        cwd=clone_que_passa,
        capture_output=True,
        check=False,
    )
    assert recusado.returncode != 0


def test_abrir_sem_ganchos_nao_instala(clone: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert sessao.main(["abrir", TEMA, "--sem-ganchos"], raiz=clone) == 0
    assert _ganchos_no_clone(clone) == []
    assert "Ganchos do git instalados." not in capsys.readouterr().out


def test_abrir_com_os_ganchos_em_dia_nao_grava_nem_anuncia(
    clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ganchos.instalar(clone)
    assert sessao.main(["abrir", TEMA, "--sem-commit"], raiz=clone) == 0
    assert "Ganchos do git instalados." not in capsys.readouterr().out


def test_abrir_nao_sobrescreve_gancho_alheio_e_avisa(
    clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    alheio = escrever(clone, ".git/hooks/pre-commit", "#!/bin/sh\nexit 0\n")
    alheio.chmod(0o755)
    assert sessao.main(["abrir", TEMA], raiz=clone) == 0
    erro = capsys.readouterr().err
    assert "aviso:" in erro and "os ganchos do git não foram instalados" in erro
    assert "--forcar" in erro, "o aviso diz o que fazer"
    assert alheio.read_text(encoding="utf-8") == "#!/bin/sh\nexit 0\n"
    assert _ganchos_no_clone(clone) == ["pre-commit"]
    assert git(clone, "log", "-1", "--format=%s").startswith("docs(sessao): abre a sessão")


def test_falha_ao_gravar_os_ganchos_so_avisa(
    clone: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def sem_permissao(raiz: Path, forcar: bool = False) -> dict:
        raise PermissionError("pasta só de leitura")

    monkeypatch.setattr(ganchos, "instalar", sem_permissao)
    assert sessao.main(["abrir", TEMA], raiz=clone) == 0
    erro = capsys.readouterr().err
    assert "aviso:" in erro and "pasta só de leitura" in erro
    assert "tools/ganchos.py instalar" in erro
    assert git(clone, "log", "-1", "--format=%s").startswith("docs(sessao): abre a sessão")


def test_abertura_desfeita_leva_junto_os_ganchos_que_ela_instalou(
    clone: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Achado s1: a abertura era desfeita e os ganchos ficavam, travando a tentativa seguinte."""
    antes = git(clone, "rev-parse", "HEAD")

    def commit_recusado(*args: object, **kwargs: object) -> None:
        raise ErroDeUso("`git commit` falhou: o gancho recusou")

    monkeypatch.setattr(sessao, "_commit", commit_recusado)
    assert sessao.main(["abrir", TEMA], raiz=clone) == 2
    erro = capsys.readouterr().err
    assert "a abertura foi desfeita" in erro and "também foram retirados" in erro
    assert _ganchos_no_clone(clone) == []
    assert git(clone, "branch", "--show-current") == "main"
    assert git(clone, "rev-parse", "HEAD") == antes
    assert git(clone, "status", "--porcelain", "--untracked-files=all") == ""
    # A saída que a mensagem oferece destrava de verdade.
    monkeypatch.undo()
    assert sessao.main(["abrir", TEMA, "--sem-commit", "--sem-ganchos"], raiz=clone) == 0


def test_abertura_desfeita_nao_tira_gancho_que_ja_estava_la(
    clone: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    ganchos.instalar(clone)
    velho = clone / ".git" / "hooks" / "pre-push"
    antigo = f"#!/bin/sh\n# {ganchos.MARCA_DO_LANCADOR}: versão antiga\nexit 0\n"
    velho.write_text(antigo, encoding="utf-8")

    def commit_recusado(*args: object, **kwargs: object) -> None:
        raise ErroDeUso("`git commit` falhou: o gancho recusou")

    monkeypatch.setattr(sessao, "_commit", commit_recusado)
    assert sessao.main(["abrir", TEMA], raiz=clone) == 2
    capsys.readouterr()
    assert _ganchos_no_clone(clone) == sorted(ganchos.GANCHOS), "os que já estavam ficam"
    assert velho.read_text(encoding="utf-8") == antigo, "o regravado volta ao que era"


def test_abrir_com_ramos_protegidos_no_tipo_errado(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Achado f4: texto vale como lista de um item; outro tipo é erro, e não lista vazia."""
    arquivo = modelo / "pyproject.toml"
    texto = arquivo.read_text(encoding="utf-8")
    assert 'ramos_protegidos = ["main"]' in texto
    arquivo.write_text(
        texto.replace('ramos_protegidos = ["main"]', "ramos_protegidos = 7"), encoding="utf-8"
    )
    git(modelo, "commit", "--quiet", "-am", "chore: muda a configuração")
    assert sessao.main(["abrir", TEMA, "--sem-ganchos"], raiz=modelo) == 2
    assert "lista de textos" in capsys.readouterr().err
    arquivo.write_text(
        texto.replace('ramos_protegidos = ["main"]', 'ramos_protegidos = "main"'), encoding="utf-8"
    )
    git(modelo, "commit", "--quiet", "-am", "chore: muda a configuração de novo")
    assert sessao.main(["abrir", TEMA, "--ramo-atual", "--sem-ganchos"], raiz=modelo) == 2
    assert "é ramo protegido" in capsys.readouterr().err


# --------------------------------------------------------------------------
# situacao
# --------------------------------------------------------------------------


def test_situacao_sem_sessao_aberta_sai_com_um(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert sessao.main(["situacao"], raiz=modelo) == 1
    assert "não há sessão aberta" in capsys.readouterr().out


def test_situacao_mostra_a_sessao_e_o_que_falta(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    abrir(modelo, capsys)
    escrever(modelo, "rascunho.txt", "sem commit\n")
    antes = retrato(modelo)
    assert sessao.main(["situacao"], raiz=modelo) == 0
    saida = capsys.readouterr().out
    assert f"Sessão {ID}: Tema de teste" in saida
    assert f"ramo: {RAMO}" in saida and f"log:  {LOG}" in saida
    assert "campo(s) por preencher" in saida and "linha 8: - **Participantes:**" in saida
    assert 'a seção "Em andamento" do log não é "Nada."' in saida
    assert "não cita a sessão" in saida
    assert "rascunho.txt" in saida
    assert retrato(modelo) == antes, "situacao não grava nada"


def test_situacao_com_tudo_pronto(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pronta_para_encerrar(modelo, capsys)
    assert sessao.main(["situacao"], raiz=modelo) == 0
    saida = capsys.readouterr().out
    assert "Nada falta" in saida
    assert "tools/sessao.py encerrar" in saida


def test_situacao_com_dois_logs_abertos_e_nenhum_do_ramo(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    abrir(modelo, capsys)
    abrir(modelo, capsys, tema="segundo-tema")
    git(modelo, "switch", "--quiet", "-c", "outro-ramo")
    assert sessao.main(["situacao"], raiz=modelo) == 1
    saida = capsys.readouterr().out
    assert "há 2 logs abertos" in saida
    assert LOG in saida and f"{HOJE}-02-segundo-tema.md" in saida


def test_situacao_e_encerrar_fora_de_repositorio_git(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    escrever(
        tmp_path,
        LOG,
        f"# Sessão {ID}: Tema\n\n- **Situação:** aberta\n- **Ramo:** `{RAMO}`\n\n"
        "## Em andamento\n\nNada.\n",
    )
    assert sessao.main(["situacao"], raiz=tmp_path) == 0
    saida = capsys.readouterr().out
    assert f"ramo: {RAMO} (você não está em nenhum ramo)" in saida
    assert "Nada falta" in saida
    assert sessao.main(["encerrar", "--rapido"], raiz=tmp_path) == 2
    assert "não é um repositório git" in capsys.readouterr().err


# --------------------------------------------------------------------------
# encerrar: recusas
# --------------------------------------------------------------------------


def test_encerrar_com_campo_por_preencher_lista_as_linhas_e_nao_altera_nada(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    abrir(modelo, capsys)
    atualizar_estado(modelo)
    antes = retrato(modelo)
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 1
    erro = capsys.readouterr().err
    assert f"A sessão {ID} não foi encerrada" in erro
    linhas = (modelo / LOG).read_text(encoding="utf-8").split("\n")
    com_marcador = [n for n, linha in enumerate(linhas, start=1) if MARCADOR in linha]
    assert len(com_marcador) >= 9
    assert f"{len(com_marcador)} campo(s) por preencher" in erro
    for numero in com_marcador:
        assert f"linha {numero}: " in erro
    assert "Nenhum arquivo foi alterado" in erro
    assert retrato(modelo) == antes
    assert campo(modelo, "Situação") == "aberta"
    # Com o log por preencher não há o que encerrar: as verificações rodam sobre o log aberto.
    assert verificacoes.chamadas == 1
    assert "- **Situação:** aberta" in verificacoes.log


def test_encerrar_com_em_andamento_diferente_de_nada(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    abrir(modelo, capsys)
    preencher_log(modelo, em_andamento="- Falta rodar os testes da tabela.")
    atualizar_estado(modelo)
    antes = retrato(modelo)
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 1
    erro = capsys.readouterr().err
    assert 'a seção "Em andamento" do log não é "Nada."' in erro
    assert "por preencher" not in erro
    assert retrato(modelo) == antes


def test_em_andamento_com_comentario_e_nada_conta_como_nada() -> None:
    texto = "# T\n\n## Em andamento\n\n<!-- lembrete -->\n\nNada.\n\n## Pendências\n\nNenhuma.\n"
    assert sessao.em_andamento(texto) == "Nada."
    assert sessao.em_andamento("# T\n\n## Outra\n\nx\n") is None


def test_encerrar_com_o_painel_sem_a_sessao(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    abrir(modelo, capsys)
    preencher_log(modelo)
    antes = retrato(modelo)
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 1
    erro = capsys.readouterr().err
    assert f"não cita a sessão {ID}" in erro and ARQUIVO_ESTADO in erro
    assert retrato(modelo) == antes

    atualizar_estado(modelo, identificador=f"{HOJE}-02")  # cita outra sessão
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 1
    assert f"não cita a sessão {ID}" in capsys.readouterr().err

    escrever(modelo, ARQUIVO_ESTADO, f"# Estado\n\nSessão {ID}, sem a linha.\n")
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 1
    assert "não tem a linha `**Última atualização:**`" in capsys.readouterr().err

    (modelo / ARQUIVO_ESTADO).unlink()
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 1
    assert "não existe" in capsys.readouterr().err
    assert campo(modelo, "Situação") == "aberta"


def test_encerrar_com_arquivo_alheio_sem_commit(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    pronta_para_encerrar(modelo, capsys)
    escrever(modelo, "notas/rascunho.txt", "arquivo novo\n")
    escrever(modelo, "pyproject.toml", (modelo / "pyproject.toml").read_text("utf-8") + "\n# x\n")
    antes = retrato(modelo)
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 1
    erro = capsys.readouterr().err
    assert "2 arquivo(s) com alteração sem commit" in erro
    assert "notas/rascunho.txt" in erro and "pyproject.toml" in erro
    assert "faça antes o commit do resto" in erro
    for nome in DO_ENCERRAMENTO:
        assert f"    {nome}\n" not in erro, "os arquivos do encerramento não contam como alheios"
    assert retrato(modelo) == antes


def test_encerrar_com_verificacao_reprovada_desfaz_as_gravacoes(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    pronta_para_encerrar(modelo, capsys)
    verificacoes.resultados = [
        (
            "links",
            "links do Markdown",
            [
                Achado(
                    nivel=REPROVOU,
                    verificacao="links",
                    arquivo="README.md",
                    mensagem="o link aponta para arquivo que não existe",
                    linha=3,
                    conserto="corrija o caminho do link",
                )
            ],
        )
    ]
    antes = retrato(modelo)
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 1
    erro = capsys.readouterr().err
    assert "as verificações reprovaram (1)" in erro
    assert "[links] README.md:3: o link aponta para arquivo que não existe" in erro
    assert "conserto: corrija o caminho do link" in erro
    assert "uv run python tools/verificar.py" in erro

    # As verificações enxergaram o log já encerrado e o índice refeito...
    assert "- **Situação:** encerrada" in verificacoes.log
    assert f"| [{ID}]({ID}-{TEMA}.md) | Tema de teste | encerrada |" in verificacoes.indice
    # ... e a recusa devolveu tudo ao que era.
    assert retrato(modelo) == antes
    assert campo(modelo, "Situação") == "aberta"
    assert "| aberta |" in (modelo / INDICE_SESSOES).read_text(encoding="utf-8")


def test_verificacao_que_quebra_tambem_desfaz_as_gravacoes(
    modelo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    pronta_para_encerrar(modelo, capsys)

    def quebrou(raiz: Path, base: str | None = None, so: list[str] | None = None):
        assert "- **Situação:** encerrada" in (raiz / LOG).read_text(encoding="utf-8")
        raise RuntimeError("quebrou no meio")

    monkeypatch.setattr(sessao.verificar, "rodar", quebrou)
    antes = retrato(modelo)
    with pytest.raises(RuntimeError, match="quebrou no meio"):
        sessao.main(["encerrar", "--rapido"], raiz=modelo)
    assert retrato(modelo) == antes


def test_encerrar_junta_todas_as_falhas_numa_rodada(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    abrir(modelo, capsys)
    escrever(modelo, "rascunho.txt", "sem commit\n")
    verificacoes.resultados = [
        ("links", "", [Achado(REPROVOU, "links", "README.md", "link quebrado")])
    ]
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 1
    erro = capsys.readouterr().err
    for trecho in (
        "1. o log",
        "campo(s) por preencher",
        '2. a seção "Em andamento"',
        "3. a linha `**Última atualização:**`",
        "4. há 1 arquivo(s) com alteração sem commit",
        "5. as verificações reprovaram (1)",
    ):
        assert trecho in erro, trecho


def test_encerrar_recusa_em_ramo_protegido(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    abrir(modelo, capsys, "--sem-commit")
    preencher_log(modelo)
    atualizar_estado(modelo)
    git(modelo, "switch", "--quiet", "main")  # leva junto os arquivos ainda sem commit
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "`main` é ramo protegido" in erro and RAMO in erro
    assert campo(modelo, "Situação") == "aberta"
    assert verificacoes.chamadas == 0


def test_encerrar_sem_sessao_aberta(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    git(modelo, "switch", "--quiet", "-c", "sessao/sem-log")
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "não há sessão aberta" in erro and "tools/sessao.py abrir" in erro


def test_encerrar_com_dois_logs_abertos_lista_os_candidatos(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    abrir(modelo, capsys)
    abrir(modelo, capsys, tema="segundo-tema")
    git(modelo, "switch", "--quiet", "-c", "outro-ramo")
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "há 2 logs abertos" in erro
    assert f"{ID}  ramo `{RAMO}`" in erro
    assert f"{HOJE}-02  ramo `sessao/{HOJE}-02-segundo-tema`" in erro
    assert verificacoes.chamadas == 0


def test_encerrar_com_dois_logs_abertos_escolhe_o_do_ramo(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    abrir(modelo, capsys)
    abrir(modelo, capsys, tema="segundo-tema")
    segundo = f"docs/sessoes/{HOJE}-02-segundo-tema.md"
    preencher_log(modelo, caminho=segundo)
    atualizar_estado(modelo, identificador=f"{HOJE}-02")
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 0
    capsys.readouterr()
    assert campo(modelo, "Situação", segundo) == "encerrada"
    assert campo(modelo, "Situação") == "aberta", "o log da outra sessão não muda"


# --------------------------------------------------------------------------
# encerrar: caminho feliz
# --------------------------------------------------------------------------


def test_encerrar_marca_o_log_refaz_o_indice_e_faz_o_commit(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    pronta_para_encerrar(modelo, capsys)
    antes = git(modelo, "rev-parse", "HEAD")
    texto_antes = (modelo / LOG).read_text(encoding="utf-8")

    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 0
    saida = capsys.readouterr()

    assert campo(modelo, "Situação") == "encerrada"
    assert (modelo / LOG).read_text(encoding="utf-8") == texto_antes.replace(
        "- **Situação:** aberta", "- **Situação:** encerrada"
    )
    indice = (modelo / INDICE_SESSOES).read_text(encoding="utf-8")
    assert f"| [{ID}]({ID}-{TEMA}.md) | Tema de teste | encerrada |" in indice

    assert git(modelo, "rev-parse", "HEAD~1") == antes
    assert git(modelo, "log", "-1", "--format=%B") == (
        f"chore(sessao): encerra a sessão {ID}\n\nSessao: {ID}"
    )
    assert git(modelo, "log", "-1", "--format=%(trailers:key=Sessao,valueonly)") == ID
    commitados = arquivos_do_commit(modelo)
    assert commitados == {LOG, ARQUIVO_ESTADO, INDICE_SESSOES}
    assert commitados <= set(DO_ENCERRAMENTO)
    assert git(modelo, "status", "--porcelain") == ""
    assert sessao_aberta(modelo) is None

    assert f"Sessão {ID} encerrada" in saida.out
    assert f"git push -u origin {RAMO}" in saida.out
    assert "Tire o PR do rascunho" in saida.out
    assert "só ela mescla" in saida.out
    assert "Não verificado" in saida.out, "com --rapido, lembra o que não rodou"
    assert verificacoes.chamadas == 1


def test_aviso_das_verificacoes_nao_impede_o_encerramento(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    pronta_para_encerrar(modelo, capsys)
    verificacoes.resultados = [
        ("licencas", "", [Achado(AVISO, "licencas", "", "licença não declarada")])
    ]
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 0
    assert "As verificações deixaram 1 aviso(s)" in capsys.readouterr().out
    assert campo(modelo, "Situação") == "encerrada"


def test_encerrar_sem_commit_grava_e_mostra_os_comandos(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    pronta_para_encerrar(modelo, capsys)
    antes = git(modelo, "rev-parse", "HEAD")
    assert sessao.main(["encerrar", "--rapido", "--sem-commit"], raiz=modelo) == 0
    saida = capsys.readouterr().out
    assert campo(modelo, "Situação") == "encerrada"
    assert git(modelo, "rev-parse", "HEAD") == antes
    assert f"git add -- {' '.join(DO_ENCERRAMENTO)}" in saida
    assert f'git commit -m "chore(sessao): encerra a sessão {ID}" -m "Sessao: {ID}"' in saida


def _tipos_de_commit(raiz: Path, *tipos: str) -> None:
    """Troca `tipos_de_commit` no pyproject.toml da cópia e faz o commit da troca."""
    arquivo = raiz / "pyproject.toml"
    texto = arquivo.read_text(encoding="utf-8")
    novo, trocas = re.subn(
        r"^tipos_de_commit = \[.*?\]$",
        f"tipos_de_commit = {list(tipos)!r}".replace("'", '"'),
        texto,
        flags=re.M | re.S,
    )
    assert trocas == 1
    arquivo.write_text(novo, encoding="utf-8")
    git(raiz, "commit", "--quiet", "-am", "chore: muda os tipos de commit")


def test_abrir_recusa_antes_de_gravar_se_falta_o_tipo_docs(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _tipos_de_commit(modelo, "feat", "fix", "chore")
    antes = git(modelo, "rev-parse", "HEAD")
    assert sessao.main(["abrir", TEMA, "--sem-ganchos"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "`docs`" in erro and "tipos_de_commit" in erro and "--sem-commit" in erro
    assert git(modelo, "branch", "--show-current") == "main"
    assert git(modelo, "rev-parse", "HEAD") == antes
    assert git(modelo, "status", "--porcelain") == ""
    assert git(modelo, "branch", "--list", "sessao/*") == ""
    # Sem commit, a ferramenta não escreve o tipo: a abertura segue.
    abrir(modelo, capsys, "--sem-commit")
    assert (modelo / LOG).is_file()


def test_encerrar_recusa_antes_de_gravar_se_falta_o_tipo_chore(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    abrir(modelo, capsys)
    _tipos_de_commit(modelo, "feat", "fix", "docs")  # num commit da própria sessão
    preencher_log(modelo)
    atualizar_estado(modelo)
    antes = retrato(modelo)
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "`chore`" in erro and "tipos_de_commit" in erro
    assert retrato(modelo) == antes
    assert verificacoes.chamadas == 0, "recusa antes de rodar as verificações"
    assert sessao.main(["encerrar", "--rapido", "--sem-commit"], raiz=modelo) == 0


def test_com_os_tipos_na_configuracao_abre_e_encerra(
    modelo: Path, capsys: pytest.CaptureFixture[str], verificacoes: SimpleNamespace
) -> None:
    _tipos_de_commit(modelo, "docs", "chore")
    pronta_para_encerrar(modelo, capsys)
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 0
    assert git(modelo, "log", "-2", "--format=%s").splitlines() == [
        f"chore(sessao): encerra a sessão {ID}",
        f"docs(sessao): abre a sessão {ID} ({TEMA})",
    ]


def test_commit_de_encerramento_que_falha_reabre_o_log(
    modelo: Path,
    capsys: pytest.CaptureFixture[str],
    verificacoes: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pronta_para_encerrar(modelo, capsys)
    antes = retrato(modelo)

    def commit_recusado(*args: object, **kwargs: object) -> None:
        raise ErroDeUso("`git commit` falhou: o gancho recusou")

    monkeypatch.setattr(sessao, "_commit", commit_recusado)
    assert sessao.main(["encerrar", "--rapido"], raiz=modelo) == 2
    assert "o log voltou a `aberta`" in capsys.readouterr().err
    assert retrato(modelo) == antes


# --------------------------------------------------------------------------
# encerrar sem --rapido: ruff e testes
# --------------------------------------------------------------------------


@pytest.fixture
def programas(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Troca a execução do ruff e do pytest. O teste põe as respostas em `respostas`."""
    estado = SimpleNamespace(chamadas=[], respostas={})

    def rodar_modulo(raiz: Path, modulo: str, *args: str) -> tuple[int | None, str]:
        chamada = " ".join((modulo, *args))
        estado.chamadas.append(chamada)
        return estado.respostas.get(chamada, (0, ""))

    monkeypatch.setattr(sessao, "_rodar_modulo", rodar_modulo)
    return estado


def test_encerrar_completo_roda_o_ruff_e_os_testes(
    modelo: Path,
    capsys: pytest.CaptureFixture[str],
    verificacoes: SimpleNamespace,
    programas: SimpleNamespace,
) -> None:
    pronta_para_encerrar(modelo, capsys)
    assert sessao.main(["encerrar"], raiz=modelo) == 0
    assert programas.chamadas == ["ruff check .", "ruff format --check .", "pytest -q"]
    assert "Não verificado" not in capsys.readouterr().out
    assert campo(modelo, "Situação") == "encerrada"


def test_encerrar_completo_com_teste_falhando_desfaz_e_mostra_a_saida(
    modelo: Path,
    capsys: pytest.CaptureFixture[str],
    verificacoes: SimpleNamespace,
    programas: SimpleNamespace,
) -> None:
    pronta_para_encerrar(modelo, capsys)
    programas.respostas = {
        "ruff format --check .": (1, "Would reformat: tools/exemplo.py"),
        "pytest -q": (1, "FAILED tests/test_exemplo.py::test_soma\n1 failed, 3 passed"),
    }
    antes = retrato(modelo)
    assert sessao.main(["encerrar"], raiz=modelo) == 1
    erro = capsys.readouterr().err
    assert "`uv run ruff format --check .` falhou (código 1)" in erro
    assert "Would reformat: tools/exemplo.py" in erro
    assert "`uv run pytest -q` falhou (código 1)" in erro
    assert "1 failed, 3 passed" in erro
    assert "ruff check ." not in erro
    assert programas.chamadas == ["ruff check .", "ruff format --check .", "pytest -q"]
    assert retrato(modelo) == antes


def test_encerrar_completo_sem_o_ruff_e_o_pytest_instalados(
    modelo: Path,
    capsys: pytest.CaptureFixture[str],
    verificacoes: SimpleNamespace,
    programas: SimpleNamespace,
) -> None:
    pronta_para_encerrar(modelo, capsys)
    programas.respostas = {
        "ruff check .": (None, ""),
        "ruff format --check .": (None, ""),
        "pytest -q": (None, ""),
    }
    antes = retrato(modelo)
    assert sessao.main(["encerrar"], raiz=modelo) == 1
    erro = capsys.readouterr().err
    assert erro.count("não instalado: rode `uv sync` ou") == 3
    assert "`python -m pip install -r requirements-dev.txt`" in erro
    assert "ou use `--rapido` e registre em 'Não verificado'" in erro
    assert "pytest não instalado" in erro and "ruff não instalado" in erro
    assert retrato(modelo) == antes


def test_rodar_modulo_distingue_o_que_nao_esta_instalado(tmp_path: Path) -> None:
    assert sessao._rodar_modulo(tmp_path, "modulo_que_nao_existe_no_ambiente") == (None, "")
    codigo, saida = sessao._rodar_modulo(tmp_path, "platform")
    assert codigo == 0 and saida
    codigo, saida = sessao._rodar_modulo(tmp_path, "json.tool", "arquivo-que-nao-existe.json")
    assert codigo not in (0, None) and saida


# --------------------------------------------------------------------------
# apoio e linha de comando
# --------------------------------------------------------------------------


def test_alteracoes_lista_novos_alterados_e_renomeados(repo: Path) -> None:
    escrever(repo, "a.txt", "a\n")
    escrever(repo, "pasta/b.txt", "b\n")
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", "chore: arquivos")
    assert sessao._alteracoes(repo) == []
    git(repo, "mv", "a.txt", "c.txt")
    escrever(repo, "pasta/b.txt", "mudou\n")
    escrever(repo, "nova pasta/d e.txt", "novo\n")
    assert sessao._alteracoes(repo) == ["a.txt", "c.txt", "nova pasta/d e.txt", "pasta/b.txt"]


def test_linhas_com_marcador_e_linha_do_estado() -> None:
    texto = f"# T\n\n{MARCADOR}: algo -->\n\ntexto\n  {MARCADOR} -->\n"
    assert [numero for numero, _ in sessao.linhas_com_marcador(texto)] == [3, 6]
    assert sessao.linha_do_estado("# E\n\n**Última atualização:** hoje\n") == (
        3,
        "**Última atualização:** hoje",
    )
    assert sessao.linha_do_estado("# E\n\nÚltima atualização: hoje\n") is None


def test_sem_comando_e_erro_de_uso(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert sessao.main([], raiz=modelo) == 2
    assert sessao.main(["abrir"], raiz=modelo) == 2
    assert sessao.main(["fechar"], raiz=modelo) == 2
    capsys.readouterr()


def test_ajuda_sai_com_zero(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert sessao.main(["--help"], raiz=modelo) == 0
    saida = capsys.readouterr().out
    assert "abrir" in saida and "situacao" in saida and "encerrar" in saida


def test_base_de_comparacao_usa_o_ramo_protegido_do_remoto(modelo: Path) -> None:
    """Sem remoto não há base; com a referência remota do ramo protegido, é ela."""
    assert sessao.base_de_comparacao(modelo) is None
    git(modelo, "update-ref", "refs/remotes/origin/main", "HEAD")
    assert sessao.base_de_comparacao(modelo) == "origin/main"
