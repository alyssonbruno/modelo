"""Testes de tools/indices.py: as tabelas geradas dos índices de ADRs e de sessões."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.conftest import RAIZ, escrever
from tools import indices
from tools.comum import INDICE_ADR, INDICE_FIM, INDICE_INICIO, INDICE_SESSOES, ErroDeUso

ADR = """# ADR {numero}: {titulo}

- **Status:** {status}
- **Data:** 2026-01-15
- **Sessão:** [2026-01-15-01](../sessoes/2026-01-15-01-tema.md)
- **Quem decidiu:** a pessoa responsável

## Contexto

Texto.

## Opções consideradas

Texto.

## Decisão

Texto.

## Consequências

Texto.

## Referências

Nenhuma.
"""

LOG = """# Sessão {id}: {titulo}

- **Data:** 2026-01-15
- **Situação:** {situacao}
- **Ramo:** `sessao/{id}-tema`
"""


def adr(raiz: Path, numero: str, slug: str, titulo: str, status: str = "Aceita") -> None:
    texto = ADR.format(numero=numero, titulo=titulo, status=status)
    escrever(raiz, f"docs/adr/{numero}-{slug}.md", texto)


def entre_marcadores(raiz: Path, caminho: str) -> str:
    texto = (raiz / caminho).read_text(encoding="utf-8")
    return texto.split(INDICE_INICIO, 1)[1].split(INDICE_FIM, 1)[0]


def test_pastas_vazias_levam_a_frase(modelo: Path) -> None:
    assert indices.tabela_adrs(modelo) == "Nenhuma ADR registrada."
    assert indices.tabela_sessoes(modelo) == "Nenhuma sessão registrada."
    assert indices.gerar(modelo) == [INDICE_ADR, INDICE_SESSOES]
    assert entre_marcadores(modelo, INDICE_ADR) == "\n\nNenhuma ADR registrada.\n\n"
    assert entre_marcadores(modelo, INDICE_SESSOES) == "\n\nNenhuma sessão registrada.\n\n"


def test_tabela_das_adrs(modelo: Path) -> None:
    adr(modelo, "0001", "guardar-em-texto", "Guardar em texto", "Revogada pela [ADR 0002](x.md)")
    adr(modelo, "0002", "guardar-em-tabelas", "Guardar em tabelas")
    adr(modelo, "0003", "usar-a-ou-b", "Usar A | B", "Proposta")
    assert indices.tabela_adrs(modelo).split("\n") == [
        "| Nº | Decisão | Status | Data |",
        "|----|---------|--------|------|",
        "| 0001 | [Guardar em texto](0001-guardar-em-texto.md) "
        "| Revogada pela [0002](0002-guardar-em-tabelas.md) | 2026-01-15 |",
        "| 0002 | [Guardar em tabelas](0002-guardar-em-tabelas.md) | Aceita | 2026-01-15 |",
        "| 0003 | [Usar A \\| B](0003-usar-a-ou-b.md) | Proposta | 2026-01-15 |",
    ]


def test_adr_com_titulo_fora_do_formato_entra_pelo_nome(modelo: Path) -> None:
    escrever(modelo, "docs/adr/0001-sem-titulo.md", "texto solto\n\n- **Status:** Proposta\n")
    assert "| 0001 | [sem-titulo](0001-sem-titulo.md) | Proposta |  |" in indices.tabela_adrs(
        modelo
    )


def test_tabela_das_sessoes_em_ordem_de_id(modelo: Path) -> None:
    for identificador, titulo, situacao in (
        ("2026-01-16-01", "Segunda | parte", "aberta"),
        ("2026-01-15-01", "Primeira", "encerrada"),
    ):
        texto = LOG.format(id=identificador, titulo=titulo, situacao=situacao)
        escrever(modelo, f"docs/sessoes/{identificador}-tema.md", texto)
    assert indices.tabela_sessoes(modelo).split("\n") == [
        "| Sessão | Tema | Situação |",
        "|--------|------|----------|",
        "| [2026-01-15-01](2026-01-15-01-tema.md) | Primeira | encerrada |",
        "| [2026-01-16-01](2026-01-16-01-tema.md) | Segunda \\| parte | aberta |",
    ]


def test_gerar_so_muda_o_que_fica_entre_os_marcadores(modelo: Path) -> None:
    antes = (modelo / INDICE_ADR).read_text(encoding="utf-8")
    adr(modelo, "0001", "guardar-em-texto", "Guardar em texto")
    assert indices.gerar(modelo) == [INDICE_ADR, INDICE_SESSOES]
    depois = (modelo / INDICE_ADR).read_text(encoding="utf-8")
    assert depois.split(INDICE_INICIO)[0] == antes.split(INDICE_INICIO)[0]
    assert depois.split(INDICE_FIM)[1] == antes.split(INDICE_FIM)[1]
    assert entre_marcadores(modelo, INDICE_ADR) == f"\n\n{indices.tabela_adrs(modelo)}\n\n"
    assert b"\r" not in (modelo / INDICE_ADR).read_bytes()


def test_gerar_duas_vezes_nao_regrava(modelo: Path) -> None:
    adr(modelo, "0001", "guardar-em-texto", "Guardar em texto")
    indices.gerar(modelo)
    assert indices.gerar(modelo) == []
    assert indices.gerar(modelo, conferir=True) == []


def test_conferir_aponta_e_nao_grava(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    indices.gerar(modelo)
    adr(modelo, "0001", "guardar-em-texto", "Guardar em texto")
    antes = (modelo / INDICE_ADR).read_bytes()
    assert indices.gerar(modelo, conferir=True) == [INDICE_ADR]
    assert indices.main(["--conferir"], raiz=modelo) == 1
    assert (modelo / INDICE_ADR).read_bytes() == antes
    saida = capsys.readouterr().out
    assert f"desatualizado: {INDICE_ADR}" in saida
    assert "uv run python tools/indices.py" in saida


def test_main_regrava_e_depois_confere(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert indices.main([], raiz=modelo) == 0
    assert f"regravado: {INDICE_SESSOES}" in capsys.readouterr().out
    assert indices.main(["--conferir"], raiz=modelo) == 0
    assert "em dia" in capsys.readouterr().out


def test_arquivo_com_fim_de_linha_crlf_em_dia_nao_e_regravado(modelo: Path) -> None:
    indices.gerar(modelo)
    arquivo = modelo / INDICE_ADR
    arquivo.write_bytes(arquivo.read_bytes().replace(b"\n", b"\r\n"))
    assert indices.gerar(modelo, conferir=True) == []


def test_sem_marcadores_recusa_sem_gravar_nenhum(
    modelo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    escrever(modelo, INDICE_SESSOES, "# Sessões\n\nSem marcadores.\n")
    antes = (modelo / INDICE_ADR).read_bytes()
    with pytest.raises(ErroDeUso, match="não tem os marcadores"):
        indices.gerar(modelo)
    assert (modelo / INDICE_ADR).read_bytes() == antes, "o primeiro índice não pode ser gravado"
    assert indices.main([], raiz=modelo) == 2
    assert INDICE_SESSOES in capsys.readouterr().err


@pytest.mark.parametrize(
    "miolo",
    [
        f"{INDICE_INICIO}\n{INDICE_FIM}\n\n{INDICE_INICIO}\n{INDICE_FIM}\n",
        f"{INDICE_FIM}\n{INDICE_INICIO}\n",
    ],
    ids=["repetidos", "fora-de-ordem"],
)
def test_marcadores_repetidos_ou_fora_de_ordem_recusam(modelo: Path, miolo: str) -> None:
    escrever(modelo, INDICE_ADR, f"# ADRs\n\n{miolo}")
    with pytest.raises(indices.ErroDeIndice, match="repetidos ou fora de ordem") as erro:
        indices.gerar(modelo, conferir=True)
    assert erro.value.arquivo == INDICE_ADR


def test_indice_ausente_recusa(modelo: Path) -> None:
    (modelo / INDICE_ADR).unlink()
    with pytest.raises(ErroDeUso, match="não existe"):
        indices.gerar(modelo)


def test_opcao_desconhecida_e_erro_de_uso(modelo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert indices.main(["--inexistente"], raiz=modelo) == 2
    capsys.readouterr()


def test_indices_do_repositorio_estao_em_dia() -> None:
    """O que está entre os marcadores do repositório de verdade é o que a ferramenta gera."""
    assert indices.gerar(RAIZ, conferir=True) == [], "rode: uv run python tools/indices.py"
