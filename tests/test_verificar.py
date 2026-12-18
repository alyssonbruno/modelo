"""Testes de tools/verificar.py: o executor das verificações.

O executor é testado com verificações de mentira, para o resultado não depender
das verificações de verdade: as que `modulos()` devolve são trocadas por objetos
com o mesmo contrato (`NOME`, `DESCRICAO`, `PRECISA_DE_BASE` e `verificar`). A
descoberta dos módulos é testada numa pasta temporária posta no lugar de
tools/verificacoes/ e, depois, no repositório de verdade.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.conftest import RAIZ, escrever
from tools import verificar
from tools.comum import AVISO, REPROVOU, Achado, Contexto

PASSOU = "passou"


def falsa(
    nome: str,
    achados: Callable[[Contexto], object] | None = None,
    precisa_de_base: bool = False,
) -> SimpleNamespace:
    """Uma verificação de mentira, com o contrato de tools/verificacoes/."""
    modulo = SimpleNamespace(
        NOME=nome,
        DESCRICAO=f"descrição de {nome}",
        verificar=achados or (lambda ctx: []),
        chamadas=[],
    )
    if precisa_de_base:
        modulo.PRECISA_DE_BASE = True
    funcao = modulo.verificar

    def verificar_e_anotar(ctx: Contexto) -> object:
        modulo.chamadas.append(ctx)
        return funcao(ctx)

    modulo.verificar = verificar_e_anotar
    return modulo


def aviso(nome: str) -> Achado:
    return Achado(AVISO, nome, "docs/guia.md", "frase longa demais", 12, "quebre a frase em duas")


def reprovacao(nome: str) -> Achado:
    return Achado(REPROVOU, nome, "", "falta o arquivo", conserto="crie o arquivo")


def quebrar(ctx: Contexto) -> list[Achado]:
    raise RuntimeError("defeito de propósito")


@pytest.fixture
def falsas(monkeypatch: pytest.MonkeyPatch) -> dict[str, SimpleNamespace]:
    """Põe no executor quatro verificações de mentira e as devolve pelo nome."""
    modulos = [
        falsa("limpa"),
        falsa("com_aviso", lambda ctx: [aviso("com_aviso")]),
        falsa("com_base", lambda ctx: [reprovacao("com_base")], precisa_de_base=True),
        falsa("ultima"),
    ]
    monkeypatch.setattr(verificar, "modulos", lambda: sorted(modulos, key=lambda m: m.NOME))
    return {modulo.NOME: modulo for modulo in modulos}


def saida(capsys: pytest.CaptureFixture[str]) -> tuple[str, str]:
    capturado = capsys.readouterr()
    return capturado.out, capturado.err


# --------------------------------------------------------------------------
# Descoberta dos módulos
# --------------------------------------------------------------------------


@pytest.fixture
def pasta_de_verificacoes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Pasta temporária no lugar de tools/verificacoes/, desfeita no fim do teste."""
    pasta = tmp_path / "verificacoes_de_teste"
    pasta.mkdir()
    antes = set(sys.modules)
    monkeypatch.setattr(verificar.verificacoes, "__path__", [str(pasta)])
    yield pasta
    for nome in set(sys.modules) - antes:
        if nome.startswith("tools.verificacoes."):
            del sys.modules[nome]
            vars(verificar.verificacoes).pop(nome.rsplit(".", 1)[1], None)
    importlib.invalidate_caches()


def test_modulos_carrega_so_quem_segue_o_contrato(pasta_de_verificacoes: Path) -> None:
    funcao = "def verificar(ctx):\n    return []\n"
    escrever(pasta_de_verificacoes, "falsa_z.py", f'NOME = "alfa"\nDESCRICAO = "a"\n{funcao}')
    escrever(pasta_de_verificacoes, "falsa_a.py", f'NOME = "beta"\nDESCRICAO = "b"\n{funcao}')
    escrever(pasta_de_verificacoes, "_falsa_oculta.py", f'NOME = "oculta"\n{funcao}')
    escrever(pasta_de_verificacoes, "falsa_sem_nome.py", funcao)
    escrever(pasta_de_verificacoes, "falsa_sem_funcao.py", 'NOME = "incompleta"\n')
    escrever(pasta_de_verificacoes, "notas.txt", "não é módulo\n")
    importlib.invalidate_caches()

    modulos = verificar.modulos()

    assert [modulo.NOME for modulo in modulos] == ["alfa", "beta"]  # em ordem de NOME
    assert [modulo.__name__ for modulo in modulos] == [
        "tools.verificacoes.falsa_z",
        "tools.verificacoes.falsa_a",
    ]
    assert modulos[0].verificar(None) == []


def test_modulos_do_repositorio_seguem_o_contrato() -> None:
    modulos = verificar.modulos()
    nomes = [modulo.NOME for modulo in modulos]

    assert nomes == sorted(nomes)
    assert len(set(nomes)) == len(nomes), f"NOME repetido: {nomes}"
    assert {"estrutura", "excecoes", "instrucoes", "links", "skills"} <= set(nomes)
    for modulo in modulos:
        # O nome vai em --so (separado por vírgula) e no nome do arquivo de exceções.
        assert re.fullmatch(r"[a-z0-9_-]+", modulo.NOME), modulo.__name__
        assert callable(modulo.verificar), modulo.__name__
        descricao = getattr(modulo, "DESCRICAO", "")
        assert descricao.strip() and "\n" not in descricao, f"{modulo.__name__}: falta DESCRICAO"
        assert (modulo.__doc__ or "").strip(), f"{modulo.__name__}: falta a docstring"


def test_todo_arquivo_de_verificacoes_e_carregado() -> None:
    """Um módulo sem `NOME` ou sem `verificar` nunca roda, e ninguém percebe."""
    pasta = RAIZ / "tools" / "verificacoes"
    arquivos = {p.stem for p in pasta.glob("*.py") if not p.name.startswith("_")}
    carregados = {modulo.__name__.rsplit(".", 1)[1] for modulo in verificar.modulos()}
    assert arquivos == carregados, (
        "módulo de tools/verificacoes/ fora do contrato (falta NOME ou verificar); "
        'o arquivo de apoio começa com "_"'
    )


# --------------------------------------------------------------------------
# rodar
# --------------------------------------------------------------------------


def test_rodar_devolve_resultados_em_ordem_e_as_puladas(
    falsas: dict[str, SimpleNamespace], tmp_path: Path
) -> None:
    resultados, puladas = verificar.rodar(raiz=tmp_path)

    assert [(nome, descricao) for nome, descricao, _ in resultados] == [
        ("com_aviso", "descrição de com_aviso"),
        ("limpa", "descrição de limpa"),
        ("ultima", "descrição de ultima"),
    ]
    assert [achados for _, _, achados in resultados] == [[aviso("com_aviso")], [], []]
    assert puladas == ["com_base"]
    assert falsas["com_base"].chamadas == []


def test_rodar_entrega_o_mesmo_contexto_a_todas(
    falsas: dict[str, SimpleNamespace], tmp_path: Path
) -> None:
    verificar.rodar(raiz=tmp_path, base="origin/main")

    contextos = [modulo.chamadas[0] for modulo in falsas.values()]
    assert all(ctx is contextos[0] for ctx in contextos)  # os arquivos são lidos uma vez só
    assert (contextos[0].raiz, contextos[0].base) == (tmp_path, "origin/main")
    assert all(len(modulo.chamadas) == 1 for modulo in falsas.values())


def test_rodar_com_base_roda_a_que_precisa_de_base(
    falsas: dict[str, SimpleNamespace], tmp_path: Path
) -> None:
    resultados, puladas = verificar.rodar(raiz=tmp_path, base="origin/main")
    assert puladas == []
    assert dict((nome, achados) for nome, _, achados in resultados)["com_base"] == [
        reprovacao("com_base")
    ]


def test_rodar_so_as_pedidas(falsas: dict[str, SimpleNamespace], tmp_path: Path) -> None:
    resultados, puladas = verificar.rodar(raiz=tmp_path, so=["ultima", "limpa"])
    assert [nome for nome, _, _ in resultados] == ["limpa", "ultima"]
    assert puladas == []
    assert falsas["com_aviso"].chamadas == []


def test_rodar_recusa_nome_desconhecido_sem_rodar_nada(
    falsas: dict[str, SimpleNamespace], tmp_path: Path
) -> None:
    with pytest.raises(verificar.ErroDeUso) as erro:
        verificar.rodar(raiz=tmp_path, so=["limpa", "inventada", "outra"])
    assert "inventada, outra" in str(erro.value)
    assert "com_aviso, com_base, limpa, ultima" in str(erro.value)  # lista as que existem
    assert all(modulo.chamadas == [] for modulo in falsas.values())


def test_rodar_transforma_excecao_em_reprovacao_e_segue(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    modulos = [*falsas.values(), falsa("quebrada", quebrar)]
    monkeypatch.setattr(verificar, "modulos", lambda: sorted(modulos, key=lambda m: m.NOME))

    resultados, _ = verificar.rodar(raiz=tmp_path)

    achados = dict((nome, achados) for nome, _, achados in resultados)
    assert len(achados["quebrada"]) == 1
    achado = achados["quebrada"][0]
    assert (achado.nivel, achado.verificacao, achado.arquivo) == (REPROVOU, "quebrada", "")
    assert "a verificação quebrou" in achado.mensagem
    assert "RuntimeError('defeito de propósito')" in achado.mensagem
    assert achado.conserto
    assert len(falsas["ultima"].chamadas) == 1  # "ultima" vem depois de "quebrada" e rodou


def test_rodar_aceita_verificacao_que_devolve_gerador(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    modulo = falsa("geradora", lambda ctx: (achado for achado in [aviso("geradora")]))
    monkeypatch.setattr(verificar, "modulos", lambda: [modulo])
    resultados, _ = verificar.rodar(raiz=tmp_path)
    assert resultados == [("geradora", "descrição de geradora", [aviso("geradora")])]


# --------------------------------------------------------------------------
# Ligar e desligar: `verificacoes_ligadas`
# --------------------------------------------------------------------------


def ligar(raiz: Path, valor: str) -> None:
    escrever(raiz, "pyproject.toml", f"[tool.modelo]\nverificacoes_ligadas = {valor}\n")


def test_sem_a_chave_todas_rodam(falsas: dict[str, SimpleNamespace], tmp_path: Path) -> None:
    """Repositório adotado antes da lista existir não perde nenhuma verificação."""
    assert verificar.ligadas(tmp_path) is None
    assert verificar.desligadas(tmp_path) == []


def test_lista_vazia_nao_roda_nenhuma(falsas: dict[str, SimpleNamespace], tmp_path: Path) -> None:
    ligar(tmp_path, "[]")
    resultados, puladas = verificar.rodar(raiz=tmp_path, base="origin/main")
    assert (resultados, puladas) == ([], [])
    assert all(modulo.chamadas == [] for modulo in falsas.values())
    assert verificar.desligadas(tmp_path) == ["com_aviso", "com_base", "limpa", "ultima"]


def test_so_as_ligadas_rodam_e_so_elas_contam_como_puladas(
    falsas: dict[str, SimpleNamespace], tmp_path: Path
) -> None:
    ligar(tmp_path, '["limpa", "com_base"]')
    resultados, puladas = verificar.rodar(raiz=tmp_path)
    assert [nome for nome, _, _ in resultados] == ["limpa"]
    assert puladas == ["com_base"]
    assert falsas["com_aviso"].chamadas == [] and falsas["ultima"].chamadas == []


def test_so_escolhe_entre_as_ligadas_e_todas_roda_as_desligadas(
    falsas: dict[str, SimpleNamespace], tmp_path: Path
) -> None:
    ligar(tmp_path, '["limpa"]')
    resultados, _ = verificar.rodar(raiz=tmp_path, so=["limpa", "ultima"])
    assert [nome for nome, _, _ in resultados] == ["limpa"]
    resultados, _ = verificar.rodar(raiz=tmp_path, so=["limpa", "ultima"], todas=True)
    assert [nome for nome, _, _ in resultados] == ["limpa", "ultima"]


@pytest.mark.parametrize("valor", ['["limpa", "inventada"]', "7", '[1, "limpa"]'])
def test_lista_com_nome_ou_tipo_errado_e_erro_de_uso(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, valor: str
) -> None:
    """O erro de digitação não desliga uma verificação calado."""
    ligar(tmp_path, valor)
    with pytest.raises(verificar.ErroDeUso):
        verificar.rodar(raiz=tmp_path)
    assert all(modulo.chamadas == [] for modulo in falsas.values())
    assert verificar.main([], raiz=tmp_path) == 2


def test_main_diz_quais_estao_desligadas_e_como_ligar(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ligar(tmp_path, '["limpa"]')
    assert verificar.main([], raiz=tmp_path) == 0
    fora, _ = saida(capsys)
    assert "passou    limpa" in fora
    assert "desligada com_aviso, com_base, ultima: para ligar" in fora
    assert "verificacoes_ligadas" in fora and "--todas" in fora
    assert fora.rstrip("\n").endswith("1 verificações, 0 reprovações, 0 avisos, 3 desligadas")

    assert verificar.main(["--lista"], raiz=tmp_path) == 0
    fora, _ = saida(capsys)
    assert "ligada    limpa" in fora and "desligada ultima" in fora

    assert verificar.main(["--todas", "--base", "origin/main"], raiz=tmp_path) == 1
    fora, _ = saida(capsys)
    assert "desligada" not in fora and "reprovou  com_base" in fora


def test_o_readme_das_excecoes_diz_a_chave_de_cada_verificacao_que_as_le() -> None:
    """Os arquivos de exceção só existem quando há exceção: a chave mora no README."""
    texto = (RAIZ / "tools" / "excecoes" / "README.md").read_text(encoding="utf-8")
    for modulo in verificar.modulos():
        codigo = Path(modulo.__file__).read_text(encoding="utf-8")
        if modulo.NOME == "excecoes" or not re.search(r"excecoes\(|PASTA_EXCECOES", codigo):
            continue
        secao = re.search(rf"^### .*`{modulo.NOME}`.*?(?=^### |\Z)", texto, re.M | re.S)
        assert secao, f"falta a seção `{modulo.NOME}` em tools/excecoes/README.md"
        assert "**Chave:**" in secao.group(0) and "**Não serve para:**" in secao.group(0)


def test_o_pyproject_do_repositorio_so_liga_verificacoes_que_existem() -> None:
    verificar.ligadas(RAIZ)  # levanta ErroDeUso se citar uma que não existe


# --------------------------------------------------------------------------
# veredito e relatorio
# --------------------------------------------------------------------------


def test_veredito() -> None:
    assert verificar.veredito([]) == PASSOU
    assert verificar.veredito([aviso("x")]) == AVISO
    assert verificar.veredito([aviso("x"), reprovacao("x")]) == REPROVOU


def test_relatorio() -> None:
    resultados = [
        ("com_aviso", "descrição de com_aviso", [aviso("com_aviso")]),
        ("limpa", "descrição de limpa", []),
        ("ruim", "descrição de ruim", [reprovacao("ruim"), reprovacao("ruim")]),
    ]
    assert verificar.relatorio(resultados, ["com_base"]).split("\n") == [
        "aviso     com_aviso (1): descrição de com_aviso",
        "passou    limpa: descrição de limpa",
        "reprovou  ruim (2): descrição de ruim",
        "pulada    com_base: só roda com --base <referência do git>",
        "",
        "[aviso] com_aviso: docs/guia.md:12",
        "    frase longa demais",
        "    conserto: quebre a frase em duas",
        "[reprovou] ruim: (repositório)",
        "    falta o arquivo",
        "    conserto: crie o arquivo",
        "[reprovou] ruim: (repositório)",
        "    falta o arquivo",
        "    conserto: crie o arquivo",
        "",
        "3 verificações, 2 reprovações, 1 avisos, 1 puladas",
    ]


def test_relatorio_sem_achados_nem_puladas() -> None:
    assert verificar.relatorio([("limpa", "descrição", [])], []).split("\n") == [
        "passou    limpa: descrição",
        "",
        "1 verificações, 0 reprovações, 0 avisos",
    ]


def test_relatorio_omite_o_conserto_vazio() -> None:
    sem_conserto = Achado(REPROVOU, "ruim", "a.md", "problema")
    texto = verificar.relatorio([("ruim", "d", [sem_conserto])], [])
    assert "[reprovou] ruim: a.md\n    problema\n\n" in texto
    assert "conserto" not in texto


# --------------------------------------------------------------------------
# main: opções e códigos de saída
# --------------------------------------------------------------------------


def test_main_lista_sem_rodar(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert verificar.main(["--lista"], raiz=tmp_path) == 0
    fora, erro = saida(capsys)
    assert fora.split("\n") == [
        "ligada    com_aviso: descrição de com_aviso",
        "ligada    com_base (precisa de --base): descrição de com_base",
        "ligada    limpa: descrição de limpa",
        "ligada    ultima: descrição de ultima",
        "",
    ]
    assert erro == ""
    assert all(modulo.chamadas == [] for modulo in falsas.values())


def test_main_com_aviso_sai_com_zero(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert verificar.main([], raiz=tmp_path) == 0
    fora, _ = saida(capsys)
    assert "aviso     com_aviso (1)" in fora
    assert "pulada    com_base" in fora
    assert fora.rstrip("\n").endswith("3 verificações, 0 reprovações, 1 avisos, 1 puladas")


def test_main_estrito_faz_o_aviso_reprovar(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert verificar.main(["--estrito"], raiz=tmp_path) == 1
    assert verificar.main(["--estrito", "--so", "limpa,ultima"], raiz=tmp_path) == 0


def test_main_com_reprovacao_sai_com_um(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert verificar.main(["--base", "origin/main"], raiz=tmp_path) == 1
    fora, _ = saida(capsys)
    assert "reprovou  com_base (1)" in fora
    assert "pulada" not in fora
    assert falsas["com_base"].chamadas[0].base == "origin/main"


def test_main_pula_a_que_precisa_de_base(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert verificar.main(["--so", "com_base"], raiz=tmp_path) == 0
    fora, _ = saida(capsys)
    assert fora.split("\n")[0] == "pulada    com_base: só roda com --base <referência do git>"
    assert "0 verificações, 0 reprovações, 0 avisos, 1 puladas" in fora
    assert falsas["com_base"].chamadas == []


def test_main_so_aceita_espacos_entre_os_nomes(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert verificar.main(["--so", "limpa, ultima"], raiz=tmp_path) == 0
    fora, _ = saida(capsys)
    assert [linha.split()[1].rstrip(":") for linha in fora.split("\n")[:2]] == ["limpa", "ultima"]
    assert falsas["com_aviso"].chamadas == []


def test_main_so_com_nome_desconhecido_devolve_dois(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert verificar.main(["--so", "limpa,inventada"], raiz=tmp_path) == 2
    fora, erro = saida(capsys)
    assert fora == ""
    assert erro.startswith("erro: verificação desconhecida: inventada.")
    assert "limpa" in erro  # diz as que existem
    assert all(modulo.chamadas == [] for modulo in falsas.values())


@pytest.mark.parametrize("base", ["--output=x", "-n", "", "  "])
def test_main_recusa_base_que_nao_e_referencia_sem_rodar_nada(
    falsas: dict[str, SimpleNamespace],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    base: str,
) -> None:
    """Achado f8: o valor de --base que começa por hífen virava opção do git."""
    assert verificar.main([f"--base={base}"], raiz=tmp_path) == 2
    fora, erro = saida(capsys)
    assert fora == ""
    assert erro.startswith("erro: `--base` pede uma referência do git")
    assert "origin/main" in erro  # mostra um valor válido
    assert all(modulo.chamadas == [] for modulo in falsas.values())
    # O vizinho legítimo: referência com barra, com hífen no meio ou hash.
    for boa in ("origin/main", "sessao/2026-01-15-01-x", "0123abc"):
        assert verificar.main([f"--base={boa}"], raiz=tmp_path) in (0, 1), boa
    capsys.readouterr()


def test_main_verificacao_que_quebra_devolve_dois(
    falsas: dict[str, SimpleNamespace],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    modulos = [*falsas.values(), falsa("quebrada", quebrar)]
    monkeypatch.setattr(verificar, "modulos", lambda: sorted(modulos, key=lambda m: m.NOME))

    assert verificar.main([], raiz=tmp_path) == 2
    fora, _ = saida(capsys)
    assert "reprovou  quebrada (1): descrição de quebrada" in fora
    assert "[reprovou] quebrada: (repositório)" in fora
    assert "a verificação quebrou: RuntimeError('defeito de propósito')" in fora
    assert "passou    ultima" in fora  # as outras rodaram até o fim


def test_main_opcao_desconhecida_devolve_dois(
    falsas: dict[str, SimpleNamespace], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as fim:
        verificar.main(["--nao-existe"], raiz=tmp_path)
    assert fim.value.code == 2


# --------------------------------------------------------------------------
# Como script, no repositório de verdade
# --------------------------------------------------------------------------


def rodar_como_script(*argumentos: str) -> subprocess.CompletedProcess[str]:
    """Roda o executor como programa. O `-X utf8` fixa a codificação da saída no Windows."""
    return subprocess.run(
        [sys.executable, "-X", "utf8", "tools/verificar.py", *argumentos],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def test_script_lista_as_verificacoes_do_repositorio() -> None:
    resultado = rodar_como_script("--lista")
    assert resultado.returncode == 0, resultado.stderr
    listadas = [linha[10:].split(":")[0].split(" (")[0] for linha in resultado.stdout.splitlines()]
    assert listadas == [modulo.NOME for modulo in verificar.modulos()]


def test_script_devolve_dois_para_verificacao_desconhecida() -> None:
    resultado = rodar_como_script("--so", "verificacao-que-nao-existe")
    assert resultado.returncode == 2
    assert resultado.stdout == ""
    assert "verificação desconhecida: verificacao-que-nao-existe" in resultado.stderr
