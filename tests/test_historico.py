"""Testes da verificação `historico`: o que cada commit do ramo acrescentou.

Os textos proibidos são montados em tempo de execução, como em
tests/test_verificacoes_protecao.py, para este arquivo não disparar as
verificações que ele testa. Cada caso que reprova tem o vizinho legítimo que
continua passando.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.conftest import RAIZ, escrever, git
from tests.test_verificacoes_protecao import (
    CABECALHO_DE_CHAVE,
    CPF,
    EMAIL_DE_VERDADE,
    VALOR_LONGO,
    atribuicao,
    cartao_de_teste,
    documento_de_escritorio,
)
from tools import comum, dados_sensiveis, verificar
from tools.comum import AVISO, PASTA_EXCECOES, REPROVOU, Achado, Contexto
from tools.verificacoes import historico, privacidade, segredos

EXCECOES = f"{PASTA_EXCECOES}/historico.txt"
RAMO = "sessao/2026-01-15-01-tema"
SEGREDO = atribuicao("senha")
OUTRO_SEGREDO = SEGREDO.replace(VALOR_LONGO[:5], VALOR_LONGO[:5][::-1])
PROIBIDOS = (CPF, EMAIL_DE_VERDADE, VALOR_LONGO, VALOR_LONGO[:5][::-1], CABECALHO_DE_CHAVE)


@pytest.fixture
def ramo(repo: Path) -> Path:
    """Repositório com um arquivo no ramo principal e um ramo de sessão saído dele."""
    escrever(repo, "docs/notas.md", "# Notas\n\nLinha um.\nLinha dois.\n")
    commit(repo, "docs: notas")
    git(repo, "switch", "--quiet", "-c", RAMO)
    return repo


def commit(raiz: Path, mensagem: str = "docs: muda") -> str:
    """Grava tudo num commit e devolve o hash dele."""
    git(raiz, "add", "-A")
    git(raiz, "commit", "--quiet", "--allow-empty", "-m", mensagem)
    return git(raiz, "rev-parse", "HEAD")


def do_historico(raiz: Path, base: str = "main") -> list[Achado]:
    achados = historico.verificar(Contexto(raiz=raiz, base=base))
    for achado in achados:
        assert achado.verificacao == "historico" and achado.nivel in (REPROVOU, AVISO)
        assert achado.mensagem and achado.conserto
        texto = achado.mensagem + achado.conserto
        assert not any(proibido in texto for proibido in PROIBIDOS), "o achado mostrou o valor"
    return achados


def reprovados(raiz: Path, base: str = "main") -> list[Achado]:
    return [achado for achado in do_historico(raiz, base) if achado.nivel == REPROVOU]


# --------------------------------------------------------------------------
# O contrato
# --------------------------------------------------------------------------


def test_segue_o_contrato_e_tem_arquivo_de_excecoes() -> None:
    assert historico.NOME == "historico" and historico.PRECISA_DE_BASE is True
    assert historico.DESCRICAO and "\n" not in historico.DESCRICAO
    assert "historico" in [modulo.NOME for modulo in verificar.modulos()]
    cabecalho = (RAIZ / EXCECOES).read_text(encoding="utf-8")
    assert cabecalho.startswith("#") and "Chave:" in cabecalho and "Não serve para" in cabecalho
    for linha in cabecalho.splitlines():
        if linha.strip() and not linha.startswith("#"):
            chave, _, motivo = linha.partition("|")
            assert chave.strip() and motivo.strip(), f"exceção sem motivo: {linha}"


def test_so_roda_com_base_e_diz_quando_a_base_nao_existe(ramo: Path) -> None:
    resultados, puladas = verificar.rodar(raiz=ramo, so=["historico"])
    assert resultados == [] and puladas == ["historico"]
    [achado] = do_historico(ramo, base="origin/nao-existe")
    assert achado.nivel == REPROVOU and "não existe neste repositório" in achado.mensagem
    [achado] = historico.verificar(Contexto(raiz=ramo))
    assert "nenhuma foi informada" in achado.mensagem and "--base" in achado.conserto


def test_sem_o_git_diz_que_falta_o_git_e_nao_a_base(
    ramo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vazia = tmp_path / "sem-programas"
    vazia.mkdir()
    monkeypatch.setenv("PATH", str(vazia))
    [achado] = do_historico(ramo)
    assert achado.nivel == REPROVOU and "o git não está instalado" in achado.mensagem
    assert "instale o git" in achado.conserto
    assert "não existe" not in achado.mensagem and "fetch" not in achado.conserto


def test_base_com_cara_de_opcao_nao_vira_opcao_do_git(ramo: Path, tmp_path: Path) -> None:
    alvo = tmp_path / "injetado"
    [achado] = do_historico(ramo, base=f"--output={alvo}")
    assert "não existe neste repositório" in achado.mensagem
    assert not list(tmp_path.glob("injetado*"))


# --------------------------------------------------------------------------
# O dado gravado num commit e apagado no seguinte
# --------------------------------------------------------------------------


def test_passa_sem_commits_e_com_commits_limpos(ramo: Path) -> None:
    assert do_historico(ramo) == []
    escrever(ramo, "docs/contato.md", "Fale com pessoa@example.com.\n")
    escrever(ramo, "docs/notas.md", "# Notas\n\nLinha um.\nLinha dois.\nLinha três.\n")
    escrever(ramo, "config.py", 'senha = os.environ["SENHA"]\ntoken = "<seu-token>"\n')
    commit(ramo)
    assert do_historico(ramo) == []


def test_reprova_o_dado_gravado_e_apagado_que_as_outras_verificacoes_nao_veem(ramo: Path) -> None:
    escrever(ramo, "docs/alunos.csv", f"nome,cpf\nPessoa de Teste,{CPF}\n{CABECALHO_DE_CHAVE}\n")
    gravou = commit(ramo, "docs: lista")
    (ramo / "docs/alunos.csv").unlink()
    commit(ramo, "docs: tira a lista")

    ctx = Contexto(raiz=ramo, base="main")
    assert privacidade.verificar(ctx) == [] and segredos.verificar(ctx) == []

    achados = reprovados(ramo)
    assert {achado.arquivo for achado in achados} == {"docs/alunos.csv"}
    assert sorted(achado.mensagem.split(": ")[1].split(".")[0] for achado in achados) == sorted(
        [dados_sensiveis.TIPO_CPF, dados_sensiveis.TIPO_CHAVE_PRIVADA]
    )
    for achado in achados:
        assert f"o commit {gravou[:10]} acrescentou" in achado.mensagem
        assert "avise a pessoa responsável" in achado.conserto
        assert "trate-a como exposta" in achado.conserto
        assert "Não reescreva o histórico por conta própria" in achado.conserto
        assert f"`{gravou[:10]}:docs/alunos.csv | motivo`" in achado.conserto
        assert EXCECOES in achado.conserto


def test_o_executor_roda_a_verificacao_com_base(ramo: Path) -> None:
    escrever(ramo, "docs/contato.md", f"Fale com {EMAIL_DE_VERDADE}.\n")
    commit(ramo)
    escrever(ramo, "docs/contato.md", "Fale com pessoa@example.com.\n")
    commit(ramo)
    resultados, puladas = verificar.rodar(
        raiz=ramo, base="main", so=["historico", "privacidade", "segredos"]
    )
    assert puladas == []
    assert {nome: [a.nivel for a in achados] for nome, _, achados in resultados} == {
        "historico": [REPROVOU],
        "privacidade": [],
        "segredos": [],
    }


def test_o_que_ja_estava_na_base_nao_e_do_ramo(repo: Path) -> None:
    escrever(repo, "docs/contato.md", f"Fale com {EMAIL_DE_VERDADE}.\n{SEGREDO}\n")
    commit(repo, "docs: contato")
    git(repo, "switch", "--quiet", "-c", RAMO)
    assert do_historico(repo) == []
    escrever(repo, "docs/contato.md", f"# Contato\n\nFale com {EMAIL_DE_VERDADE}.\n\n{SEGREDO}\n")
    commit(repo, "docs: põe o título")
    assert do_historico(repo) == [], "a linha que só mudou de lugar não foi acrescentada"


def test_cada_dado_e_cobrado_do_commit_que_o_trouxe(ramo: Path) -> None:
    escrever(ramo, "config.py", f"# configuração\n{SEGREDO}\n")
    primeiro = commit(ramo, "feat: configuração")
    escrever(ramo, "config.py", f"# configuração\n\nporta = 8080\n{SEGREDO}\n")
    commit(ramo, "feat: porta")
    assert [a.mensagem.split(" ")[2] for a in reprovados(ramo)] == [primeiro[:10]]

    escrever(ramo, "config.py", f"# configuração\n\nporta = 8080\n{OUTRO_SEGREDO}\n")
    terceiro = commit(ramo, "feat: troca a senha")
    achados = reprovados(ramo)
    assert [a.mensagem.split(" ")[2] for a in achados] == [primeiro[:10], terceiro[:10]], (
        "a credencial trocada por outra é um valor novo no histórico"
    )
    assert all(dados_sensiveis.TIPO_VALOR_LONGO in a.mensagem for a in achados)


def test_conta_as_vezes_e_junta_por_tipo(ramo: Path) -> None:
    cartao = cartao_de_teste()
    escrever(
        ramo,
        "docs/lista.md",
        f"{EMAIL_DE_VERDADE}\noutra{EMAIL_DE_VERDADE}\ncartão {cartao}\n",
    )
    commit(ramo)
    mensagens = sorted(achado.mensagem for achado in reprovados(ramo))
    assert len(mensagens) == 2
    assert f"{dados_sensiveis.TIPO_CARTAO}." in mensagens[0]
    assert f"{dados_sensiveis.TIPO_EMAIL} (2 vezes)." in mensagens[1]
    assert cartao not in "".join(mensagens)


def test_reprova_o_arquivo_de_ambiente_e_aceita_o_de_exemplo(ramo: Path) -> None:
    escrever(ramo, ".env", "PORTA=8080\n")
    escrever(ramo, ".env.example", "PORTA=8080\n")
    criou = commit(ramo, "chore: ambiente")
    escrever(ramo, ".env", "PORTA=9090\n")
    commit(ramo, "chore: muda a porta")
    git(ramo, "rm", "--quiet", ".env")
    commit(ramo, "chore: tira o ambiente")
    [achado] = reprovados(ramo)
    assert achado.arquivo == ".env" and criou[:10] in achado.mensagem
    assert dados_sensiveis.TIPO_ARQUIVO_ENV in achado.mensagem


def test_excecao_do_arquivo_de_ambiente_vale_so_com_o_caminho(ramo: Path) -> None:
    escrever(ramo, ".env", "PORTA=8080\n")
    commit(ramo, "chore: ambiente")
    git(ramo, "rm", "--quiet", ".env")
    commit(ramo, "chore: tira o ambiente")
    assert [achado.arquivo for achado in reprovados(ramo)] == [".env"]
    escrever(ramo, f"{PASTA_EXCECOES}/segredos.txt", "outro.env | só tem a porta\n")
    assert len(reprovados(ramo)) == 1, "a exceção de outro arquivo não vale para este"
    escrever(ramo, f"{PASTA_EXCECOES}/segredos.txt", ".env | só tem a porta\n")
    assert do_historico(ramo) == []


def test_link_simbolico_nao_e_lido_e_o_arquivo_que_o_substitui_e(ramo: Path) -> None:
    """O alvo do link é um caminho, e não conteúdo: não conta nem como versão anterior."""
    try:
        os.symlink(EMAIL_DE_VERDADE, ramo / "docs/atalho")
    except (OSError, NotImplementedError):
        pytest.skip("este sistema não cria link simbólico")
    commit(ramo, "docs: atalho")
    assert do_historico(ramo) == []

    (ramo / "docs/atalho").unlink()
    escrever(ramo, "docs/atalho", EMAIL_DE_VERDADE)
    virou_arquivo = commit(ramo, "docs: o atalho vira arquivo")
    (ramo / "docs/atalho").unlink()
    commit(ramo, "docs: tira o atalho")
    [achado] = reprovados(ramo)
    assert achado.arquivo == "docs/atalho" and virou_arquivo[:10] in achado.mensagem
    assert dados_sensiveis.TIPO_EMAIL in achado.mensagem


def test_le_o_primeiro_commit_de_um_ramo_sem_historia_em_comum_com_a_base(ramo: Path) -> None:
    git(ramo, "switch", "--quiet", "--orphan", "do-zero")
    escrever(ramo, "config.py", f"{SEGREDO}\n")
    primeiro = commit(ramo, "feat: começa do zero")
    escrever(ramo, "config.py", "limpo = True\n")
    commit(ramo, "fix: tira o valor")
    [achado] = reprovados(ramo)
    assert achado.arquivo == "config.py" and primeiro[:10] in achado.mensagem


def test_le_documento_de_escritorio_que_ja_saiu_do_ramo(ramo: Path) -> None:
    documento_de_escritorio(ramo / "docs/lista.docx", f"Contato: {EMAIL_DE_VERDADE}")
    commit(ramo)
    (ramo / "docs/lista.docx").unlink()
    commit(ramo)
    [achado] = reprovados(ramo)
    assert achado.arquivo == "docs/lista.docx" and dados_sensiveis.TIPO_EMAIL in achado.mensagem


def test_nao_cobra_identificador_de_arquivo_gerado_e_cobra_credencial(ramo: Path) -> None:
    escrever(ramo, "uv.lock", f"{EMAIL_DE_VERDADE}\n")
    escrever(ramo, "requirements.txt", f"{EMAIL_DE_VERDADE}\n")
    commit(ramo)
    assert do_historico(ramo) == []
    escrever(ramo, "requirements.txt", f"{CABECALHO_DE_CHAVE}\n")
    commit(ramo)
    assert [achado.arquivo for achado in reprovados(ramo)] == ["requirements.txt"]


def test_nao_le_o_que_as_verificacoes_do_repositorio_deixam_de_fora(ramo: Path) -> None:
    excecao = f"docs/contato.md:{EMAIL_DE_VERDADE} | canal público de atendimento\n"
    escrever(ramo, f"{PASTA_EXCECOES}/privacidade.txt", excecao)
    commit(ramo)
    assert dados_sensiveis.fora_da_conferencia(f"{PASTA_EXCECOES}/privacidade.txt")
    assert do_historico(ramo) == []


def test_ve_o_arquivo_de_nome_fora_do_utf8(ramo: Path) -> None:
    try:
        with open(os.path.join(os.fsencode(ramo), b"docs/relat\xf3rio.md"), "wb") as arquivo:
            arquivo.write(f"{CABECALHO_DE_CHAVE}\n".encode())
    except (OSError, UnicodeError):
        pytest.skip("este sistema de arquivos não aceita nome fora do UTF-8")
    commit(ramo)
    [achado] = reprovados(ramo)
    assert os.fsencode(achado.arquivo) == b"docs/relat\xf3rio.md"


# --------------------------------------------------------------------------
# Commits de merge
# --------------------------------------------------------------------------


def test_merge_que_so_traz_o_ramo_principal_nao_reprova(repo: Path) -> None:
    escrever(repo, "a.md", "um\n")
    commit(repo)
    git(repo, "switch", "--quiet", "-c", RAMO)
    escrever(repo, "b.md", "dois\n")
    commit(repo)
    git(repo, "switch", "--quiet", "main")
    escrever(repo, "docs/contato.md", f"Fale com {EMAIL_DE_VERDADE}.\n")
    commit(repo, "docs: contato aceito no ramo principal")
    git(repo, "switch", "--quiet", RAMO)
    git(repo, "merge", "--quiet", "--no-edit", "main")
    assert do_historico(repo) == []


def test_merge_que_escreve_dado_novo_reprova(repo: Path) -> None:
    escrever(repo, "a.md", "um\n")
    commit(repo)
    git(repo, "switch", "--quiet", "-c", "outro")
    escrever(repo, "a.md", "um\ndois\n")
    commit(repo)
    git(repo, "switch", "--quiet", "-c", RAMO, "main")
    escrever(repo, "b.md", "três\n")
    commit(repo)
    git(repo, "merge", "--quiet", "--no-commit", "--no-ff", "outro")
    escrever(repo, "a.md", f"um\ndois\n{SEGREDO}\n")
    do_merge = commit(repo, "Merge do ramo outro")
    [achado] = reprovados(repo)
    assert achado.arquivo == "a.md" and do_merge[:10] in achado.mensagem


def test_merge_com_conflito_nao_cobra_o_que_veio_do_segundo_pai(repo: Path) -> None:
    """A resolução do conflito difere dos dois pais, e o dado já estava no ramo principal."""
    escrever(repo, "docs/contato.md", "Contato\n")
    commit(repo)
    git(repo, "switch", "--quiet", "-c", RAMO)
    escrever(repo, "docs/contato.md", "Contato da sessão\n")
    commit(repo)
    git(repo, "switch", "--quiet", "main")
    escrever(repo, "docs/contato.md", f"Contato geral\nFale com {EMAIL_DE_VERDADE}.\n")
    commit(repo, "docs: contato aceito no ramo principal")
    git(repo, "switch", "--quiet", RAMO)
    comum.git("merge", "--quiet", "--no-edit", "main", raiz=repo, conferir=False)
    assert "<<<<<<<" in (repo / "docs/contato.md").read_text(encoding="utf-8")
    escrever(repo, "docs/contato.md", f"Contato da sessão\nFale com {EMAIL_DE_VERDADE}.\n")
    commit(repo, "Merge do ramo principal, com o conflito resolvido")
    assert do_historico(repo) == []

    # O vizinho: o que a resolução escreveu e nenhum dos pais trazia continua cobrado.
    git(repo, "reset", "--quiet", "--hard", "HEAD~1")
    comum.git("merge", "--quiet", "--no-edit", "main", raiz=repo, conferir=False)
    escrever(repo, "docs/contato.md", f"Fale com {EMAIL_DE_VERDADE}.\n{SEGREDO}\n")
    do_merge = commit(repo, "Merge do ramo principal, com um valor novo")
    [achado] = reprovados(repo)
    assert do_merge[:10] in achado.mensagem and dados_sensiveis.TIPO_EMAIL not in achado.mensagem


# --------------------------------------------------------------------------
# Exceções
# --------------------------------------------------------------------------


def test_excecao_da_privacidade_vale_para_o_historico(ramo: Path) -> None:
    escrever(ramo, "docs/contato.md", f"Fale com {EMAIL_DE_VERDADE}.\n")
    commit(ramo)
    assert len(reprovados(ramo)) == 1
    escrever(
        ramo,
        f"{PASTA_EXCECOES}/privacidade.txt",
        f"docs/contato.md:{EMAIL_DE_VERDADE} | canal público de atendimento\n",
    )
    assert do_historico(ramo) == []
    escrever(ramo, "docs/outro.md", f"Fale com {EMAIL_DE_VERDADE}.\n")
    commit(ramo)
    assert [achado.arquivo for achado in reprovados(ramo)] == ["docs/outro.md"]


def test_excecao_dos_segredos_vale_pela_linha_e_nao_pelo_numero(ramo: Path) -> None:
    escrever(ramo, "docs/exemplo.md", f"{SEGREDO}\n")
    commit(ramo, "docs: exemplo")
    escrever(ramo, "docs/exemplo.md", f"# Exemplo\n\n{SEGREDO}\n")
    commit(ramo, "docs: título")
    assert len(reprovados(ramo)) == 1
    escrever(ramo, f"{PASTA_EXCECOES}/segredos.txt", "docs/exemplo.md:3 | valor de demonstração\n")
    assert segredos.verificar(Contexto(raiz=ramo)) == []
    assert do_historico(ramo) == [], "a linha aceita hoje é aceita onde quer que tenha estado"

    # Outra credencial que passou pelo mesmo número de linha não ganha a exceção.
    escrever(ramo, "docs/exemplo.md", f"# Exemplo\n\n{OUTRO_SEGREDO}\n")
    trocou = commit(ramo, "docs: outro valor")
    escrever(ramo, "docs/exemplo.md", f"# Exemplo\n\n{SEGREDO}\n")
    commit(ramo, "docs: volta o valor")
    [achado] = reprovados(ramo)
    assert trocou[:10] in achado.mensagem


def test_excecao_dos_segredos_vale_para_a_linha_que_mudou_de_recuo(ramo: Path) -> None:
    escrever(ramo, "config.py", f"{SEGREDO}\n")
    commit(ramo, "feat: valor de demonstração")
    escrever(ramo, "config.py", f"if True:\n    {SEGREDO}\n")
    commit(ramo, "refactor: recua a linha")
    assert len(reprovados(ramo)) == 1
    escrever(ramo, f"{PASTA_EXCECOES}/segredos.txt", "config.py:2 | valor de demonstração\n")
    assert segredos.verificar(Contexto(raiz=ramo)) == []
    assert do_historico(ramo) == []


def test_excecao_do_historico_libera_o_commit_e_o_arquivo_dela(ramo: Path) -> None:
    escrever(ramo, "a.md", f"{SEGREDO}\n")
    escrever(ramo, "b.md", f"{SEGREDO}\n")
    primeiro = commit(ramo)
    escrever(ramo, "a.md", f"{OUTRO_SEGREDO}\n")
    commit(ramo)
    assert len(reprovados(ramo)) == 3

    escrever(ramo, EXCECOES, f"# cabeçalho\n{primeiro[:7]}:a.md\n")
    assert len(reprovados(ramo)) == 3, "linha sem motivo não vale"

    escrever(ramo, EXCECOES, f"{primeiro[:7].upper()}:a.md | token trocado na origem\n")
    achados = do_historico(ramo)
    assert sorted((a.arquivo, a.nivel) for a in achados) == [("a.md", REPROVOU), ("b.md", REPROVOU)]
    assert not any(primeiro[:10] in a.mensagem and a.arquivo == "a.md" for a in achados)


def test_excecao_fora_do_formato_reprova_e_a_que_sobra_avisa(ramo: Path) -> None:
    escrever(ramo, "a.md", "limpo\n")
    feito = commit(ramo)
    escrever(ramo, EXCECOES, f"a.md | sem o hash\n{feito[:8]}:a.md | nada foi achado nele\n")
    achados = do_historico(ramo)
    assert [(a.nivel, a.arquivo) for a in achados] == [(REPROVOU, EXCECOES), (AVISO, EXCECOES)]
    assert "não tem a forma `hash:arquivo`" in achados[0].mensagem
    assert "não está em uso" in achados[1].mensagem and "apague a linha" in achados[1].conserto


def test_excecao_com_hash_curto_demais_reprova(ramo: Path) -> None:
    """Com poucos caracteres, o começo do hash casaria com mais de um commit."""
    escrever(ramo, "a.md", f"{SEGREDO}\n")
    feito = commit(ramo)
    escrever(ramo, EXCECOES, f"{feito[:6]}:a.md | token trocado na origem\n")
    achados = reprovados(ramo)
    assert sorted(a.arquivo for a in achados) == sorted([EXCECOES, "a.md"])
    assert any("não tem a forma `hash:arquivo`" in a.mensagem for a in achados)
    escrever(ramo, EXCECOES, f"{feito[:7]}:a.md | token trocado na origem\n")
    assert do_historico(ramo) == []


# --------------------------------------------------------------------------
# O que não deu para ler
# --------------------------------------------------------------------------


def test_avisa_da_versao_que_nao_deu_para_ler_e_ja_saiu(ramo: Path) -> None:
    (ramo / "docs/estragado.docx").write_bytes(b"PK\x03\x04 isto nao e um pacote")
    gravou = commit(ramo)
    achados = do_historico(ramo)
    assert achados == [], "a versão que está no HEAD é assunto da verificação `privacidade`"

    (ramo / "docs/estragado.docx").unlink()
    (ramo / "docs/figura.png").write_bytes(b"\x89PNG\r\n\xff\xfe")
    commit(ramo)
    (ramo / "docs/figura.png").unlink()
    commit(ramo)
    [achado] = do_historico(ramo)
    assert (achado.nivel, achado.arquivo) == (AVISO, "docs/estragado.docx")
    assert gravou[:10] in achado.mensagem and "não foi conferida" in achado.mensagem
    assert f"git show {gravou[:10]}:docs/estragado.docx" in achado.conserto

    escrever(ramo, EXCECOES, f"{gravou[:10]}:docs/estragado.docx | conferido à mão\n")
    assert do_historico(ramo) == []


def test_excecao_da_privacidade_para_o_arquivo_cala_o_aviso_da_versao_nao_lida(ramo: Path) -> None:
    (ramo / "docs/estragado.docx").write_bytes(b"PK\x03\x04 isto nao e um pacote")
    commit(ramo)
    (ramo / "docs/estragado.docx").unlink()
    commit(ramo)
    assert [(a.nivel, a.arquivo) for a in do_historico(ramo)] == [(AVISO, "docs/estragado.docx")]
    escrever(ramo, f"{PASTA_EXCECOES}/privacidade.txt", "docs/outro.docx | conferido à mão\n")
    assert len(do_historico(ramo)) == 1, "a exceção de outro arquivo não cala este"
    escrever(ramo, f"{PASTA_EXCECOES}/privacidade.txt", "docs/estragado.docx | conferido à mão\n")
    assert do_historico(ramo) == []


def test_avisa_do_arquivo_grande_demais_sem_trazer_o_conteudo(ramo: Path, monkeypatch) -> None:
    monkeypatch.setattr(dados_sensiveis, "TAMANHO_MAXIMO", 64)
    escrever(ramo, "docs/grande.md", f"{CABECALHO_DE_CHAVE}\n" + "x" * 100 + "\n")
    escrever(ramo, "docs/pequeno.md", "cabe\n")
    commit(ramo)
    (ramo / "docs/grande.md").unlink()
    commit(ramo)
    [achado] = do_historico(ramo)
    assert (achado.nivel, achado.arquivo) == (AVISO, "docs/grande.md")
    assert "grande demais" in achado.mensagem


# --------------------------------------------------------------------------
# Tempo
# --------------------------------------------------------------------------


def test_usa_poucos_processos_do_git_num_ramo_longo(ramo: Path, monkeypatch) -> None:
    """A verificação roda em todo PR: o custo não pode crescer com o número de commits."""
    for numero in range(12):
        escrever(ramo, f"docs/arquivo-{numero % 4}.md", f"versão {numero}\n")
        commit(ramo, f"docs: versão {numero}")
    chamadas = []
    abrir = historico.subprocess.Popen

    def popen(comando, *args, **kwargs):
        chamadas.append(comando[1])
        return abrir(comando, *args, **kwargs)

    # `subprocess.run` também abre o processo por aqui.
    monkeypatch.setattr(historico.subprocess, "Popen", popen)
    assert do_historico(ramo) == []
    assert len(chamadas) <= 6, chamadas
