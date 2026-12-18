"""Testes das verificações de proteção: privacidade, segredos, termos e licenças.

Os textos proibidos (um e-mail fora dos domínios de exemplo, um CPF de dígitos
verificadores certos, um número de cartão, um cabeçalho de chave privada, um
valor com cara de segredo) são montados em tempo de execução. Assim este
arquivo não dispara as verificações que ele testa quando elas rodam no
repositório. A regra de detecção mora em tools/dados_sensiveis.py e é testada
em tests/test_dados_sensiveis.py: aqui se testa o que cada verificação reprova.
"""

from __future__ import annotations

import os
import zipfile
from email.message import Message
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.conftest import RAIZ, escrever, git, so_se_ligada
from tools import dados_sensiveis, verificar
from tools.comum import AVISO, PASTA_EXCECOES, REPROVOU, Achado, Contexto
from tools.verificacoes import excecoes, licencas, privacidade, segredos, termos

MODULOS = [privacidade, segredos, termos, licencas]

ARROBA = "@"
EMAIL_DE_VERDADE = "alguem" + ARROBA + "dominio-fora-da-lista" + ".org"
TRACOS = "-" * 5
CABECALHO_DE_CHAVE = TRACOS + "BEGIN " + "RSA " + "PRIVATE " + "KEY" + TRACOS
VALOR_LONGO = "q7Xw2" + "Lm9Zp4" + "Rt8Kv"
TERMO = "Zorblax"  # palavra inventada, para os testes de termos


def cpf_de_teste(certo: bool = True) -> str:
    """CPF pontuado, com os dígitos verificadores calculados aqui (ou errados de propósito)."""
    numeros = [2, 7, 1, 8, 2, 8, 1, 8, 2]
    for tamanho in (9, 10):
        soma = sum(n * peso for n, peso in zip(numeros, range(tamanho + 1, 1, -1), strict=False))
        numeros.append(soma * 10 % 11 % 10)
    if not certo:
        numeros[-1] = (numeros[-1] + 1) % 10
    d = "".join(str(numero) for numero in numeros)
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"


def cartao_de_teste(certo: bool = True) -> str:
    """Dezesseis dígitos em quatro grupos que passam (ou não) na soma de verificação."""
    base = "43215678" + "8765432"
    finais = [d for d in "0123456789" if dados_sensiveis.soma_de_cartao_confere(base + d) is certo]
    numero = base + finais[0]
    return " ".join(numero[indice : indice + 4] for indice in range(0, 16, 4))


CPF = cpf_de_teste()
CPF_ERRADO = cpf_de_teste(certo=False)


def achados_de(modulo, raiz: Path) -> list[Achado]:
    return modulo.verificar(Contexto(raiz=raiz))


def excecao(raiz: Path, modulo, linha: str) -> None:
    escrever(raiz, f"{PASTA_EXCECOES}/{modulo.NOME}.txt", f"# cabeçalho\n{linha}\n")


def atribuicao(nome: str, sinal: str = " = ", aspa: str = '"') -> str:
    """Linha que atribui o valor longo a um nome, montada só aqui."""
    return nome + sinal + aspa + VALOR_LONGO + aspa


def documento_de_escritorio(caminho: Path, paragrafo: str, imagem: bool = False) -> Path:
    """Documento de texto de mentira: um pacote compactado com um parágrafo."""
    corpo = (
        f"<w:document><w:body><w:p><w:r><w:t>{paragrafo}</w:t></w:r></w:p></w:body></w:document>"
    )
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(caminho, "w") as pacote:
        pacote.writestr("word/document.xml", corpo)
        if imagem:
            pacote.writestr("word/media/image1.png", "bytes da imagem")
    return caminho


# --------------------------------------------------------------------------
# O contrato e o repositório de verdade
# --------------------------------------------------------------------------


@pytest.mark.parametrize("modulo", MODULOS, ids=lambda m: m.NOME)
def test_modulo_segue_o_contrato_e_tem_arquivo_de_excecoes(modulo):
    assert modulo in verificar.modulos()
    assert modulo.DESCRICAO
    assert not getattr(modulo, "PRECISA_DE_BASE", False)
    cabecalho = (RAIZ / PASTA_EXCECOES / f"{modulo.NOME}.txt").read_text(encoding="utf-8")
    assert cabecalho.startswith("#"), "o arquivo de exceções abre com um cabeçalho"
    assert "Chave:" in cabecalho
    assert "Não serve para:" in cabecalho


@pytest.mark.parametrize("modulo", MODULOS, ids=lambda m: m.NOME)
def test_repositorio_de_verdade_passa(modulo):
    so_se_ligada(modulo.NOME)
    reprovacoes = [a for a in achados_de(modulo, RAIZ) if a.nivel == REPROVOU]
    assert reprovacoes == []


def conferir_lista_de_termos(raiz: Path) -> None:
    """O que a lista de termos vetados tem de cumprir, vazia ou preenchida."""
    _termos_lidos, sem_motivo = termos.ler_termos(raiz)
    assert sem_motivo == [], f"linha sem motivo em {termos.ARQUIVO_DE_TERMOS}: {sem_motivo}"
    assert (raiz / termos.ARQUIVO_DE_TERMOS).read_text(encoding="utf-8").startswith("#")


def test_lista_de_termos_do_repositorio_so_tem_linha_com_motivo():
    """Vale também no repositório de quem adota o modelo e já escreveu os termos dele."""
    conferir_lista_de_termos(RAIZ)


def test_conferencia_da_lista_de_termos_aceita_lista_preenchida(repo):
    lista_de_termos(repo, "# cabeçalho", f"{TERMO} | cliente; o contrato proíbe citar o nome")
    conferir_lista_de_termos(repo)
    lista_de_termos(repo, "# cabeçalho", TERMO)
    with pytest.raises(AssertionError, match="linha sem motivo"):
        conferir_lista_de_termos(repo)


def test_privacidade_e_segredos_dividem_uma_varredura_so(repo, monkeypatch):
    escrever(repo, "docs/contato.md", f"Fale com {EMAIL_DE_VERDADE}.\n{atribuicao('senha')}\n")
    ctx = Contexto(raiz=repo)
    assert len(privacidade.verificar(ctx)) == 1

    def nao_deve_varrer(*_args, **_kwargs):
        raise AssertionError("o arquivo já foi varrido neste contexto")

    monkeypatch.setattr(dados_sensiveis, "examinar", nao_deve_varrer)
    assert len(segredos.verificar(ctx)) == 1


# --------------------------------------------------------------------------
# privacidade
# --------------------------------------------------------------------------


def test_privacidade_passa_com_enderecos_de_exemplo(repo):
    escrever(
        repo,
        "docs/contato.md",
        "Escreva para pessoa@example.com ou para aluna@escola.example.\n"
        "Nos testes: maquina@servico.test e outra@correio.example.org.\n",
    )
    assert achados_de(privacidade, repo) == []


def test_privacidade_reprova_email_fora_dos_dominios_sem_mostrar_o_endereco(repo):
    escrever(repo, "docs/contato.md", f"# Contato\n\nFale com {EMAIL_DE_VERDADE}.\n")
    [achado] = achados_de(privacidade, repo)
    assert achado.nivel == REPROVOU
    assert achado.verificacao == "privacidade"
    assert (achado.arquivo, achado.linha) == ("docs/contato.md", 3)
    assert "endereço de e-mail fora dos domínios de exemplo (linha 3)" in achado.mensagem
    assert "`docs/contato.md:<o trecho como está no arquivo> | motivo`" in achado.conserto
    assert EMAIL_DE_VERDADE not in achado.mensagem + achado.conserto
    assert EMAIL_DE_VERDADE.split(ARROBA)[1] not in achado.mensagem + achado.conserto


def test_privacidade_reprova_cpf_so_com_os_digitos_verificadores_certos(repo):
    escrever(repo, "dados/lista.csv", f"nome,documento\nPessoa de Teste,{CPF}\n")
    [achado] = achados_de(privacidade, repo)
    assert achado.nivel == REPROVOU
    assert (achado.arquivo, achado.linha) == ("dados/lista.csv", 2)
    assert "CPF com os dígitos verificadores certos" in achado.mensagem
    assert CPF not in achado.mensagem + achado.conserto

    escrever(repo, "dados/lista.csv", f"nome,documento\nPessoa de Teste,{CPF_ERRADO}\n")
    assert achados_de(privacidade, repo) == []


def test_privacidade_cpf_sem_pontuacao_so_vale_com_o_rotulo(repo):
    digitos = "".join(c for c in CPF if c.isdigit())
    escrever(repo, "docs/numeros.md", f"protocolo {digitos}\n9.{CPF}\n{CPF}0\nddd.ddd.ddd-dd\n")
    assert achados_de(privacidade, repo) == []
    escrever(repo, "docs/numeros.md", f"CPF do titular: {digitos}\n")
    assert [a.linha for a in achados_de(privacidade, repo)] == [1]


def test_privacidade_reprova_cartao_de_pagamento_que_passa_na_conferencia(repo):
    escrever(repo, "docs/compra.md", f"Pago com {cartao_de_teste()}.\n")
    [achado] = achados_de(privacidade, repo)
    assert achado.nivel == REPROVOU
    assert "número de cartão de pagamento (linha 1)" in achado.mensagem
    escrever(repo, "docs/compra.md", f"Pago com {cartao_de_teste(certo=False)}.\n")
    assert achados_de(privacidade, repo) == []


def test_privacidade_junta_o_mesmo_trecho_num_achado_so(repo):
    linha = f"contato: {EMAIL_DE_VERDADE}\n"
    escrever(repo, "docs/equipe.md", linha + "\n" + linha + linha)
    [achado] = achados_de(privacidade, repo)
    assert achado.linha == 1
    assert "(linhas 1, 3, 4)" in achado.mensagem


def test_privacidade_ignora_escape_de_codigo_e_usuario_de_servico(repo):
    inclusao = "\\n" + ARROBA + "AGENTS.md"
    remoto = "git" + ARROBA + "hospedagem-qualquer.com" + ":grupo/projeto.git"
    escrever(repo, "tests/test_exemplo.py", f'texto = "{inclusao}"\nremoto = "{remoto}"\n')
    assert achados_de(privacidade, repo) == []


def test_privacidade_nao_reprova_os_indicios_do_varredor(repo):
    escrever(
        repo, dados_sensiveis.ARQUIVO_DE_TERMOS, "saude | quimioterapia\nsigilo | sob sigilo\n"
    )
    escrever(
        repo,
        "docs/relato.md",
        "Telefone (29) 91234-5678, nascimento em 05/03/1990, CEP 00000-000.\n"
        "Fez quimioterapia. O processo corre sob sigilo.\n",
    )
    assert achados_de(privacidade, repo) == []


def test_privacidade_diz_quando_ha_dado_sensivel_vinculado_a_pessoa(repo):
    escrever(repo, dados_sensiveis.ARQUIVO_DE_TERMOS, "saude | quimioterapia\n")
    escrever(repo, "docs/relato.md", f"Contato: {EMAIL_DE_VERDADE}\n\nFez quimioterapia.\n")
    [achado] = achados_de(privacidade, repo)
    assert achado.nivel == REPROVOU
    assert "termo sensível (linha 3)" in achado.mensagem
    assert "dado sensível vinculado a pessoa identificada" in achado.mensagem


def test_privacidade_excecao_com_motivo_libera_e_sem_motivo_nao(repo):
    escrever(repo, "docs/contato.md", f"Fale com {EMAIL_DE_VERDADE}.\n")
    excecao(repo, privacidade, f"docs/contato.md:{EMAIL_DE_VERDADE}")
    assert len(achados_de(privacidade, repo)) == 1
    excecao(repo, privacidade, f"docs/contato.md:{EMAIL_DE_VERDADE} | canal público de atendimento")
    assert achados_de(privacidade, repo) == []


def test_privacidade_nao_confere_os_gerados_nem_a_lista_de_excecoes_dela(repo):
    texto = f"{EMAIL_DE_VERDADE}\n{CPF}\n"
    for caminho in ("uv.lock", "requirements.txt", "requirements-dev.txt"):
        escrever(repo, caminho, texto)
    excecao(repo, privacidade, f"docs/outro.md:{EMAIL_DE_VERDADE} | canal público de atendimento")
    assert achados_de(privacidade, repo) == []
    escrever(repo, "docs/requirements.md", texto)
    assert {a.arquivo for a in achados_de(privacidade, repo)} == {"docs/requirements.md"}


def test_privacidade_le_a_skill_a_lista_de_termos_e_as_outras_listas_de_excecoes(repo):
    """Só a lista de exceções dela fica de fora: nela, as chaves repetem os trechos aceitos."""
    texto = f"nome,cpf\nPessoa de Teste,{CPF}\n"
    lidos = (
        ".agents/skills/proteger-dados/assets/alunos.md",
        f"{PASTA_EXCECOES}/segredos.txt",
        f"{PASTA_EXCECOES}/alunos.md",
    )
    for caminho in lidos:
        escrever(repo, caminho, texto)
    escrever(repo, f"{PASTA_EXCECOES}/privacidade.txt", f"# {CPF}\n")
    assert {a.arquivo for a in achados_de(privacidade, repo)} == set(lidos)


def test_privacidade_excecao_de_um_trecho_nao_libera_o_outro(repo):
    outro = "outra" + EMAIL_DE_VERDADE
    escrever(repo, "docs/contato.md", f"Fale com {EMAIL_DE_VERDADE}.\nOu com {outro}.\n")
    excecao(repo, privacidade, f"docs/contato.md:{EMAIL_DE_VERDADE} | canal público de atendimento")
    [achado] = achados_de(privacidade, repo)
    assert (achado.arquivo, achado.linha) == ("docs/contato.md", 2)


def copia_de_ponte(raiz: Path, caminho: str, texto: str) -> str:
    """Grava um arquivo numa pasta marcada com `.ponte` e devolve o caminho dele."""
    escrever(raiz, ".ferramenta/skills/.ponte", "cópia de .agents/skills\n")
    escrever(raiz, f".ferramenta/skills/{caminho}", texto)
    return f".ferramenta/skills/{caminho}"


def test_privacidade_le_a_pasta_marcada_como_copia_de_ponte(repo):
    """Um `.ponte` criado à mão não esconde uma pasta de dados."""
    arquivo = copia_de_ponte(repo, "alunos.csv", f"nome,cpf\nPessoa de Teste,{CPF}\n")
    [achado] = achados_de(privacidade, repo)
    assert (achado.nivel, achado.arquivo) == (REPROVOU, arquivo)
    escrever(repo, arquivo, "nome,nota\nPessoa de Teste,10\n")
    assert achados_de(privacidade, repo) == []


def test_privacidade_le_documento_de_escritorio(repo):
    documento_de_escritorio(repo / "docs/lista.docx", f"Contato: {EMAIL_DE_VERDADE}")
    [achado] = achados_de(privacidade, repo)
    assert (achado.nivel, achado.arquivo, achado.linha) == (REPROVOU, "docs/lista.docx", None)
    assert "(word/document.xml:1)" in achado.mensagem


def test_privacidade_le_pdf_quando_o_pypdf_esta_instalado(repo):
    canvas = pytest.importorskip("reportlab.pdfgen.canvas", reason="o reportlab não está instalado")
    pytest.importorskip("pypdf", reason="o pypdf não está instalado")
    folha = canvas.Canvas(str(repo / "relato.pdf"))
    folha.drawString(72, 760, f"Contato: {EMAIL_DE_VERDADE}")
    folha.save()
    [achado] = achados_de(privacidade, repo)
    assert (achado.nivel, achado.arquivo, achado.linha) == (REPROVOU, "relato.pdf", None)
    assert "(página 1)" in achado.mensagem


def test_privacidade_avisa_do_arquivo_que_nao_deu_para_ler(repo):
    (repo / "foto.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    (repo / "quebrado.docx").write_bytes(b"isto nao e um pacote compactado")
    documento_de_escritorio(repo / "ilustrado.docx", "Texto sem nada.", imagem=True)
    achados = achados_de(privacidade, repo)
    # A imagem solta não vira aviso: um aviso por figura ensinaria a ignorar os avisos.
    assert [(a.nivel, a.arquivo) for a in achados] == [
        (AVISO, "ilustrado.docx"),
        (AVISO, "quebrado.docx"),
    ]
    assert "1 imagem dentro do documento" in achados[0].mensagem
    assert "`ilustrado.docx | motivo`" in achados[0].conserto

    excecao(repo, privacidade, "ilustrado.docx | figura conferida pela pessoa responsável")
    assert [a.arquivo for a in achados_de(privacidade, repo)] == ["quebrado.docx"]


def test_privacidade_reprova_linha_errada_na_lista_de_termos_sensiveis(repo):
    escrever(repo, dados_sensiveis.ARQUIVO_DE_TERMOS, "# lista\nsaude | febre\nhumor | riso\n")
    [achado] = achados_de(privacidade, repo)
    assert achado.nivel == REPROVOU
    assert (achado.arquivo, achado.linha) == (dados_sensiveis.ARQUIVO_DE_TERMOS, 3)
    assert "categoria desconhecida" in achado.mensagem


# --------------------------------------------------------------------------
# segredos
# --------------------------------------------------------------------------


def test_segredos_passa_com_referencias_e_exemplos_obvios(repo):
    escrever(
        repo,
        "docs/configuracao.md",
        "\n".join(
            [
                'senha = "<sua-senha-aqui>"',
                'api_key = "${CHAVE_DO_SERVICO}"',
                'password = "changeme-agora-123"',
                'token = os.environ["TOKEN_DE_ACESSO"]',
                'token_type = "paragraph_open"',
                'secret = "abc123"',
                'if token == "' + VALOR_LONGO + '":',
                "Use o cabeçalho " + TRACOS + "BEGIN ... PRIVATE " + "KEY" + TRACOS + ".",
                "",
            ]
        ),
    )
    escrever(repo, ".env.example", "TOKEN_DO_SERVICO=troque-por-um-valor\n")
    assert achados_de(segredos, repo) == []


def test_segredos_reprova_cabecalho_de_chave_privada(repo):
    escrever(repo, "config/chave.txt", f"comentário\n{CABECALHO_DE_CHAVE}\nMIIB\n")
    [achado] = achados_de(segredos, repo)
    assert achado.nivel == REPROVOU
    assert achado.verificacao == "segredos"
    assert (achado.arquivo, achado.linha) == ("config/chave.txt", 2)
    assert "chave privada" in achado.mensagem
    assert "config/chave.txt:2 | motivo" in achado.conserto


@pytest.mark.parametrize(
    "linha",
    [
        atribuicao("senha"),
        atribuicao("API_TOKEN", sinal=": str = "),
        atribuicao('"api_key"', sinal=": "),
        atribuicao('config["password"]', aspa="'"),
        atribuicao("  client_secret", sinal=": "),
        atribuicao("export SEGREDO_DO_SERVICO", sinal="="),
    ],
)
def test_segredos_reprova_atribuicao_de_valor_longo_sem_mostrar_o_valor(repo, linha):
    escrever(repo, "app/ajustes.txt", f"# ajustes\n\n{linha}\n")
    [achado] = achados_de(segredos, repo)
    assert achado.nivel == REPROVOU
    assert (achado.arquivo, achado.linha) == ("app/ajustes.txt", 3)
    assert "senha, token ou chave com valor longo" in achado.mensagem
    assert VALOR_LONGO not in achado.mensagem + achado.conserto


def test_segredos_reprova_arquivo_env_e_aceita_o_de_exemplo(repo):
    escrever(repo, ".env", "NOME=valor\n")
    escrever(repo, "servico/.env.local", "NOME=valor\n")
    escrever(repo, ".env.example", "NOME=valor-ficticio\n")
    achados = achados_de(segredos, repo)
    assert [(a.nivel, a.arquivo, a.linha) for a in achados] == [
        (REPROVOU, ".env", None),
        (REPROVOU, "servico/.env.local", None),
    ]
    assert "git rm --cached .env" in achados[0].conserto


def test_segredos_nao_ve_o_env_que_o_git_ignora(repo):
    escrever(repo, ".gitignore", ".env\n")
    escrever(repo, ".env", "NOME=valor\n")
    assert achados_de(segredos, repo) == []
    git(repo, "add", "--force", ".env")
    assert [a.arquivo for a in achados_de(segredos, repo)] == [".env"]


def test_segredos_excecao_por_linha_e_por_arquivo(repo):
    escrever(repo, "docs/exemplo.md", f"{atribuicao('token')}\n{CABECALHO_DE_CHAVE}\n")
    escrever(repo, ".env", "NOME=valor\n")
    assert len(achados_de(segredos, repo)) == 3
    escrever(
        repo,
        f"{PASTA_EXCECOES}/segredos.txt",
        "docs/exemplo.md:1 | valor de demonstração, sem uso em serviço algum\n"
        ".env | só nomes de serviço, sem segredo\n"
        "docs/exemplo.md:2\n",
    )
    [achado] = achados_de(segredos, repo)
    assert (achado.arquivo, achado.linha) == ("docs/exemplo.md", 2)


def test_segredos_le_documento_de_escritorio_e_confere_os_gerados(repo):
    documento_de_escritorio(repo / "docs/ajustes.docx", atribuicao("senha").replace('"', "&quot;"))
    escrever(repo, "requirements.txt", f"{CABECALHO_DE_CHAVE}\n")
    achados = achados_de(segredos, repo)
    assert [(a.arquivo, a.linha) for a in achados] == [
        ("docs/ajustes.docx", None),
        ("requirements.txt", 1),
    ]
    assert "(word/document.xml:1)" in achados[0].mensagem


def test_segredos_le_a_pasta_marcada_como_copia_de_ponte(repo):
    arquivo = copia_de_ponte(repo, "exemplo/SKILL.md", f"{CABECALHO_DE_CHAVE}\n")
    [achado] = achados_de(segredos, repo)
    assert (achado.nivel, achado.arquivo, achado.linha) == (REPROVOU, arquivo, 1)
    escrever(repo, arquivo, "# Skill de exemplo\n")
    assert achados_de(segredos, repo) == []


def test_segredos_le_a_skill_e_as_listas_de_excecoes(repo):
    lidos = (
        ".agents/skills/proteger-dados/assets/exemplo.md",
        f"{PASTA_EXCECOES}/segredos.txt",
        f"{PASTA_EXCECOES}/outra.txt",
    )
    for caminho in lidos:
        escrever(repo, caminho, f"# {CABECALHO_DE_CHAVE}\n")
    assert {a.arquivo for a in achados_de(segredos, repo)} == set(lidos)


def test_segredos_ve_o_arquivo_de_nome_fora_do_utf8(repo):
    """O nome em outra codificação (pacote vindo de outro sistema) não esconde o arquivo."""
    (repo / "docs").mkdir()
    try:
        with open(os.path.join(os.fsencode(repo), b"docs/relat\xf3rio.md"), "wb") as arquivo:
            arquivo.write(f"{CABECALHO_DE_CHAVE}\n".encode())
    except (OSError, UnicodeError):
        pytest.skip("este sistema de arquivos não aceita nome fora do UTF-8")
    [achado] = achados_de(segredos, repo)
    assert achado.nivel == REPROVOU
    assert os.fsencode(achado.arquivo) == b"docs/relat\xf3rio.md"


# --------------------------------------------------------------------------
# termos
# --------------------------------------------------------------------------


def lista_de_termos(raiz: Path, *linhas: str) -> None:
    escrever(raiz, termos.ARQUIVO_DE_TERMOS, "# cabeçalho\n" + "".join(f"{x}\n" for x in linhas))


def test_termos_passa_sem_lista_e_com_lista_vazia(repo):
    escrever(repo, "docs/texto.md", f"O cliente {TERMO} pediu um relatório.\n")
    assert achados_de(termos, repo) == []
    lista_de_termos(repo)
    assert achados_de(termos, repo) == []


def test_termos_reprova_sem_diferenciar_maiusculas_e_por_palavra_inteira(repo):
    lista_de_termos(repo, f"{TERMO} | cliente; o contrato proíbe citar o nome")
    escrever(
        repo,
        "docs/texto.md",
        "\n".join(
            [
                "# Relatório",
                f"O cliente {TERMO.upper()} pediu um relatório.",
                f"cliente_{TERMO.lower()} = 1",
                f"Os {TERMO.lower()}ianos e a super{TERMO.lower()} não contam.",
                "",
            ]
        ),
    )
    [achado] = achados_de(termos, repo)
    assert achado.nivel == REPROVOU
    assert achado.verificacao == "termos"
    assert (achado.arquivo, achado.linha) == ("docs/texto.md", 2)
    assert f'"{TERMO}"' in achado.mensagem
    assert "em 2 linhas deste arquivo: 2, 3" in achado.mensagem
    assert "o contrato proíbe citar o nome" in achado.mensagem
    assert f"docs/texto.md:{TERMO} | motivo" in achado.conserto


def test_termos_acha_termo_composto_partido_pela_quebra_de_linha(repo):
    lista_de_termos(repo, "Empresa Fictícia | cliente", "Empresa | palavra sozinha")
    escrever(repo, "docs/texto.md", "Contrato com a Empresa\nFictícia de software.\n")
    [achado] = achados_de(termos, repo)
    assert achado.linha == 1
    assert '"Empresa Fictícia"' in achado.mensagem


def test_termos_reprova_termo_no_caminho_do_arquivo(repo):
    lista_de_termos(repo, f"{TERMO} | cliente")
    escrever(repo, f"docs/{TERMO.lower()}-contrato.md", "Texto sem o nome.\n")
    [achado] = achados_de(termos, repo)
    assert achado.nivel == REPROVOU
    assert (achado.arquivo, achado.linha) == (f"docs/{TERMO.lower()}-contrato.md", None)
    assert "caminho do arquivo" in achado.mensagem


def test_termos_le_a_pasta_marcada_como_copia_de_ponte(repo):
    lista_de_termos(repo, f"{TERMO} | cliente")
    arquivo = copia_de_ponte(repo, "notas.md", f"Reunião com a {TERMO}.\n")
    [achado] = achados_de(termos, repo)
    assert (achado.nivel, achado.arquivo, achado.linha) == (REPROVOU, arquivo, 1)
    escrever(repo, arquivo, "Reunião com o cliente.\n")
    assert achados_de(termos, repo) == []


def test_termos_excecao_vale_para_um_arquivo_so(repo):
    lista_de_termos(repo, f"{TERMO} | cliente")
    escrever(repo, "CREDITOS.md", f"Ideia de {TERMO}.\n")
    escrever(repo, "README.md", f"Feito para {TERMO}.\n")
    excecao(repo, termos, f"CREDITOS.md:{TERMO.lower()} | o crédito exige citar o nome")
    assert [a.arquivo for a in achados_de(termos, repo)] == ["README.md"]


def test_termos_reprova_linha_sem_motivo_e_nao_confere_a_propria_lista(repo):
    lista_de_termos(repo, f"{TERMO} | cliente", "OutroNome")
    escrever(repo, "docs/texto.md", "Texto com OutroNome.\n")
    [achado] = achados_de(termos, repo)
    assert achado.nivel == REPROVOU
    assert (achado.arquivo, achado.linha) == (termos.ARQUIVO_DE_TERMOS, 3)
    assert "termo | motivo" in achado.conserto


# --------------------------------------------------------------------------
# licencas
# --------------------------------------------------------------------------

CLASSIFICADOR_GPL = "License :: OSI Approved :: GNU General Public License v3 (GPLv3)"
CLASSIFICADOR_LGPL = (
    "License :: OSI Approved :: GNU Library or Lesser General Public License (LGPL)"
)
CLASSIFICADOR_MIT = "License :: OSI Approved :: MIT License"
TEXTO_PERMISSIVO = (
    "Copyright (c) Pessoa de Teste\n\nPermission is hereby granted, free of charge...\n"
    + "linha do corpo da licença\n" * 20
    + "This license is compatible with the GNU General Public License.\n"
)


def distribuicao(nome, *, expressao=None, licenca=None, classificadores=(), versao="1.0"):
    """Distribuição de mentira, com os metadados no formato do `importlib.metadata`."""
    metadados = Message()
    metadados["Name"] = nome
    metadados["Version"] = versao
    if expressao is not None:
        metadados["License-Expression"] = expressao
    if licenca is not None:
        metadados["License"] = licenca
    for classificador in classificadores:
        metadados["Classifier"] = classificador
    return SimpleNamespace(metadata=metadados)


def test_licencas_passa_com_licencas_permissivas():
    instaladas = [
        distribuicao("a", expressao="MIT"),
        distribuicao("b", expressao="Apache-2.0 OR BSD-3-Clause"),
        distribuicao("c", licenca="BSD-3-Clause, Apache-2.0, dependency licenses"),
        distribuicao("d", classificadores=["Programming Language :: Python", CLASSIFICADOR_MIT]),
        distribuicao("e", licenca="PSF-2.0 (GPL-compatible)"),
        distribuicao("f", licenca=TEXTO_PERMISSIVO),
    ]
    assert licencas.avaliar(instaladas) == []


@pytest.mark.parametrize(
    "campos",
    [
        {"expressao": "GPL-3.0-or-later"},
        {"expressao": "LGPL-2.1-only"},
        {"expressao": "AGPL-3.0-only"},
        {"expressao": "MIT AND GPL-2.0-only"},
        {"expressao": "GPL-2.0-only OR LGPL-3.0-only"},
        {"expressao": "GPL-2.0-only WITH Classpath-exception-2.0"},
        {"licenca": "GPLv2+"},
        {"licenca": "GNU Affero General Public License v3"},
        {"licenca": "GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n" + "texto\n" * 50},
        {"licenca": "MIT", "classificadores": [CLASSIFICADOR_MIT, CLASSIFICADOR_GPL]},
        {"classificadores": [CLASSIFICADOR_LGPL]},
    ],
    ids=str,
)
def test_licencas_reprova_a_familia_gpl(campos):
    [achado] = licencas.avaliar([distribuicao("Pacote_Copyleft", versao="2.5", **campos)])
    assert achado.nivel == REPROVOU
    assert achado.verificacao == "licencas"
    assert achado.arquivo == "pyproject.toml"
    assert "Pacote_Copyleft 2.5" in achado.mensagem
    assert "pacote-copyleft | motivo" in achado.conserto


@pytest.mark.parametrize(
    "expressao",
    [
        "MIT OR GPL-2.0-or-later",
        "GPL-3.0-only OR (Apache-2.0 AND BSD-3-Clause)",
        "GPL-2.0-only WITH Classpath-exception-2.0 OR MIT",
    ],
)
def test_licencas_avisa_quando_o_or_oferece_alternativa(expressao):
    [achado] = licencas.avaliar([distribuicao("pacote-duplo", expressao=expressao)])
    assert achado.nivel == AVISO
    assert "escolha de licença" in achado.mensagem
    [no_campo_livre] = licencas.avaliar([distribuicao("pacote-duplo", licenca=expressao)])
    assert no_campo_livre.nivel == AVISO


@pytest.mark.parametrize(
    "campos", [{}, {"licenca": "UNKNOWN"}, {"classificadores": ["Typing :: Typed"]}]
)
def test_licencas_avisa_quando_a_licenca_nao_e_declarada(campos):
    [achado] = licencas.avaliar([distribuicao("pacote-mudo", **campos)])
    assert achado.nivel == AVISO
    assert "não declara licença" in achado.mensagem


def test_licencas_expressao_ilegivel_reprova_em_vez_de_quebrar():
    aninhada = "(" * 5000 + "GPL-3.0-only OR MIT"
    [achado] = licencas.avaliar([distribuicao("pacote-torto", expressao=aninhada)])
    assert achado.nivel == REPROVOU
    assert len(achado.mensagem) < 300


def test_licencas_excecao_com_motivo_libera_e_repetida_conta_uma_vez():
    instaladas = [
        distribuicao("Pacote_Copyleft", expressao="GPL-3.0-only"),
        distribuicao("pacote-copyleft", expressao="GPL-3.0-only"),
        distribuicao("pacote-mudo"),
    ]
    assert [a.nivel for a in licencas.avaliar(instaladas)] == [REPROVOU, AVISO]
    aceitas = {"pacote.copyleft": "metadados errados; é MIT, conferida no arquivo do pacote"}
    assert [a.nivel for a in licencas.avaliar(instaladas, aceitas)] == [AVISO]


@pytest.mark.parametrize(
    ("expressao", "esperado"),
    [
        ("MIT OR GPL-3.0-only", True),
        ("GPL-3.0-only OR MIT", True),
        ("GPL-3.0-only AND MIT", False),
        ("(GPL-3.0-only OR MIT) AND LGPL-2.1-only", False),
        ("(GPL-3.0-only OR MIT) AND (LGPL-2.1-only OR BSD-2-Clause)", True),
        ("GNU General Public License v2 OR LATER", False),
        ("GPL-3.0-only OR (MIT", True),
        ("GPL-3.0-only) OR MIT", False),
        ("GPL-3.0-only OR", False),
    ],
)
def test_tem_alternativa(expressao, esperado):
    assert licencas.tem_alternativa(expressao) is esperado


def test_licencas_verificar_le_o_ambiente_e_as_excecoes(repo, monkeypatch):
    instaladas = [
        distribuicao("pacote-livre", expressao="MIT"),
        distribuicao("pacote-copyleft", expressao="GPL-3.0-only"),
        distribuicao("pacote-mudo"),
    ]
    monkeypatch.setattr(licencas, "em_ambiente_virtual", lambda: True)
    monkeypatch.setattr(licencas.metadata, "distributions", lambda: iter(instaladas))
    assert [a.nivel for a in achados_de(licencas, repo)] == [REPROVOU, AVISO]
    excecao(repo, licencas, "pacote-mudo | é MIT, conferida no arquivo de licença do pacote")
    assert [a.nivel for a in achados_de(licencas, repo)] == [REPROVOU]


def test_licencas_fora_de_ambiente_virtual_avisa_que_nao_conferiu(repo, monkeypatch):
    def nao_deve_ler():
        raise AssertionError("fora do ambiente virtual, os pacotes do sistema não são lidos")

    monkeypatch.setattr(licencas, "em_ambiente_virtual", lambda: False)
    monkeypatch.setattr(licencas.metadata, "distributions", nao_deve_ler)
    [achado] = achados_de(licencas, repo)
    assert achado.nivel == AVISO
    assert "não foram conferidas" in achado.mensagem
    assert "docs/processo/contornos.md" in achado.conserto


# --------------------------------------------------------------------------
# excecoes: o que não é lista de exceções não mora em tools/excecoes/
# --------------------------------------------------------------------------


def test_excecoes_reprova_arquivo_estranho_na_pasta_de_excecoes(repo):
    escrever(repo, f"{PASTA_EXCECOES}/README.md", "# Exceções\n")
    escrever(repo, f"{PASTA_EXCECOES}/termos.txt", "# cabeçalho\n")
    assert achados_de(excecoes, repo) == []
    escrever(repo, f"{PASTA_EXCECOES}/alunos.md", "nome,nota\n")
    escrever(repo, f"{PASTA_EXCECOES}/dados/alunos.csv", "nome,nota\n")
    escrever(repo, f"{PASTA_EXCECOES}/dados/termos.txt", "# cabeçalho\n")
    escrever(repo, f"{PASTA_EXCECOES}/.ponte", "")
    achados = achados_de(excecoes, repo)
    assert {a.arquivo for a in achados} == {
        f"{PASTA_EXCECOES}/.ponte",
        f"{PASTA_EXCECOES}/alunos.md",
        f"{PASTA_EXCECOES}/dados/alunos.csv",
        f"{PASTA_EXCECOES}/dados/termos.txt",
    }
    for achado in achados:
        assert achado.nivel == REPROVOU
        assert "não é lista de exceções" in achado.mensagem
        assert "README.md" in achado.conserto
