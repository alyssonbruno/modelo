"""Testes das verificações dos registros: `adrs`, `sessoes`, `indices` e `adr_imutavel`.

Cada verificação tem caso que passa e caso que reprova, com o nível conferido. As
de formato rodam também contra o repositório de verdade, só para leitura.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.conftest import RAIZ, escrever, git, so_se_ligada
from tools import indices, verificar
from tools.comum import (
    ARQUIVO_ESTADO,
    AVISO,
    INDICE_ADR,
    INDICE_FIM,
    INDICE_INICIO,
    INDICE_SESSOES,
    MARCADOR,
    MODELO_ADR,
    MODELO_LOG,
    REPROVOU,
    Achado,
    Contexto,
    configuracao,
)
from tools.verificacoes import adr_imutavel, adrs, sessoes
from tools.verificacoes import indices as verificacao_indices

MODULOS = (adrs, sessoes, verificacao_indices, adr_imutavel)


def reprovados(achados: list[Achado]) -> list[Achado]:
    """Os achados de reprovação, depois de conferir que todos seguem o contrato."""
    for achado in achados:
        assert achado.nivel in (REPROVOU, AVISO)
        assert achado.mensagem and achado.conserto, f"achado sem mensagem ou conserto: {achado}"
        assert "\\" not in achado.arquivo and not achado.arquivo.startswith("/")
    return [achado for achado in achados if achado.nivel == REPROVOU]


def unico(achados: list[Achado], trecho: str) -> Achado:
    """O único achado de reprovação, que precisa trazer `trecho` na mensagem."""
    lista = reprovados(achados)
    assert len(lista) == 1, [f"{a.onde()}: {a.mensagem}" for a in lista]
    assert trecho in lista[0].mensagem, lista[0].mensagem
    return lista[0]


def test_os_quatro_modulos_seguem_o_contrato() -> None:
    nomes = {modulo.NOME for modulo in verificar.modulos()}
    for modulo, nome in zip(MODULOS, ("adrs", "sessoes", "indices", "adr_imutavel"), strict=True):
        assert nome == modulo.NOME
        assert nome in nomes
        assert modulo.DESCRICAO and "\n" not in modulo.DESCRICAO
        assert callable(modulo.verificar)
    assert adr_imutavel.PRECISA_DE_BASE is True
    assert not getattr(adrs, "PRECISA_DE_BASE", False)
    assert (RAIZ / "tools/excecoes/adr_imutavel.txt").is_file()


# --------------------------------------------------------------------------
# adrs
# --------------------------------------------------------------------------

ADR = """# ADR {numero}: {titulo}

- **Status:** {status}
- **Data:** {data}
- **Sessão:** [2026-01-15-01](../sessoes/2026-01-15-01-tema.md)
- **Quem decidiu:** a pessoa responsável

## Contexto

Havia um problema.

## Opções consideradas

Duas opções.

## Decisão

Escolhemos a primeira.

## Consequências

Fica mais simples.

## Referências

Nenhuma.
"""


def adr(
    raiz: Path,
    nome: str,
    status: str = "Aceita",
    data: str = "2026-01-15",
    titulo: str = "Decisão de teste",
    numero: str | None = None,
) -> str:
    """Grava uma ADR completa em docs/adr/ e devolve o caminho relativo."""
    texto = ADR.format(numero=numero or nome[:4], titulo=titulo, status=status, data=data)
    escrever(raiz, f"docs/adr/{nome}.md", texto)
    return f"docs/adr/{nome}.md"


def test_adrs_passa_com_os_tres_status(repo: Path) -> None:
    adr(repo, "0001-guardar-em-texto", "Revogada pela [ADR 0002](0002-guardar-em-tabelas.md)")
    adr(repo, "0002-guardar-em-tabelas", "Aceita")
    escrever(repo, "docs/adr/0003-ainda-em-estudo.md", (RAIZ / MODELO_ADR).read_text("utf-8"))
    texto = (repo / "docs/adr/0003-ainda-em-estudo.md").read_text(encoding="utf-8")
    texto = texto.replace("NNNN: Título", "0003: Título").replace("AAAA-MM-DD", "2026-01-15")
    escrever(repo, "docs/adr/0003-ainda-em-estudo.md", texto)
    assert MARCADOR in texto, "a Proposta pode ficar por preencher"
    # Fora da conta: o índice, o modelo, subpastas e arquivos que não são Markdown.
    escrever(repo, "docs/adr/README.md", "# Índice\n")
    escrever(repo, "docs/adr/template.md", "# ADR NNNN: Título da decisão\n")
    escrever(repo, "docs/adr/figuras/Diagrama Solto.md", "# solto\n")
    escrever(repo, "docs/adr/notas.txt", "solto\n")
    assert adrs.verificar(Contexto(raiz=repo)) == []


def test_adrs_passa_sem_nenhuma_adr(repo: Path) -> None:
    assert adrs.verificar(Contexto(raiz=repo)) == []


@pytest.mark.parametrize("nome", ["01-curta", "0001-Com-Maiuscula", "0001_sublinhado", "adr-0001"])
def test_adrs_reprova_nome_fora_do_formato(repo: Path, nome: str) -> None:
    escrever(repo, f"docs/adr/{nome}.md", "# solto\n")
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "não segue o formato `NNNN-titulo.md`")
    assert achado.arquivo == f"docs/adr/{nome}.md"
    assert "tools/adr.py nova" in achado.conserto


def test_adrs_reprova_buraco_na_numeracao(repo: Path) -> None:
    adr(repo, "0001-primeira")
    adr(repo, "0004-quarta")
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "falta 0002, 0003")
    assert achado.arquivo == "docs/adr/0004-quarta.md"


def test_adrs_reprova_numeracao_que_nao_comeca_em_0001(repo: Path) -> None:
    adr(repo, "0002-segunda")
    unico(adrs.verificar(Contexto(raiz=repo)), "falta 0001")


def test_adrs_reprova_numero_repetido(repo: Path) -> None:
    adr(repo, "0001-primeira")
    adr(repo, "0001-repetida")
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "o número 0001 está em mais de um arquivo")
    assert achado.arquivo == "docs/adr/0001-repetida.md"
    assert "0001-primeira.md, 0001-repetida.md" in achado.mensagem


def test_adrs_reprova_titulo_do_nome_acima_do_teto(repo: Path) -> None:
    adr(repo, "0001-vinte-letras-no-nome")
    config = dict(configuracao(repo), adr_slug_max=19)
    achado = unico(adrs.verificar(Contexto(raiz=repo, config=config)), "20 caracteres")
    assert "adr_slug_max" in achado.mensagem
    config["adr_slug_max"] = 20
    assert adrs.verificar(Contexto(raiz=repo, config=config)) == []


def test_adrs_reprova_primeira_linha(repo: Path) -> None:
    caminho = adr(repo, "0001-primeira", numero="0007")
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "diz ADR 0007")
    assert achado.linha == 1
    texto = (repo / caminho).read_text(encoding="utf-8")
    escrever(repo, caminho, texto.replace("# ADR 0007: ", "# 0007 - "))
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "não segue o formato `# ADR NNNN: Título`")
    assert "# ADR 0001:" in achado.conserto


@pytest.mark.parametrize(
    "status", ["Aceita (em parte)", "Descontinuada", "aceita", "Revogada pela ADR 0002"]
)
def test_adrs_reprova_status_fora_dos_tres(repo: Path, status: str) -> None:
    adr(repo, "0001-primeira", status)
    adr(repo, "0002-segunda")
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "não é um dos três aceitos")
    assert achado.arquivo == "docs/adr/0001-primeira.md" and achado.linha == 3


def test_adrs_reprova_falta_do_status(repo: Path) -> None:
    caminho = adr(repo, "0001-primeira")
    texto = (repo / caminho).read_text(encoding="utf-8")
    escrever(repo, caminho, texto.replace("- **Status:** Aceita\n", ""))
    unico(adrs.verificar(Contexto(raiz=repo)), "falta o campo `- **Status:**`")


def test_adrs_reprova_revogada_por_adr_que_nao_existe(repo: Path) -> None:
    adr(repo, "0001-primeira", "Revogada pela [ADR 0009](0009-nona.md)")
    unico(adrs.verificar(Contexto(raiz=repo)), "a ADR 0009 a revoga, e essa ADR não existe")


def test_adrs_reprova_revogada_por_adr_que_nao_esta_aceita(repo: Path) -> None:
    adr(repo, "0001-primeira", "Revogada pela [ADR 0002](0002-segunda.md)")
    adr(repo, "0002-segunda", "Proposta")
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "a ADR 0002, que a revoga, está")
    assert "precisa estar `Aceita`" in achado.conserto


def test_adrs_reprova_cadeia_de_revogacoes_e_aponta_a_que_vale(repo: Path) -> None:
    adr(repo, "0001-primeira", "Revogada pela [ADR 0002](0002-segunda.md)")
    adr(repo, "0002-segunda", "Revogada pela [ADR 0003](0003-terceira.md)")
    adr(repo, "0003-terceira", "Aceita")
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "a ADR 0002, que a revoga, está")
    assert achado.arquivo == "docs/adr/0001-primeira.md"
    assert "`Revogada pela [ADR 0003](0003-terceira.md)`" in achado.conserto


def test_adrs_reprova_link_do_status_para_outro_arquivo(repo: Path) -> None:
    adr(repo, "0001-primeira", "Revogada pela [ADR 0002](0003-terceira.md)")
    adr(repo, "0002-segunda")
    adr(repo, "0003-terceira")
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "não é o arquivo da ADR 0002")
    assert "`0002-segunda.md`" in achado.conserto


@pytest.mark.parametrize("data", ["2026-02-30", "15/01/2026", "2026-1-5", "20260115", ""])
def test_adrs_reprova_data_invalida(repo: Path, data: str) -> None:
    adr(repo, "0001-primeira", data=data)
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "não é uma data válida")
    assert achado.linha == 4


def test_adrs_reprova_secao_que_falta(repo: Path) -> None:
    caminho = adr(repo, "0001-primeira")
    texto = (repo / caminho).read_text(encoding="utf-8")
    texto = texto.replace("## Consequências", "## Efeitos").replace("## Referências", "### Refs")
    escrever(repo, caminho, texto)
    unico(adrs.verificar(Contexto(raiz=repo)), "`## Consequências`, `## Referências`")


def test_adrs_reprova_aceita_com_campo_por_preencher(repo: Path) -> None:
    caminho = adr(repo, "0001-primeira")
    texto = (repo / caminho).read_text(encoding="utf-8")
    escrever(repo, caminho, texto.replace("Fica mais simples.", f"{MARCADOR}: o que muda -->"))
    achado = unico(adrs.verificar(Contexto(raiz=repo)), "ainda tem campo por preencher")
    assert achado.linha == 22
    escrever(repo, caminho, (repo / caminho).read_text("utf-8").replace("Aceita", "Proposta"))
    assert adrs.verificar(Contexto(raiz=repo)) == []


def test_adrs_do_repositorio_passam() -> None:
    so_se_ligada("adrs")
    assert reprovados(adrs.verificar(Contexto(raiz=RAIZ))) == []


# --------------------------------------------------------------------------
# sessoes
# --------------------------------------------------------------------------

ESTADO = "# Estado do projeto\n\n**Última atualização:** 2026-01-15, na sessão 2026-01-15-01\n"


def log(raiz: Path, nome: str, encerrado: bool = False, identificador: str | None = None) -> str:
    """Grava um log a partir do modelo de verdade e devolve o caminho relativo."""
    texto = (RAIZ / MODELO_LOG).read_text(encoding="utf-8")
    valores = {
        "ID": identificador or nome[:13],
        "TITULO": "Sessão de teste",
        "DATA": nome[:10],
        "RAMO": f"sessao/{nome}",
        "COMMIT_BASE": "0123456789ab",
        "LOG_ANTERIOR": "nenhum (primeira sessão)",
    }
    for chave, valor in valores.items():
        texto = texto.replace("{{" + chave + "}}", valor)
    if encerrado:
        texto = re.sub(r"<!-- preencher.*?-->", "Preenchido.", texto, flags=re.DOTALL)
        texto = texto.replace("## Em andamento\n\nPreenchido.", "## Em andamento\n\nNada.")
        texto = texto.replace("- **Situação:** aberta", "- **Situação:** encerrada")
    escrever(raiz, f"docs/sessoes/{nome}.md", texto)
    return f"docs/sessoes/{nome}.md"


def editar(raiz: Path, caminho: str, antigo: str, novo: str) -> None:
    texto = (raiz / caminho).read_text(encoding="utf-8")
    assert antigo in texto, antigo
    escrever(raiz, caminho, texto.replace(antigo, novo))


@pytest.fixture
def com_painel(repo: Path) -> Path:
    escrever(repo, ARQUIVO_ESTADO, ESTADO)
    return repo


def test_sessoes_passa_com_log_aberto_e_log_encerrado(com_painel: Path) -> None:
    log(com_painel, "2026-01-14-01-primeira", encerrado=True)
    aberto = log(com_painel, "2026-01-15-01-segunda")
    assert MARCADOR in (com_painel / aberto).read_text(encoding="utf-8")
    escrever(com_painel, "docs/sessoes/README.md", "# Índice\n")
    escrever(com_painel, "docs/sessoes/template.md", "# Sessão {{ID}}: {{TITULO}}\n")
    escrever(com_painel, "docs/sessoes/anexos/Notas Soltas.md", "# solto\n")
    assert sessoes.verificar(Contexto(raiz=com_painel)) == []


@pytest.mark.parametrize(
    "nome", ["2026-01-15-1-tema", "2026-01-15-01-Tema", "2026-01-15-01", "notas-da-sessao"]
)
def test_sessoes_reprova_nome_fora_do_formato(com_painel: Path, nome: str) -> None:
    escrever(com_painel, f"docs/sessoes/{nome}.md", "# solto\n")
    achado = unico(sessoes.verificar(Contexto(raiz=com_painel)), "`AAAA-MM-DD-NN-tema.md`")
    assert achado.arquivo == f"docs/sessoes/{nome}.md"
    assert "tools/sessao.py abrir" in achado.conserto


def test_sessoes_reprova_data_que_nao_existe(com_painel: Path) -> None:
    log(com_painel, "2026-02-30-01-tema")
    unico(sessoes.verificar(Contexto(raiz=com_painel)), "a data `2026-02-30`")


def test_sessoes_reprova_primeira_linha(com_painel: Path) -> None:
    caminho = log(com_painel, "2026-01-15-01-tema", identificador="2026-01-15-02")
    editar(com_painel, caminho, "`Sessao: 2026-01-15-02`", "`Sessao: 2026-01-15-01`")
    achado = unico(sessoes.verificar(Contexto(raiz=com_painel)), "diz sessão 2026-01-15-02")
    assert achado.linha == 1
    editar(com_painel, caminho, "# Sessão 2026-01-15-02: ", "# Sessão de ")
    unico(sessoes.verificar(Contexto(raiz=com_painel)), "não segue o formato `# Sessão")


def test_sessoes_reprova_campo_que_falta_ou_esta_vazio(com_painel: Path) -> None:
    caminho = log(com_painel, "2026-01-15-01-tema")
    editar(com_painel, caminho, "- **Commit base:** `0123456789ab`\n", "")
    editar(com_painel, caminho, "- **Ramo:** `sessao/2026-01-15-01-tema`", "- **Ramo:**")
    unico(sessoes.verificar(Contexto(raiz=com_painel)), "`Ramo`, `Commit base`")


def test_sessoes_reprova_situacao_desconhecida(com_painel: Path) -> None:
    caminho = log(com_painel, "2026-01-15-01-tema")
    editar(com_painel, caminho, "- **Situação:** aberta", "- **Situação:** pausada")
    unico(sessoes.verificar(Contexto(raiz=com_painel)), "a situação `pausada` não é `aberta`")


def test_sessoes_reprova_secao_que_falta(com_painel: Path) -> None:
    caminho = log(com_painel, "2026-01-15-01-tema")
    editar(com_painel, caminho, "## Pedidos", "## Conversa")
    editar(com_painel, caminho, "## Como desfazer", "## Reverter")
    unico(sessoes.verificar(Contexto(raiz=com_painel)), "`## Pedidos`, `## Como desfazer`")


def test_sessoes_reprova_log_encerrado_com_campo_por_preencher(com_painel: Path) -> None:
    caminho = log(com_painel, "2026-01-15-01-tema")
    editar(com_painel, caminho, "- **Situação:** aberta", "- **Situação:** encerrada")
    achados = reprovados(sessoes.verificar(Contexto(raiz=com_painel)))
    assert [a.linha for a in achados if "campo por preencher" in a.mensagem] == [8]
    assert any('"Em andamento" não é "Nada."' in a.mensagem for a in achados)
    assert len(achados) == 2


def test_sessoes_reprova_log_encerrado_com_trabalho_em_andamento(com_painel: Path) -> None:
    caminho = log(com_painel, "2026-01-15-01-tema", encerrado=True)
    editar(com_painel, caminho, "## Em andamento\n\nNada.", "## Em andamento\n\n- Falta o teste.")
    unico(sessoes.verificar(Contexto(raiz=com_painel)), 'a seção "Em andamento" não é "Nada."')


def test_sessoes_reprova_id_repetido(com_painel: Path) -> None:
    log(com_painel, "2026-01-15-01-tema")
    log(com_painel, "2026-01-15-01-outro-tema")
    achado = unico(sessoes.verificar(Contexto(raiz=com_painel)), "o ID 2026-01-15-01 está em mais")
    assert achado.arquivo == "docs/sessoes/2026-01-15-01-tema.md"


def test_sessoes_reprova_painel_ausente_sem_a_linha_ou_grande_demais(repo: Path) -> None:
    achado = unico(sessoes.verificar(Contexto(raiz=repo)), "o painel de estado não existe")
    assert achado.arquivo == ARQUIVO_ESTADO

    escrever(repo, ARQUIVO_ESTADO, "# Estado do projeto\n\nÚltima atualização: ontem\n")
    unico(sessoes.verificar(Contexto(raiz=repo)), "não tem a linha `**Última atualização:**`")

    escrever(repo, ARQUIVO_ESTADO, ESTADO + "linha\n" * 10)
    config = dict(configuracao(repo), estado_max_linhas=12)
    achado = unico(sessoes.verificar(Contexto(raiz=repo, config=config)), "o painel tem 13 linhas")
    assert "estado_max_linhas" in achado.mensagem
    config["estado_max_linhas"] = 13
    assert sessoes.verificar(Contexto(raiz=repo, config=config)) == []


def test_sessoes_do_repositorio_passam() -> None:
    so_se_ligada("sessoes")
    if not (RAIZ / ARQUIVO_ESTADO).is_file():
        pytest.skip(f"{ARQUIVO_ESTADO} ainda não existe")
    assert reprovados(sessoes.verificar(Contexto(raiz=RAIZ))) == []


# --------------------------------------------------------------------------
# indices
# --------------------------------------------------------------------------


@pytest.fixture
def com_indices(repo: Path) -> Path:
    for caminho in (INDICE_ADR, INDICE_SESSOES):
        escrever(repo, caminho, f"# Índice\n\n{INDICE_INICIO}\n{INDICE_FIM}\n")
    adr(repo, "0001-primeira")
    indices.gerar(repo)
    return repo


def test_indices_passa_quando_as_tabelas_estao_em_dia(com_indices: Path) -> None:
    assert verificacao_indices.verificar(Contexto(raiz=com_indices)) == []


def test_indices_reprova_tabela_desatualizada_sem_gravar(com_indices: Path) -> None:
    adr(com_indices, "0002-segunda", "Proposta")
    antes = (com_indices / INDICE_ADR).read_bytes()
    achado = unico(verificacao_indices.verificar(Contexto(raiz=com_indices)), "desatualizada")
    assert achado.arquivo == INDICE_ADR
    assert "uv run python tools/indices.py" in achado.conserto
    assert (com_indices / INDICE_ADR).read_bytes() == antes

    escrever(com_indices, "docs/sessoes/2026-01-15-01-tema.md", "# Sessão 2026-01-15-01: T\n")
    arquivos = [a.arquivo for a in reprovados(verificacao_indices.verificar(Contexto(com_indices)))]
    assert arquivos == [INDICE_ADR, INDICE_SESSOES]


def test_indices_reprova_indice_sem_marcadores(com_indices: Path) -> None:
    escrever(com_indices, INDICE_SESSOES, "# Índice\n")
    achado = unico(verificacao_indices.verificar(Contexto(raiz=com_indices)), "marcadores")
    assert achado.arquivo == INDICE_SESSOES


def test_indices_do_repositorio_passam() -> None:
    so_se_ligada("indices")
    assert verificacao_indices.verificar(Contexto(raiz=RAIZ)) == []


# --------------------------------------------------------------------------
# adr_imutavel
# --------------------------------------------------------------------------

ACEITA = "docs/adr/0001-guardar-em-texto.md"
PROPOSTA = "docs/adr/0002-guardar-em-tabelas.md"
EXCECOES = "tools/excecoes/adr_imutavel.txt"


@pytest.fixture
def com_base(repo: Path) -> Path:
    """Repositório com uma ADR aceita e uma proposta no ramo principal, e um ramo de sessão."""
    adr(repo, "0001-guardar-em-texto", "Aceita")
    adr(repo, "0002-guardar-em-tabelas", "Proposta")
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", "docs(adr): registra as decisões")
    git(repo, "switch", "--quiet", "-c", "sessao/2026-01-15-01-tema")
    return repo


def imutavel(raiz: Path, base: str = "main") -> list[Achado]:
    return adr_imutavel.verificar(Contexto(raiz=raiz, base=base))


def commit(raiz: Path, mensagem: str = "docs(adr): muda") -> None:
    git(raiz, "add", "-A")
    git(raiz, "commit", "--quiet", "-m", mensagem)


def test_adr_imutavel_passa_sem_mudanca_e_com_adr_nova(com_base: Path) -> None:
    assert imutavel(com_base) == []
    adr(com_base, "0003-outra-decisao", "Proposta")
    commit(com_base)
    assert imutavel(com_base) == []


@pytest.mark.parametrize("com_commit", [True, False], ids=["no-commit", "na-arvore"])
def test_adr_imutavel_reprova_texto_mudado(com_base: Path, com_commit: bool) -> None:
    editar(com_base, ACEITA, "Escolhemos a primeira.", "Escolhemos a segunda.")
    if com_commit:
        commit(com_base)
    achado = unico(imutavel(com_base), "o texto dela mudou")
    assert achado.arquivo == ACEITA and achado.linha == 18
    assert "crie uma ADR nova que a substitua" in achado.conserto
    assert "0001-guardar-em-texto.md | motivo" in achado.conserto
    assert EXCECOES in achado.conserto


def test_adr_imutavel_reprova_linha_acrescentada_ou_tirada(com_base: Path) -> None:
    editar(com_base, ACEITA, "Nenhuma.\n", "Nenhuma.\n\nUm adendo posterior.\n")
    assert unico(imutavel(com_base), "o texto dela mudou").linha == 27
    editar(com_base, ACEITA, "\nUm adendo posterior.\n", "")
    assert imutavel(com_base) == []
    editar(com_base, ACEITA, "- **Data:** 2026-01-15\n", "")
    assert unico(imutavel(com_base), "o texto dela mudou").linha == 4


def test_adr_imutavel_passa_quando_so_o_status_muda(com_base: Path) -> None:
    adr(com_base, "0003-guardar-em-outro-formato", "Aceita")
    editar(
        com_base,
        ACEITA,
        "- **Status:** Aceita",
        "- **Status:** Revogada pela [ADR 0003](0003-guardar-em-outro-formato.md)",
    )
    commit(com_base)
    assert imutavel(com_base) == []


def test_adr_imutavel_reprova_aceita_que_volta_a_proposta(com_base: Path) -> None:
    editar(com_base, ACEITA, "- **Status:** Aceita", "- **Status:** Proposta")
    achado = unico(imutavel(com_base), "o status passou a `Proposta`")
    assert achado.linha == 3


def test_adr_imutavel_reprova_status_mudado_junto_com_o_texto(com_base: Path) -> None:
    editar(com_base, ACEITA, "- **Status:** Aceita", "- **Status:** Revogada pela [ADR 2](x.md)")
    editar(com_base, ACEITA, "Havia um problema.", "Havia dois problemas.")
    assert unico(imutavel(com_base), "o texto dela mudou").linha == 10


REVOGADA = "- **Status:** Revogada pela [ADR 0003](0003-guardar-em-outro-formato.md)"


@pytest.fixture
def com_revogada(com_base: Path) -> Path:
    """A ADR 0001 já está revogada pela 0003 no ramo principal."""
    git(com_base, "switch", "--quiet", "main")
    adr(com_base, "0003-guardar-em-outro-formato", "Aceita")
    editar(com_base, ACEITA, "- **Status:** Aceita", REVOGADA)
    commit(com_base, "docs(adr): revoga a 0001")
    git(com_base, "switch", "--quiet", "-C", "sessao/2026-01-15-02-outra")
    return com_base


def test_adr_imutavel_passa_com_a_revogada_intacta(com_revogada: Path) -> None:
    assert imutavel(com_revogada) == []
    adr(com_revogada, "0004-mais-uma", "Proposta")
    commit(com_revogada)
    assert imutavel(com_revogada) == []


def test_adr_imutavel_reprova_revogada_que_volta_a_valer(com_revogada: Path) -> None:
    editar(com_revogada, ACEITA, REVOGADA, "- **Status:** Aceita")
    achado = unico(imutavel(com_revogada), "estava revogada na base")
    assert achado.arquivo == ACEITA and achado.linha == 3
    assert "crie uma ADR nova" in achado.conserto
    editar(com_revogada, ACEITA, "Escolhemos a primeira.", "Escolhemos a segunda.")
    commit(com_revogada)
    assert unico(imutavel(com_revogada), "estava revogada na base").linha == 3


def test_adr_imutavel_reprova_texto_mudado_na_revogada(com_revogada: Path) -> None:
    editar(com_revogada, ACEITA, "Escolhemos a primeira.", "Escolhemos a segunda.")
    achado = unico(imutavel(com_revogada), "estava revogada na base")
    assert achado.linha == 18
    assert "0001-guardar-em-texto.md | motivo" in achado.conserto


def test_adr_imutavel_reprova_revogada_que_troca_de_revogadora(com_revogada: Path) -> None:
    adr(com_revogada, "0004-mais-uma", "Aceita")
    editar(com_revogada, ACEITA, "[ADR 0003](0003-guardar-em-outro-formato.md)", "[ADR 0004](x.md)")
    assert unico(imutavel(com_revogada), "estava revogada na base").linha == 3


def test_adr_imutavel_reprova_revogada_apagada(com_revogada: Path) -> None:
    (com_revogada / ACEITA).unlink()
    achado = unico(imutavel(com_revogada), "foi apagada ou renomeada")
    assert "estava revogada na base" in achado.mensagem
    assert "restaure o arquivo" in achado.conserto


def test_adr_imutavel_excecao_vale_para_o_link_corrigido_na_revogada(com_revogada: Path) -> None:
    editar(com_revogada, ACEITA, "(../sessoes/2026-01-15-01-tema.md)", "(../sessoes/novo.md)")
    unico(imutavel(com_revogada), "estava revogada na base")
    escrever(com_revogada, EXCECOES, "0001-guardar-em-texto.md | link do log renomeado\n")
    assert imutavel(com_revogada) == []


def test_adr_imutavel_nao_conta_a_marca_de_ordem_dos_bytes(repo: Path) -> None:
    """A ADR gravada com a marca (BOM) na base não reprova por causa dela."""
    adr(repo, "0001-guardar-em-texto", "Aceita")
    arquivo = repo / ACEITA
    arquivo.write_bytes(b"\xef\xbb\xbf" + arquivo.read_bytes())
    commit(repo, "docs(adr): registra a decisão")
    git(repo, "switch", "--quiet", "-c", "sessao/2026-01-15-01-tema")
    adr(repo, "0002-guardar-em-outro-formato", "Aceita")
    texto = arquivo.read_bytes().replace(
        b"- **Status:** Aceita",
        b"- **Status:** Revogada pela [ADR 0002](0002-guardar-em-outro-formato.md)",
    )
    arquivo.write_bytes(texto)
    assert imutavel(repo) == []
    arquivo.write_bytes(texto.replace(b"Escolhemos a primeira.", b"Escolhemos a segunda."))
    assert unico(imutavel(repo), "o texto dela mudou").linha == 18


def test_adr_imutavel_deixa_a_proposta_mudar(com_base: Path) -> None:
    editar(com_base, PROPOSTA, "Escolhemos a primeira.", "Escolhemos a terceira.")
    editar(com_base, PROPOSTA, "- **Status:** Proposta", "- **Status:** Aceita")
    commit(com_base)
    assert imutavel(com_base) == []


def test_adr_imutavel_reprova_adr_aceita_apagada_ou_renomeada(com_base: Path) -> None:
    git(com_base, "mv", ACEITA, "docs/adr/0001-guardar-em-arquivos.md")
    achado = unico(imutavel(com_base), "foi apagada ou renomeada")
    assert achado.arquivo == ACEITA
    commit(com_base)
    unico(imutavel(com_base), "foi apagada ou renomeada")
    (com_base / PROPOSTA).unlink()
    assert len(reprovados(imutavel(com_base))) == 1, "apagar a Proposta não reprova"


def test_adr_imutavel_aceita_excecao_com_motivo_e_avisa_da_que_sobra(com_base: Path) -> None:
    editar(com_base, ACEITA, "(../sessoes/2026-01-15-01-tema.md)", "(../sessoes/novo-nome.md)")
    unico(imutavel(com_base), "o texto dela mudou")

    escrever(com_base, EXCECOES, "# cabeçalho\n0001-guardar-em-texto.md\n")
    unico(imutavel(com_base), "o texto dela mudou")  # linha sem motivo não vale

    escrever(com_base, EXCECOES, "0001-guardar-em-texto.md | link do log renomeado\n")
    assert imutavel(com_base) == []

    git(com_base, "restore", ACEITA)
    achados = imutavel(com_base)
    assert reprovados(achados) == []
    assert [a.nivel for a in achados] == [AVISO]
    assert "não está em uso" in achados[0].mensagem and achados[0].arquivo == EXCECOES


def test_adr_imutavel_compara_com_o_ponto_em_que_o_ramo_saiu_da_base(com_base: Path) -> None:
    """O que mudou no ramo principal depois da saída não é mudança deste ramo."""
    git(com_base, "switch", "--quiet", "main")
    editar(com_base, PROPOSTA, "Escolhemos a primeira.", "Escolhemos a quarta.")
    editar(com_base, PROPOSTA, "- **Status:** Proposta", "- **Status:** Aceita")
    commit(com_base, "docs(adr): aceita a 0002 em outra sessão")
    git(com_base, "switch", "--quiet", "sessao/2026-01-15-01-tema")
    assert imutavel(com_base) == []
    editar(com_base, ACEITA, "Fica mais simples.", "Fica mais difícil.")
    unico(imutavel(com_base), "o texto dela mudou")


def test_adr_imutavel_reprova_base_que_nao_existe(com_base: Path) -> None:
    achado = unico(imutavel(com_base, base="origin/nao-existe"), "não existe neste repositório")
    assert "git fetch" in achado.conserto
    achado = unico(adr_imutavel.verificar(Contexto(raiz=com_base)), "nenhuma foi informada")
    assert "--base" in achado.conserto


def test_adr_imutavel_sem_o_git_diz_que_falta_o_git_e_nao_a_base(
    com_base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vazia = tmp_path / "sem-programas"
    vazia.mkdir()
    monkeypatch.setenv("PATH", str(vazia))
    achado = unico(imutavel(com_base), "o git não está instalado")
    assert "instale o git" in achado.conserto
    assert "não existe" not in achado.mensagem and "fetch" not in achado.conserto


def test_adr_imutavel_passa_em_repositorio_sem_adrs(repo: Path) -> None:
    git(repo, "switch", "--quiet", "-c", "sessao/2026-01-15-01-tema")
    assert imutavel(repo) == []


def test_adr_imutavel_so_roda_com_base(com_base: Path) -> None:
    editar(com_base, ACEITA, "Escolhemos a primeira.", "Escolhemos a segunda.")
    resultados, puladas = verificar.rodar(raiz=com_base, so=["adr_imutavel"])
    assert resultados == [] and puladas == ["adr_imutavel"]
    resultados, puladas = verificar.rodar(raiz=com_base, base="main", so=["adr_imutavel"])
    assert puladas == []
    assert [a.nivel for _, _, achados in resultados for a in achados] == [REPROVOU]


def test_arquivo_de_excecoes_do_repositorio_so_tem_o_cabecalho_ou_linhas_com_motivo() -> None:
    texto = (RAIZ / EXCECOES).read_text(encoding="utf-8")
    assert texto.startswith("#")
    assert "Chave:" in texto and "não é" in texto
    for linha in texto.splitlines():
        if linha.strip() and not linha.startswith("#"):
            chave, _, motivo = linha.partition("|")
            assert chave.strip() and motivo.strip(), f"exceção sem motivo: {linha}"
