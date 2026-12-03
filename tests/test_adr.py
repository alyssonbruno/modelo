"""Testes de tools/adr.py: criar, aceitar, revogar e listar ADRs, de ponta a ponta."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.conftest import escrever, git
from tools import adr, indices, sessao
from tools.comum import INDICE_ADR, MARCADOR, MODELO_ADR, Contexto, adrs, configuracao
from tools.verificacoes import adrs as verificacao_adrs

HOJE = "2026-01-15"


@pytest.fixture(autouse=True)
def _data_fixa(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODELO_HOJE", HOJE)


def nova(raiz: Path, titulo: str, capsys: pytest.CaptureFixture[str]) -> Path:
    """Cria uma ADR pela linha de comando e devolve o caminho que ela imprimiu."""
    assert adr.main(["nova", titulo], raiz=raiz) == 0
    return raiz / capsys.readouterr().out.strip().splitlines()[-1]


def preencher(arquivo: Path, extra: str = "") -> None:
    """Troca cada campo por preencher por um texto e apaga o comentário de instruções."""
    texto = arquivo.read_text(encoding="utf-8")
    texto = re.sub(r"<!-- preencher.*?-->", "Preenchido no teste.", texto, flags=re.DOTALL)
    texto = re.sub(r"<!-- Status:.*?-->\n\n", "", texto, flags=re.DOTALL)
    escrever(arquivo.parent, arquivo.name, texto + extra)


def aceita(raiz: Path, titulo: str, capsys: pytest.CaptureFixture[str], extra: str = "") -> Path:
    """Cria, preenche e aceita uma ADR."""
    arquivo = nova(raiz, titulo, capsys)
    preencher(arquivo, extra)
    assert adr.main(["aceitar", arquivo.name[:4]], raiz=raiz) == 0
    capsys.readouterr()
    return arquivo


def status(arquivo: Path) -> str:
    achou = re.search(r"^- \*\*Status:\*\* (.*)$", arquivo.read_text(encoding="utf-8"), re.M)
    assert achou, f"sem linha de status em {arquivo}"
    return achou.group(1)


# --------------------------------------------------------------------------
# nova
# --------------------------------------------------------------------------


def test_nova_cria_a_primeira_adr_do_modelo(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert adr.main(["nova", "Guardar os dados em arquivos de texto"], raiz=modelo) == 0
    saida = capsys.readouterr()
    assert saida.out.strip() == "docs/adr/0001-guardar-os-dados-em-arquivos-de-texto.md"
    assert "não há sessão aberta" in saida.err

    texto = (modelo / saida.out.strip()).read_text(encoding="utf-8")
    linhas = texto.split("\n")
    assert linhas[0] == "# ADR 0001: Guardar os dados em arquivos de texto"
    assert "- **Status:** Proposta" in linhas
    assert f"- **Data:** {HOJE}" in linhas
    assert f"- **Sessão:** {MARCADOR}: link do log da sessão -->" in linhas
    assert "AAAA-MM-DD" not in texto and "SESSAO" not in texto
    for secao in ("Contexto", "Opções consideradas", "Decisão", "Consequências", "Referências"):
        assert f"## {secao}" in linhas
    assert b"\r" not in (modelo / saida.out.strip()).read_bytes()

    indice = (modelo / INDICE_ADR).read_text(encoding="utf-8")
    assert (
        "| 0001 | [Guardar os dados em arquivos de texto]"
        f"(0001-guardar-os-dados-em-arquivos-de-texto.md) | Proposta | {HOJE} |"
    ) in indice
    assert git(modelo, "log", "--oneline").count("\n") == 0, "a ferramenta não faz commit"


def test_nova_numera_em_sequencia_e_nao_reaproveita_numero(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert nova(modelo, "Primeira decisão", capsys).name == "0001-primeira-decisao.md"
    assert nova(modelo, "Segunda decisão", capsys).name == "0002-segunda-decisao.md"
    # Um arquivo de nome fora do formato também ocupa o número dele.
    escrever(modelo, "docs/adr/0007-Fora_do_formato.md", "# solto\n")
    assert nova(modelo, "Terceira decisão", capsys).name == "0008-terceira-decisao.md"


def test_nova_corta_o_nome_no_teto_e_guarda_o_titulo_inteiro(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    titulo = "Guardar todos os dados de configuração do projeto em arquivos de texto simples"
    arquivo = nova(modelo, titulo, capsys)
    teto = int(str(configuracao(modelo)["adr_slug_max"]))
    nome = arquivo.name[5:-3]
    assert len(nome) <= teto
    assert nome == "guardar-todos-os-dados-de-configuracao-do-projeto-em"[: len(nome)]
    assert not nome.endswith("-em"), "o nome cortado não termina em palavra de ligação"
    assert arquivo.read_text(encoding="utf-8").split("\n")[0] == f"# ADR 0001: {titulo}"


def test_nova_com_sessao_aberta_leva_o_link_do_log(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert sessao.main(["abrir", "tema-de-teste", "--sem-ganchos"], raiz=modelo) == 0
    capsys.readouterr()
    assert adr.main(["nova", "Decisão da sessão"], raiz=modelo) == 0
    saida = capsys.readouterr()
    assert saida.err == ""
    texto = (modelo / saida.out.strip()).read_text(encoding="utf-8")
    assert f"- **Sessão:** [{HOJE}-01](../sessoes/{HOJE}-01-tema-de-teste.md)" in texto.split("\n")
    assert (modelo / "docs/sessoes" / f"{HOJE}-01-tema-de-teste.md").is_file()


@pytest.mark.parametrize("titulo", ["", "   ", "!!!"])
def test_nova_recusa_titulo_sem_letra(
    modelo: Path, capsys: pytest.CaptureFixture[str], titulo: str
) -> None:
    assert adr.main(["nova", titulo], raiz=modelo) == 2
    assert "erro:" in capsys.readouterr().err
    assert adrs(modelo) == []


def test_nova_recusa_modelo_ausente_ou_alterado(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    escrever(modelo, MODELO_ADR, "# Outro título\n\n- **Status:** Proposta\n")
    assert adr.main(["nova", "Decisão"], raiz=modelo) == 2
    assert "primeira linha" in capsys.readouterr().err
    (modelo / MODELO_ADR).unlink()
    assert adr.main(["nova", "Decisão"], raiz=modelo) == 2
    assert MODELO_ADR in capsys.readouterr().err
    assert adrs(modelo) == []


def test_nova_recusa_sem_gravar_quando_o_indice_nao_tem_marcadores(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    escrever(modelo, INDICE_ADR, "# ADRs\n")
    assert adr.main(["nova", "Decisão"], raiz=modelo) == 2
    assert "marcadores" in capsys.readouterr().err
    assert adrs(modelo) == [], "a ADR não pode ser criada se o índice não puder ser refeito"


# --------------------------------------------------------------------------
# aceitar
# --------------------------------------------------------------------------


def test_aceitar_recusa_adr_com_campo_por_preencher(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arquivo = nova(modelo, "Decisão", capsys)
    antes = arquivo.read_bytes()
    assert adr.main(["aceitar", "1"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "por preencher" in erro
    assert re.search(r"linha \d+: ## |linha \d+: <!-- preencher|linha \d+: - \*\*", erro)
    assert arquivo.read_bytes() == antes
    assert status(arquivo) == "Proposta"


@pytest.mark.parametrize("numero", ["1", "01", "0001"])
def test_aceitar_troca_o_status_e_o_indice(
    modelo: Path, capsys: pytest.CaptureFixture[str], numero: str
) -> None:
    arquivo = nova(modelo, "Decisão", capsys)
    preencher(arquivo)
    antes = arquivo.read_text(encoding="utf-8")
    assert adr.main(["aceitar", numero], raiz=modelo) == 0
    assert "docs/adr/0001-decisao.md: Aceita" in capsys.readouterr().out
    depois = arquivo.read_text(encoding="utf-8")
    assert status(arquivo) == "Aceita"
    assert depois == antes.replace("- **Status:** Proposta", "- **Status:** Aceita")
    assert "| 0001 | [Decisão](0001-decisao.md) | Aceita |" in (modelo / INDICE_ADR).read_text(
        encoding="utf-8"
    )
    assert indices.gerar(modelo, conferir=True) == []


def test_aceitar_com_dois_status_le_e_troca_a_mesma_linha(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """O status que a ferramenta lê é o da linha que ela troca: a primeira."""
    arquivo = nova(modelo, "Decisão", capsys)
    preencher(arquivo)
    texto = arquivo.read_text(encoding="utf-8")
    escrever(
        modelo,
        f"docs/adr/{arquivo.name}",
        texto.replace("- **Status:** Proposta\n", "- **Status:** Proposta\n- **Status:** Aceita\n"),
    )
    assert adr.main(["aceitar", "1"], raiz=modelo) == 0
    capsys.readouterr()
    assert status(arquivo) == "Aceita"
    assert adrs(modelo)[0].campos["Status"] == "Aceita"


def test_verificacao_reprova_campo_repetido_no_cabecalho(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arquivo = aceita(modelo, "Decisão", capsys)
    assert verificacao_adrs.verificar(Contexto(raiz=modelo)) == []
    texto = arquivo.read_text(encoding="utf-8")
    texto = texto.replace(
        "- **Status:** Aceita\n", "- **Status:** Aceita\n- **Status:** Proposta\n"
    )
    escrever(modelo, f"docs/adr/{arquivo.name}", texto + "\n- **Status:** citado no corpo\n")
    (achado,) = verificacao_adrs.verificar(Contexto(raiz=modelo))
    assert achado.arquivo == f"docs/adr/{arquivo.name}" and achado.linha == 4
    assert "`Status`" in achado.mensagem and "linhas 3 e 4" in achado.mensagem
    assert "uma linha só" in achado.conserto


def test_aceitar_so_vale_para_proposta(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    aceita(modelo, "Decisão", capsys)
    assert adr.main(["aceitar", "0001"], raiz=modelo) == 2
    assert "só uma `Proposta` pode ser aceita" in capsys.readouterr().err


@pytest.mark.parametrize("numero", ["0002", "abc", "0", "12345", "-1"])
def test_aceitar_recusa_numero_inexistente_ou_invalido(
    modelo: Path, capsys: pytest.CaptureFixture[str], numero: str
) -> None:
    nova(modelo, "Decisão", capsys)
    assert adr.main(["aceitar", numero], raiz=modelo) == 2
    capsys.readouterr()


def test_aceitar_recusa_numero_em_dois_arquivos(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arquivo = nova(modelo, "Decisão", capsys)
    preencher(arquivo)
    escrever(modelo, "docs/adr/0001-outra.md", arquivo.read_text(encoding="utf-8"))
    assert adr.main(["aceitar", "0001"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "0001-decisao.md" in erro and "0001-outra.md" in erro
    assert status(arquivo) == "Proposta"


# --------------------------------------------------------------------------
# revogar
# --------------------------------------------------------------------------


def test_revogar_grava_o_status_com_o_link_e_refaz_o_indice(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    antiga = aceita(modelo, "Guardar em texto", capsys)
    nova_adr = aceita(modelo, "Guardar em tabelas", capsys, "\nSubstitui a ADR 0001.\n")
    texto_da_antiga = antiga.read_text(encoding="utf-8")
    texto_da_nova = nova_adr.read_bytes()

    assert adr.main(["revogar", "1", "--pela", "2"], raiz=modelo) == 0
    assert "0001-guardar-em-texto.md: Revogada pela ADR 0002" in capsys.readouterr().out
    assert status(antiga) == "Revogada pela [ADR 0002](0002-guardar-em-tabelas.md)"
    assert antiga.read_text(encoding="utf-8") == texto_da_antiga.replace(
        "- **Status:** Aceita",
        "- **Status:** Revogada pela [ADR 0002](0002-guardar-em-tabelas.md)",
    )
    assert nova_adr.read_bytes() == texto_da_nova, "a ADR que revoga não muda"
    indice = (modelo / INDICE_ADR).read_text(encoding="utf-8")
    assert "| Revogada pela [0002](0002-guardar-em-tabelas.md) |" in indice
    assert indices.gerar(modelo, conferir=True) == []


def test_revogar_leva_as_ja_revogadas_para_a_adr_que_vale(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    primeira = aceita(modelo, "Primeira", capsys)
    segunda = aceita(modelo, "Segunda", capsys, "\nSubstitui a ADR 0001.\n")
    aceita(modelo, "Terceira", capsys, "\nSubstitui a ADR 0002.\n")
    assert adr.main(["revogar", "0001", "--pela", "0002"], raiz=modelo) == 0
    assert adr.main(["revogar", "0002", "--pela", "0003"], raiz=modelo) == 0
    saida = capsys.readouterr().out
    assert "0001-primeira.md: Revogada pela ADR 0003" in saida
    assert status(segunda) == "Revogada pela [ADR 0003](0003-terceira.md)"
    assert status(primeira) == "Revogada pela [ADR 0003](0003-terceira.md)"


def test_revogar_recusa_a_si_mesma(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    arquivo = aceita(modelo, "Decisão", capsys, "\nCita a ADR 0001.\n")
    assert adr.main(["revogar", "0001", "--pela", "1"], raiz=modelo) == 2
    assert "não revoga a si mesma" in capsys.readouterr().err
    assert status(arquivo) == "Aceita"


def test_revogar_recusa_quando_a_antiga_nao_esta_aceita(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    proposta = nova(modelo, "Ainda proposta", capsys)
    aceita(modelo, "Nova", capsys, "\nSubstitui a ADR 0001.\n")
    assert adr.main(["revogar", "0001", "--pela", "0002"], raiz=modelo) == 2
    assert "só uma ADR `Aceita` pode ser revogada" in capsys.readouterr().err
    assert status(proposta) == "Proposta"


def test_revogar_recusa_quando_a_nova_nao_esta_aceita(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    antiga = aceita(modelo, "Antiga", capsys)
    proposta = nova(modelo, "Nova ainda proposta", capsys)
    preencher(proposta, "\nSubstitui a ADR 0001.\n")
    assert adr.main(["revogar", "0001", "--pela", "0002"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert "a ADR que revoga precisa estar `Aceita`" in erro
    assert "tools/adr.py aceitar 0002" in erro
    assert status(antiga) == "Aceita"


def test_revogar_recusa_quando_a_nova_nao_cita_a_antiga(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    antiga = aceita(modelo, "Antiga", capsys)
    aceita(modelo, "Nova", capsys, "\nFala da ADR 00012 e da ADR 0011, e não da outra.\n")
    assert adr.main(["revogar", "0001", "--pela", "0002"], raiz=modelo) == 2
    erro = capsys.readouterr().err
    assert 'não cita "ADR 0001"' in erro
    assert "crie uma ADR nova" in erro
    assert status(antiga) == "Aceita"


def test_revogar_recusa_adr_inexistente_e_falta_do_pela(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    aceita(modelo, "Antiga", capsys)
    assert adr.main(["revogar", "0001", "--pela", "0009"], raiz=modelo) == 2
    assert "a ADR 0009 não existe" in capsys.readouterr().err
    assert adr.main(["revogar", "0001"], raiz=modelo) == 2
    capsys.readouterr()


# --------------------------------------------------------------------------
# lista
# --------------------------------------------------------------------------


def test_lista_mostra_numero_status_e_titulo(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert adr.main(["lista"], raiz=modelo) == 0
    assert capsys.readouterr().out.strip() == "Nenhuma ADR registrada."
    assert adr.main(["lista", "--vigentes"], raiz=modelo) == 0
    assert capsys.readouterr().out.strip() == "Nenhuma ADR aceita."

    aceita(modelo, "Guardar em texto", capsys)
    aceita(modelo, "Guardar em tabelas", capsys, "\nSubstitui a ADR 0001.\n")
    nova(modelo, "Trocar de formato", capsys)
    assert adr.main(["revogar", "0001", "--pela", "0002"], raiz=modelo) == 0
    capsys.readouterr()

    assert adr.main(["lista"], raiz=modelo) == 0
    linhas = [re.split(r"\s{2,}", linha) for linha in capsys.readouterr().out.splitlines()]
    assert linhas == [
        ["0001", "Revogada pela ADR 0002", "Guardar em texto"],
        ["0002", "Aceita", "Guardar em tabelas"],
        ["0003", "Proposta", "Trocar de formato"],
    ]
    assert adr.main(["lista", "--vigentes"], raiz=modelo) == 0
    assert capsys.readouterr().out.split() == ["0002", "Aceita", "Guardar", "em", "tabelas"]


def test_sem_comando_e_erro_de_uso(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert adr.main([], raiz=modelo) == 2
    assert adr.main(["apagar", "0001"], raiz=modelo) == 2
    capsys.readouterr()


def test_ajuda_sai_com_zero(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert adr.main(["--help"], raiz=modelo) == 0
    assert "nova" in capsys.readouterr().out
