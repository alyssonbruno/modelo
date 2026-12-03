"""Testes de tools/pontes.py: as pontes para a ferramenta em uso.

Tudo roda numa pasta temporária, com um AGENTS.md e uma skill de exemplo. Os
nomes `ferramenta.md` e `.ferramenta/skills` são inventados: o modelo não cita
nenhuma ferramenta. Os testes que criam um link simbólico de verdade são
pulados onde o sistema não deixa criá-lo.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import escrever, git
from tools import pontes
from tools.comum import Contexto, arquivos_do_repositorio

INSTRUCOES = "# AGENTS.md\n\nInstruções de teste.\n"
# Texto de inclusão inventado: cada ferramenta tem a sintaxe dela.
INCLUSAO = "incluir: AGENTS.md"
SKILL = "---\nname: exemplo\ndescription: Faz um exemplo. Use quando testar.\n---\n\n# Exemplo\n"


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """Raiz de um repositório de teste, com o AGENTS.md e uma skill."""
    pasta = tmp_path / "projeto"
    pasta.mkdir()
    escrever(pasta, "AGENTS.md", INSTRUCOES)
    escrever(pasta, ".agents/skills/exemplo/SKILL.md", SKILL)
    return pasta


@pytest.fixture
def com_links(tmp_path: Path) -> None:
    """Pula o teste onde o sistema não deixa criar links simbólicos."""
    alvo = tmp_path / "alvo-do-ensaio"
    alvo.mkdir()
    try:
        os.symlink("alvo-do-ensaio", tmp_path / "link-do-ensaio", target_is_directory=True)
    except (OSError, NotImplementedError) as erro:
        pytest.skip(f"o sistema não deixa criar links simbólicos aqui ({erro})")


def conteudo(arquivo: Path) -> str:
    """Texto do arquivo como está no disco, sem conversão de fim de linha."""
    return arquivo.read_bytes().decode("utf-8")


# --------------------------------------------------------------------------
# --instrucoes
# --------------------------------------------------------------------------


def test_cria_o_arquivo_de_instrucoes_com_duas_linhas(raiz: Path, capsys) -> None:
    assert pontes.main(["--instrucoes", "ferramenta.md"], raiz=raiz) == 0

    texto = conteudo(raiz / "ferramenta.md")
    assert texto.split("\n") == [
        "<!-- ponte: gerado por tools/pontes.py; as instruções estão no AGENTS.md -->",
        "Leia e siga o arquivo [AGENTS.md](AGENTS.md) deste repositório. "
        "Ele é a única fonte de instruções.",
        "",
    ]
    assert "\r" not in texto
    assert "ferramenta.md: ponte criada" in capsys.readouterr().out
    assert conteudo(raiz / "AGENTS.md") == INSTRUCOES


def test_instrucoes_e_idempotente(raiz: Path, capsys) -> None:
    assert pontes.main(["--instrucoes", "ferramenta.md"], raiz=raiz) == 0
    primeiro = conteudo(raiz / "ferramenta.md")
    capsys.readouterr()

    assert pontes.main(["--instrucoes", "ferramenta.md"], raiz=raiz) == 0

    assert conteudo(raiz / "ferramenta.md") == primeiro
    assert "já estava em dia" in capsys.readouterr().out


def test_conteudo_troca_a_frase_e_mantem_o_comentario(raiz: Path) -> None:
    assert pontes.main(["--instrucoes", "ferramenta.md", "--conteudo", INCLUSAO], raiz=raiz) == 0

    assert conteudo(raiz / "ferramenta.md").split("\n") == [pontes.COMENTARIO, INCLUSAO, ""]


def test_conteudo_atualiza_uma_ponte_que_ja_existe(raiz: Path, capsys) -> None:
    assert pontes.main(["--instrucoes", "ferramenta.md"], raiz=raiz) == 0
    capsys.readouterr()

    assert pontes.main(["--instrucoes", "ferramenta.md", "--conteudo", INCLUSAO], raiz=raiz) == 0

    assert conteudo(raiz / "ferramenta.md") == f"{pontes.COMENTARIO}\n{INCLUSAO}\n"
    assert "ponte atualizada" in capsys.readouterr().out


def test_conteudo_vazio_e_erro_de_uso(raiz: Path, capsys) -> None:
    assert pontes.main(["--instrucoes", "ferramenta.md", "--conteudo", "  "], raiz=raiz) == 2

    assert not (raiz / "ferramenta.md").exists()
    assert "--conteudo veio vazio" in capsys.readouterr().err


def test_instrucoes_em_subpasta_apontam_o_agents_md_de_la(raiz: Path) -> None:
    assert pontes.main(["--instrucoes", ".ferramenta/regras.md"], raiz=raiz) == 0

    assert "[AGENTS.md](../AGENTS.md)" in conteudo(raiz / ".ferramenta" / "regras.md")


def test_recusa_sobrescrever_arquivo_que_nao_e_ponte(raiz: Path, capsys) -> None:
    escrever(raiz, "ferramenta.md", "# Regras escritas à mão\n")

    assert pontes.main(["--instrucoes", "ferramenta.md"], raiz=raiz) == 2

    assert conteudo(raiz / "ferramenta.md") == "# Regras escritas à mão\n"
    erro = capsys.readouterr().err
    assert "não é uma ponte" in erro
    assert "apague o arquivo e rode de novo" in erro


@pytest.mark.parametrize("nome", ["AGENTS.md", "agents.md", "./AGENTS.md"])
def test_recusa_o_proprio_arquivo_de_instrucoes(raiz: Path, nome: str, capsys) -> None:
    assert pontes.main(["--instrucoes", nome], raiz=raiz) == 2

    assert conteudo(raiz / "AGENTS.md") == INSTRUCOES
    assert "é a fonte das instruções" in capsys.readouterr().err


def test_recusa_caminho_relativo_fora_da_raiz(raiz: Path, capsys) -> None:
    assert pontes.main(["--instrucoes", "../ferramenta.md"], raiz=raiz) == 2

    assert not (raiz.parent / "ferramenta.md").exists()
    assert "fora do repositório" in capsys.readouterr().err


def test_recusa_caminho_absoluto_fora_da_raiz(raiz: Path, tmp_path: Path, capsys) -> None:
    fora = tmp_path / "outro-lugar" / "ferramenta.md"

    assert pontes.main(["--instrucoes", str(fora)], raiz=raiz) == 2

    assert not fora.exists()
    assert "fora do repositório" in capsys.readouterr().err


def test_recusa_a_pasta_do_git_e_caminho_que_passa_por_arquivo(raiz: Path, capsys) -> None:
    assert pontes.main(["--instrucoes", ".git/ferramenta.md"], raiz=raiz) == 2
    assert ".git é do git" in capsys.readouterr().err

    assert pontes.main(["--instrucoes", "AGENTS.md/ferramenta.md"], raiz=raiz) == 2
    assert "é um arquivo, e não uma pasta" in capsys.readouterr().err
    assert conteudo(raiz / "AGENTS.md") == INSTRUCOES


def test_instrucoes_nao_grava_atraves_de_link_simbolico(
    raiz: Path, tmp_path: Path, com_links: None, capsys
) -> None:
    """Nem pelo link solto (o alvo nasceria fora do repositório), nem pelo que aponta um arquivo."""
    fora = tmp_path / "fora-do-repositorio.md"
    os.symlink(fora, raiz / "solto.md")
    escrever(raiz, "notas.md", "minhas notas\n")
    os.symlink("notas.md", raiz / "ferramenta.md")

    assert pontes.main(["--instrucoes", "solto.md"], raiz=raiz) == 2
    assert "é um link simbólico" in capsys.readouterr().err
    assert not fora.exists() and (raiz / "solto.md").is_symlink()

    assert pontes.main(["--instrucoes", "ferramenta.md"], raiz=raiz) == 2
    assert "é um link simbólico" in capsys.readouterr().err
    assert conteudo(raiz / "notas.md") == "minhas notas\n"


def test_recusa_a_pasta_do_git_com_outra_caixa(raiz: Path, capsys) -> None:
    """No sistema de arquivos que não diferencia maiúsculas, `.GIT` é a pasta do git."""
    assert pontes.main(["--instrucoes", ".GIT/ferramenta.md"], raiz=raiz) == 2
    assert ".git é do git" in capsys.readouterr().err
    assert not (raiz / ".GIT").exists()
    assert pontes.main(["--instrucoes", ".github/ferramenta.md"], raiz=raiz) == 0


def test_sem_agents_md_nao_cria_ponte(tmp_path: Path, capsys) -> None:
    assert pontes.main(["--instrucoes", "ferramenta.md"], raiz=tmp_path) == 2

    assert not (tmp_path / "ferramenta.md").exists()
    assert "não achei o AGENTS.md" in capsys.readouterr().err


# --------------------------------------------------------------------------
# Opções que não combinam
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("argumentos", "trecho"),
    [
        ([], "diga qual ponte criar"),
        (["--conteudo", INCLUSAO], "--conteudo só vale junto com --instrucoes"),
        (["--copiar"], "--copiar só vale junto com --skills"),
    ],
)
def test_opcoes_que_nao_combinam_sao_erro_de_uso(
    raiz: Path, argumentos: list[str], trecho: str, capsys
) -> None:
    antes = sorted(p.relative_to(raiz).as_posix() for p in raiz.rglob("*"))

    assert pontes.main(argumentos, raiz=raiz) == 2

    assert trecho in capsys.readouterr().err
    assert sorted(p.relative_to(raiz).as_posix() for p in raiz.rglob("*")) == antes


def test_as_duas_pontes_no_mesmo_comando(raiz: Path) -> None:
    argumentos = ["--instrucoes", "ferramenta.md", "--skills", ".ferramenta/skills", "--copiar"]

    assert pontes.main(argumentos, raiz=raiz) == 0

    assert (raiz / "ferramenta.md").is_file()
    assert (raiz / ".ferramenta" / "skills" / "exemplo" / "SKILL.md").is_file()


# --------------------------------------------------------------------------
# --skills com link simbólico
# --------------------------------------------------------------------------


def test_link_simbolico_relativo_e_idempotente(raiz: Path, com_links: None, capsys) -> None:
    destino = raiz / ".ferramenta" / "skills"

    assert pontes.main(["--skills", ".ferramenta/skills"], raiz=raiz) == 0

    assert destino.is_symlink()
    alvo = os.readlink(destino)
    assert not os.path.isabs(alvo)
    assert Path(alvo) == Path("..", ".agents", "skills")
    assert conteudo(destino / "exemplo" / "SKILL.md") == SKILL
    assert "link criado" in capsys.readouterr().out

    assert pontes.main(["--skills", ".ferramenta/skills"], raiz=raiz) == 0

    assert os.readlink(destino) == alvo
    assert "já existia" in capsys.readouterr().out


def test_link_acompanha_a_origem(raiz: Path, com_links: None) -> None:
    assert pontes.main(["--skills", ".ferramenta/skills/"], raiz=raiz) == 0

    escrever(raiz, ".agents/skills/outra/SKILL.md", SKILL.replace("exemplo", "outra"))

    assert (raiz / ".ferramenta" / "skills" / "outra" / "SKILL.md").is_file()


def test_link_absoluto_e_refeito_como_relativo(raiz: Path, com_links: None, capsys) -> None:
    destino = raiz / ".ferramenta" / "skills"
    destino.parent.mkdir()
    os.symlink(raiz / ".agents" / "skills", destino, target_is_directory=True)

    assert pontes.main(["--skills", ".ferramenta/skills"], raiz=raiz) == 0

    assert destino.is_symlink()
    assert not os.path.isabs(os.readlink(destino))
    assert (destino / "exemplo" / "SKILL.md").is_file()
    assert "refeito como relativo" in capsys.readouterr().out


def test_link_que_aponta_outro_lugar_nao_e_trocado(raiz: Path, com_links: None, capsys) -> None:
    (raiz / "outra-pasta").mkdir()
    os.symlink("outra-pasta", raiz / "skills-da-ferramenta", target_is_directory=True)

    assert pontes.main(["--skills", "skills-da-ferramenta"], raiz=raiz) == 2

    assert os.readlink(raiz / "skills-da-ferramenta") == "outra-pasta"
    assert "aponta para outra-pasta" in capsys.readouterr().err


def test_link_recusa_pasta_que_ja_existe(raiz: Path, capsys) -> None:
    escrever(raiz, ".ferramenta/skills/minha/SKILL.md", "minha skill\n")

    assert pontes.main(["--skills", ".ferramenta/skills"], raiz=raiz) == 2

    destino = raiz / ".ferramenta" / "skills"
    assert destino.is_dir() and not destino.is_symlink()
    assert conteudo(destino / "minha" / "SKILL.md") == "minha skill\n"
    assert "não é uma ponte" in capsys.readouterr().err


def test_sem_permissao_de_link_explica_o_copiar(raiz: Path, monkeypatch, capsys) -> None:
    def recusar(*args: object, **kwargs: object) -> None:
        raise OSError("o sistema recusou o link")

    monkeypatch.setattr(pontes.os, "symlink", recusar)

    assert pontes.main(["--skills", ".ferramenta/skills"], raiz=raiz) == 2

    erro = capsys.readouterr().err
    assert "o sistema recusou o link" in erro
    assert "uv run python tools/pontes.py --skills .ferramenta/skills --copiar" in erro
    assert not (raiz / ".ferramenta" / "skills").exists()


def test_link_nao_entra_na_lista_de_arquivos_do_repositorio(repo: Path, com_links: None) -> None:
    escrever(repo, "AGENTS.md", INSTRUCOES)
    escrever(repo, ".agents/skills/exemplo/SKILL.md", SKILL)

    assert pontes.main(["--skills", ".ferramenta/skills"], raiz=repo) == 0

    nomes = [caminho.as_posix() for caminho in arquivos_do_repositorio(repo)]
    assert ".agents/skills/exemplo/SKILL.md" in nomes
    assert not [nome for nome in nomes if nome.startswith(".ferramenta/")]


# --------------------------------------------------------------------------
# --skills --copiar
# --------------------------------------------------------------------------


def test_copiar_grava_a_copia_e_o_arquivo_ponte(raiz: Path, capsys) -> None:
    escrever(raiz, ".agents/skills/exemplo/scripts/__pycache__/lixo.pyc", "x")

    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 0

    destino = raiz / ".ferramenta" / "skills"
    assert destino.is_dir() and not destino.is_symlink()
    assert conteudo(destino / "exemplo" / "SKILL.md") == SKILL
    assert not (destino / "exemplo" / "scripts" / "__pycache__").exists()
    marca = conteudo(destino / ".ponte")
    assert marca.count("\n") == 1 and marca.endswith("\n")
    assert ".agents/skills" in marca
    assert "uv run python tools/pontes.py --skills .ferramenta/skills --copiar" in marca
    assert "cópia criada" in capsys.readouterr().out


def test_copiar_refaz_a_copia_que_tem_o_arquivo_ponte(raiz: Path, capsys) -> None:
    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 0
    destino = raiz / ".ferramenta" / "skills"
    escrever(raiz, ".agents/skills/nova/SKILL.md", SKILL.replace("exemplo", "nova"))
    (raiz / ".agents" / "skills" / "exemplo" / "SKILL.md").unlink()
    (raiz / ".agents" / "skills" / "exemplo").rmdir()
    capsys.readouterr()

    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 0

    assert (destino / "nova" / "SKILL.md").is_file()
    assert not (destino / "exemplo").exists()
    assert (destino / ".ponte").is_file()
    assert "cópia refeita" in capsys.readouterr().out


def _copia_que_falha_no_meio(monkeypatch: pytest.MonkeyPatch) -> None:
    """Troca a cópia por uma que grava um arquivo e cai, como o disco cheio no meio."""

    def copia_pela_metade(origem: Path, destino: Path, **_opcoes: object) -> None:
        Path(destino).mkdir(parents=True, exist_ok=True)
        (Path(destino) / "pela-metade.txt").write_text("x", encoding="utf-8")
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(pontes.shutil, "copytree", copia_pela_metade)


def test_copiar_que_falha_no_meio_deixa_a_copia_anterior_inteira(
    raiz: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cópia nova vai para uma pasta ao lado, e só no fim toma o lugar da antiga."""
    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 0
    destino = raiz / ".ferramenta" / "skills"
    antes = sorted(p.relative_to(destino).as_posix() for p in destino.rglob("*"))
    capsys.readouterr()
    _copia_que_falha_no_meio(monkeypatch)

    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 2

    assert sorted(p.relative_to(destino).as_posix() for p in destino.rglob("*")) == antes
    assert sorted(p.name for p in destino.parent.iterdir()) == ["skills"], "nada sobra ao lado"
    erro = capsys.readouterr().err
    assert "No space left on device" in erro and "ficou como estava" in erro
    monkeypatch.undo()  # e a cópia seguinte, sem falha, segue reconhecendo a pasta como ponte
    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 0


def test_copiar_cuja_troca_falha_devolve_a_copia_anterior(
    raiz: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cópia nova ficou pronta, mas o `rename` dela para o destino falha: a antiga volta."""
    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 0
    destino = raiz / ".ferramenta" / "skills"
    antes = sorted(p.relative_to(destino).as_posix() for p in destino.rglob("*"))
    assert ".ponte" in antes
    capsys.readouterr()
    rename = Path.rename

    def rename_que_falha(origem: Path, alvo: Path) -> Path:
        if origem.name.startswith(".skills.copiando-") and Path(alvo) == destino:
            raise PermissionError(13, "Permission denied")
        return rename(origem, alvo)

    monkeypatch.setattr(Path, "rename", rename_que_falha)

    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 2

    assert sorted(p.relative_to(destino).as_posix() for p in destino.rglob("*")) == antes
    assert sorted(p.name for p in destino.parent.iterdir()) == ["skills"], "nada sobra ao lado"
    erro = capsys.readouterr().err
    assert "Permission denied" in erro and "ficou como estava" in erro


def test_primeira_copiar_que_falha_no_meio_nao_deixa_pasta(
    raiz: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    _copia_que_falha_no_meio(monkeypatch)

    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 2

    assert not (raiz / ".ferramenta" / "skills").exists()
    assert list((raiz / ".ferramenta").iterdir()) == []
    assert "No space left on device" in capsys.readouterr().err


def test_copiar_recusa_substituir_pasta_sem_o_arquivo_ponte(raiz: Path, capsys) -> None:
    escrever(raiz, ".ferramenta/skills/minha/SKILL.md", "minha skill\n")

    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 2

    destino = raiz / ".ferramenta" / "skills"
    assert conteudo(destino / "minha" / "SKILL.md") == "minha skill\n"
    assert not (destino / "exemplo").exists()
    assert not (destino / ".ponte").exists()
    assert "não tem o arquivo .ponte" in capsys.readouterr().err


@pytest.mark.parametrize("modo", [[], ["--copiar"]], ids=["ligar", "copiar"])
@pytest.mark.parametrize("fim", ["", "\n"], ids=["como-o-git-grava", "com-quebra-de-linha"])
def test_reconhece_o_link_que_o_git_gravou_como_arquivo(
    raiz: Path, modo: list[str], fim: str, capsys
) -> None:
    """No clone que não cria links, a ponte chega como um arquivo com o alvo do link."""
    arquivo = raiz / ".ferramenta" / "skills"
    arquivo.parent.mkdir()
    arquivo.write_bytes(f"../.agents/skills{fim}".encode())

    assert pontes.main(["--skills", ".ferramenta/skills", *modo], raiz=raiz) == 2

    assert arquivo.is_file() and arquivo.read_bytes() == f"../.agents/skills{fim}".encode()
    erro = capsys.readouterr().err
    assert "link simbólico que o git gravou como arquivo" in erro
    assert "apague o arquivo" in erro
    assert "tools/pontes.py --skills .ferramenta/skills --copiar" in erro
    assert "skills suas" not in erro


@pytest.mark.parametrize("modo", [[], ["--copiar"]], ids=["ligar", "copiar"])
@pytest.mark.parametrize(
    "texto", ["../outra-pasta", "minhas anotações\n", "../.agents/skills\nmais uma linha\n"]
)
def test_arquivo_comum_no_destino_nao_e_tomado_por_link_gravado(
    raiz: Path, modo: list[str], texto: str, capsys
) -> None:
    escrever(raiz, ".ferramenta/skills", texto)

    assert pontes.main(["--skills", ".ferramenta/skills", *modo], raiz=raiz) == 2

    assert conteudo(raiz / ".ferramenta" / "skills") == texto
    erro = capsys.readouterr().err
    assert "link simbólico que o git gravou" not in erro
    assert "não é uma ponte" in erro or "não tem o arquivo .ponte" in erro


def test_copiar_recusa_trocar_um_link_pela_copia(raiz: Path, com_links: None, capsys) -> None:
    assert pontes.main(["--skills", ".ferramenta/skills"], raiz=raiz) == 0
    capsys.readouterr()

    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 2

    assert (raiz / ".ferramenta" / "skills").is_symlink()
    assert not (raiz / ".agents" / "skills" / ".ponte").exists()
    assert "é um link simbólico" in capsys.readouterr().err


def test_ligar_recusa_trocar_a_copia_pelo_link(raiz: Path, capsys) -> None:
    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=raiz) == 0
    capsys.readouterr()

    assert pontes.main(["--skills", ".ferramenta/skills"], raiz=raiz) == 2

    destino = raiz / ".ferramenta" / "skills"
    assert destino.is_dir() and not destino.is_symlink()
    assert "é uma cópia feita com --copiar" in capsys.readouterr().err


@pytest.mark.parametrize(
    "pasta", [".agents/skills", ".agents", ".agents/skills/exemplo/copia", "."]
)
@pytest.mark.parametrize("modo", [[], ["--copiar"]])
def test_recusa_destino_que_e_a_origem_ou_se_mistura_com_ela(
    raiz: Path, pasta: str, modo: list[str], capsys
) -> None:
    assert pontes.main(["--skills", pasta, *modo], raiz=raiz) == 2

    assert conteudo(raiz / ".agents" / "skills" / "exemplo" / "SKILL.md") == SKILL
    assert not (raiz / ".agents" / "skills" / ".ponte").exists()
    assert not (raiz / ".agents" / "skills" / "exemplo" / "copia").exists()
    assert capsys.readouterr().err.startswith("erro: ")


def test_copia_fica_fora_da_verificacao_de_links(repo: Path) -> None:
    """A cópia traz os links da origem, que quebram em outra profundidade: o .ponte a dispensa."""
    links = pytest.importorskip(
        "tools.verificacoes.links", reason="a verificação de links ainda não existe"
    )
    escrever(repo, "AGENTS.md", INSTRUCOES)
    escrever(
        repo,
        ".agents/skills/exemplo/SKILL.md",
        SKILL + "\nVeja as [instruções](../../../AGENTS.md).\n",
    )
    copia = "ferramenta/funda/skills"
    assert pontes.main(["--skills", copia, "--copiar"], raiz=repo) == 0

    com_ponte = [a.arquivo for a in links.verificar(Contexto(raiz=repo))]
    assert com_ponte == []

    (repo / copia / ".ponte").unlink()
    sem_ponte = [a.arquivo for a in links.verificar(Contexto(raiz=repo))]
    assert sem_ponte == [f"{copia}/exemplo/SKILL.md"]


def test_recusa_pasta_de_skills_fora_da_raiz(raiz: Path, capsys) -> None:
    assert pontes.main(["--skills", "../skills-de-fora", "--copiar"], raiz=raiz) == 2

    assert not (raiz.parent / "skills-de-fora").exists()
    assert "fora do repositório" in capsys.readouterr().err


def test_sem_a_pasta_de_skills_nao_cria_ponte(tmp_path: Path, capsys) -> None:
    escrever(tmp_path, "AGENTS.md", INSTRUCOES)

    assert pontes.main(["--skills", ".ferramenta/skills", "--copiar"], raiz=tmp_path) == 2

    assert not (tmp_path / ".ferramenta").exists()
    assert "não achei a pasta .agents/skills" in capsys.readouterr().err


# --------------------------------------------------------------------------
# O script chamado pelo terminal
# --------------------------------------------------------------------------


def test_ajuda_nao_grava_nada(raiz: Path, capsys) -> None:
    with pytest.raises(SystemExit) as saida:
        pontes.main(["--help"], raiz=raiz)

    assert saida.value.code == 0
    ajuda = capsys.readouterr().out
    assert "--instrucoes" in ajuda and "--skills" in ajuda and "--copiar" in ajuda
    assert not (raiz / "ferramenta.md").exists()


def test_roda_como_script_com_o_python_puro(modelo: Path) -> None:
    """`python tools/pontes.py` funciona sem instalação e grava na raiz do próprio script."""
    escrever(modelo, "AGENTS.md", INSTRUCOES)
    escrever(modelo, ".agents/skills/exemplo/SKILL.md", SKILL)

    resultado = subprocess.run(
        [sys.executable, "-I", "-S", "tools/pontes.py", "--instrucoes", "ferramenta.md"],
        cwd=modelo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    assert resultado.returncode == 0, resultado.stderr
    assert conteudo(modelo / "ferramenta.md").startswith(pontes.MARCA_DE_PONTE)
    assert "ferramenta.md" in git(modelo, "status", "--porcelain")
