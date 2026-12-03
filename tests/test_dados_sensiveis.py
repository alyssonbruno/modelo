"""Testes do varredor de dados pessoais, sensíveis e sigilosos (tools/dados_sensiveis.py).

Os valores que o varredor acusa como achado (um CPF de dígitos certos, um
número de cartão que passa na conferência, um e-mail fora dos domínios de
exemplo, um valor com cara de segredo, um cabeçalho de chave) são montados em
tempo de execução. Assim este arquivo não dispara as verificações `privacidade`
e `segredos` quando elas rodam no repositório.
"""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import pytest

from tests.conftest import RAIZ, escrever, git
from tools import dados_sensiveis as varredor
from tools.dados_sensiveis import (
    ACHADO,
    CREDENCIAL,
    FORMATO_NAO_LIDO,
    IDENTIFICADOR,
    INDICIO,
    MENOR,
    SENSIVEL,
    SIGILO,
    VINCULADO,
    Ocorrencia,
    Regras,
)

ARROBA = "@"
EMAIL = "alguem" + ARROBA + "dominio-fora-da-lista" + ".org"
BASE_DO_CPF = "".join(str(digito) for digito in (3, 1, 4, 1, 5, 9, 2, 6, 5))
TRACOS = "-" * 5
CABECALHO_DE_CHAVE = TRACOS + "BEGIN " + "OPENSSH " + "PRIVATE " + "KEY" + TRACOS
VALOR_LONGO = "q7Xw2" + "Lm9Zp4" + "Rt8Kv"
CELULAR = "(63) 91234-5678"
PALAVRA_DE_SAUDE = "quimioterapia"


def digitos_do_cpf(base: str) -> str:
    """Os onze dígitos de um CPF, com os dois verificadores calculados aqui."""
    numeros = [int(digito) for digito in base]
    for tamanho in (9, 10):
        soma = sum(n * peso for n, peso in zip(numeros, range(tamanho + 1, 1, -1), strict=False))
        numeros.append(soma * 10 % 11 % 10)
    return "".join(str(numero) for numero in numeros)


def pontuar(cpf: str) -> str:
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


def errar(numero: str) -> str:
    """Troca o último dígito, para a conferência do número falhar."""
    return numero[:-1] + str((int(numero[-1]) + 1) % 10)


def numero_de_cartao(base: str = "12345678" + "1234567") -> str:
    """Dezesseis dígitos que passam na soma de verificação, com o último calculado aqui."""
    for ultimo in "0123456789":
        if varredor.soma_de_cartao_confere(base + ultimo):
            return base + ultimo
    raise AssertionError("algum dígito final sempre fecha a conta")


def em_grupos(numero: str, separador: str = " ") -> str:
    return separador.join(numero[indice : indice + 4] for indice in range(0, len(numero), 4))


CPF = digitos_do_cpf(BASE_DO_CPF)
CPF_PONTUADO = pontuar(CPF)
CARTAO = numero_de_cartao()
ATRIBUICAO = "senha" + ' = "' + VALOR_LONGO + '"'

REGRAS = Regras(
    dominios_de_exemplo=["example.com", ".example", ".test"],
    termos={
        ("quimioterapia",): "saude",
        ("plano", "de", "saude"): "saude",
        ("religiao",): "religiao",
        ("crianca",): "menor",
        ("segredo", "de", "justica"): "sigilo",
    },
)


def varrer(texto: str, nome: str = "t.txt") -> list[Ocorrencia]:
    return varredor.varrer_texto(texto, nome, REGRAS)


def tipos(ocorrencias: list[Ocorrencia]) -> list[tuple[str, str, str]]:
    return [(o.nivel, o.categoria, o.tipo) for o in ocorrencias]


# --------------------------------------------------------------------------
# As contas
# --------------------------------------------------------------------------


def test_cpf_valido_confere_os_dois_digitos_e_recusa_sequencia_de_um_digito_so():
    assert varredor.cpf_valido(CPF)
    assert not varredor.cpf_valido(errar(CPF))
    assert not varredor.cpf_valido(CPF[:9] + errar(CPF[9:10]) + CPF[10:])
    assert not varredor.cpf_valido("7" * 11)
    assert not varredor.cpf_valido(CPF[:-1])


def test_soma_de_cartao_confere_no_numero_certo_e_falha_no_de_digito_trocado():
    assert varredor.soma_de_cartao_confere(CARTAO)
    assert not varredor.soma_de_cartao_confere(errar(CARTAO))
    assert not varredor.soma_de_cartao_confere("12a4")


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (VALOR_LONGO, True),
        ("a1" + "B2c3D4e5F6" + "g7", True),
        ("curto1", False),
        ("somenteletrasminusculas", False),
        ("000000000000000000", False),
        ("<seu-token-de-acesso-1>", False),
        ("${TOKEN_DO_SERVICO_1}", False),
        ("https://servico.example/token/1", False),
        ("valor-de-exemplo-123", False),
    ],
)
def test_parece_segredo(valor, esperado):
    assert varredor.parece_segredo(valor) is esperado


@pytest.mark.parametrize(
    ("dominio", "esperado"),
    [
        ("example.com", True),
        ("Correio.Example.COM", True),
        ("escola.example", True),
        ("servico.test", True),
        ("naoexample.com", False),
        ("example.com.br", False),
    ],
)
def test_dominio_de_exemplo(dominio, esperado):
    aceitos = ["example.com", ".example", ".test"]
    assert varredor.dominio_de_exemplo(dominio, aceitos) is esperado


# --------------------------------------------------------------------------
# Cada tipo: o que acusa e o que não acusa
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (CABECALHO_DE_CHAVE, (ACHADO, CREDENCIAL, varredor.TIPO_CHAVE_PRIVADA)),
        (ATRIBUICAO, (ACHADO, CREDENCIAL, varredor.TIPO_VALOR_LONGO)),
        (f"contato: {EMAIL}", (ACHADO, IDENTIFICADOR, varredor.TIPO_EMAIL)),
        (f"documento {CPF_PONTUADO}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CPF)),
        (f"CPF: {CPF}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CPF)),
        (f"cpf;{CPF[:9]}-{CPF[9:]}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CPF)),
        (f"pago com {em_grupos(CARTAO)}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CARTAO)),
        (f"pago com {em_grupos(CARTAO, '-')}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CARTAO)),
        (f"cartão final {CARTAO}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CARTAO)),
        (f"ligar para {CELULAR}", (INDICIO, IDENTIFICADOR, varredor.TIPO_CELULAR)),
        ("ligar para +55 63 91234 5678", (INDICIO, IDENTIFICADOR, varredor.TIPO_CELULAR)),
        ("data de nascimento: 05/03/1990", (INDICIO, IDENTIFICADOR, varredor.TIPO_NASCIMENTO)),
        ("nascida em 5 de março de 1990", (INDICIO, IDENTIFICADOR, varredor.TIPO_NASCIMENTO)),
        ("CEP 77000-000", (INDICIO, IDENTIFICADOR, varredor.TIPO_CEP)),
        ("fez QUIMIOTERAPIA em maio", (INDICIO, SENSIVEL, "termo de saúde")),
        ("tem plano\nde saúde", (INDICIO, SENSIVEL, "termo de saúde")),
        ("declarou a religião", (INDICIO, SENSIVEL, "termo de religião")),
        ("laudo com CID F32.1", (INDICIO, SENSIVEL, varredor.TIPO_CID)),
        ("laudo com CID-10: J45", (INDICIO, SENSIVEL, varredor.TIPO_CID)),
        ("a criança chegou", (INDICIO, MENOR, "termo de criança ou adolescente")),
        ("corre em Segredo de Justiça", (INDICIO, SIGILO, "marca de sigilo")),
    ],
)
def test_cada_tipo_acusa(texto, esperado):
    assert tipos(varrer("linha de cima\n" + texto + "\n")) == [esperado]
    assert varrer("linha de cima\n" + texto + "\n")[0].linha == 2


@pytest.mark.parametrize(
    "texto",
    [
        TRACOS + "BEGIN ... PRIVATE " + "KEY" + TRACOS,
        'senha = "<sua-senha-aqui>"',
        'token_type = "paragraph_open"',
        "if token == " + '"' + VALOR_LONGO + '":',
        "contato: pessoa@example.com e aluna@escola.example",
        "documento " + pontuar(errar(CPF)),
        "CPF: " + errar(CPF),
        "número " + CPF,
        "CPF: 000.000.000-00 e 77777777777",
        "pago com " + em_grupos(errar(CARTAO)),
        "protocolo " + CARTAO,
        "cartão " + "5" * 16,
        "sequência " + em_grupos(CARTAO) + " 9012",
        "ligar para 63912345678",
        "ramal 3212-5678",
        "reunião em 05/03/1990",
        "código 77000-000",
        "a quimioterapias e a superquimioterapia",
        "o CID da tabela",
        "cidade A12",
    ],
)
def test_cada_tipo_nao_acusa(texto):
    assert varrer(texto + "\n") == []


def test_cpf_sem_pontuacao_vale_com_o_rotulo_no_cabecalho_da_tabela():
    tabela = f"nome;cpf;turma\nPessoa de Teste;{CPF};A\nOutra Pessoa;{errar(CPF)};B\n"
    assert [(o.linha, o.tipo) for o in varrer(tabela)] == [(2, varredor.TIPO_CPF)]
    assert varrer(tabela.replace("cpf", "matricula")) == []


def test_termo_sensivel_sozinho_e_indicio_e_junto_de_identificador_e_achado():
    sozinho = varrer("Relato: fez quimioterapia.\nA criança está sob segredo de justiça.\n")
    assert {o.nivel for o in sozinho} == {INDICIO}

    junto = varrer(f"Relato: fez quimioterapia.\nA criança mora longe.\nContato: {EMAIL}\n")
    assert tipos(junto) == [
        (ACHADO, SENSIVEL, "termo de saúde" + VINCULADO),
        (INDICIO, MENOR, "termo de criança ou adolescente"),
        (ACHADO, IDENTIFICADOR, varredor.TIPO_EMAIL),
    ]


def test_arquivo_env_e_credencial_pelo_nome(tmp_path):
    escrever(tmp_path, ".env", "NOME=valor\n")
    escrever(tmp_path, ".env.example", "NOME=valor-ficticio\n")
    achadas, motivo = varredor.varrer_arquivo(tmp_path / ".env", REGRAS)
    assert tipos(achadas) == [(ACHADO, CREDENCIAL, varredor.TIPO_ARQUIVO_ENV)]
    assert (achadas[0].linha, motivo) == (None, None)
    assert varredor.varrer_arquivo(tmp_path / ".env.example", REGRAS) == ([], None)


def test_varrer_texto_usa_a_lista_do_repositorio_quando_nao_recebe_regras():
    [ocorrencia] = varredor.varrer_texto("O paciente saiu.", nome="pedido")
    assert ocorrencia == Ocorrencia("pedido", 1, INDICIO, SENSIVEL, "termo de saúde")
    assert varredor.varrer_texto("Texto sem nada disso.") == []


# --------------------------------------------------------------------------
# A lista de termos
# --------------------------------------------------------------------------


def test_lista_de_termos_do_modelo_vale_e_cobre_todas_as_categorias():
    arquivo = RAIZ / varredor.ARQUIVO_DE_TERMOS
    termos, problemas = varredor.ler_termos(arquivo)
    assert problemas == []
    assert set(termos.values()) == set(varredor.CATEGORIAS_DE_TERMOS)
    assert arquivo.read_text(encoding="utf-8").startswith("#")


def test_linha_errada_na_lista_de_termos_e_erro_de_uso(modelo, capsys):
    escrever(modelo, varredor.ARQUIVO_DE_TERMOS, "# lista\nsaude | febre\nhumor | riso\nsolta\n")
    termos, problemas = varredor.ler_termos(modelo / varredor.ARQUIVO_DE_TERMOS)
    assert termos == {("febre",): "saude"}
    assert [numero for numero, _ in problemas] == [3, 4]
    assert varredor.main(["--stdin"], raiz=modelo) == 2
    assert "linha 3: categoria desconhecida" in capsys.readouterr().err


def test_lista_de_termos_ausente_vazia_ou_ilegivel_e_erro_de_uso(repo, capsys):
    arquivo = escrever(repo, "a.txt", "O paciente fez quimioterapia.\n")
    lista = repo / varredor.ARQUIVO_DE_TERMOS

    assert varredor.main([str(arquivo)], raiz=repo) == 2
    saida = capsys.readouterr()
    assert saida.out == ""
    assert "falta a lista de termos" in saida.err
    assert str(lista) in saida.err, "a mensagem diz o caminho esperado"

    escrever(repo, varredor.ARQUIVO_DE_TERMOS, "# só o cabeçalho\n\n")
    assert varredor.main([str(arquivo)], raiz=repo) == 2
    saida = capsys.readouterr()
    assert "não tem nenhum termo" in saida.err
    assert str(lista) in saida.err

    lista.write_bytes(b"saude | febre\n\xff\xfe\x00binario\n")
    assert varredor.main([str(arquivo)], raiz=repo) == 2
    saida = capsys.readouterr()
    assert "não deu para ler" in saida.err
    assert str(lista) in saida.err

    escrever(repo, varredor.ARQUIVO_DE_TERMOS, "saude | quimioterapia\n")
    assert varredor.main([str(arquivo)], raiz=repo) == 1


# --------------------------------------------------------------------------
# Formatos de arquivo
# --------------------------------------------------------------------------


def pacote(caminho: Path, membros: dict[str, str]) -> Path:
    """Documento de escritório de mentira: um pacote compactado com as partes dadas."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as arquivo:
        for nome, conteudo in membros.items():
            arquivo.writestr(nome, conteudo)
    return caminho


def test_documento_de_texto_de_escritorio(tmp_path):
    corpo = (
        '<?xml version="1.0"?><w:document xmlns:w="w"><w:body>'
        "<w:p><w:r><w:t>Relat&#243;rio da turma</w:t></w:r></w:p>"
        f"<w:p><w:r><w:t>CPF </w:t></w:r><w:r><w:t>{CPF[:5]}</w:t></w:r>"
        f"<w:r><w:t>{CPF[5:]}</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Fez quimio</w:t></w:r><w:r><w:t>terapia.</w:t></w:r></w:p>"
        "</w:body></w:document>"
    )
    ligacoes = f'<Relationships><Relationship Target="mailto:{EMAIL}"/></Relationships>'
    documento = pacote(
        tmp_path / "relatorio.docx",
        {"word/document.xml": corpo, "word/_rels/document.xml.rels": ligacoes},
    )
    achadas, motivo = varredor.varrer_arquivo(documento, REGRAS)
    assert motivo is None
    assert [(o.linha, o.nivel, o.tipo) for o in achadas] == [
        ("word/document.xml:2", ACHADO, varredor.TIPO_CPF),
        ("word/document.xml:3", ACHADO, "termo de saúde" + VINCULADO),
        ("word/_rels/document.xml.rels:1", ACHADO, varredor.TIPO_EMAIL),
    ]


def test_planilha_leva_o_texto_da_celula_para_a_linha_dela(tmp_path):
    textos = ["Nome", "CPF", "Pessoa de Teste", CPF]
    compartilhados = "<sst>" + "".join(f"<si><t>{texto}</t></si>" for texto in textos) + "</sst>"
    folha = (
        "<worksheet><sheetData>"
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="s"><v>3</v></c></row>'
        f'<row r="3"><c r="A3" t="s"><v>2</v></c><c r="B3"><v>{errar(CPF)}</v></c></row>'
        "</sheetData></worksheet>"
    )
    planilha = pacote(
        tmp_path / "turma.xlsx",
        {"xl/sharedStrings.xml": compartilhados, "xl/worksheets/sheet1.xml": folha},
    )
    achadas, motivo = varredor.varrer_arquivo(planilha, REGRAS)
    assert motivo is None
    assert [(o.linha, o.tipo) for o in achadas] == [
        ("xl/worksheets/sheet1.xml:2", varredor.TIPO_CPF)
    ]


def test_documento_em_formato_aberto_e_tabela_numa_linha_so(tmp_path):
    conteudo = (
        "<office:document-content><office:body><office:text><table:table>"
        "<table:table-row><table:table-cell><text:p>Nome</text:p></table:table-cell>"
        "<table:table-cell><text:p>Nascimento</text:p></table:table-cell></table:table-row>"
        "<table:table-row><table:table-cell><text:p>Pessoa de Teste</text:p></table:table-cell>"
        "<table:table-cell><text:p>05/03/1990</text:p></table:table-cell></table:table-row>"
        "</table:table></office:text></office:body></office:document-content>"
    )
    documento = pacote(tmp_path / "lista.odt", {"content.xml": conteudo})
    achadas, motivo = varredor.varrer_arquivo(documento, REGRAS)
    assert motivo is None
    assert [(o.linha, o.nivel, o.tipo) for o in achadas] == [
        ("content.xml:2", INDICIO, varredor.TIPO_NASCIMENTO)
    ]


def test_pacote_corrompido_imagem_e_texto_em_outra_codificacao(tmp_path):
    quebrado = tmp_path / "quebrado.docx"
    quebrado.write_bytes(b"isto nao e um pacote compactado")
    achadas, motivo = varredor.varrer_arquivo(quebrado, REGRAS)
    assert achadas == []
    assert "pacote compactado" in motivo

    imagem = tmp_path / "foto.png"
    imagem.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    assert varredor.varrer_arquivo(imagem, REGRAS) == ([], FORMATO_NAO_LIDO)

    antigo = tmp_path / "antigo.csv"
    antigo.write_bytes(f"Relatório;religião\nContato;{EMAIL}\n".encode("latin-1"))
    achadas, motivo = varredor.varrer_arquivo(antigo, REGRAS)
    assert motivo is None
    assert [(o.linha, o.categoria) for o in achadas] == [(1, SENSIVEL), (2, IDENTIFICADOR)]

    assert "não é um arquivo comum" in varredor.varrer_arquivo(tmp_path, REGRAS)[1]


def gerar_pdf(caminho: Path, paginas: list[list[str]]) -> Path:
    canvas = pytest.importorskip("reportlab.pdfgen.canvas", reason="o reportlab não está instalado")
    folha = canvas.Canvas(str(caminho))
    for linhas in paginas:
        for indice, linha in enumerate(linhas):
            folha.drawString(72, 760 - 20 * indice, linha)
        folha.showPage()
    folha.save()
    return caminho


def test_pdf_traz_a_pagina_no_lugar_da_linha(tmp_path):
    pytest.importorskip("pypdf", reason="o pypdf não está instalado")
    documento = gerar_pdf(
        tmp_path / "relato.pdf",
        [["Primeira pagina, sem nada."], [f"Contato: {EMAIL}", "Fez quimioterapia."]],
    )
    achadas, motivo = varredor.varrer_arquivo(documento, REGRAS)
    assert motivo is None
    assert [(o.linha, o.nivel, o.categoria) for o in achadas] == [
        ("página 2", ACHADO, IDENTIFICADOR),
        ("página 2", ACHADO, SENSIVEL),
    ]
    assert achadas[0].onde().endswith("relato.pdf:página 2")


def test_pdf_sem_texto_e_pdf_sem_o_pypdf_ficam_como_nao_lidos(tmp_path, monkeypatch):
    pytest.importorskip("pypdf", reason="o pypdf não está instalado")
    vazio = gerar_pdf(tmp_path / "digitalizado.pdf", [[]])
    assert varredor.varrer_arquivo(vazio, REGRAS) == ([], "PDF sem camada de texto (digitalizado?)")

    torto = tmp_path / "torto.pdf"
    torto.write_bytes(b"%PDF-1.7\nisto nao continua como um PDF\n")
    assert "não conseguiu ler" in varredor.varrer_arquivo(torto, REGRAS)[1]

    monkeypatch.setitem(sys.modules, "pypdf", None)
    achadas, motivo = varredor.varrer_arquivo(vazio, REGRAS)
    assert achadas == []
    assert "falta o pypdf" in motivo
    assert "uv sync" in motivo


# --------------------------------------------------------------------------
# Linha de comando
# --------------------------------------------------------------------------

LINHAS_DO_ARQUIVO_CHEIO = [
    f"nome;cpf;contato\nPessoa de Teste;{CPF};{EMAIL}",
    f"Outro documento: {CPF_PONTUADO}",
    f"Pagamento: {em_grupos(CARTAO)}",
    ATRIBUICAO,
    CABECALHO_DE_CHAVE,
    f"Telefone: {CELULAR}",
    "Nascimento: 05/03/1990, CEP 77000-000",
    f"Fez {PALAVRA_DE_SAUDE}, CID C50.9",
]
VALORES_DO_ARQUIVO_CHEIO = [
    CPF,
    CPF_PONTUADO,
    CPF[:3],
    EMAIL,
    EMAIL.split(ARROBA)[1],
    em_grupos(CARTAO),
    CARTAO[-4:],
    VALOR_LONGO,
    VALOR_LONGO[:6],
    CELULAR,
    "91234",
    "05/03/1990",
    "77000",
    PALAVRA_DE_SAUDE,
    "C50",
]


def test_nenhum_valor_aparece_na_saida(tmp_path, capsys):
    arquivo = escrever(tmp_path, "entrega/cheio.csv", "\n".join(LINHAS_DO_ARQUIVO_CHEIO) + "\n")
    assert varredor.main([str(arquivo)], raiz=RAIZ) == 1
    saida = capsys.readouterr()
    nome = arquivo.as_posix()
    # O caminho da pasta temporária tem números próprios: sai da conta antes da procura.
    texto = (saida.out + saida.err).replace(nome, "<arquivo>")
    for valor in VALORES_DO_ARQUIVO_CHEIO:
        assert valor not in texto, "a saída trouxe um pedaço do valor encontrado"
    assert f"{nome}:2  achado  identificador: CPF" in saida.out
    assert f"{nome}:2  achado  identificador: e-mail" in saida.out
    assert f"{nome}:4  achado  identificador: cartão de pagamento" in saida.out
    assert f"{nome}:5  achado  credencial: senha, token ou chave com valor longo" in saida.out
    assert f"{nome}:6  achado  credencial: cabeçalho de chave privada" in saida.out
    assert f"{nome}:7  indício  identificador: telefone celular" in saida.out
    assert f"{nome}:9  achado  sensivel: termo de saúde{VINCULADO}" in saida.out
    assert "  credencial: 2 achados" in saida.out
    assert "  identificador: 4 achados, 3 indícios" in saida.out
    assert "  sensivel: 2 achados" in saida.out
    assert "não substitui a leitura da pessoa" in saida.out


def test_codigos_de_saida(tmp_path, capsys):
    limpo = escrever(tmp_path, "limpo.md", "# Título\n\nTexto sem dado de ninguém.\n")
    indicio = escrever(tmp_path, "indicio.md", f"Telefone: {CELULAR}\n")
    achado = escrever(tmp_path, "achado.md", f"Contato: {EMAIL}\n")
    imagem = tmp_path / "foto.png"
    imagem.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")

    assert varredor.main([str(limpo)], raiz=RAIZ) == 0
    assert "Nada encontrado (1 arquivo)." in capsys.readouterr().out
    assert varredor.main([str(indicio)], raiz=RAIZ) == 1
    assert varredor.main(["--so-achados", str(indicio)], raiz=RAIZ) == 0
    saida = capsys.readouterr().out
    assert "indício  identificador: telefone celular" in saida
    assert "os indícios não mudam o código de saída" in saida
    assert varredor.main(["--so-achados", str(achado)], raiz=RAIZ) == 1
    assert varredor.main(["--so-achados", str(imagem)], raiz=RAIZ) == 1
    assert f"{imagem.as_posix()}  não lido  {FORMATO_NAO_LIDO}" in capsys.readouterr().out


@pytest.mark.parametrize(
    "argumentos",
    [[], ["--preparados", "--stdin"], ["--stdin", "arquivo.txt"], ["nao-existe-aqui.txt"]],
)
def test_erro_de_uso_sai_com_2(argumentos, capsys):
    assert varredor.main(argumentos, raiz=RAIZ) == 2
    assert capsys.readouterr().err.startswith("erro: ")


def test_opcao_desconhecida_sai_com_2():
    with pytest.raises(SystemExit) as saida:
        varredor.main(["--opcao-que-nao-existe"], raiz=RAIZ)
    assert saida.value.code == 2


def test_pasta_e_varrida_por_dentro_menos_as_pastas_ignoradas(tmp_path, capsys):
    escrever(tmp_path, "entrega/a.txt", "sem nada\n")
    escrever(tmp_path, "entrega/dentro/b.txt", f"Contato: {EMAIL}\n")
    escrever(tmp_path, "entrega/.venv/c.txt", f"Contato: {EMAIL}\n")
    escrever(tmp_path, "entrega/.git/d.txt", f"Contato: {EMAIL}\n")
    assert varredor.main([str(tmp_path / "entrega")], raiz=RAIZ) == 1
    saida = capsys.readouterr().out
    assert "dentro/b.txt:1  achado  identificador: e-mail" in saida
    assert "c.txt" not in saida
    assert "d.txt" not in saida
    assert "Resumo (2 arquivos):" in saida


def test_saida_resume_o_tipo_que_se_repete_muito(tmp_path, capsys):
    linhas = "".join(f"Telefone {indice}: {CELULAR}\n" for indice in range(8))
    arquivo = escrever(tmp_path, "agenda.txt", linhas)
    assert varredor.main([str(arquivo)], raiz=RAIZ) == 1
    saida = capsys.readouterr().out
    assert saida.count("indício  identificador: telefone celular") == 6
    assert "telefone celular (mais 3 ocorrências neste arquivo)" in saida
    assert "  identificador: 8 indícios" in saida


def test_stdin(monkeypatch, capsys):
    entrada = io.TextIOWrapper(io.BytesIO(f"Resumo do caso.\nContato: {EMAIL}\n".encode()))
    monkeypatch.setattr(sys, "stdin", entrada)
    assert varredor.main(["--stdin"], raiz=RAIZ) == 1
    saida = capsys.readouterr().out
    assert "(entrada padrão):2  achado  identificador: e-mail" in saida
    assert EMAIL not in saida

    monkeypatch.setattr(sys, "stdin", io.StringIO("Texto sem dado de ninguém.\n"))
    assert varredor.main(["--stdin"], raiz=RAIZ) == 0


def test_preparados_le_o_conteudo_que_vai_entrar_no_commit(modelo, capsys):
    # Sem nada preparado, nada foi lido: não é sucesso.
    assert varredor.main(["--preparados"], raiz=modelo) == 1
    assert "Nada preparado para o commit: nenhum arquivo foi lido" in capsys.readouterr().out

    escrever(modelo, "docs/contato.md", f"Contato: {EMAIL}\n")
    escrever(modelo, "docs/fora.md", f"Documento {CPF_PONTUADO}\n")
    escrever(modelo, "docs/relato.md", "Notas sobre o plano de saúde.\n")
    git(modelo, "add", "docs/contato.md", "docs/relato.md")
    # Depois do `git add`, o arquivo muda no disco: vale o que foi preparado.
    escrever(modelo, "docs/contato.md", "Contato: pessoa@example.com\n")

    assert varredor.main(["--preparados"], raiz=modelo) == 1
    saida = capsys.readouterr().out
    assert "docs/contato.md:1  achado  identificador: e-mail" in saida
    assert "docs/relato.md:1  indício  sensivel: termo de saúde" in saida
    assert "docs/fora.md" not in saida
    assert EMAIL not in saida

    git(modelo, "restore", "--staged", "docs/contato.md")
    assert varredor.main(["--preparados"], raiz=modelo) == 1
    assert varredor.main(["--preparados", "--so-achados"], raiz=modelo) == 0


def test_preparados_fora_de_um_repositorio_git_e_erro_de_uso(tmp_path, capsys):
    escrever(tmp_path, varredor.ARQUIVO_DE_TERMOS, "saude | febre\n")
    assert varredor.main(["--preparados"], raiz=tmp_path) == 2
    assert "repositório git" in capsys.readouterr().err


def test_caminho_pedido_e_sempre_varrido_e_as_excecoes_valem_no_arquivo_delas(modelo, capsys):
    contato = escrever(modelo, "docs/contato.md", f"Contato: {EMAIL}\n")
    ajustes = escrever(modelo, "docs/ajustes.md", ATRIBUICAO + "\n")
    lista = modelo / varredor.ARQUIVO_DE_TERMOS
    gerado = escrever(modelo, "requirements.txt", f"pacote=={EMAIL}\n")

    # A lista de termos e o arquivo gerado ficam fora das verificações do repositório,
    # mas quem os pede pelo nome recebe a varredura deles.
    assert varredor.main([str(contato), str(ajustes), str(lista), str(gerado)], raiz=modelo) == 1
    saida = capsys.readouterr().out
    assert "Resumo (4 arquivos):" in saida
    assert f"{lista.as_posix()}:" in saida
    assert f"{gerado.as_posix()}:1  achado  identificador: e-mail" in saida

    escrever(
        modelo,
        "tools/excecoes/privacidade.txt",
        f"docs/contato.md:{EMAIL} | canal público de atendimento\n",
    )
    escrever(modelo, "tools/excecoes/segredos.txt", "docs/ajustes.md:1 | valor de demonstração\n")
    assert varredor.main([str(contato), str(ajustes)], raiz=modelo) == 0
    assert "Nada encontrado (2 arquivos)." in capsys.readouterr().out
    # A pasta das exceções, pedida pelo nome, também é varrida: a chave repete o endereço.
    excecoes = modelo / "tools/excecoes"
    assert varredor.main([str(excecoes)], raiz=modelo) == 1
    saida = capsys.readouterr().out
    assert "privacidade.txt:1  achado  identificador: e-mail" in saida
    assert EMAIL not in saida
    # Para a função, que não conhece o repositório, a exceção não vale.
    assert varredor.varrer_arquivo(contato)[0] != []


def test_nenhum_arquivo_lido_nunca_e_sucesso(tmp_path, monkeypatch, capsys):
    vazia = tmp_path / "entrega"
    vazia.mkdir()
    assert varredor.main([str(vazia)], raiz=RAIZ) == 1
    saida = capsys.readouterr().out
    assert varredor.NADA_LIDO in saida
    assert "Nada encontrado" not in saida

    (vazia / "foto.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    assert varredor.main(["--so-achados", str(vazia)], raiz=RAIZ) == 1
    saida = capsys.readouterr().out
    assert "  não lido: 1 arquivo" in saida
    assert varredor.NADA_LIDO in saida

    monkeypatch.setattr(sys, "stdin", io.StringIO("  \n"))
    assert varredor.main(["--stdin"], raiz=RAIZ) == 1
    assert "(entrada padrão)  não lido  a entrada padrão veio vazia" in capsys.readouterr().out

    escrever(tmp_path, "entrega/vazio.txt", "")
    assert varredor.main(["--so-achados", str(vazia / "vazio.txt")], raiz=RAIZ) == 0


def test_imagem_dentro_de_documento_fica_como_nao_lida(tmp_path, capsys):
    corpo = (
        "<w:document><w:body><w:p><w:r><w:t>Texto sem nada.</w:t></w:r></w:p></w:body></w:document>"
    )
    com_imagens = pacote(
        tmp_path / "com-imagens.docx",
        {
            "word/document.xml": corpo,
            "word/media/image1.png": "bytes da imagem",
            "word/media/image2.JPEG": "bytes da imagem",
            "word/embeddings/planilha.xlsx": "bytes do objeto",
            "docProps/thumbnail.jpeg": "miniatura do próprio documento",
        },
    )
    achadas, motivo = varredor.varrer_arquivo(com_imagens, REGRAS)
    assert achadas == []
    assert motivo == "2 imagens dentro do documento e 1 objeto embutido no documento"

    aberto = pacote(
        tmp_path / "aberto.odt",
        {
            "content.xml": "<office:text><text:p>Texto sem nada.</text:p></office:text>",
            "Pictures/foto.png": "bytes da imagem",
            "Thumbnails/thumbnail.png": "miniatura do próprio documento",
        },
    )
    assert varredor.varrer_arquivo(aberto, REGRAS) == ([], "1 imagem dentro do documento")

    so_texto = pacote(tmp_path / "so-texto.docx", {"word/document.xml": corpo})
    assert varredor.varrer_arquivo(so_texto, REGRAS) == ([], None)

    assert varredor.main([str(com_imagens), str(so_texto)], raiz=RAIZ) == 1
    saida = capsys.readouterr().out
    assert f"{com_imagens.as_posix()}  não lido  2 imagens dentro do documento" in saida
    assert "  lido só em parte: 1 arquivo" in saida
    assert varredor.NADA_LIDO not in saida


def test_pdf_com_pagina_sem_texto_diz_quais_paginas(tmp_path, capsys):
    pytest.importorskip("pypdf", reason="o pypdf não está instalado")
    documento = gerar_pdf(
        tmp_path / "misto.pdf",
        [["Primeira pagina, com texto."], [], [f"Contato: {EMAIL}"], []],
    )
    achadas, motivo = varredor.varrer_arquivo(documento, REGRAS)
    assert [(o.linha, o.tipo) for o in achadas] == [("página 3", varredor.TIPO_EMAIL)]
    assert motivo == "páginas 2, 4 sem camada de texto (digitalizadas?)"

    uma = gerar_pdf(tmp_path / "uma.pdf", [["Texto."], []])
    assert varredor.varrer_arquivo(uma, REGRAS) == (
        [],
        "página 2 sem camada de texto (digitalizada?)",
    )
    assert varredor.main(["--so-achados", str(uma)], raiz=RAIZ) == 1
    assert "  lido só em parte: 1 arquivo" in capsys.readouterr().out
