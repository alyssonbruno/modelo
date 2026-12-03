"""Testes do varredor de dados pessoais, sensíveis e sigilosos (tools/dados_sensiveis.py).

Os valores que o varredor acusa como achado (um CPF de dígitos certos, um
número de cartão que passa na conferência, um e-mail fora dos domínios de
exemplo, um valor com cara de segredo, um token, um cabeçalho de chave) são
montados em tempo de execução. Assim este arquivo não dispara as verificações
`privacidade` e `segredos` quando elas rodam no repositório.

O telefone e o CEP dos exemplos não são de lugar nenhum: o código de área não
está em uso, e o CEP é só zeros.
"""

from __future__ import annotations

import base64
import io
import string
import sys
import time
import zipfile
from pathlib import Path

import pytest

from tests.conftest import RAIZ, escrever, git
from tools import dados_sensiveis as varredor
from tools.comum import Contexto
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
    Parte,
    Regras,
)

ARROBA = "@"
EMAIL = "alguem" + ARROBA + "dominio-fora-da-lista" + ".org"
BASE_DO_CPF = "".join(str(digito) for digito in (3, 1, 4, 1, 5, 9, 2, 6, 5))
TRACOS = "-" * 5
CABECALHO_DE_CHAVE = TRACOS + "BEGIN " + "OPENSSH " + "PRIVATE " + "KEY" + TRACOS
VALOR_LONGO = "q7Xw2" + "Lm9Zp4" + "Rt8Kv"
# Valor de senha curto demais para ser achado: fica como indício.
VALOR_CURTO = VALOR_LONGO[:10]
# Token de 40 caracteres, com maiúsculas, minúsculas e dígitos intercalados.
TOKEN = VALOR_LONGO * 2 + VALOR_LONGO[:8]
# Três partes separadas por ponto, as duas primeiras com o começo de um objeto codificado.
PARTE_DE_TOKEN_ASSINADO = "ey" + "J" + VALOR_LONGO
TOKEN_ASSINADO = ".".join([PARTE_DE_TOKEN_ASSINADO, PARTE_DE_TOKEN_ASSINADO, VALOR_LONGO])
# Trinta e dois dígitos hexadecimais, como os tokens que só têm minúsculas e dígitos.
TOKEN_HEXADECIMAL = "".join(format((7 * indice + 3) % 16, "x") for indice in range(32))
# Usuário e senha codificados, como vão no cabeçalho de autorização do tipo "Basic".
USUARIO_E_SENHA = base64.b64encode(f"pessoa:{VALOR_LONGO}".encode()).decode("ascii")
# Senha que uma pessoa escolhe: uma palavra, um sinal e um ano.
SENHA_ESCOLHIDA = "Brasil" + ARROBA + "2024"
CELULAR = "(29) 91234-5678"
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
CPF_COM_ESPACOS = f"{CPF[:3]} {CPF[3:6]} {CPF[6:9]} {CPF[9:]}"
# CPF que começa por zero: a planilha que o guarda como número come os zeros.
CPF_COM_UM_ZERO = digitos_do_cpf("0" + BASE_DO_CPF[:8])
CPF_COM_DOIS_ZEROS = digitos_do_cpf("00" + BASE_DO_CPF[:7])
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
        ("$TOKEN_DO_SERVICO_1", False),
        ("$(ler_a1b2c3d4e5f6)", False),
        ("$" + VALOR_LONGO, True),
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
        (f"CPF: {CPF_COM_ESPACOS}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CPF)),
        (f"CPF {CPF_PONTUADO[:11]} - {CPF[9:]}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CPF)),
        (f"CPF {CPF_PONTUADO[:11]}/{CPF[9:]}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CPF)),
        (f"número {CPF}", (INDICIO, IDENTIFICADOR, varredor.TIPO_CPF_POSSIVEL)),
        (f"documento {CPF_COM_ESPACOS}", (INDICIO, IDENTIFICADOR, varredor.TIPO_CPF_POSSIVEL)),
        ('{"documento": "' + CPF + '"}', (INDICIO, IDENTIFICADOR, varredor.TIPO_CPF_POSSIVEL)),
        (f"pago com {em_grupos(CARTAO)}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CARTAO)),
        (f"pago com {em_grupos(CARTAO, '-')}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CARTAO)),
        (f"cartão final {CARTAO}", (ACHADO, IDENTIFICADOR, varredor.TIPO_CARTAO)),
        (f"ligar para {CELULAR}", (INDICIO, IDENTIFICADOR, varredor.TIPO_CELULAR)),
        ("ligar para +55 29 91234 5678", (INDICIO, IDENTIFICADOR, varredor.TIPO_CELULAR)),
        ("ligar para 29 9 1234-5678", (INDICIO, IDENTIFICADOR, varredor.TIPO_CELULAR)),
        ("ligar para (029) 91234-5678", (INDICIO, IDENTIFICADOR, varredor.TIPO_CELULAR)),
        ("ligar para 029 91234.5678", (INDICIO, IDENTIFICADOR, varredor.TIPO_CELULAR)),
        ("data de nascimento: 05/03/1990", (INDICIO, IDENTIFICADOR, varredor.TIPO_NASCIMENTO)),
        ("nascida em 5 de março de 1990", (INDICIO, IDENTIFICADOR, varredor.TIPO_NASCIMENTO)),
        ("CEP 00000-000", (INDICIO, IDENTIFICADOR, varredor.TIPO_CEP)),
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
        "contato: pessoa@example.com e aluna@escola.example",
        "documento " + pontuar(errar(CPF)),
        "CPF: " + errar(CPF),
        "número " + errar(CPF),
        "documento " + errar(CPF_COM_ESPACOS),
        # Colados a letras, os onze dígitos são pedaço de um código, e não um número solto.
        "resumo a" + CPF + "f",
        "matrícula " + CPF[1:],
        "CPF: 000.000.000-00 e 77777777777",
        "pago com " + em_grupos(errar(CARTAO)),
        "protocolo " + CARTAO,
        "cartão " + "5" * 16,
        "sequência " + em_grupos(CARTAO) + " 9012",
        "ligar para 29912345678",
        "valores 29 9 1234 e 5678",
        "ramal 3212-5678",
        "reunião em 05/03/1990",
        "código 00000-000",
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
    # Sem o rótulo, os onze dígitos de conta certa pedem o julgamento de uma pessoa.
    sem_rotulo = varrer(tabela.replace("cpf", "matricula"))
    assert [(o.linha, o.nivel, o.tipo) for o in sem_rotulo] == [
        (2, INDICIO, varredor.TIPO_CPF_POSSIVEL)
    ]


@pytest.mark.parametrize(
    "texto",
    [
        f"# Inscritos\n\n| Nome | CPF |\n|---|---|\n| Pessoa de Teste | {CPF} |",
        f"sep=;\nNome;CPF\nPessoa de Teste;{CPF}",
        f"Relatório da turma\nCPF:\n{CPF}",
        f"Pessoa de Teste, {CPF}\n\nA segunda coluna é o CPF.",
    ],
)
def test_cpf_vale_com_o_rotulo_em_qualquer_linha_da_mesma_parte(texto):
    assert tipos(varrer(texto + "\n")) == [(ACHADO, IDENTIFICADOR, varredor.TIPO_CPF)]
    # O número de conta errada continua passando, com rótulo e tudo.
    assert varrer(texto.replace(CPF, errar(CPF)) + "\n") == []


def test_cpf_sem_os_zeros_da_frente_vale_na_parte_rotulada():
    sem_um_zero = CPF_COM_UM_ZERO.lstrip("0")
    sem_dois_zeros = CPF_COM_DOIS_ZEROS.lstrip("0")
    assert (len(sem_um_zero), len(sem_dois_zeros)) == (10, 9)
    tabela = f"Nome;CPF\nPessoa de Teste;{sem_um_zero}\nOutra Pessoa;{sem_dois_zeros}\n"
    assert [(o.linha, o.nivel, o.tipo) for o in varrer(tabela)] == [
        (2, ACHADO, varredor.TIPO_CPF),
        (3, ACHADO, varredor.TIPO_CPF),
    ]
    # Sem o rótulo, dez dígitos são só um número; e a conta errada não vale nem rotulada.
    assert varrer(tabela.replace("CPF", "Matrícula")) == []
    assert varrer(f"Nome;CPF\nPessoa de Teste;{errar(sem_um_zero)}\n") == []
    # Colados a letras, os dez dígitos são pedaço de um código.
    assert varrer(f"Nome;CPF\nPessoa de Teste;lote{sem_um_zero}a\n") == []


def test_termo_sensivel_sozinho_e_indicio_e_junto_de_identificador_e_achado():
    sozinho = varrer("Relato: fez quimioterapia.\nA criança está sob segredo de justiça.\n")
    assert {o.nivel for o in sozinho} == {INDICIO}

    junto = varrer(f"Relato: fez quimioterapia.\nA criança mora longe.\nContato: {EMAIL}\n")
    assert tipos(junto) == [
        (ACHADO, SENSIVEL, "termo de saúde" + VINCULADO),
        (INDICIO, MENOR, "termo de criança ou adolescente"),
        (ACHADO, IDENTIFICADOR, varredor.TIPO_EMAIL),
    ]


def test_cabecalho_de_chave_privada_com_e_sem_o_nome_do_algoritmo():
    comeco, fim = TRACOS + "BEGIN ", "PRIVATE " + "KEY"
    for cabecalho in (
        comeco + fim + TRACOS,
        comeco + "EC " + fim + TRACOS,
        comeco + "PGP " + fim + " BLOCK" + TRACOS,
    ):
        assert tipos(varrer(cabecalho + "\n")) == [
            (ACHADO, CREDENCIAL, varredor.TIPO_CHAVE_PRIVADA)
        ], cabecalho[6:-5]
    # A chave pública e o certificado não são segredo.
    assert varrer(comeco + "PUBLIC " + "KEY" + TRACOS + "\n") == []
    assert varrer(comeco + "CERTIFICATE" + TRACOS + "\n") == []


def so_achados(texto: str, nome: str = "t.txt") -> list[tuple[str, str, str]]:
    """O que as verificações do repositório veem: o motor sem os indícios."""
    deteccoes = varredor.examinar([Parte(None, texto)], nome, REGRAS, indicios=False)
    return [(d.nivel, d.categoria, d.tipo) for d in deteccoes]


@pytest.mark.parametrize(
    ("texto", "tipo"),
    [
        (f"senha: {VALOR_LONGO}", varredor.TIPO_VALOR_LONGO),
        (f"    SENHA_DO_BANCO: {VALOR_LONGO}", varredor.TIPO_VALOR_LONGO),
        (f"DB_PASSWORD={VALOR_LONGO}", varredor.TIPO_VALOR_LONGO),
        (f"SMTP_PASS={VALOR_LONGO}", varredor.TIPO_VALOR_LONGO),
        (f"password = {VALOR_LONGO}", varredor.TIPO_VALOR_LONGO),
        (f"servico_secret_access_key = {TOKEN}", varredor.TIPO_VALOR_LONGO),
        (f"export TOKEN_DO_SERVICO={TOKEN}", varredor.TIPO_VALOR_LONGO),
        (f"//registro.example/:_authToken={TOKEN}", varredor.TIPO_VALOR_LONGO),
        (f"senha: {VALOR_LONGO}  # a de produção", varredor.TIPO_VALOR_LONGO),
        (f"https://api.example/v1?api_key={VALOR_LONGO}&pagina=2", varredor.TIPO_VALOR_LONGO),
        (f"token: {TOKEN_HEXADECIMAL}", varredor.TIPO_VALOR_LONGO),
        (f"<senha>{VALOR_LONGO}</senha>", varredor.TIPO_VALOR_LONGO),
        # A senha que começa por "$" não é referência a uma variável: o resto dela é sorteado.
        (f"DB_PASSWORD=${VALOR_LONGO}", varredor.TIPO_VALOR_LONGO),
        ('senha: "$' + VALOR_LONGO + '"', varredor.TIPO_VALOR_LONGO),
        (f'curl -H "Authorization: Bearer {TOKEN}" https://api.example', varredor.TIPO_AUTORIZACAO),
        (f"Authorization: bearer {TOKEN_ASSINADO}", varredor.TIPO_AUTORIZACAO),
        (f"Authorization: Basic {USUARIO_E_SENHA}", varredor.TIPO_AUTORIZACAO),
        (f"headers = {{'authorization': 'basic {USUARIO_E_SENHA}'}}", varredor.TIPO_AUTORIZACAO),
        (f"2026-01-01 entrada aceita {TOKEN_ASSINADO}", varredor.TIPO_TOKEN_ASSINADO),
        (f"postgres://admin:{VALOR_LONGO}@banco.interno/base", varredor.TIPO_ENDERECO_COM_SENHA),
        # No endereço o formato não deixa dúvida: a senha de 8 a 11 caracteres já é achado.
        (f"postgres://admin:{VALOR_CURTO}@banco.interno/base", varredor.TIPO_ENDERECO_COM_SENHA),
    ],
)
def test_credencial_sem_aspas_e_achado(texto, tipo):
    assert tipos(varrer("linha de cima\n" + texto + "\n")) == [(ACHADO, CREDENCIAL, tipo)]
    assert varrer("linha de cima\n" + texto + "\n")[0].linha == 2
    assert so_achados(texto + "\n") == [(ACHADO, CREDENCIAL, tipo)]


@pytest.mark.parametrize(
    "texto",
    [
        # Código: o que vem depois do sinal é uma expressão, e não o valor.
        'token = os.environ["TOKEN_DE_ACESSO"]',
        "token = proximo_token(fila, 2)",
        "senha = ler_senha_v2()",
        "if token == valor_esperado_2:",
        'senha: str = ""',
        "token: str | None = None",
        # Referência a um valor guardado em outro lugar.
        "token: ${{ secrets.TOKEN_DO_SERVICO }}",
        "password: ${SENHA_DO_BANCO_1}",
        "DB_PASSWORD=$SENHA_DO_BANCO_1",
        'senha: "$SENHA_DO_BANCO_1"',
        'senha: "$$SENHA_DO_BANCO_1"',
        'token: "$(ler_o_token_a1b2c3d4)"',
        "DB_PASSWORD=$1",
        "senha: <sua-senha-aqui-123>",
        # O nome fala de senha ou de token, mas o valor é outra coisa.
        "token_file: /run/secrets/token-do-servico-1",
        "senha_file: /run/segredos/banco-1a2b3c4d",
        "senha_file = segredos/banco-1a2b3c4d.txt;",
        "PWD=/home/pessoa1/projeto",
        "token_expires_at: 2026-12-31T23:59:59Z",
        "max_tokens: 4096",
        "secretName: certificado-tls-2024-producao",
        "tokenizers==0.15.2",
        "--token-cor: #a1b2c3d4;",
        # Cabeçalho de autorização sem o valor.
        "Authorization: Bearer <token>",
        "Authorization: Bearer $TOKEN_DO_SERVICO",
        "o cabeçalho Bearer leva o token de acesso",
        "Authorization: Bearer " + string.ascii_lowercase,
        "Authorization: Basic <usuario-e-senha-codificados>",
        "o modo basic configuracao2024ok vale para o servidor",
        "a forma Basic leva usuario-e-senha-codificados-em-base64 no cabeçalho",
        "authorization = base64.b64encode(credenciais)",
        # Endereço sem senha de verdade.
        "https://usuario:senha@servidor.example/caminho",
        "https://conta-de-servico:${TOKEN}@servidor.example/grupo/projeto.git",
        "https://servidor.example:8080/caminho",
        "ssh://git@servidor.example:22/grupo/projeto.git",
        "ftp://anonimo:-@servidor.example/publico",
        # Parece o começo de um token assinado, e não tem as três partes.
        "começa por " + PARTE_DE_TOKEN_ASSINADO,
        # Palavra longa que não é token: a soma de conferência, o nome de classe com versão e
        # o arquivo embutido no texto.
        "sha256:" + TOKEN_HEXADECIMAL * 2,
        "pacote/modulo.py,sha256=" + TOKEN + ",1234",
        "pacote/tokens.py,sha256=" + TOKEN + ",1234",
        "integridade sha512-" + TOKEN + "/" + TOKEN + "+" + TOKEN + "==",
        "a classe ControladorDeListaDePessoasV2 herda de outra",
        # Só minúsculas e dígitos, ou só maiúsculas e dígitos: um resumo, um código de commit.
        "o resumo é " + TOKEN_HEXADECIMAL,
        "o pedido " + TOKEN_HEXADECIMAL.upper() + " foi aceito",
        '<img src="data:image/png;base64,' + (TOKEN + "+" + TOKEN + "/") * 8 + '">',
        # Linha que fala de senha e traz um caminho de código ou um endereço.
        "chave = modulo.Classe2Privada.de_bytes_v3(secret)",
        "a senha se troca em https://ajuda.interno/pagina?aba=Guia-1-do-arquivo#leiame",
        "regex = '(^(?:[a-z0-9.+-]*)://)(?:[^:]+(?::[^@]*)?@)?servidor'",
        # Perto da palavra "senha", a palavra sem sinal e com os dígitos num canto só é nome
        # de coisa, e a que traz marca de exemplo é exemplo.
        "A senha é Brasil2024",
        "troque a senha Exemplo1Forte2Longa3 pela sua",
        # "pass" e "pwd" sozinhos não são nome de senha.
        "PASS: verificacao-do-caso-2-concluida",
    ],
)
def test_vizinho_legitimo_da_credencial_nao_e_acusado(texto):
    assert varrer(texto + "\n") == []


@pytest.mark.parametrize(
    ("texto", "tipo"),
    [
        ('{"senha": "' + VALOR_CURTO + '"}', varredor.TIPO_VALOR_DUVIDOSO),
        (f"senha: {VALOR_CURTO}", varredor.TIPO_VALOR_DUVIDOSO),
        ("DB_PASSWORD=minha_frase_123", varredor.TIPO_VALOR_DUVIDOSO),
        ("token: codigoDoServico2Antigo", varredor.TIPO_VALOR_DUVIDOSO),
        (f"A senha do painel é {VALOR_LONGO}.", varredor.TIPO_VALOR_DUVIDOSO),
        (f"A senha é {SENHA_ESCOLHIDA}", varredor.TIPO_VALOR_DUVIDOSO),
        (f"machine servidor login pessoa password {VALOR_LONGO}", varredor.TIPO_VALOR_DUVIDOSO),
        ("if token == " + '"' + VALOR_LONGO + '":', varredor.TIPO_VALOR_DUVIDOSO),
        ("mysql://root:root@banco.interno/base", varredor.TIPO_ENDERECO_COM_SENHA),
        (f"O valor é {TOKEN} mesmo.", varredor.TIPO_PALAVRA_LONGA),
    ],
)
def test_credencial_que_pede_julgamento_e_indicio(texto, tipo):
    assert tipos(varrer(texto + "\n")) == [(INDICIO, CREDENCIAL, tipo)]
    # As verificações do repositório só veem os achados: o indício não as reprova.
    assert so_achados(texto + "\n") == []


def manifesto(valor: str, nome: str = "DB_PASSWORD") -> str:
    """Manifesto de implantação: o nome da variável numa linha e o valor na seguinte."""
    return (
        "apiVersion: v1\nkind: Deployment\nspec:\n  env:\n"
        f'    - name: {nome}\n      value: {valor}\n    - name: PORTA\n      value: "8080"\n'
    )


@pytest.mark.parametrize(
    "texto",
    [
        manifesto(VALOR_LONGO),
        manifesto(f'"{VALOR_LONGO}"'),
        manifesto(f"'{TOKEN}'", nome='"servico.api-token"'),
        '{\n  "environment": [\n    {\n      "name": "DB_PASSWORD",\n'
        '      "value": "' + VALOR_LONGO + '"\n    }\n  ]\n}\n',
        'ambiente:\n  - {"name": "DB_PASSWORD", "value": "' + VALOR_LONGO + '"}\n',
    ],
)
def test_nome_numa_linha_e_valor_na_seguinte_e_achado(texto):
    """O par `name:` e `value:` dos manifestos vale como a atribuição ao nome."""
    [linha_do_valor] = [
        numero for numero, linha in enumerate(texto.splitlines(), 1) if VALOR_LONGO in linha
    ]
    assert [(o.linha, o.nivel, o.tipo) for o in varrer(texto)] == [
        (linha_do_valor, ACHADO, varredor.TIPO_VALOR_LONGO)
    ]
    assert so_achados(texto) == [(ACHADO, CREDENCIAL, varredor.TIPO_VALOR_LONGO)]


@pytest.mark.parametrize(
    "texto",
    [
        manifesto('"8080"'),
        manifesto("producao"),
        manifesto("$(SENHA_DO_BANCO_1)"),
        manifesto("/run/segredos/banco-1a2b3c"),
        # O nome não é de credencial: o valor sorteado é um identificador qualquer.
        manifesto(VALOR_LONGO, nome="CODIGO_DA_IMPLANTACAO"),
        manifesto("https://entrada.interno/oauth2/v1/token", nome="TOKEN_URL"),
        # O valor vem de outro lugar: a linha de baixo não é `value:`.
        "env:\n  - name: DB_PASSWORD\n    valueFrom:\n      secretKeyRef:\n"
        "        name: banco-v2\n        key: senha-do-banco-1\n",
        # `name` e `value` como pedaço de outros nomes.
        f"container_name: servico_pass\nvalue: {VALOR_LONGO}\n",
        f"name: servico_pass\nvalue_id: {VALOR_LONGO}\n",
    ],
)
def test_par_de_nome_e_valor_sem_credencial_nao_e_acusado(texto):
    assert varrer(texto) == []


@pytest.mark.parametrize(
    "texto",
    [
        f"apiVersion: v1\nsenha: |\n  {VALOR_LONGO}\n",
        f"apiVersion: v1\nsenha:\n  {VALOR_LONGO}\n",
        f"Notas da reunião\n\nSenha do painel:\n{VALOR_LONGO}\n",
        f"Notas da reunião\n\n## Senha do painel\n\n{VALOR_LONGO}\n",
        '{\n "a": 1,\n "senha":\n   "' + VALOR_LONGO + '"\n}\n',
        manifesto(SENHA_ESCOLHIDA),
    ],
)
def test_senha_na_linha_de_baixo_do_rotulo_e_indicio(texto):
    [linha_do_valor] = [
        numero
        for numero, linha in enumerate(texto.splitlines(), 1)
        if VALOR_LONGO in linha or SENHA_ESCOLHIDA in linha
    ]
    assert [(o.linha, o.nivel, o.tipo) for o in varrer(texto)] == [
        (linha_do_valor, INDICIO, varredor.TIPO_VALOR_DUVIDOSO)
    ]
    assert so_achados(texto) == []


@pytest.mark.parametrize(
    "texto",
    [
        # Entre o rótulo e a palavra há outra linha escrita: a palavra é de outro assunto.
        f"Notas\nsenha: pedir à coordenação\nresponsável: Pessoa de Teste\nsala: {VALOR_LONGO}\n",
        # O rótulo ficou longe, depois de muitas linhas em branco.
        f"Notas\nSenha do painel:\n\n\n\n\n{VALOR_LONGO}\n",
        # A linha de cima fala de outra coisa, e a de baixo é que fala de senha.
        f"Notas\nsala: {VALOR_LONGO}\nsenha: pedir à coordenação\n",
    ],
)
def test_palavra_longe_do_rotulo_de_senha_nao_e_acusada(texto):
    assert varrer(texto) == []


def test_rotulo_de_cima_vale_so_para_a_linha_logo_abaixo():
    texto = (
        f"Notas\nSenha do painel:\n{VALOR_LONGO} {VALOR_CURTO}\n"
        f"responsável: Pessoa de Teste\nsala: {VALOR_LONGO}\n\nToken:\n{TOKEN[:20]}\n"
    )
    assert [(o.linha, o.nivel, o.tipo) for o in varrer(texto)] == [
        (3, INDICIO, varredor.TIPO_VALOR_DUVIDOSO),
        (8, INDICIO, varredor.TIPO_VALOR_DUVIDOSO),
    ]


def test_tamanhos_minimos_de_cada_formato():
    """Os limites que a docstring do varredor declara: abaixo de cada um, o valor passa."""
    duvidoso = [(INDICIO, CREDENCIAL, varredor.TIPO_VALOR_DUVIDOSO)]
    assert varrer(f"senha: {VALOR_LONGO[:7]}\n") == []
    assert tipos(varrer(f"senha: {VALOR_LONGO[:8]}\n")) == duvidoso
    assert tipos(varrer(f"senha: {VALOR_LONGO[:11]}\n")) == duvidoso
    assert tipos(varrer(f"senha: {VALOR_LONGO[:12]}\n")) == [
        (ACHADO, CREDENCIAL, varredor.TIPO_VALOR_LONGO)
    ]
    # Depois de "Bearer", sem o nome do cabeçalho antes.
    assert varrer(f"Bearer {TOKEN[:19]}\n") == []
    assert tipos(varrer(f"Bearer {TOKEN[:20]}\n")) == [
        (ACHADO, CREDENCIAL, varredor.TIPO_AUTORIZACAO)
    ]
    # A palavra solta, sem nome por perto.
    assert varrer(f"O valor é {TOKEN[:23]} mesmo.\n") == []
    assert tipos(varrer(f"O valor é {TOKEN[:24]} mesmo.\n")) == [
        (INDICIO, CREDENCIAL, varredor.TIPO_PALAVRA_LONGA)
    ]
    # A senha do endereço.
    assert tipos(varrer(f"mysql://root:{VALOR_LONGO[:7]}{ARROBA}banco.interno/base\n")) == [
        (INDICIO, CREDENCIAL, varredor.TIPO_ENDERECO_COM_SENHA)
    ]
    assert tipos(varrer(f"mysql://root:{VALOR_LONGO[:8]}{ARROBA}banco.interno/base\n")) == [
        (ACHADO, CREDENCIAL, varredor.TIPO_ENDERECO_COM_SENHA)
    ]


def test_senha_em_tabela_vale_com_o_rotulo_no_cabecalho():
    tabela = f"usuario;senha\npessoa;{VALOR_LONGO}\n"
    assert [(o.linha, o.nivel, o.tipo) for o in varrer(tabela)] == [
        (2, INDICIO, varredor.TIPO_VALOR_DUVIDOSO)
    ]
    assert varrer(tabela.replace("senha", "turma")) == []


def test_endereco_com_senha_nao_sai_tambem_como_e_mail():
    endereco = f"postgres://admin:{VALOR_LONGO}@banco.interno/base"
    assert [o.tipo for o in varrer(endereco + "\n")] == [varredor.TIPO_ENDERECO_COM_SENHA]
    # O e-mail de verdade na mesma linha continua sendo achado.
    junto = varrer(f"{endereco} avisar {EMAIL}\n")
    assert [o.tipo for o in junto] == [varredor.TIPO_ENDERECO_COM_SENHA, varredor.TIPO_EMAIL]


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        (".env", (ACHADO, varredor.TIPO_ARQUIVO_ENV)),
        (".env.local", (ACHADO, varredor.TIPO_ARQUIVO_ENV)),
        ("producao.env", (ACHADO, varredor.TIPO_ARQUIVO_ENV)),
        ("servico/Producao.ENV", (ACHADO, varredor.TIPO_ARQUIVO_ENV)),
        (".envrc", (INDICIO, varredor.TIPO_NOME_DE_SEGREDO)),
        (".netrc", (INDICIO, varredor.TIPO_NOME_DE_SEGREDO)),
        (".npmrc", (INDICIO, varredor.TIPO_NOME_DE_SEGREDO)),
        (".pgpass", (INDICIO, varredor.TIPO_NOME_DE_SEGREDO)),
        ("credentials.json", (INDICIO, varredor.TIPO_NOME_DE_SEGREDO)),
        ("config/secrets.yaml", (INDICIO, varredor.TIPO_NOME_DE_SEGREDO)),
        ("Senhas.txt", (INDICIO, varredor.TIPO_NOME_DE_SEGREDO)),
        (".env.example", None),
        ("producao.env.example", None),
        ("ambiente.md", None),
        ("envelope.txt", None),
        ("docs/senha-esquecida.md", None),
        ("tools/verificacoes/segredos.py", None),
    ],
)
def test_arquivo_com_nome_de_segredo(tmp_path, nome, esperado):
    arquivo = escrever(tmp_path, nome, "NOME=valor\n")
    achadas, motivo = varredor.varrer_arquivo(arquivo, REGRAS)
    assert motivo is None
    if esperado is None:
        assert achadas == []
        return
    assert [(o.nivel, o.categoria, o.tipo, o.linha) for o in achadas] == [
        (esperado[0], CREDENCIAL, esperado[1], None)
    ]
    # O indício pelo nome não chega às verificações do repositório; o achado chega.
    vistos = [d.nivel for d in varredor.examinar([], arquivo.as_posix(), REGRAS, indicios=False)]
    assert vistos == ([ACHADO] if esperado[0] == ACHADO else [])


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


def pacote(caminho: Path, membros: dict[str, str | bytes]) -> Path:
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


def test_planilha_com_titulo_antes_do_cabecalho_e_cpf_gravado_como_numero(tmp_path):
    textos = ["Relatório de inscritos", "Nome", "CPF", "Pessoa de Teste", CPF]
    compartilhados = "<sst>" + "".join(f"<si><t>{texto}</t></si>" for texto in textos) + "</sst>"

    def linha(numero: int, valor: str) -> str:
        """Linha com o nome numa célula de texto e o valor numa célula de número."""
        return (
            f'<row r="{numero}"><c r="A{numero}" t="s"><v>3</v></c>'
            f'<c r="B{numero}"><v>{valor}</v></c></row>'
        )

    folha = (
        "<worksheet><sheetData>"
        '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2" t="s"><v>2</v></c></row>'
        '<row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3" t="s"><v>4</v></c></row>'
        + linha(4, CPF_COM_UM_ZERO.lstrip("0"))
        + linha(5, CPF_COM_DOIS_ZEROS.lstrip("0"))
        + linha(6, errar(CPF_COM_UM_ZERO).lstrip("0"))
        + "</sheetData></worksheet>"
    )
    planilha = pacote(
        tmp_path / "inscritos.xlsx",
        {"xl/sharedStrings.xml": compartilhados, "xl/worksheets/sheet1.xml": folha},
    )
    achadas, motivo = varredor.varrer_arquivo(planilha, REGRAS)
    assert motivo is None
    assert [(o.linha, o.nivel, o.tipo) for o in achadas] == [
        (f"xl/worksheets/sheet1.xml:{numero}", ACHADO, varredor.TIPO_CPF) for numero in (3, 4, 5)
    ]


def test_documento_com_titulo_antes_da_tabela_de_cpf(tmp_path):
    def celula(texto: str) -> str:
        return f"<w:tc><w:p><w:r><w:t>{texto}</w:t></w:r></w:p></w:tc>"

    corpo = (
        '<w:document xmlns:w="w"><w:body>'
        "<w:p><w:r><w:t>Lista de inscritos</w:t></w:r></w:p><w:tbl>"
        f"<w:tr>{celula('Nome')}{celula('CPF')}</w:tr>"
        f"<w:tr>{celula('Pessoa de Teste')}{celula(CPF)}</w:tr>"
        "</w:tbl></w:body></w:document>"
    )
    documento = pacote(tmp_path / "inscritos.docx", {"word/document.xml": corpo})
    achadas, motivo = varredor.varrer_arquivo(documento, REGRAS)
    assert motivo is None
    assert [(o.linha, o.nivel, o.tipo) for o in achadas] == [
        ("word/document.xml:3", ACHADO, varredor.TIPO_CPF)
    ]


def test_documento_de_escritorio_com_senha_sem_aspas(tmp_path):
    corpo = (
        '<w:document xmlns:w="w"><w:body>'
        "<w:p><w:r><w:t>Acesso ao painel</w:t></w:r></w:p>"
        f"<w:p><w:r><w:t>senha: {VALOR_LONGO}</w:t></w:r></w:p>"
        "</w:body></w:document>"
    )
    documento = pacote(tmp_path / "acesso.docx", {"word/document.xml": corpo})
    achadas, motivo = varredor.varrer_arquivo(documento, REGRAS)
    assert motivo is None
    assert [(o.linha, o.nivel, o.tipo) for o in achadas] == [
        ("word/document.xml:2", ACHADO, varredor.TIPO_VALOR_LONGO)
    ]


# Entradas que faziam as expressões do varredor custar o quadrado do tamanho: um documento
# pequeno prendia o commit por minutos. Com o custo linear, cada uma leva centésimos de segundo.
ENTRADAS_GRANDES = {
    "CID seguido de espaços": lambda: varredor.varrer_texto(
        "laudo cid" + " " * 200_000, "t", REGRAS
    ),
    "marca que não fecha": lambda: varredor._sem_marcas("<" + "a" * 200_000),
    "marcas que não fecham": lambda: varredor._sem_marcas("<a " * 60_000),
    "textos de planilha sem fim": lambda: list(
        varredor._RE_TEXTO_COMPARTILHADO.finditer("<si>" * 60_000)
    ),
    "células de planilha sem valor": lambda: varredor._RE_CELULA_DE_TEXTO.sub(
        "", '<c t="s"/>' * 60_000
    ),
    "nomes de senha sem valor": lambda: varredor.varrer_texto("senha " * 60_000, "t", REGRAS),
    "começos de token assinado": lambda: varredor.varrer_texto("ey" + "J" * 200_000, "t", REGRAS),
    "endereços sem fim": lambda: varredor.varrer_texto("://a:" * 60_000, "t", REGRAS),
    "palavra enorme": lambda: varredor.varrer_texto("senha: " + "aB3" * 70_000, "t", REGRAS),
    "dígitos com espaços": lambda: varredor.varrer_texto("CPF " + "123 " * 60_000, "t", REGRAS),
    # Os espaços entre o nono dígito e os dois últimos do CPF eram lidos duas vezes.
    "nove dígitos e espaços": lambda: varredor.varrer_texto(
        "111222333" + " " * 60_000 + "fim", "t", REGRAS
    ),
    "nove dígitos e tabulações": lambda: varredor.varrer_texto(
        "CPF 111222333" + "\t" * 60_000, "t", REGRAS
    ),
    "colunas de largura fixa": lambda: varredor.varrer_texto(
        ("111222333" + " " * 1_000 + "\n") * 1_000, "t", REGRAS
    ),
    # Os espaços entre o nome e o `value:` do par dos manifestos, e as linhas em branco entre
    # o rótulo de senha e as palavras da linha de baixo.
    "nome de credencial e espaços": lambda: varredor.varrer_texto(
        "value\nname: senha" + " " * 30_000 + "fim", "t", REGRAS
    ),
    "palavras sob linhas em branco": lambda: varredor.varrer_texto(
        "senha\n" + "\n" * 50_000 + (VALOR_CURTO + " ") * 20_000, "t", REGRAS
    ),
}


@pytest.mark.parametrize("caso", list(ENTRADAS_GRANDES))
def test_entrada_grande_nao_prende_o_varredor(caso):
    inicio = time.perf_counter()
    ENTRADAS_GRANDES[caso]()
    assert time.perf_counter() - inicio < 2, "a expressão voltou a custar o quadrado da entrada"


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


CORPO_SEM_NADA = (
    "<w:document><w:body><w:p><w:r><w:t>Texto sem nada.</w:t></w:r></w:p></w:body></w:document>"
)


def test_parte_de_texto_do_documento_e_lida(tmp_path):
    desenho = f"<xml><v:shape><div>{em_grupos(CARTAO)}</div></v:shape></xml>"
    documento = pacote(
        tmp_path / "importado.docx",
        {
            "word/document.xml": CORPO_SEM_NADA,
            "word/afchunk.txt": f"Pessoa de Teste, {CPF_PONTUADO}\n",
            "word/afchunk.html": f"<html><body><p>Fale com <b>{EMAIL}</b></p></body></html>",
            "customXml/item1.json": '{"documento": "' + CPF_PONTUADO + '"}',
            "xl/drawings/vmlDrawing1.vml": desenho,
        },
    )
    achadas, motivo = varredor.varrer_arquivo(documento, REGRAS)
    assert motivo is None
    assert [(o.linha, o.tipo) for o in achadas] == [
        ("word/afchunk.txt:1", varredor.TIPO_CPF),
        ("word/afchunk.html:1", varredor.TIPO_EMAIL),
        ("customXml/item1.json:1", varredor.TIPO_CPF),
        ("xl/drawings/vmlDrawing1.vml:1", varredor.TIPO_CARTAO),
    ]


def test_campos_das_propriedades_do_documento_nao_se_colam(tmp_path):
    """Nas partes sem texto corrido, cada marca é um campo: colados, fabricavam ocorrências."""
    propriedades = (
        "<cp:coreProperties><dc:title>modelo-padrao</dc:title>"
        "<dc:creator>gerado por programa</dc:creator><cp:revision>1</cp:revision>"
        "<dcterms:created>2013-12-23T23:15:00Z</dcterms:created>"
        "<dcterms:modified>2013-12-23T23:15:00Z</dcterms:modified></cp:coreProperties>"
    )
    # Os onze dígitos de um CPF repartidos em três campos: juntos, viravam "possível CPF".
    contagens = (
        f"<Properties><Pages>{CPF[:3]}</Pages><Words>{CPF[3:6]}</Words>"
        f"<Characters>{CPF[6:]}</Characters><Application>Programa0</Application>"
        "<DocSecurity>0</DocSecurity><ScaleCrop>false</ScaleCrop></Properties>"
    )
    ajustes = (
        "<office:settings><config:config-item>0</config:config-item>"
        + "<config:config-item>true</config:config-item>" * 6
        + "<config:config-item>12632256</config:config-item>"
        + "<config:config-item>Sheet1</config:config-item></office:settings>"
    )
    documento = pacote(
        tmp_path / "comum.docx",
        {
            "word/document.xml": CORPO_SEM_NADA,
            "docProps/core.xml": propriedades,
            "docProps/app.xml": contagens,
            "settings.xml": ajustes,
        },
    )
    assert varredor.varrer_arquivo(documento, REGRAS) == ([], None)

    # O campo que traz mesmo um valor continua sendo visto, e o texto corrido continua junto:
    # o processador de texto reparte a palavra em pedaços, e o varredor a remonta.
    com_valor = pacote(
        tmp_path / "com-valor.docx",
        {
            "word/document.xml": (
                "<w:document><w:body><w:p>"
                f"<w:r><w:t>Fale com {EMAIL[:4]}</w:t></w:r><w:r><w:t>{EMAIL[4:]}</w:t></w:r>"
                "</w:p></w:body></w:document>"
            ),
            "docProps/core.xml": propriedades.replace("modelo-padrao", TOKEN),
            "docProps/custom.xml": f"<Properties><property><vt:lpwstr>{CPF}</vt:lpwstr></property>"
            "<property><vt:lpwstr>ficha</vt:lpwstr></property></Properties>",
        },
    )
    achadas, _motivo = varredor.varrer_arquivo(com_valor, REGRAS)
    assert [(o.linha, o.nivel, o.tipo) for o in achadas] == [
        ("word/document.xml:1", ACHADO, varredor.TIPO_EMAIL),
        ("docProps/core.xml:1", INDICIO, varredor.TIPO_PALAVRA_LONGA),
        ("docProps/custom.xml:1", INDICIO, varredor.TIPO_CPF_POSSIVEL),
    ]


def test_trecho_importado_em_html_separa_as_celulas_e_junta_o_negrito(tmp_path):
    importado = (
        "<html><body><table><tr>"
        f"<td>ficha </td><td>{CPF[:4]}</td><td>{CPF[4:]}</td><td> fim</td>"
        f"<td>Fale com <b>{EMAIL[:4]}</b>{EMAIL[4:]}</td>"
        "</tr></table></body></html>"
    )
    documento = pacote(
        tmp_path / "importado.docx",
        {"word/document.xml": CORPO_SEM_NADA, "word/afchunk.html": importado},
    )
    achadas, _motivo = varredor.varrer_arquivo(documento, REGRAS)
    assert [(o.linha, o.tipo) for o in achadas] == [("word/afchunk.html:1", varredor.TIPO_EMAIL)]


def test_parte_que_o_varredor_nao_le_deixa_o_documento_lido_so_em_parte(tmp_path, capsys):
    com_video = pacote(
        tmp_path / "com-video.pptx",
        {
            "ppt/slides/slide1.xml": CORPO_SEM_NADA,
            "ppt/media/media1.mp4": "bytes do vídeo",
            "ppt/activeX/activeX1.bin": "bytes do controle",
            "ppt/outra/parte sem extensao": "bytes",
        },
    )
    achadas, motivo = varredor.varrer_arquivo(com_video, REGRAS)
    assert achadas == []
    assert motivo == "3 partes que o varredor não lê (.bin, .mp4, sem extensão)"

    com_macro = pacote(
        tmp_path / "com-macro.docx",
        {"word/document.xml": CORPO_SEM_NADA, "word/vbaProject.bin": "bytes da macro"},
    )
    assert varredor.varrer_arquivo(com_macro, REGRAS) == (
        [],
        "1 parte que o varredor não lê (.bin)",
    )
    assert varredor.main(["--so-achados", str(com_macro)], raiz=RAIZ) == 1
    assert "  lido só em parte: 1 arquivo" in capsys.readouterr().out


def test_partes_sem_conteudo_que_os_programas_gravam_nao_viram_nao_lido(tmp_path):
    """Os nomes vêm de documentos gravados por programas de escritório e por bibliotecas."""
    aberto = pacote(
        tmp_path / "texto.odt",
        {
            "mimetype": "application/vnd.oasis.opendocument.text",
            "content.xml": "<office:text><text:p>Texto sem nada.</text:p></office:text>",
            "manifest.rdf": "<rdf:RDF><rdf:Description/></rdf:RDF>",
            "layout-cache": "bytes da diagramação",
            "Thumbnails/thumbnail.png": "miniatura do próprio documento",
            "Configurations2/accelerator/current.xml": "",
        },
    )
    assert varredor.varrer_arquivo(aberto, REGRAS) == ([], None)

    planilha = pacote(
        tmp_path / "planilha.xlsx",
        {
            "xl/worksheets/sheet1.xml": "<worksheet><sheetData/></worksheet>",
            "xl/printerSettings/printerSettings1.bin": "bytes da impressora",
            "xl/drawings/vmlDrawing1.vml": "<xml><v:shape/></xml>",
            "xl/fonts/font1.odttf": "bytes da fonte",
            "ppt/fonts/font2.fntdata": "bytes da fonte",
            "docProps/thumbnail.jpeg": "miniatura do próprio documento",
            "_xmlsignatures/origin.sigs": "",
        },
    )
    assert varredor.varrer_arquivo(planilha, REGRAS) == ([], None)

    # A figura que o programa grava em formato próprio conta como imagem.
    com_figura = pacote(
        tmp_path / "slides.odp",
        {"content.xml": "<office:text/>", "Pictures/TablePreview1.svm": "bytes da figura"},
    )
    assert varredor.varrer_arquivo(com_figura, REGRAS) == ([], "1 imagem dentro do documento")


def test_texto_em_utf_16_e_em_utf_32_com_marca_de_ordem(tmp_path):
    for codificacao in ("utf-16", "utf-32"):
        arquivo = tmp_path / f"{codificacao}.txt"
        arquivo.write_bytes(f"Lista da turma\nCPF {CPF_PONTUADO}\n".encode(codificacao))
        achadas, motivo = varredor.varrer_arquivo(arquivo, REGRAS)
        assert motivo is None, codificacao
        assert [(o.linha, o.tipo) for o in achadas] == [(2, varredor.TIPO_CPF)], codificacao
    # Sem a marca de ordem, o varredor não adivinha a codificação: o arquivo fica como não lido.
    sem_marca = tmp_path / "sem-marca.txt"
    sem_marca.write_bytes(f"CPF {CPF_PONTUADO}\n".encode("utf-32-le"))
    assert varredor.varrer_arquivo(sem_marca, REGRAS) == ([], FORMATO_NAO_LIDO)


def test_parte_do_documento_em_utf_16_e_lida_e_a_binaria_fica_como_nao_lida(tmp_path, capsys):
    """O XML dos dois formatos de pacote pode vir em UTF-16, com a marca de ordem dos bytes."""
    corpo = (
        '<?xml version="1.0" encoding="UTF-16"?><w:document><w:body>'
        f"<w:p><w:r><w:t>Ficha: {CPF_PONTUADO}</w:t></w:r></w:p>"
        f"<w:p><w:r><w:t>senha: {VALOR_LONGO}</w:t></w:r></w:p></w:body></w:document>"
    )
    for nome, parte in (("u16.docx", "word/document.xml"), ("u16.odt", "content.xml")):
        documento = pacote(tmp_path / nome, {parte: corpo.encode("utf-16")})
        achadas, motivo = varredor.varrer_arquivo(documento, REGRAS)
        assert motivo is None, nome
        assert [(o.linha, o.nivel, o.tipo) for o in achadas] == [
            (f"{parte}:1", ACHADO, varredor.TIPO_CPF),
            (f"{parte}:2", ACHADO, varredor.TIPO_VALOR_LONGO),
        ], nome

    # Sem a marca, ou com bytes que não são texto, a parte não é lida: o documento fica lido
    # só em parte, e o que foi lido das outras partes continua valendo.
    binario = pacote(
        tmp_path / "binario.docx",
        {
            "word/document.xml": f"<w:document><w:t>Ficha: {CPF_PONTUADO}</w:t></w:document>",
            "word/sem-marca.xml": corpo.encode("utf-16-le"),
            "customXml/item1.xml": b"\x00\x01\x02 bytes que nao sao texto",
        },
    )
    achadas, motivo = varredor.varrer_arquivo(binario, REGRAS)
    assert [(o.linha, o.tipo) for o in achadas] == [("word/document.xml:1", varredor.TIPO_CPF)]
    assert motivo == "2 partes que o varredor não lê (.xml)"
    so_binario = pacote(tmp_path / "so-binario.docx", {"word/document.xml": b"\x00\x01\x02"})
    assert varredor.varrer_arquivo(so_binario, REGRAS) == (
        [],
        "1 parte que o varredor não lê (.xml)",
    )
    assert varredor.main(["--so-achados", str(so_binario)], raiz=RAIZ) == 1
    assert "  lido só em parte: 1 arquivo" in capsys.readouterr().out
    # A parte em Latin-1, sem byte nulo, continua lida, como o arquivo de texto.
    antigo = pacote(
        tmp_path / "antigo.odt",
        {"content.xml": f"<text:p>Relatório: {CPF_PONTUADO}</text:p>".encode("latin-1")},
    )
    achadas, motivo = varredor.varrer_arquivo(antigo, REGRAS)
    assert motivo is None
    assert [(o.linha, o.tipo) for o in achadas] == [("content.xml:1", varredor.TIPO_CPF)]


def test_arquivo_e_pacote_acima_do_teto_ficam_como_nao_lidos(tmp_path, monkeypatch, capsys):
    grande = escrever(tmp_path, "grande.txt", f"Contato: {EMAIL}\n" + "linha de enchimento\n" * 100)
    paragrafos = "<w:p><w:r><w:t>Texto sem nada.</w:t></w:r></w:p>" * 200
    documento = pacote(
        tmp_path / "grande.docx",
        {"word/document.xml": f"<w:document><w:body>{paragrafos}</w:body></w:document>"},
    )
    assert documento.stat().st_size < 1000 < grande.stat().st_size
    assert varredor.varrer_arquivo(documento, REGRAS) == ([], None)

    monkeypatch.setattr(varredor, "TAMANHO_MAXIMO", 1000)
    achadas, motivo = varredor.varrer_arquivo(grande, REGRAS)
    assert achadas == []
    assert "arquivo grande demais para o varredor" in motivo
    assert varredor.main(["--so-achados", str(grande)], raiz=RAIZ) == 1
    saida = capsys.readouterr().out
    assert f"{grande.as_posix()}  não lido  arquivo grande demais" in saida
    assert varredor.NADA_LIDO in saida

    # O pacote pequeno com conteúdo enorme para no teto do conteúdo descompactado.
    monkeypatch.setattr(varredor, "PACOTE_MAXIMO", 1000)
    achadas, motivo = varredor.varrer_arquivo(documento, REGRAS)
    assert achadas == []
    assert motivo == "o conteúdo do documento é grande demais para o varredor"
    assert varredor.main(["--so-achados", str(documento)], raiz=RAIZ) == 1


def test_pdf_protegido_por_senha_fica_como_nao_lido(tmp_path):
    canvas = pytest.importorskip("reportlab.pdfgen.canvas", reason="o reportlab não está instalado")
    pytest.importorskip("pypdf", reason="o pypdf não está instalado")
    protegido = tmp_path / "protegido.pdf"
    folha = canvas.Canvas(str(protegido), encrypt="abre-" + VALOR_CURTO)
    folha.drawString(72, 760, f"Contato: {EMAIL}")
    folha.save()
    assert varredor.varrer_arquivo(protegido, REGRAS) == ([], "PDF protegido por senha")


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
    "Nascimento: 05/03/1990, CEP 00000-000",
    f"Fez {PALAVRA_DE_SAUDE}, CID C50.9",
    f"DB_PASSWORD={VALOR_LONGO}",
    f"Authorization: Bearer {TOKEN}",
    f"postgres://admin:{VALOR_LONGO}@banco.interno/base",
    f"entrada aceita {TOKEN_ASSINADO}",
    '{"senha": "' + VALOR_CURTO + '"}',
    f"solto no texto: {TOKEN_HEXADECIMAL.upper()}{TOKEN}",
    f"documento {CPF_COM_ESPACOS}",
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
    VALOR_LONGO[-6:],
    VALOR_CURTO,
    TOKEN,
    TOKEN_ASSINADO,
    PARTE_DE_TOKEN_ASSINADO,
    TOKEN_HEXADECIMAL.upper(),
    "admin",
    "banco.interno",
    CPF_COM_ESPACOS,
    CELULAR,
    "91234",
    "05/03/1990",
    "00000-000",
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
    assert f"{nome}:9  achado  sensível: termo de saúde{VINCULADO}" in saida.out
    assert f"{nome}:10  achado  credencial: senha, token ou chave com valor longo" in saida.out
    assert f"{nome}:11  achado  credencial: token ou senha em cabeçalho de autorização" in saida.out
    assert f"{nome}:12  achado  credencial: endereço com usuário e senha" in saida.out
    assert f"{nome}:13  achado  credencial: token assinado (JWT)" in saida.out
    assert f"{nome}:14  indício  credencial: possível senha, token ou chave" in saida.out
    assert f"{nome}:15  indício  credencial: palavra longa com cara de token" in saida.out
    assert f"{nome}:16  achado  identificador: CPF" in saida.out
    assert "  credencial: 6 achados, 2 indícios" in saida.out
    assert "  identificador: 5 achados, 3 indícios" in saida.out
    assert "  sensível: 2 achados" in saida.out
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
    assert "docs/relato.md:1  indício  sensível: termo de saúde" in saida
    assert "docs/fora.md" not in saida
    assert EMAIL not in saida

    git(modelo, "restore", "--staged", "docs/contato.md")
    assert varredor.main(["--preparados"], raiz=modelo) == 1
    assert varredor.main(["--preparados", "--so-achados"], raiz=modelo) == 0


def test_preparados_com_nome_de_quebra_de_linha_e_com_arquivo_acima_do_teto(
    modelo, monkeypatch, capsys
):
    # O nome com quebra de linha vem antes dos outros na lista do git: se ele fosse pedido, a
    # resposta dele (duas linhas) tiraria do lugar o conteúdo dos arquivos seguintes.
    try:
        escrever(modelo, "docs/a com\nquebra.md", f"Contato: {EMAIL}\n")
    except OSError:
        pytest.skip("este sistema de arquivos não aceita quebra de linha em nome de arquivo")
    escrever(modelo, "docs/contato.md", f"Contato: {EMAIL}\n")
    escrever(modelo, "docs/grande.md", "linha de enchimento\n" * 100)
    git(modelo, "add", "docs")
    monkeypatch.setattr(varredor, "TAMANHO_MAXIMO", 1000)

    assert varredor.main(["--preparados", "--so-achados"], raiz=modelo) == 1
    saida = capsys.readouterr().out
    # O arquivo que o git não entrega pelo nome fica como não lido, e os outros são lidos certo.
    assert "quebra.md  não lido  o git não entregou o conteúdo preparado deste arquivo" in saida
    assert "docs/contato.md:1  achado  identificador: e-mail" in saida
    assert "docs/grande.md  não lido  arquivo grande demais para o varredor" in saida
    assert "  não lido: 2 arquivos" in saida


def test_excecao_do_arquivo_nao_lido_registra_a_conferencia(modelo, capsys):
    figura = modelo / "docs/figura.png"
    figura.parent.mkdir(parents=True, exist_ok=True)
    figura.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    assert varredor.main([str(figura)], raiz=modelo) == 1
    assert varredor.NADA_LIDO in capsys.readouterr().out

    escrever(
        modelo,
        "tools/excecoes/privacidade.txt",
        "docs/figura.png | diagrama sem dado de pessoa, conferido pela pessoa responsável\n",
    )
    assert varredor.main([str(figura)], raiz=modelo) == 0
    assert "Nada encontrado (1 arquivo)." in capsys.readouterr().out
    # A exceção vale para aquele arquivo: a figura vizinha continua não lida.
    outra = modelo / "docs/outra.png"
    outra.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    assert varredor.main([str(figura), str(outra)], raiz=modelo) == 1


def test_preparados_fora_de_um_repositorio_git_e_erro_de_uso(tmp_path, capsys):
    escrever(tmp_path, varredor.ARQUIVO_DE_TERMOS, "saude | febre\n")
    assert varredor.main(["--preparados"], raiz=tmp_path) == 2
    assert "repositório git" in capsys.readouterr().err


def test_caminho_pedido_e_sempre_varrido_e_as_excecoes_valem_no_arquivo_delas(modelo, capsys):
    contato = escrever(modelo, "docs/contato.md", f"Contato: {EMAIL}\n")
    ajustes = escrever(modelo, "docs/ajustes.md", f"{ATRIBUICAO}\nsenha: {VALOR_CURTO}\n")
    lista = modelo / varredor.ARQUIVO_DE_TERMOS
    gerado = escrever(modelo, "requirements.txt", f"pacote=={EMAIL}\n")

    # O arquivo gerado tem os identificadores dispensados nas verificações do repositório,
    # mas quem o pede pelo nome recebe a varredura inteira dele, como a de qualquer arquivo.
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
    # Sem exceção, a linha 2 segue como indício.
    assert varredor.main([str(contato), str(ajustes)], raiz=modelo) == 1
    assert f"{ajustes.as_posix()}:2  indício  credencial" in capsys.readouterr().out
    # A exceção da linha vale para o achado e para o indício de credencial.
    escrever(
        modelo,
        "tools/excecoes/segredos.txt",
        "docs/ajustes.md:1 | valor de demonstração\ndocs/ajustes.md:2 | valor de demonstração\n",
    )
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


def test_so_o_arquivo_de_excecoes_da_privacidade_fica_fora_da_conferencia():
    # A chave dele é `arquivo:trecho`: repete o endereço ou o número que foi aceito.
    assert varredor.fora_da_conferencia("tools/excecoes/privacidade.txt")
    for nome in (
        # A chave deste é `arquivo:linha`: valor de segredo copiado para cá é erro a acusar.
        "tools/excecoes/segredos.txt",
        "tools/excecoes/alunos.md",
        "tools/excecoes/termos.txt",
        "tools/excecoes/README.md",
        "tools/excecoes/privacidade.txt.md",
        "tools/termos-sensiveis.txt",
        ".agents/skills/proteger-dados/SKILL.md",
        ".agents/skills/proteger-dados/assets/alunos.md",
        "docs/tools/excecoes/privacidade.txt",
    ):
        assert not varredor.fora_da_conferencia(nome), nome


def test_varredura_do_repositorio_le_a_skill_a_lista_de_termos_e_a_pasta_das_excecoes(repo):
    conteudo = f"Pessoa de Teste;{CPF_PONTUADO};{EMAIL}\n{CABECALHO_DE_CHAVE}\n"
    plantados = [
        ".agents/skills/proteger-dados/assets/alunos.md",
        "tools/excecoes/alunos.md",
        "docs/alunos.md",
    ]
    for caminho in plantados:
        escrever(repo, caminho, conteudo)
    escrever(repo, varredor.ARQUIVO_DE_TERMOS, f"saude | febre\n# dúvidas com {EMAIL}\n")
    # A chave da exceção repete o endereço aceito: só por isso o arquivo dela fica de fora.
    escrever(
        repo,
        "tools/excecoes/privacidade.txt",
        f"docs/alunos.md:{EMAIL} | endereço público de atendimento\n",
    )
    escrever(repo, "tools/excecoes/segredos.txt", "docs/alunos.md:2 | chave de demonstração\n")

    resultado = varredor.varrer_repositorio(Contexto(raiz=repo))
    assert "tools/excecoes/privacidade.txt" not in resultado
    tipos_de = {nome: [d.tipo for d in deteccoes] for nome, (deteccoes, _) in resultado.items()}
    assert tipos_de["tools/excecoes/segredos.txt"] == []
    for caminho in plantados[:2]:
        assert tipos_de[caminho] == [
            varredor.TIPO_CPF,
            varredor.TIPO_EMAIL,
            varredor.TIPO_CHAVE_PRIVADA,
        ], caminho
    # A lista de termos traz os próprios termos: com o endereço, eles saem como vinculados.
    assert varredor.TIPO_EMAIL in tipos_de[varredor.ARQUIVO_DE_TERMOS]
    # No arquivo que tem exceção registrada, só fica o que a exceção não cobre.
    assert tipos_de["docs/alunos.md"] == [varredor.TIPO_CPF]

    # O valor copiado por engano para as exceções dos segredos é visto como em qualquer arquivo.
    escrever(repo, "tools/excecoes/segredos.txt", f"docs/alunos.md:2 | senha: {VALOR_LONGO}\n")
    resultado = varredor.varrer_repositorio(Contexto(raiz=repo))
    vistos = [d.tipo for d in resultado["tools/excecoes/segredos.txt"][0]]
    assert vistos == [varredor.TIPO_VALOR_LONGO]


def test_o_que_saiu_da_isencao_passa_sem_ela(capsys):
    """A skill, a lista de termos e a pasta das exceções deste repositório não têm achado."""
    caminhos = [".agents/skills/proteger-dados", varredor.ARQUIVO_DE_TERMOS, "tools/excecoes"]
    presentes = [str(RAIZ / caminho) for caminho in caminhos if (RAIZ / caminho).exists()]
    assert presentes, "nenhum dos caminhos existe: o teste não conferiu nada"
    assert varredor.main(["--so-achados", *presentes], raiz=RAIZ) == 0, capsys.readouterr().out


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


def test_dominio_de_exemplo_escrito_como_texto_vale_como_lista_de_um_item(tmp_path: Path) -> None:
    """`dominios_de_exemplo = "example.com"` vale como a lista com esse domínio só."""
    regras = varredor.carregar_regras(tmp_path, {"dominios_de_exemplo": "Example.com"})
    assert regras.dominios_de_exemplo == ("example.com",)
    with pytest.raises(varredor.ErroDeUso):
        varredor.carregar_regras(tmp_path, {"dominios_de_exemplo": 7})
