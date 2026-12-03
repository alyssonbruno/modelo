"""Varre arquivos e textos atrás de dado pessoal, sensível ou sigiloso, sem mostrar o valor.

Uso:
    uv run python tools/dados_sensiveis.py CAMINHO...     varre arquivos e pastas
    uv run python tools/dados_sensiveis.py --preparados   varre o que está preparado para o commit
    uv run python tools/dados_sensiveis.py --stdin        varre o texto da entrada padrão
    opção --so-achados: os indícios aparecem, mas não mudam o código de saída

O que faz: procura formatos e termos e responde com uma linha por ocorrência,
`arquivo:linha  nível  categoria: tipo`, e com um resumo por categoria. Nenhuma
parte do valor encontrado é impressa, nem mascarada. Para um agente, ler um
arquivo já é enviá-lo ao serviço de IA: por isso o varredor roda antes da
leitura. Não altera nenhum arquivo e não usa a rede.

Níveis: "achado" é o formato que se confere, com pouca chance de engano;
"indício" é o que pede o julgamento de uma pessoa. Categorias:

    credencial     achado   chave privada; senha, token ou chave com valor longo,
                            com ou sem aspas; token ou senha em cabeçalho de
                            autorização; token assinado (JWT); endereço com usuário
                            e senha; arquivo .env
    credencial     indício  possível senha, token ou chave; palavra longa com cara
                            de token; endereço com usuário e senha curta; arquivo
                            com nome de segredo
    identificador  achado   e-mail fora dos domínios de exemplo; CPF; cartão de pagamento
    identificador  indício  possível CPF; telefone celular; data de nascimento e CEP,
                            quando rotulados
    sensível       indício  termo de tools/termos-sensiveis.txt; código de doença rotulado
    menor          indício  termo que indica criança ou adolescente
    sigilo         indício  marca de sigilo

O termo sensível vira achado quando o mesmo arquivo traz um identificador do
nível achado: é dado sensível vinculado a uma pessoa. "Rotulado" quer dizer que
a linha, ou a primeira linha do texto (o cabeçalho de uma tabela), nomeia o
dado: "cartão", "nascimento", "CEP", "senha". Para a senha vale também a linha
escrita logo acima: o nome numa linha e o valor na seguinte.

Credencial. O varredor reconhece estes formatos:

- a atribuição a um nome que contém senha, password, passwd, passphrase, token,
  secret, segredo ou api_key, ou que tem "pass" ou "pwd" como palavra de um nome
  composto ("DB_PASS"): `nome = "valor"`, `"nome": "valor"`, `nome: valor`,
  `NOME=valor`, `export NOME=valor`, `?nome=valor` e `<nome>valor</nome>`.
  Entre aspas, é achado o valor de 12 caracteres ou mais, com letras e dígitos,
  que não é exemplo óbvio nem referência a outro lugar ("${NOME}", "$NOME").
  Sem aspas, o que vem depois do sinal pode ser código, e por isso o achado
  pede mais: os dígitos no meio das letras, como no valor que uma máquina
  sorteia. O valor de 8 a 11 caracteres e o valor sem aspas com cara de nome
  ("minha_frase_123") ficam como indício, quando o nome é de senha ou o valor
  mistura minúscula, maiúscula e dígito;
- o par dos manifestos de implantação, `name: NOME` e, na linha seguinte ou
  depois da vírgula, `value: valor`: vale como a atribuição ao NOME;
- o cabeçalho de autorização: "Bearer" e o token, e `Authorization: Basic` com o
  usuário e a senha codificados;
- o token assinado (JWT), solto no texto;
- o endereço `esquema://usuario:senha@servidor`;
- como indício, a palavra de 24 caracteres ou mais com minúscula, maiúscula e
  dígitos no meio, e a palavra com cara de senha na linha que fala de senha, na
  linha logo abaixo dela (`senha:` e o valor embaixo, o bloco `senha: |`, o
  título "Senha do painel") ou sob um cabeçalho que fala de senha;
- pelo nome do arquivo: `.env`, `.env.<algo>` e todo nome terminado em `.env`
  são achado (menos o `.env.example`); os nomes de NOMES_DE_SEGREDO (`.netrc`,
  `.npmrc`, `credentials*`, `secrets*`, `senhas*` e outros) são indício.

CPF. Com a pontuação inteira (ddd.ddd.ddd-dd) e os dois dígitos verificadores
certos, é achado em qualquer lugar. Sem a pontuação, com espaços ou com barra,
é achado quando "CPF" aparece em qualquer linha da mesma parte do arquivo (o
texto inteiro, a página do PDF, a folha da planilha) e indício ("possível CPF")
quando não aparece. Na parte que fala de CPF valem também nove ou dez dígitos:
a planilha que guarda o CPF como número come os zeros da frente.

O que continua passando, sem ocorrência nenhuma:

- nome próprio, endereço e o relato que identifica alguém pelo contexto;
- documentos que não são o CPF: RG, CNH, passaporte, CNPJ, título de eleitor,
  conta de banco; o telefone fixo; o celular escrito com os onze dígitos colados;
- o CPF de menos de onze dígitos fora de uma parte que fale de CPF, e o número
  digitado errado, que não fecha a conta dos dígitos verificadores;
- senha só de letras ou só de dígitos, senha de menos de 8 caracteres e senha
  com espaços, em qualquer formato;
- senha, token ou chave sob um nome fora da lista ("chave", "auth", "key",
  "pin", "cookie"), e "pass" ou "pwd" quando são o nome inteiro;
- o valor que traz uma marca de exemplo ("test", "example", "fake", "xxxx" e
  as outras de MARCAS_DE_EXEMPLO), mesmo que seja de verdade;
- o valor lido como referência a outro lugar: o que traz "${...}", "{...}" ou
  "<...>", o que começa por "$(" e o que começa por "$" e tem cara de nome de
  variável ("$SENHA_DO_BANCO_1"). A senha que começa por "$" só é vista quando
  tem os dígitos no meio das letras;
- o valor sem aspas que começa por "/", "./" ou "~": é lido como caminho de
  arquivo. O que tem parêntese, colchete, chave, "<" ou ">" (lido como código)
  e o que começa por sinal de comparação ou de comentário, por data ou por
  número de versão não são achado: só saem, como indício, se a palavra tiver
  cara de senha ou de token;
- a senha em texto corrido ou em tabela, longe da palavra "senha": só valem a
  linha, a linha escrita logo acima (com até uma linha em branco no meio) e a
  primeira linha do texto. Passam a segunda linha de um bloco `senha: |` e a
  tabela cujo cabeçalho não é a primeira linha nem a de cima. E, mesmo perto,
  só é indício a palavra que mistura minúscula, maiúscula e dígito e que tem os
  dígitos no meio das letras ou um sinal como "@" ("A senha é Brasil2024"
  passa; "Brasil@2024" é indício);
- o par `name:` e `value:` com outra linha escrita no meio, ou com o `value:`
  antes do `name:`;
- o token solto de menos de 24 caracteres, o que só tem minúsculas e dígitos
  (hexadecimal) ou só maiúsculas e dígitos, o que vem depois do nome de uma soma
  de conferência ("sha256=") e o que está numa sequência de mais de 512
  caracteres (é lida como arquivo embutido);
- o que está codificado, compactado ou cifrado, e o que está em imagem.

Lê texto, documentos de escritório em pacote compactado (.docx, .xlsx, .pptx,
.odt, .ods, .odp) e, com o pypdf instalado, PDF. Em PDF, a página vem no lugar
da linha. Em documento de escritório, vêm a parte interna e a linha do texto
tirado dela: são lidas as partes em XML, em HTML e em texto, em UTF-8, em
Latin-1 e, com a marca de ordem dos bytes, em UTF-16 e UTF-32. O que o varredor
não lê sai como "não lido", com o motivo: imagem e outro binário, texto em
UTF-16 ou UTF-32 sem a marca de ordem dos bytes, PDF digitalizado ou com senha,
as páginas sem texto de um PDF e, de dentro de um documento, as imagens, os
objetos embutidos e as outras partes que ele não lê (um vídeo, uma macro, uma
parte de nome de texto que não é texto). A imagem posta numa página de PDF que
tem texto ele não percebe.

O varredor ajuda, mas não substitui a leitura da pessoa. Ele não vê nomes
próprios, não entende o contexto e erra para os dois lados: acusa texto que só
fala de um tema e deixa passar o que não tem formato conhecido.

Todo caminho pedido é varrido. Numa pasta, só ficam de fora as pastas do git e
do ambiente (PASTAS_IGNORADAS). Em arquivo do próprio repositório valem as
exceções registradas em tools/excecoes/ para as verificações `privacidade` e
`segredos`, que usam este motor. Sem a lista tools/termos-sensiveis.txt, ou com
ela vazia ou ilegível, o varredor não roda: é erro de uso.

Um programa que chama uma API de IA usa `varrer_texto` antes de montar o pedido.

Códigos de saída: 0 = algo foi lido e nada foi encontrado; 1 = há achado,
indício ou arquivo que não deu para ler, no todo ou em parte, ou nenhum arquivo
foi lido (o que não foi verificado não se envia sem a pessoa conferir); 2 = erro
de uso.
"""

from __future__ import annotations

import argparse
import codecs
import html
import io
import os
import re
import string
import subprocess
import sys
import unicodedata
import zipfile
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from fnmatch import fnmatch
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.comum import (
    PASTA_EXCECOES,
    PASTA_SKILLS,
    RAIZ,
    Contexto,
    ErroDeUso,
    configuracao,
    eh_repositorio_git,
    git,
    ler_excecoes,
    lista_de_textos,
)

# --------------------------------------------------------------------------
# Vocabulário da saída
# --------------------------------------------------------------------------

ACHADO = "achado"
INDICIO = "indício"
NAO_LIDO = "não lido"

CREDENCIAL = "credencial"
IDENTIFICADOR = "identificador"
SENSIVEL = "sensível"
MENOR = "menor"
SIGILO = "sigilo"

TIPO_CHAVE_PRIVADA = "cabeçalho de chave privada"
TIPO_VALOR_LONGO = "senha, token ou chave com valor longo"
TIPO_AUTORIZACAO = "token ou senha em cabeçalho de autorização"
TIPO_TOKEN_ASSINADO = "token assinado (JWT)"
# Achado quando a senha tem cara de segredo; indício quando é curta ou só tem letras.
TIPO_ENDERECO_COM_SENHA = "endereço com usuário e senha"
TIPO_ARQUIVO_ENV = "arquivo .env"
TIPO_VALOR_DUVIDOSO = "possível senha, token ou chave"
TIPO_PALAVRA_LONGA = "palavra longa com cara de token"
TIPO_NOME_DE_SEGREDO = "arquivo com nome de segredo"
TIPO_EMAIL = "e-mail"
TIPO_CPF = "CPF"
TIPO_CPF_POSSIVEL = "possível CPF"
TIPO_CARTAO = "cartão de pagamento"
TIPO_CELULAR = "telefone celular"
TIPO_NASCIMENTO = "data de nascimento"
TIPO_CEP = "CEP"
TIPO_CID = "código de doença (CID)"
# Acrescentado ao tipo do termo sensível que está no mesmo arquivo de um identificador.
VINCULADO = ", vinculado a pessoa identificada"

ARQUIVO_DE_TERMOS = "tools/termos-sensiveis.txt"
# Categoria escrita na lista de termos -> (categoria da ocorrência, tipo da ocorrência).
CATEGORIAS_DE_TERMOS = {
    "saude": (SENSIVEL, "termo de saúde"),
    "religiao": (SENSIVEL, "termo de religião"),
    "opiniao-politica": (SENSIVEL, "termo de opinião política"),
    "filiacao-sindical": (SENSIVEL, "termo de filiação sindical"),
    "origem-racial-ou-etnica": (SENSIVEL, "termo de origem racial ou étnica"),
    "vida-sexual": (SENSIVEL, "termo de vida sexual"),
    "genetica-ou-biometria": (SENSIVEL, "termo de dado genético ou biométrico"),
    "menor": (MENOR, "termo de criança ou adolescente"),
    "sigilo": (SIGILO, "marca de sigilo"),
}

# --------------------------------------------------------------------------
# Limites e listas do motor
# --------------------------------------------------------------------------

# Abaixo disto o valor é curto demais para ser chave ou token de serviço.
TAMANHO_MINIMO = 12
# Daqui até TAMANHO_MINIMO, o valor é curto demais para ser achado e fica como indício.
# Vale também como o mínimo da senha achada num endereço, em que o formato não deixa dúvida.
TAMANHO_CURTO = 8
# Tamanho mínimo do token que vem depois de "Bearer" sem o nome do cabeçalho antes.
TAMANHO_DO_TOKEN = 20
# Tamanho mínimo da palavra solta, sem nome por perto, que vira indício de token.
TAMANHO_DA_PALAVRA_LONGA = 24
# Com menos trocas entre letra e dígito que isto, o valor parece um nome com versão
# ("servico_v2", "certificado-2024"), e não um valor sorteado por uma máquina.
TROCAS_DE_VALOR_SORTEADO = 3
# Sinais que, numa palavra solta, dão a ela cara de senha escolhida por uma pessoa.
SINAIS_DE_SENHA = "!@#$%&*?^"
# Acima disto, a sequência de letras e dígitos é um arquivo embutido no texto (uma imagem,
# uma fonte), e não um token: as palavras longas de dentro dela não viram indício.
SEQUENCIA_MAXIMA = 512
# Pedaços que denunciam um valor de exemplo (comparados em minúsculas).
MARCAS_DE_EXEMPLO = (
    "exemplo",
    "example",
    "placeholder",
    "troque",
    "changeme",
    "ficticio",
    "fictício",
    "fake",
    "dummy",
    "test",
    "xxxx",
    "****",
    "....",
    "seu-",
    "sua-",
    "seu_",
    "sua_",
    "your-",
    "your_",
)
# Com menos caracteres diferentes que isto, o valor é enchimento ("000000000000").
VARIEDADE_MINIMA = 4

ARQUIVO_DE_AMBIENTE = ".env"
ARQUIVO_DE_AMBIENTE_DE_EXEMPLO = ".env.example"
# Nomes de arquivo que costumam guardar credencial: viram indício pelo nome. São padrões do
# `fnmatch`, comparados com o nome em minúsculas. Os de configuração são os que os programas
# de linha de comando leem na pasta da pessoa.
NOMES_DE_SEGREDO = (
    ".envrc",
    ".netrc",
    "_netrc",
    ".npmrc",
    ".pypirc",
    ".pgpass",
    ".htpasswd",
    ".git-credentials",
    "credentials*",
    "credenciais*",
    "secrets*",
    "senhas*",
    "passwords*",
)
# Senhas que só enfeitam o exemplo de um endereço ("https://usuario:senha@servidor").
SENHAS_DE_ENFEITE = frozenset(
    {"senha", "password", "passwd", "pass", "pwd", "secret", "segredo", "token", "chave", "key"}
)

# Documentos de escritório que são um pacote compactado de arquivos XML.
DOCUMENTOS_DE_ESCRITORIO = (".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp")
# Acima disto o arquivo não é lido: o varredor carrega o conteúdo inteiro na memória.
TAMANHO_MAXIMO = 50 * 1024 * 1024
# Teto do conteúdo descompactado de um documento de escritório (um pacote pequeno
# pode esconder um conteúdo enorme).
PACOTE_MAXIMO = 100 * 1024 * 1024
# Pastas que a varredura de uma pasta pula: o git e o que se recria.
PASTAS_IGNORADAS = (".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache")
# Quantas linhas a saída mostra de cada tipo em cada arquivo, antes de resumir o resto.
LINHAS_POR_TIPO = 5
# Quantos números de página a mensagem lista antes de cortar.
NUMEROS_NA_MENSAGEM = 20
# Partes de um documento de escritório que o varredor lê. As de marcas (XML e HTML) têm as
# marcas tiradas. As de texto são lidas como estão, e as de ligações (`.rels`) também: nelas
# o endereço do link está num atributo. O trecho importado de outro arquivo
# (`word/afchunk.*`) vem numa destas.
PARTES_DE_PAGINA = (".htm", ".html", ".xhtml", ".mht", ".mhtml")
PARTES_COM_MARCAS = (".xml", ".vml", ".rdf", *PARTES_DE_PAGINA)
PARTES_DE_TEXTO = (".rels", ".txt", ".json", ".csv", ".rtf", ".md")
# Partes que os programas de escritório gravam e que não trazem conteúdo do documento: o tipo
# do pacote, a memória da diagramação, as definições da impressora e as fontes. São padrões
# do `fnmatch` para o nome da parte, sem a pasta, em minúsculas. Toda outra parte que o
# varredor não lê deixa o documento como lido só em parte.
PARTES_SEM_CONTEUDO = (
    "mimetype",
    "layout-cache",
    "printersettings*.bin",
    "*.odttf",
    "*.fntdata",
    "*.ttf",
    "*.otf",
)
# Imagens que um documento de escritório pode trazer dentro: o varredor não as lê.
IMAGENS = (
    ".png",
    ".jpg",
    ".jpeg",
    ".jfif",
    ".gif",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
    ".svg",
    ".emf",
    ".wmf",
    ".ico",
    ".heic",
    ".svm",
)

# Arquivos que as verificações do repositório não conferem. Só entra aqui o arquivo de
# exceções cuja chave repete o trecho aceito: em privacidade.txt, a chave é `arquivo:trecho`,
# com o endereço ou o número que pode ficar. O arquivo de exceções dos segredos não entra: a
# chave dele é `arquivo:linha`, e um valor copiado para lá é erro que a verificação tem de
# ver. Pedido pelo nome na linha de comando, o arquivo daqui é varrido como qualquer outro.
FORA_DA_CONFERENCIA = (f"{PASTA_EXCECOES}/privacidade.txt",)
# Gerados a partir das dependências: trazem só nomes de pacotes, e nenhum identificador.
ARQUIVOS_GERADOS = ("uv.lock", "requirements*.txt")

FORMATO_NAO_LIDO = "formato que o varredor não lê"

# --------------------------------------------------------------------------
# Expressões dos formatos
# --------------------------------------------------------------------------


def _ou_mais(minimo: int) -> str:
    """Quantificador de expressão regular: `minimo` ou mais, lidos de uma vez só."""
    return "{" + str(minimo) + ",}+"


_RE_CHAVE_PRIVADA = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")

# Pedaço que faz de um nome um nome de credencial. "pass" e "pwd" só valem como palavra de um
# nome composto ("DB_PASS", "--pass"): sozinhos são a pasta atual do terminal e o resultado de
# um teste, e dentro de outra palavra ("passo", "bypass") não querem dizer senha.
_NOME_DE_CREDENCIAL = (
    r"(?:senha|password|passwd|passphrase|token|secret|segredo|api[_-]?key"
    r"|(?<=[_-])(?:pass|pwd)(?![A-Za-z0-9])|(?<![A-Za-z0-9])(?:pass|pwd)(?=[_-]))"
)
# O nome que é de senha: nele, o valor que uma pessoa escolhe (palavras e um número) conta.
_RE_NOME_DE_SENHA = re.compile(
    r"senha|passw|passphrase|(?<![A-Za-z0-9])(?:pass|pwd)(?![A-Za-z0-9])", re.IGNORECASE
)
# nome = "valor", nome: "valor", "nome": "valor", ["nome"] = "valor" e nome: tipo = "valor",
# tudo na mesma linha, e as mesmas formas com o valor sem aspas (`NOME=valor`, `nome: valor`,
# `export NOME=valor`, `?nome=valor`). O nome começa em início de palavra e é lido de uma vez
# só (`++`), para a busca seguir linear num arquivo de uma linha só, como os gerados e os
# minificados. Sem aspas, o valor vai até o espaço e não começa por sinal de comparação
# ("=="), de comentário ("#") nem de marca ("<").
_RE_ATRIBUICAO = re.compile(
    r"""
    (?<![A-Za-z0-9_-])
    (?= [A-Za-z0-9_-]*? """
    + _NOME_DE_CREDENCIAL
    + r""" )
    (?P<nome> [A-Za-z0-9_-]++ )
    ["']? [ \t]* (?: \] [ \t]* )?
    (?: : [ \t]* [A-Za-z_][A-Za-z0-9_.\[\]|, ]* = | [:=] )
    [ \t]*
    (?: (?P<aspa>["']) (?P<valor> [^"'\s]++ ) (?P=aspa)
      | (?P<solto> [^\s"'`=<>~!&|\#] [^\s"'`]*+ )
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)
# O par dos manifestos de implantação: `name: NOME` numa linha e `value: valor` na seguinte,
# ou os dois na mesma linha, separados por vírgula. Vale como a atribuição ao NOME. As duas
# chaves são minúsculas, e o nome e os espaços são lidos de uma vez só (`++`, `*+`), para a
# busca seguir linear.
_RE_PAR_DE_NOME_E_VALOR = re.compile(
    r"""
    (?<![A-Za-z0-9_-]) name ["']? [ \t]*+ : [ \t]*+ ["']?
    (?= [A-Za-z0-9_.-]*? (?i: """
    + _NOME_DE_CREDENCIAL
    + r""" ) )
    (?P<nome> [A-Za-z0-9_.-]++ ) ["']?
    [ \t]*+ ,? [ \t]*+ (?: \r?\n [ \t]*+ )?
    (?P<chave> ["']? value ["']? [ \t]*+ : ) [ \t]*+
    (?: (?P<aspa>["']) (?P<valor> [^"'\s]++ ) (?P=aspa)
      | (?P<solto> [^\s"'`=<>~!&|\#] [^\s"'`]*+ )
    )
    """,
    re.VERBOSE,
)
# <nome>valor</nome>, em arquivo de configuração escrito em XML.
_RE_ELEMENTO = re.compile(
    r"<(?=[A-Za-z0-9_.:-]*?"
    + _NOME_DE_CREDENCIAL
    + r")(?P<nome>[A-Za-z0-9_.:-]++)>[ \t]*(?P<valor>[^<>\s]++)[ \t]*</",
    re.IGNORECASE,
)
# O cabeçalho `Authorization` de um pedido: "Bearer" e o token, com ou sem o nome do
# cabeçalho antes, e "Basic" com o usuário e a senha codificados, só depois do nome dele
# ("basic" solto é palavra comum).
_RE_AUTORIZACAO = re.compile(
    r"(?<![A-Za-z0-9_-])(?:bearer[ \t]++(?P<portador>[A-Za-z0-9._~+/=-]"
    + _ou_mais(TAMANHO_DO_TOKEN)
    + r")|authorization[\"']?[ \t]*[:=][ \t]*[\"']?basic[ \t]++(?P<basico>[A-Za-z0-9+/=_-]"
    + _ou_mais(TAMANHO_MINIMO)
    + r"))",
    re.IGNORECASE,
)
# esquema://usuario:senha@servidor. A busca parte do "://", e cada pedaço é lido de uma vez.
_RE_ENDERECO_COM_SENHA = re.compile(
    r"://(?P<usuario>[A-Za-z0-9._~%+-]*+):(?P<senha>[^\s/@\"'`<>]++)@"
)
# Token assinado: três partes separadas por ponto, as duas primeiras começadas por "eyJ", que
# é como fica o começo de um objeto depois de codificado.
_RE_TOKEN_ASSINADO = re.compile(
    r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}+\.eyJ[A-Za-z0-9_-]{8,}+\.[A-Za-z0-9_-]{8,}+"
)
# Palavra longa, só de letras, dígitos, "_" e "-": candidata a token solto no texto.
_RE_PALAVRA_LONGA = re.compile(
    r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]" + _ou_mais(TAMANHO_DA_PALAVRA_LONGA)
)
# O que tem palavra longa e não é token: a soma de conferência, que vem depois do nome do
# algoritmo ("sha256=", "sha512-", "h1:"), e a sequência comprida demais, que é um arquivo
# embutido. As duas buscas partem do começo da sequência, para o custo seguir linear.
_RE_SOMA_DE_CONFERENCIA = re.compile(
    r"(?<![A-Za-z0-9])(?:sha-?\d{1,3}|md5|h1)[-=:][A-Za-z0-9+/=_-]{16,}+", re.IGNORECASE
)
_RE_SEQUENCIA_LONGA = re.compile(
    r"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/=_-]" + _ou_mais(SEQUENCIA_MAXIMA + 1)
)
# Caminho de código, como `modulo.Classe.funcao`: nomes ligados por ponto.
_RE_CAMINHO_DE_CODIGO = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")
# Palavra solta, candidata a senha na linha que fala de senha. Os sinais de atribuição
# separam: o que vem depois de ":" ou "=" já foi conferido como atribuição.
_RE_PALAVRA_SOLTA = re.compile(r"[^\s\"'`<>()\[\]{},;|=:]" + _ou_mais(TAMANHO_CURTO))
# Referência a um valor guardado em outro lugar, em vez do valor. O "$" seguido de um nome
# ("$NOME", "$1") é conferido à parte, em `_exemplo_ou_referencia`: a senha também pode
# começar por "$".
_RE_REFERENCIA = re.compile(r"^\$[{(]|\{[^{}]*\}|<[^<>]*>|%\([^()]*\)|^[A-Za-z][A-Za-z0-9+.-]*://")
# Sem aspas, o que vem depois do sinal pode não ser um valor: uma chamada ou um índice de
# código, um caminho de arquivo, uma data ou uma versão.
_RE_EXPRESSAO = re.compile(r"[()\[\]{}<>]")
_RE_CAMINHO = re.compile(r"^(?:[/\\~]|\.{1,2}[/\\]|[A-Za-z]:[/\\])|[/\\][^/\\]*\.[A-Za-z0-9]{1,5}$")
_RE_DATA_OU_VERSAO = re.compile(r"\d{4}-\d{2}-\d{2}|v?\d+(?:\.\d+)+")

# O domínio se acha a partir do "@"; a parte de antes se lê de trás para a frente.
# Assim uma linha muito longa sem "@" não custa nada.
_RE_DOMINIO = re.compile(r"@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})")
_LETRAS_DO_USUARIO = frozenset(string.ascii_letters + string.digits + "._%+-")
_USUARIO_MAX = 64  # tamanho máximo da parte de antes do "@" num endereço
# "git@servidor" é o usuário de conexão dos serviços de hospedagem: não identifica uma pessoa.
_USUARIOS_DE_SERVICO = frozenset({"git"})

# Onze dígitos, com ou sem a pontuação do CPF: os grupos podem vir separados por ponto ou
# por espaço, e os dois últimos por hífen ou barra, com espaços em volta. Com a pontuação
# inteira é achado; sem ela, é achado na parte rotulada e indício fora dela. Os espaços são
# lidos de uma vez só (`*+`): com nove dígitos e uma linha de espaços, a busca repartia os
# espaços entre os dois trechos de todos os jeitos, e o custo era o quadrado do tamanho.
_RE_CPF = re.compile(r"(?<![\d.])\d{3}[ .]?\d{3}[ .]?\d{3}[ \t]*+[-/]?[ \t]*+\d{2}(?!\d)")
_RE_CPF_PONTUADO = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
# Nove ou dez dígitos: o CPF que perdeu os zeros da frente ao ser guardado como número numa
# planilha. Só vale na parte rotulada.
_RE_CPF_SEM_ZEROS = re.compile(r"(?<![\d.,/-])\d{9,10}(?![\d.,/-])")
# Dezesseis dígitos em quatro grupos, que não sejam pedaço de uma sequência maior.
_RE_CARTAO_EM_GRUPOS = re.compile(r"(?<![\d-])(?<!\d )\d{4}([ -])\d{4}\1\d{4}\1\d{4}(?!\1?\d)")
# De 13 a 19 dígitos, juntos ou em grupos: só vale como cartão quando rotulado.
_RE_NUMERO_LONGO = re.compile(r"(?<![\d-])(?<!\d )\d(?:[ -]?\d){12,18}(?![ -]?\d)")
# DDD (com ou sem o zero na frente) e nove dígitos começados por 9, que pode vir separado,
# com alguma pontuação ou com o código do país.
_RE_CELULAR = re.compile(
    r"(?<![\d.,/-])(?:\+55[ .-]?)?(?:\(0?[1-9]{2}\)|0?[1-9]{2})[ .-]?"
    r"9[ .-]?\d{4}[ .-]?\d{4}(?![.,/-]?\d)"
)
_RE_DATA = re.compile(
    r"(?<![\d/.-])(?:\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2})(?![\d/.-])"
    r"|(?<!\d)\d{1,2}º?\s+de\s+[A-Za-zçÇ]+\s+de\s+\d{4}(?!\d)"
)
_RE_CEP = re.compile(r"(?<![\d.-])(?:\d{5}-?\d{3}|\d{2}\.\d{3}-\d{3})(?![\d-])")
# "CID" seguido do código: uma letra, dois dígitos e, às vezes, a subcategoria. Os espaços
# são lidos de uma vez só (`*+`): com "CID" e uma linha de espaços, a busca voltava atrás em
# cada um deles, e o custo era o quadrado do tamanho.
_RE_CID = re.compile(
    r"(?<![a-z])cid(?:[- ]?1[01])?\s*+(?:[:.-]\s*+)?[a-z]\d{2}(?:\.\d{1,2})?(?![a-z0-9])"
)

_RE_ROTULO_CPF = re.compile(r"(?<![a-z])cpf(?![a-z])", re.IGNORECASE)
_RE_ROTULO_CARTAO = re.compile(r"(?<![a-z])(?:cart[aã]o|cart[oõ]es|cards?)(?![a-z])", re.IGNORECASE)
_RE_ROTULO_NASCIMENTO = re.compile(
    r"(?<![a-z])(?:nasc(?:imento|id[oa]s?|eu)?|dn)(?![a-z0-9])", re.IGNORECASE
)
_RE_ROTULO_CEP = re.compile(r"(?<![a-z])cep(?![a-z])", re.IGNORECASE)
_RE_ROTULO_SENHA = re.compile(
    r"(?<![a-z])(?:senhas?|passwords?|passwd|passphrase|tokens?|secrets?|segredos?"
    r"|api[ _-]?keys?|credencia(?:l|is)|credentials?)(?![a-z])",
    re.IGNORECASE,
)

_RE_QUEBRA = re.compile(r"\n")
_RE_PRIMEIRA_LINHA = re.compile(r"\S[^\n]*")
_RE_ACENTOS = re.compile(r"[̀-ͯ]")
_RE_PALAVRA = re.compile(r"[a-z0-9]+")
# Quanto da linha, antes e depois do valor, se lê atrás do rótulo.
_JANELA_ANTES = 300
_JANELA_DEPOIS = 100
# Quantas linhas em branco podem ficar entre o rótulo e a palavra da linha de baixo.
_LINHAS_EM_BRANCO = 1

# --------------------------------------------------------------------------
# Tipos
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Ocorrencia:
    """O que o varredor encontrou: o lugar, o nível, a categoria e o tipo. Nunca o valor.

    `linha` é o número da linha. Em PDF, é o texto "página N". Em documento de
    escritório, é a parte interna e a linha do texto tirado dela.
    """

    arquivo: str
    linha: int | str | None
    nivel: str
    categoria: str
    tipo: str

    def onde(self) -> str:
        if self.linha is None or self.linha == "":
            return self.arquivo
        return f"{self.arquivo}:{self.linha}" if self.arquivo else str(self.linha)


class Deteccao(NamedTuple):
    """Ocorrência ainda com o trecho encontrado, para uso das verificações.

    O `trecho` serve só para casar a chave de uma exceção (`arquivo:trecho`).
    Ele fica vazio nas credenciais e nunca vai para a saída.
    """

    local: int | str | None
    nivel: str
    categoria: str
    tipo: str
    trecho: str = ""


class Parte(NamedTuple):
    """Um pedaço de texto de um arquivo e o rótulo do lugar dele.

    Arquivo de texto tem uma parte só, sem rótulo. PDF tem uma por página, e o
    rótulo ("página N") fica no lugar da linha. Documento de escritório tem uma
    por parte interna, e a linha do texto tirado dela vem depois do rótulo.
    """

    rotulo: str | None
    texto: str
    com_linha: bool = True


class Leitura(NamedTuple):
    """O texto tirado de um arquivo: as partes, o que ficou sem ler e se algo foi lido."""

    partes: list[Parte]
    motivo: str | None
    lido: bool = True


class Resultado(NamedTuple):
    """A varredura de um arquivo: as ocorrências e o que ficou sem ler.

    `motivo` diz o que não foi lido, no todo ou em parte. `lido` é falso quando
    nada do arquivo foi lido.
    """

    nome: str
    ocorrencias: list[Ocorrencia]
    motivo: str | None
    lido: bool = True


class Excecoes(NamedTuple):
    """As exceções das duas verificações que usam o motor (chave -> motivo)."""

    privacidade: dict[str, str]
    segredos: dict[str, str]


class Regras:
    """O que muda de um repositório para outro: os domínios de exemplo e os termos."""

    def __init__(
        self,
        dominios_de_exemplo: tuple[str, ...] | list[str] = (),
        termos: dict[tuple[str, ...], str] | None = None,
        problemas: list[tuple[int, str]] | None = None,
    ) -> None:
        self.dominios_de_exemplo = tuple(str(dominio).lower() for dominio in dominios_de_exemplo)
        # Palavras do termo, já sem acento e em minúsculas -> categoria escrita na lista.
        self.termos = dict(termos or {})
        # Linhas da lista que não valem, como pares (número da linha, o que está errado).
        self.problemas = list(problemas or [])
        self._por_primeira: dict[str, list[tuple[str, ...]]] = {}
        for palavras in sorted(self.termos, key=len, reverse=True):
            self._por_primeira.setdefault(palavras[0], []).append(palavras)

    def candidatos(self, palavra: str) -> list[tuple[str, ...]]:
        """Termos que começam pela palavra, os mais longos primeiro."""
        return self._por_primeira.get(palavra, [])


# --------------------------------------------------------------------------
# Regras: domínios de exemplo e lista de termos
# --------------------------------------------------------------------------


def dobrar(texto: str) -> str:
    """Texto em minúsculas e sem acentos, com as mesmas quebras de linha."""
    return _RE_ACENTOS.sub("", unicodedata.normalize("NFD", texto.lower()))


def ler_termos(arquivo: Path) -> tuple[dict[tuple[str, ...], str], list[tuple[int, str]]]:
    """Lê a lista de termos: devolve (palavras do termo -> categoria, linhas com problema).

    Cada linha útil é `categoria | termo`. Linhas vazias e as que começam com
    "#" são ignoradas. Arquivo ausente é lista vazia. O arquivo que não dá para
    ler é um problema da linha 0.
    """
    termos: dict[tuple[str, ...], str] = {}
    problemas: list[tuple[int, str]] = []
    if not arquivo.is_file():
        return termos, problemas
    try:
        texto = arquivo.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as erro:
        return termos, [(0, f"não deu para ler o arquivo como texto UTF-8 ({type(erro).__name__})")]
    for numero, linha in enumerate(texto.split("\n"), start=1):
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        categoria, separador, termo = (parte.strip() for parte in linha.partition("|"))
        palavras = tuple(_RE_PALAVRA.findall(dobrar(termo)))
        if not separador or not palavras:
            problemas.append((numero, "a linha não está no formato `categoria | termo`"))
        elif categoria not in CATEGORIAS_DE_TERMOS:
            conhecidas = ", ".join(CATEGORIAS_DE_TERMOS)
            problemas.append((numero, f"categoria desconhecida; as que existem: {conhecidas}"))
        else:
            termos[palavras] = categoria
    return termos, problemas


def carregar_regras(raiz: Path = RAIZ, config: dict[str, object] | None = None) -> Regras:
    """Regras de um repositório: `dominios_de_exemplo` da configuração e a lista de termos."""
    config = config if config is not None else configuracao(raiz)
    termos, problemas = ler_termos(raiz / ARQUIVO_DE_TERMOS)
    return Regras(lista_de_textos(config, "dominios_de_exemplo"), termos, problemas)


def regras_conferidas(raiz: Path = RAIZ) -> Regras:
    """Regras para varrer de verdade. Lista de termos ausente, ilegível ou vazia é erro de uso.

    O varredor não segue sem a lista nem com meia lista: quem lê "nada
    encontrado" contaria com termos que não foram procurados.
    """
    lista = raiz / ARQUIVO_DE_TERMOS
    formato = "Cada linha dela é `categoria | termo`"
    if not lista.is_file():
        raise ErroDeUso(
            f"falta a lista de termos, esperada em {lista}. Sem ela o varredor não procura "
            f"termo sensível, de menor nem de sigilo. Restaure o arquivo. {formato}"
        )
    regras = carregar_regras(raiz)
    if regras.problemas:
        problemas = "; ".join(
            f"linha {numero}: {problema}" if numero else problema
            for numero, problema in regras.problemas
        )
        raise ErroDeUso(f"a lista de termos em {lista} não vale ({problemas}). Corrija a lista")
    if not regras.termos:
        raise ErroDeUso(
            f"a lista de termos em {lista} não tem nenhum termo. Sem termos o varredor não "
            f"procura termo sensível, de menor nem de sigilo. Restaure a lista. {formato}"
        )
    return regras


@lru_cache(maxsize=1)
def regras_deste_repositorio() -> Regras:
    """Regras do repositório em que este arquivo está, lidas uma vez só."""
    return regras_conferidas(RAIZ)


def ler_as_excecoes(raiz: Path = RAIZ) -> Excecoes:
    """Exceções válidas das verificações `privacidade` e `segredos`."""
    pasta = raiz / PASTA_EXCECOES
    return Excecoes(
        privacidade=ler_excecoes(pasta / "privacidade.txt")[0],
        segredos=ler_excecoes(pasta / "segredos.txt")[0],
    )


# --------------------------------------------------------------------------
# Conferência de cada formato
# --------------------------------------------------------------------------


def _exemplo_ou_referencia(valor: str) -> bool:
    """Diz se o valor é exemplo óbvio ou aponta um valor guardado em outro lugar.

    O que começa por "$" é o nome de uma variável ("$SENHA_DO_BANCO", "$1"),
    menos quando o resto tem os dígitos no meio das letras, como o valor que
    uma máquina sorteia: aí é a própria senha, que começa por "$".
    """
    if _RE_REFERENCIA.search(valor) or (valor.startswith("$") and not _sorteado(valor)):
        return True
    minusculo = valor.lower()
    return any(marca in minusculo for marca in MARCAS_DE_EXEMPLO)


def parece_segredo(valor: str, minimo: int = TAMANHO_MINIMO) -> bool:
    """Diz se um valor tem cara de segredo de verdade.

    Tem de ter o tamanho mínimo, misturar letras e dígitos e não ser exemplo
    óbvio: marca de exemplo, enchimento ou referência a um valor guardado em
    outro lugar.
    """
    if len(valor) < minimo or len(set(valor)) < VARIEDADE_MINIMA:
        return False
    if _exemplo_ou_referencia(valor):
        return False
    return any(c.isalpha() for c in valor) and any(c.isdigit() for c in valor)


def _trocas(valor: str) -> int:
    """Quantas vezes o valor passa de letra a dígito, ou de dígito a letra, sem nada no meio."""
    return sum(
        1
        for antes, depois in pairwise(valor)
        if antes.isalnum() and depois.isalnum() and antes.isdigit() != depois.isdigit()
    )


def _sorteado(valor: str) -> bool:
    """Diz se os dígitos vêm no meio das letras, como no valor que uma máquina sorteia.

    O nome com versão ("servico_v2", "certificado-tls-2024") tem os dígitos num
    canto só e fica de fora.
    """
    return _trocas(valor) >= TROCAS_DE_VALOR_SORTEADO


def _tres_classes(valor: str) -> bool:
    """Diz se o valor mistura letra minúscula, letra maiúscula e dígito."""
    return (
        any(c.islower() for c in valor)
        and any(c.isupper() for c in valor)
        and any(c.isdigit() for c in valor)
    )


def _nivel_da_atribuicao(nome: str, valor: str, com_aspas: bool) -> str | None:
    """Nível do valor atribuído a um nome de credencial: achado, indício ou None.

    Entre aspas, o valor longo com cara de segredo é achado. Sem aspas, o que
    vem depois do sinal pode ser código, caminho, data ou versão, e nada disso
    é credencial. O que sobra só é achado quando é longo e sorteado; o nome com
    versão, que pode ser o de uma variável, não é. Abaixo do achado fica o
    indício: o valor curto e o valor longo sem cara de sorteado, quando o nome
    é de senha ou o valor mistura minúscula, maiúscula e dígito.
    """
    if com_aspas:
        if parece_segredo(valor):
            return ACHADO
    else:
        valor = valor.rstrip(",;")
        if (
            _RE_EXPRESSAO.search(valor)
            or _RE_CAMINHO.search(valor)
            or _RE_DATA_OU_VERSAO.match(valor)
        ):
            return None
        if parece_segredo(valor) and _sorteado(valor):
            return ACHADO
    if not parece_segredo(valor, TAMANHO_CURTO):
        return None
    if _RE_NOME_DE_SENHA.search(nome) or _tres_classes(valor):
        return INDICIO
    return None


def _nivel_da_senha_do_endereco(senha: str) -> str | None:
    """Nível da senha de um endereço `esquema://usuario:senha@servidor`."""
    if len(senha) < 3 or senha.lower() in SENHAS_DE_ENFEITE or _exemplo_ou_referencia(senha):
        return None
    return ACHADO if parece_segredo(senha, TAMANHO_CURTO) else INDICIO


def _cara_de_token(palavra: str) -> bool:
    """Diz se a palavra longa e solta parece um token: três classes de letra e sorteada."""
    return (
        _tres_classes(palavra)
        and _sorteado(palavra)
        and parece_segredo(palavra, TAMANHO_DA_PALAVRA_LONGA)
    )


def _cara_de_senha(palavra: str) -> bool:
    """Diz se a palavra solta parece uma senha, para a linha que fala de senha.

    Pede minúscula, maiúscula e dígito, e mais um sinal de que não é nome de
    coisa: os dígitos no meio das letras ou um caractere como "@" e "#".
    """
    # A conta mais barata vem primeiro: quase toda palavra de um texto para nela.
    if not _tres_classes(palavra) or not parece_segredo(palavra, TAMANHO_CURTO):
        return False
    if "/" in palavra or "\\" in palavra or _RE_CAMINHO_DE_CODIGO.fullmatch(palavra):
        return False  # pedaço de caminho de arquivo, de endereço ou de código
    return _sorteado(palavra) or any(sinal in palavra for sinal in SINAIS_DE_SENHA)


def _nome_do_arquivo(nome: str) -> str:
    return nome.replace("\\", "/").rsplit("/", 1)[-1].lower()


def arquivo_de_ambiente(nome: str) -> bool:
    """Diz se o nome é de arquivo de ambiente, que costuma guardar segredos.

    Vale `.env`, `.env.<algo>` e todo nome terminado em `.env`, sem diferenciar
    maiúsculas. O `.env.example` fica de fora: leva só nomes e valores fictícios.
    """
    nome = _nome_do_arquivo(nome)
    if nome == ARQUIVO_DE_AMBIENTE_DE_EXEMPLO:
        return False
    return nome.endswith(ARQUIVO_DE_AMBIENTE) or nome.startswith(ARQUIVO_DE_AMBIENTE + ".")


def nome_de_segredo(nome: str) -> bool:
    """Diz se o nome do arquivo é dos que costumam guardar credencial (NOMES_DE_SEGREDO)."""
    nome = _nome_do_arquivo(nome)
    return any(fnmatch(nome, padrao) for padrao in NOMES_DE_SEGREDO)


def dominio_de_exemplo(dominio: str, aceitos: tuple[str, ...] | list[str]) -> bool:
    """Diz se o domínio é um dos reservados para exemplos.

    Um item que começa com "." vale como terminação; os outros valem para o
    domínio e para os subdomínios dele.
    """
    dominio = dominio.lower()
    for aceito in aceitos:
        aceito = aceito.lower()
        if aceito.startswith("."):
            if dominio.endswith(aceito):
                return True
        elif dominio == aceito or dominio.endswith("." + aceito):
            return True
    return False


def cpf_valido(digitos: str) -> bool:
    """Diz se os onze dígitos têm os dois dígitos verificadores certos.

    Sequência de um dígito só ("00000000000") fecha a conta e não é CPF.
    """
    if len(digitos) != 11 or not digitos.isdigit() or len(set(digitos)) == 1:
        return False
    numeros = [int(digito) for digito in digitos]
    for tamanho in (9, 10):
        pesos = range(tamanho + 1, 1, -1)
        soma = sum(numero * peso for numero, peso in zip(numeros, pesos, strict=False))
        if soma * 10 % 11 % 10 != numeros[tamanho]:
            return False
    return True


def soma_de_cartao_confere(digitos: str) -> bool:
    """Diz se a sequência passa na soma de verificação dos cartões de pagamento.

    É a conta de módulo 10. O nome do algoritmo está no CREDITOS.md.
    """
    if not digitos.isdigit():
        return False
    soma = 0
    for posicao, digito in enumerate(reversed(digitos)):
        numero = int(digito)
        if posicao % 2 == 1:
            numero = numero * 2 - 9 if numero > 4 else numero * 2
        soma += numero
    return soma % 10 == 0


def _so_digitos(texto: str) -> str:
    return "".join(caractere for caractere in texto if caractere.isdigit())


class _Texto:
    """Um texto com a linha de cada posição e a conferência dos rótulos."""

    def __init__(self, texto: str) -> None:
        self.texto = texto
        self._inicios: list[int] | None = None
        primeira = _RE_PRIMEIRA_LINHA.search(texto)
        self.cabecalho = primeira.group(0)[: _JANELA_ANTES + _JANELA_DEPOIS] if primeira else ""
        # O que já se conferiu do cabeçalho e da linha de cima: a resposta é a mesma para
        # todas as palavras da linha, e numa linha cheia delas a conta se repetia.
        self._no_cabecalho: dict[re.Pattern[str], bool] = {}
        self._em_cima: dict[tuple[int, re.Pattern[str]], bool] = {}

    def _linhas(self) -> list[int]:
        if self._inicios is None:
            self._inicios = [0, *(achou.end() for achou in _RE_QUEBRA.finditer(self.texto))]
        return self._inicios

    def numero(self, posicao: int) -> int:
        return bisect_right(self._linhas(), posicao)

    def rotulada(
        self, inicio: int, fim: int, rotulo: re.Pattern[str], de_cima: bool = False
    ) -> bool:
        """Diz se a linha do valor, ou a primeira linha do texto, traz o rótulo.

        Com `de_cima`, vale também o rótulo na linha escrita logo acima: o
        nome numa linha e o valor na seguinte.
        """
        inicios = self._linhas()
        indice = bisect_right(inicios, inicio) - 1
        fim_da_linha = inicios[indice + 1] - 1 if indice + 1 < len(inicios) else len(self.texto)
        de = max(inicios[indice], inicio - _JANELA_ANTES)
        ate = min(fim_da_linha, fim + _JANELA_DEPOIS)
        if rotulo.search(self.texto, de, ate):
            return True
        if rotulo not in self._no_cabecalho:
            self._no_cabecalho[rotulo] = bool(rotulo.search(self.cabecalho))
        if self._no_cabecalho[rotulo]:
            return True
        if not de_cima:
            return False
        if (indice, rotulo) not in self._em_cima:
            self._em_cima[indice, rotulo] = self._rotulada_em_cima(indice, rotulo)
        return self._em_cima[indice, rotulo]

    def _rotulada_em_cima(self, indice: int, rotulo: re.Pattern[str]) -> bool:
        """Diz se a linha escrita logo acima da linha `indice` traz o rótulo.

        Pula as linhas em branco, até _LINHAS_EM_BRANCO, e lê só o fim da linha,
        do tamanho da janela: o custo não depende do tamanho do texto.
        """
        inicios = self._linhas()
        for acima in range(indice - 1, max(indice - 2 - _LINHAS_EM_BRANCO, -1), -1):
            fim = inicios[acima + 1] - 1
            de = max(inicios[acima], fim - _JANELA_ANTES - _JANELA_DEPOIS)
            if self.texto[de:fim].strip():
                return bool(rotulo.search(self.texto, de, fim))
        return False


class _Trechos:
    """Trechos do texto que uma detecção já tomou, para o mesmo valor não sair duas vezes."""

    def __init__(self) -> None:
        self._trechos: list[tuple[int, int]] = []
        self._inicios: list[int] = []
        self._fins: list[int] = []  # o maior fim entre os trechos até cada posição da lista

    def juntar(self, trechos: Iterable[tuple[int, int]]) -> None:
        """Acrescenta os trechos de uma passada: a lista é reordenada uma vez por passada."""
        novos = list(trechos)
        if not novos:
            return
        self._trechos = sorted([*self._trechos, *novos])
        self._inicios = [de for de, _ate in self._trechos]
        self._fins = []
        maior = 0
        for _de, ate in self._trechos:
            maior = max(maior, ate)
            self._fins.append(maior)

    def livre(self, inicio: int, fim: int) -> bool:
        """Diz se nenhum trecho tomado encosta no pedaço que vai de `inicio` a `fim`."""
        indice = bisect_right(self._inicios, fim - 1)
        return indice == 0 or self._fins[indice - 1] <= inicio


# (início, fim, nível, categoria, tipo, trecho)
_Bruta = tuple[int, int, str, str, str, str]


def _solto(texto: str, inicio: int, fim: int) -> bool:
    """Diz se o número não está colado a letra, dígito, "_" ou "-".

    Colado, ele é pedaço de um código (uma soma de conferência, um nome de
    arquivo), e não um número escrito sozinho.
    """
    antes = texto[inicio - 1] if inicio else " "
    depois = texto[fim] if fim < len(texto) else " "
    return not (antes.isalnum() or antes in "_-" or depois.isalnum() or depois in "_-")


def _emails(
    texto: str, regras: Regras, fora: frozenset[int] | set[int] = frozenset()
) -> Iterator[tuple[int, int, str]]:
    """Endereços fora dos domínios de exemplo, como (início, fim, endereço).

    `fora` traz as posições dos "@" que não são de e-mail: os que separam a
    senha do servidor num endereço `esquema://usuario:senha@servidor`.
    """
    for achou in _RE_DOMINIO.finditer(texto):
        inicio = achou.start()
        if inicio in fora:
            continue
        limite = max(0, inicio - _USUARIO_MAX)
        while inicio > limite and texto[inicio - 1] in _LETRAS_DO_USUARIO:
            inicio -= 1
        usuario = texto[inicio : achou.start()]
        if inicio > 0 and texto[inicio - 1] == "\\":
            # Em código, "\n@arquivo.md" não é endereço: o "n" é da sequência de escape.
            usuario = usuario[1:]
        usuario = usuario.lstrip("._%+-")
        if not usuario or usuario in _USUARIOS_DE_SERVICO:
            continue
        if not dominio_de_exemplo(achou.group(1), regras.dominios_de_exemplo):
            yield achou.start() - len(usuario), achou.end(), usuario + achou.group(0)


def _sem_cara_de_valor(texto: str) -> _Trechos:
    """Trechos em que a palavra longa não é token nem senha.

    São a soma de conferência e o arquivo embutido no texto.
    """
    fora = _Trechos()
    fora.juntar(achou.span() for achou in _RE_SOMA_DE_CONFERENCIA.finditer(texto))
    fora.juntar(achou.span() for achou in _RE_SEQUENCIA_LONGA.finditer(texto))
    return fora


def _credenciais(
    texto: str, indicios: bool, tomados: _Trechos, fora: _Trechos
) -> tuple[list[_Bruta], set[int]]:
    """Credenciais pelo formato. Devolve as detecções e os "@" dos endereços com senha.

    Cada passada só acusa o que as anteriores não tomaram: o token de um
    cabeçalho de autorização não sai de novo como token assinado nem como
    palavra longa. O trecho da detecção fica vazio: o valor não sai daqui.
    `fora` traz os trechos em que a palavra longa não é token.
    """
    brutas: list[_Bruta] = []

    def acusar(achados: list[tuple[int, int, str, str]]) -> None:
        """Guarda as detecções de uma passada, como (início, fim, nível, tipo)."""
        validos = [achado for achado in achados if indicios or achado[2] == ACHADO]
        brutas.extend((de, ate, nivel, CREDENCIAL, tipo, "") for de, ate, nivel, tipo in validos)
        tomados.juntar((de, ate) for de, ate, _nivel, _tipo in validos)

    if "PRIVATE KEY" in texto:
        acusar(
            [
                (*achou.span(), ACHADO, TIPO_CHAVE_PRIVADA)
                for achou in _RE_CHAVE_PRIVADA.finditer(texto)
            ]
        )

    def tipo_do(nivel: str) -> str:
        return TIPO_VALOR_LONGO if nivel == ACHADO else TIPO_VALOR_DUVIDOSO

    def nivel_do(achou: re.Match[str]) -> str | None:
        """Nível do valor de uma atribuição, que vem no grupo `valor` ou no `solto`."""
        com_aspas = achou.group("valor") is not None
        valor = achou.group("valor") if com_aspas else achou.group("solto")
        return _nivel_da_atribuicao(achou.group("nome"), valor, com_aspas)

    passada = []
    for achou in _RE_ATRIBUICAO.finditer(texto):
        nivel = nivel_do(achou)
        if nivel:
            passada.append((*achou.span(), nivel, tipo_do(nivel)))
    acusar(passada)

    if "value" in texto:
        passada = []
        for achou in _RE_PAR_DE_NOME_E_VALOR.finditer(texto):
            nivel = nivel_do(achou)
            if nivel:
                # A ocorrência fica na linha do valor, que é a que a pessoa tem de ver.
                passada.append((achou.start("chave"), achou.end(), nivel, tipo_do(nivel)))
        acusar(passada)

    if "</" in texto:
        passada = []
        for achou in _RE_ELEMENTO.finditer(texto):
            nivel = _nivel_da_atribuicao(achou.group("nome"), achou.group("valor"), True)
            if nivel and tomados.livre(*achou.span()):
                passada.append((*achou.span(), nivel, tipo_do(nivel)))
        acusar(passada)

    acusar(
        [
            (*achou.span(), ACHADO, TIPO_AUTORIZACAO)
            for achou in _RE_AUTORIZACAO.finditer(texto)
            if parece_segredo(achou.group("portador") or achou.group("basico"))
            and tomados.livre(*achou.span())
        ]
    )

    arrobas: set[int] = set()
    if "://" in texto:
        passada = []
        for achou in _RE_ENDERECO_COM_SENHA.finditer(texto):
            arrobas.add(achou.end() - 1)
            nivel = _nivel_da_senha_do_endereco(achou.group("senha"))
            if nivel and tomados.livre(*achou.span()):
                passada.append((*achou.span(), nivel, TIPO_ENDERECO_COM_SENHA))
        acusar(passada)

    if "eyJ" in texto:
        acusar(
            [
                (*achou.span(), ACHADO, TIPO_TOKEN_ASSINADO)
                for achou in _RE_TOKEN_ASSINADO.finditer(texto)
                if tomados.livre(*achou.span())
            ]
        )

    if indicios:
        acusar(
            [
                (*achou.span(), INDICIO, TIPO_PALAVRA_LONGA)
                for achou in _RE_PALAVRA_LONGA.finditer(texto)
                if _cara_de_token(achou.group(0))
                and tomados.livre(*achou.span())
                and fora.livre(*achou.span())
            ]
        )
    return brutas, arrobas


def _em_endereco(texto: str, inicio: int) -> bool:
    """Diz se a palavra é pedaço de um endereço: o trecho sem espaços que a traz tem "://"."""
    comeco = inicio
    limite = max(0, inicio - _JANELA_ANTES)
    while comeco > limite and not texto[comeco - 1].isspace():
        comeco -= 1
    return "://" in texto[comeco:inicio]


def _senhas_rotuladas(texto: str, lido: _Texto, tomados: _Trechos, fora: _Trechos) -> list[_Bruta]:
    """Palavras com cara de senha perto de quem fala de senha: indícios.

    Perto é a mesma linha, a linha escrita logo acima (o nome numa linha e o
    valor na seguinte) e a primeira linha do texto (o cabeçalho de uma tabela).
    """
    if not _RE_ROTULO_SENHA.search(texto):
        return []
    brutas: list[_Bruta] = []
    for achou in _RE_PALAVRA_SOLTA.finditer(texto):
        palavra = achou.group(0).rstrip(".!?")
        fim = achou.start() + len(palavra)
        if (
            _cara_de_senha(palavra)
            and tomados.livre(achou.start(), fim)
            and fora.livre(achou.start(), fim)
            and lido.rotulada(achou.start(), fim, _RE_ROTULO_SENHA, de_cima=True)
            and not _em_endereco(texto, achou.start())
        ):
            brutas.append((achou.start(), fim, INDICIO, CREDENCIAL, TIPO_VALOR_DUVIDOSO, ""))
    return brutas


def _formatos(texto: str, regras: Regras, indicios: bool) -> list[Deteccao]:
    """Detecções por formato: credenciais, identificadores e, com `indicios`, os rotulados."""
    if not unicodedata.is_normalized("NFC", texto):
        texto = unicodedata.normalize("NFC", texto)
    lido = _Texto(texto)
    tomados = _Trechos()  # trechos já tomados por uma credencial ou por um identificador
    fora = _sem_cara_de_valor(texto) if indicios else _Trechos()
    brutas, arrobas = _credenciais(texto, indicios, tomados, fora)

    passada: list[_Bruta] = []
    if "@" in texto:
        for inicio, fim, endereco in _emails(texto, regras, arrobas):
            passada.append((inicio, fim, ACHADO, IDENTIFICADOR, TIPO_EMAIL, endereco))
    tem_rotulo_de_cpf = bool(_RE_ROTULO_CPF.search(texto))
    for achou in _RE_CPF.finditer(texto):
        trecho = achou.group(0)
        if not cpf_valido(_so_digitos(trecho)):
            continue
        if tem_rotulo_de_cpf or _RE_CPF_PONTUADO.fullmatch(trecho):
            passada.append((*achou.span(), ACHADO, IDENTIFICADOR, TIPO_CPF, trecho))
        elif indicios and _solto(texto, *achou.span()):
            passada.append((*achou.span(), INDICIO, IDENTIFICADOR, TIPO_CPF_POSSIVEL, ""))
    if tem_rotulo_de_cpf:
        for achou in _RE_CPF_SEM_ZEROS.finditer(texto):
            trecho = achou.group(0)
            if cpf_valido(trecho.zfill(11)) and _solto(texto, *achou.span()):
                passada.append((*achou.span(), ACHADO, IDENTIFICADOR, TIPO_CPF, trecho))
    numeros = _Trechos()  # os CPFs: o mesmo número não sai também como cartão
    numeros.juntar((de, ate) for de, ate, *_resto, tipo, _trecho in passada if tipo != TIPO_EMAIL)
    cartoes = list(_RE_CARTAO_EM_GRUPOS.finditer(texto))
    if _RE_ROTULO_CARTAO.search(texto):
        cartoes += [
            achou
            for achou in _RE_NUMERO_LONGO.finditer(texto)
            if lido.rotulada(*achou.span(), _RE_ROTULO_CARTAO)
        ]
    for achou in cartoes:
        digitos = _so_digitos(achou.group(0))
        if len(set(digitos)) == 1 or not soma_de_cartao_confere(digitos):
            continue
        if numeros.livre(*achou.span()):
            passada.append((*achou.span(), ACHADO, IDENTIFICADOR, TIPO_CARTAO, achou.group(0)))
    brutas += passada
    tomados.juntar((de, ate) for de, ate, *_resto in passada)

    if indicios:
        brutas += _senhas_rotuladas(texto, lido, tomados, fora)
        for achou in _RE_CELULAR.finditer(texto):
            # Onze dígitos colados, sem pontuação nem código do país, não bastam.
            if not achou.group(0).isdigit() and tomados.livre(*achou.span()):
                brutas.append((*achou.span(), INDICIO, IDENTIFICADOR, TIPO_CELULAR, ""))
        if _RE_ROTULO_NASCIMENTO.search(texto):
            for achou in _RE_DATA.finditer(texto):
                if lido.rotulada(*achou.span(), _RE_ROTULO_NASCIMENTO):
                    brutas.append((*achou.span(), INDICIO, IDENTIFICADOR, TIPO_NASCIMENTO, ""))
        if _RE_ROTULO_CEP.search(texto):
            for achou in _RE_CEP.finditer(texto):
                if tomados.livre(*achou.span()) and lido.rotulada(*achou.span(), _RE_ROTULO_CEP):
                    brutas.append((*achou.span(), INDICIO, IDENTIFICADOR, TIPO_CEP, ""))

    vistas: set[tuple[int, int, str]] = set()
    deteccoes = []
    for inicio, fim, nivel, categoria, tipo, trecho in sorted(brutas):
        if (inicio, fim, tipo) in vistas:
            continue
        vistas.add((inicio, fim, tipo))
        deteccoes.append(Deteccao(lido.numero(inicio), nivel, categoria, tipo, trecho))
    return deteccoes


def _termos(texto: str, regras: Regras, so_sensiveis: bool) -> list[Deteccao]:
    """Detecções por termo da lista e por código de doença rotulado."""
    dobrado = dobrar(texto)
    lido = _Texto(dobrado)
    brutas: list[tuple[int, str, str]] = []  # (posição, categoria, tipo)
    if regras.termos:
        palavras = [(achou.group(0), achou.start()) for achou in _RE_PALAVRA.finditer(dobrado)]
        for indice, (palavra, posicao) in enumerate(palavras):
            for termo in regras.candidatos(palavra):
                tamanho = len(termo)
                seguintes = tuple(p for p, _ in palavras[indice : indice + tamanho])
                if tamanho == 1 or seguintes == termo:
                    brutas.append((posicao, *CATEGORIAS_DE_TERMOS[regras.termos[termo]]))
                    break
    if "cid" in dobrado:
        for achou in _RE_CID.finditer(dobrado):
            brutas.append((achou.start(), SENSIVEL, TIPO_CID))
    return [
        Deteccao(lido.numero(posicao), INDICIO, categoria, tipo)
        for posicao, categoria, tipo in sorted(brutas)
        if categoria == SENSIVEL or not so_sensiveis
    ]


def _tem_pessoa(deteccoes: list[Deteccao]) -> bool:
    return any(d.categoria == IDENTIFICADOR and d.nivel == ACHADO for d in deteccoes)


def promover(deteccoes: list[Deteccao]) -> list[Deteccao]:
    """Faz do termo sensível um achado quando o mesmo arquivo identifica uma pessoa."""
    if not _tem_pessoa(deteccoes):
        return deteccoes
    return [
        d._replace(nivel=ACHADO, tipo=d.tipo + VINCULADO) if d.categoria == SENSIVEL else d
        for d in deteccoes
    ]


# --------------------------------------------------------------------------
# Do arquivo ao texto
# --------------------------------------------------------------------------


def _texto_de(dados: bytes) -> str | None:
    """Texto de um arquivo, ou None se ele for binário.

    Com marca de ordem dos bytes, lê UTF-32 e UTF-16. Sem ela, tenta UTF-8. O
    que não é UTF-8 e não tem byte nulo é lido como Latin-1, a codificação das
    planilhas exportadas por programas antigos.
    """
    # A marca do UTF-32 começa pelos bytes da marca do UTF-16: ela é conferida antes.
    if dados.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        try:
            return dados.decode("utf-32")
        except UnicodeDecodeError:
            pass  # não era UTF-32: segue para o UTF-16
    if dados.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            return dados.decode("utf-16")
        except UnicodeDecodeError:
            return None
    if b"\0" in dados:
        return None
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("latin-1")


def _numeros(numeros: list[int]) -> str:
    """Lista de números para a mensagem, cortada quando é longa."""
    mostrados = ", ".join(str(numero) for numero in numeros[:NUMEROS_NA_MENSAGEM])
    return mostrados + ("..." if len(numeros) > NUMEROS_NA_MENSAGEM else "")


def _paginas_do_pdf(dados: bytes) -> Leitura:
    try:
        from pypdf import PdfReader
    except ImportError:
        return Leitura(
            [],
            "falta o pypdf para ler PDF: instale com `uv sync` ou com "
            "`python -m pip install -r requirements.txt`",
            lido=False,
        )
    partes = []
    vazias: list[int] = []
    try:
        leitor = PdfReader(io.BytesIO(dados))
        if leitor.is_encrypted and not leitor.decrypt(""):
            return Leitura([], "PDF protegido por senha", lido=False)
        for numero, pagina in enumerate(leitor.pages, start=1):
            texto = pagina.extract_text() or ""
            if texto.strip():
                partes.append(Parte(f"página {numero}", texto, com_linha=False))
            else:
                vazias.append(numero)
    except Exception as erro:  # o pypdf levanta erros de vários tipos num PDF malformado
        return Leitura([], f"o pypdf não conseguiu ler o PDF ({type(erro).__name__})", lido=False)
    if not partes:
        return Leitura([], "PDF sem camada de texto (digitalizado?)", lido=False)
    if len(vazias) == 1:
        return Leitura(partes, f"página {vazias[0]} sem camada de texto (digitalizada?)")
    if vazias:
        return Leitura(partes, f"páginas {_numeros(vazias)} sem camada de texto (digitalizadas?)")
    return Leitura(partes, None)


# Fim de parágrafo dentro de célula de tabela: a célula fica na linha da tabela.
_RE_PARAGRAFO_EM_CELULA = re.compile(
    r"</(?:[\w.-]+:)?p>\s*(?=(?:</(?:[\w.-]+:)?txBody>\s*)?</(?:[\w.-]+:)?(?:tc|table-cell)>)"
)
# Uma marca não tem "<" dentro, e o nome dela é lido de uma vez só (`++`): assim o "<" que
# nunca fecha custa uma passada, e não uma passada por "<" do arquivo.
_RE_MARCA = re.compile(r"<(/?)(?:[\w.-]++:)?([\w.-]++)[^<>]*?(/?)>|<[^<>]*+>")
# As últimas de cada lista são do HTML, para o trecho importado de uma página.
_MARCAS_DE_LINHA = frozenset(
    {"p", "h", "tr", "row", "table-row", "si", "br", "cr", "line-break"}
    | {"div", "li", "title", "h1", "h2", "h3", "h4", "h5", "h6"}
)
_MARCAS_DE_ESPACO = frozenset({"tc", "c", "table-cell", "tab", "s", "td", "th"})
# Marcas de texto corrido: a letra de um documento de texto ou de slides (`<w:t>`, `<a:t>`), a
# de uma planilha (`<t>`) e as do formato aberto (`<text:p>`, `<text:span>`). A parte que não
# tem nenhuma delas é de campos: propriedades, ajustes, dados de um gráfico.
_RE_TEXTO_CORRIDO = re.compile(r"<(?:(?:[\w.-]++:)?t[\s/>]|text:)")
# O texto de um item vai até o `</si>` dele e para no começo do item seguinte; a célula vai
# até o `<v>` dela e para na célula seguinte. Sem esses limites, o item ou a célula que não
# fecha fazia a busca correr o arquivo inteiro a cada começo.
_RE_TEXTO_COMPARTILHADO = re.compile(r"<si\b[^<>]*?(?:/>|>((?:(?!<si\b).)*?)</si>)", re.DOTALL)
_RE_CELULA_DE_TEXTO = re.compile(
    r"(<c\b[^<>]*\bt=\"s\"[^<>]*>\s*(?:<(?!/?c\b)[^<>]*>\s*)*?<v>)(\d+)(</v>)", re.DOTALL
)


def _sem_marcas(xml: str, campos: bool = False) -> str:
    """Texto de um XML de documento: parágrafos e linhas de tabela viram linhas.

    No texto corrido, as outras marcas somem sem deixar nada: o processador de
    texto reparte uma palavra em pedaços, e ela tem de voltar inteira. Com
    `campos`, cada marca separa: a parte é de propriedades ou de ajustes, e
    dois campos colados fabricariam um número ou uma palavra que não existe.
    """
    resto = " " if campos else ""

    def trocar(achou: re.Match[str]) -> str:
        nome = achou.group(2)
        if nome is None:
            return resto
        fecha = achou.group(1) == "/" or achou.group(3) == "/"
        if fecha and nome in _MARCAS_DE_LINHA:
            return "\n"
        if fecha and nome in _MARCAS_DE_ESPACO:
            return " "
        return resto

    return html.unescape(_RE_MARCA.sub(trocar, _RE_PARAGRAFO_EM_CELULA.sub(" ", xml)))


def _imagem_do_pacote(nome: str) -> bool:
    """Diz se a parte é uma imagem posta no documento (a miniatura dele não conta)."""
    nome = nome.lower()
    if nome.startswith(("thumbnails/", "docprops/thumbnail")):
        return False  # retrato do próprio documento, que o programa de escritório grava
    return nome.endswith(IMAGENS) or "objectreplacements/" in nome


def _quantos(numero: int, um: str, varios: str) -> str:
    return f"{numero} {um if numero == 1 else varios}"


_RE_EXTENSAO = re.compile(r"\.[a-z0-9]{1,8}")


def _parte_sem_conteudo(membro: zipfile.ZipInfo) -> bool:
    """Diz se a parte não traz conteúdo do documento: está vazia, é miniatura ou é das
    que os programas gravam para uso deles (PARTES_SEM_CONTEUDO)."""
    nome = membro.filename.lower()
    if membro.file_size == 0 or nome.startswith(("thumbnails/", "docprops/thumbnail")):
        return True
    return any(fnmatch(_nome_do_arquivo(nome), padrao) for padrao in PARTES_SEM_CONTEUDO)


def _extensao_para_a_mensagem(nome: str) -> str:
    """A extensão de uma parte, para a mensagem. Só letras e dígitos: o nome vem do arquivo."""
    sufixo = Path(nome).suffix.lower()
    return sufixo if _RE_EXTENSAO.fullmatch(sufixo) else "sem extensão"


def _partes_do_pacote(dados: bytes) -> Leitura:
    """Texto das partes de um documento de escritório, lido com o `zipfile`.

    Lê as partes de marcas e as de texto (PARTES_COM_MARCAS e PARTES_DE_TEXTO),
    na codificação que `_texto_de` reconhece. As imagens, os objetos embutidos
    e as outras partes que não são lidas, inclusive a de nome de texto que não
    é texto, entram no motivo, que diz quantas são. Só ficam de fora da conta
    as partes sem conteúdo do documento (PARTES_SEM_CONTEUDO).
    """
    invalido = "não é um pacote compactado válido (documento protegido por senha ou corrompido?)"
    try:
        with zipfile.ZipFile(io.BytesIO(dados)) as pacote:
            membros = [membro for membro in pacote.infolist() if not membro.is_dir()]
            imagens = sum(1 for membro in membros if _imagem_do_pacote(membro.filename))
            embutidos = sum(1 for membro in membros if "/embeddings/" in membro.filename.lower())
            outras: set[str] = set()  # as extensões das outras partes que não são lidas
            total_de_outras = 0
            restante = PACOTE_MAXIMO
            brutos: list[tuple[str, str]] = []
            for membro in membros:
                nome_da_parte = membro.filename.lower()
                if not nome_da_parte.endswith((*PARTES_COM_MARCAS, *PARTES_DE_TEXTO)):
                    contada = _imagem_do_pacote(membro.filename) or "/embeddings/" in nome_da_parte
                    if not contada and not _parte_sem_conteudo(membro):
                        total_de_outras += 1
                        outras.add(_extensao_para_a_mensagem(membro.filename))
                    continue
                with pacote.open(membro) as aberto:
                    conteudo = aberto.read(restante + 1)
                restante -= len(conteudo)
                if restante < 0:
                    grande = "o conteúdo do documento é grande demais para o varredor"
                    return Leitura([], grande, lido=False)
                texto_da_parte = _texto_de(conteudo)
                if texto_da_parte is None:
                    # Bytes que não são texto, ou UTF-16 sem a marca de ordem: a parte tem
                    # nome de texto, e o varredor não consegue ler o que ela traz.
                    total_de_outras += 1
                    outras.add(_extensao_para_a_mensagem(membro.filename))
                    continue
                brutos.append((membro.filename, texto_da_parte))
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError):
        return Leitura([], invalido, lido=False)

    # Planilha: o texto das células mora numa parte à parte e é levado de volta à linha dele,
    # para o cabeçalho da tabela ("CPF") ficar na mesma parte dos valores.
    compartilhados: list[str] = []
    for nome, xml in brutos:
        if nome.lower().endswith("sharedstrings.xml"):
            itens = _RE_TEXTO_COMPARTILHADO.finditer(xml)
            compartilhados = [item.group(1) or "" for item in itens]
    tem_planilha = any("/worksheets/" in nome.lower() for nome, _ in brutos)

    def texto_da_celula(achou: re.Match[str]) -> str:
        indice = int(achou.group(2))
        texto = compartilhados[indice] if indice < len(compartilhados) else ""
        return achou.group(1) + texto + achou.group(3)

    partes = []
    for nome, xml in brutos:
        minusculo = nome.lower()
        if minusculo.endswith(".rels"):
            texto = html.unescape(xml)  # os endereços dos links estão nos atributos
        elif minusculo.endswith(PARTES_DE_TEXTO):
            texto = xml
        elif tem_planilha and minusculo.endswith("sharedstrings.xml"):
            continue
        else:
            if compartilhados and "/worksheets/" in minusculo:
                xml = _RE_CELULA_DE_TEXTO.sub(texto_da_celula, xml)
            de_pagina = minusculo.endswith(PARTES_DE_PAGINA)
            texto = _sem_marcas(xml, campos=not de_pagina and not _RE_TEXTO_CORRIDO.search(xml))
        if texto.strip():
            partes.append(Parte(nome, texto))

    sem_ler = []
    if imagens:
        sem_ler.append(_quantos(imagens, "imagem", "imagens") + " dentro do documento")
    if embutidos:
        sem_ler.append(
            _quantos(embutidos, "objeto embutido", "objetos embutidos") + " no documento"
        )
    if total_de_outras:
        quantas = _quantos(total_de_outras, "parte", "partes")
        sem_ler.append(f"{quantas} que o varredor não lê ({', '.join(sorted(outras))})")
    return Leitura(partes, " e ".join(sem_ler) or None)


def _partes(dados: bytes, nome: str) -> Leitura:
    """Divide o conteúdo de um arquivo em partes de texto, conforme o formato dele."""
    sufixo = Path(nome).suffix.lower()
    if dados.startswith(b"%PDF-") or sufixo == ".pdf":
        return _paginas_do_pdf(dados)
    if sufixo in DOCUMENTOS_DE_ESCRITORIO:
        return _partes_do_pacote(dados)
    texto = _texto_de(dados)
    if texto is None:
        return Leitura([], FORMATO_NAO_LIDO, lido=False)
    return Leitura([Parte(None, texto)], None)


def _no_lugar(parte: Parte, deteccoes: list[Deteccao]) -> list[Deteccao]:
    if parte.rotulo is None:
        return deteccoes
    if parte.com_linha:
        return [d._replace(local=f"{parte.rotulo}:{d.local}") for d in deteccoes]
    return [d._replace(local=parte.rotulo) for d in deteccoes]


def examinar(
    partes: list[Parte], nome: str, regras: Regras, indicios: bool = True
) -> list[Deteccao]:
    """Detecções das partes de um arquivo, antes das exceções e sem promover o termo sensível.

    Sem `indicios`, procura só o nível achado. O termo sensível entra assim
    mesmo quando o arquivo tem um identificador achado, porque aí ele é achado.
    """
    por_parte = [_formatos(parte.texto, regras, indicios) for parte in partes]
    if indicios or any(_tem_pessoa(achadas) for achadas in por_parte):
        for indice, parte in enumerate(partes):
            por_parte[indice] += _termos(parte.texto, regras, not indicios)
    deteccoes: list[Deteccao] = []
    if arquivo_de_ambiente(nome):
        deteccoes.append(Deteccao(None, ACHADO, CREDENCIAL, TIPO_ARQUIVO_ENV))
    elif indicios and nome_de_segredo(nome):
        deteccoes.append(Deteccao(None, INDICIO, CREDENCIAL, TIPO_NOME_DE_SEGREDO))
    for parte, achadas in zip(partes, por_parte, strict=True):
        deteccoes += _no_lugar(parte, sorted(achadas, key=lambda d: d.local))
    return deteccoes


def examinar_bytes(
    dados: bytes, nome: str, regras: Regras, indicios: bool = True
) -> tuple[list[Deteccao], str | None, bool]:
    """Detecções do conteúdo de um arquivo, o que ficou sem ler e se algo foi lido."""
    leitura = _partes(dados, nome)
    return examinar(leitura.partes, nome, regras, indicios), leitura.motivo, leitura.lido


# --------------------------------------------------------------------------
# Arquivos do repositório: exclusões das verificações e exceções
# --------------------------------------------------------------------------


def fora_da_conferencia(nome: str) -> bool:
    """Diz se as verificações do repositório pulam o arquivo (caminho relativo, com "/").

    Vale só para as verificações. O que se pede ao varredor pelo nome é sempre
    varrido.
    """
    return any(
        nome == trecho or (trecho.endswith("/") and nome.startswith(trecho))
        for trecho in FORA_DA_CONFERENCIA
    )


def com_excecoes(
    nome: str, deteccoes: list[Deteccao], motivo: str | None, excecoes: Excecoes
) -> tuple[list[Deteccao], str | None]:
    """Tira de um arquivo do repositório o que tem exceção registrada.

    As chaves: `arquivo:trecho` e `arquivo` (para o que não foi lido) em
    privacidade.txt; `arquivo:linha` e `arquivo` (para o arquivo .env) em
    segredos.txt.
    """
    ficam = []
    for deteccao in deteccoes:
        if deteccao.categoria == IDENTIFICADOR and deteccao.nivel == ACHADO:
            if f"{nome}:{deteccao.trecho}" in excecoes.privacidade:
                continue
        elif deteccao.categoria == CREDENCIAL:
            chave = nome if deteccao.local is None else f"{nome}:{deteccao.local}"
            if chave in excecoes.segredos:
                continue
        ficam.append(deteccao)
    if motivo and nome in excecoes.privacidade:
        motivo = None
    return ficam, motivo


_GUARDADO = "_varredura_de_dados_sensiveis"


def varrer_repositorio(ctx: Contexto) -> dict[str, tuple[list[Deteccao], str | None]]:
    """Varre uma vez os arquivos do repositório, para as verificações que usam o motor.

    Devolve, por arquivo, as detecções do nível achado (já sem as exceções e com
    o termo sensível promovido) e o que ficou sem ler. Pula os arquivos fora da
    conferência e, nos gerados, os identificadores. O resultado fica guardado no
    contexto: `privacidade` e `segredos` leem cada arquivo uma vez.
    """
    guardado = ctx.__dict__.get(_GUARDADO)
    if guardado is not None:
        return guardado
    regras = carregar_regras(ctx.raiz, ctx.config)
    excecoes = Excecoes(ctx.excecoes("privacidade"), ctx.excecoes("segredos"))
    resultado: dict[str, tuple[list[Deteccao], str | None]] = {}
    for arquivo in ctx.arquivos():
        nome = arquivo.as_posix()
        if fora_da_conferencia(nome):
            continue
        texto = ctx.texto(arquivo)
        em_pacote = arquivo.suffix.lower() in (".pdf", *DOCUMENTOS_DE_ESCRITORIO)
        if texto is not None and not em_pacote and not texto.startswith("%PDF-"):
            leitura = Leitura([Parte(None, texto)], None)
        else:
            try:
                leitura = _partes((ctx.raiz / arquivo).read_bytes(), nome)
            except OSError as erro:
                motivo = f"não deu para abrir o arquivo ({type(erro).__name__})"
                leitura = Leitura([], motivo, lido=False)
        deteccoes = examinar(leitura.partes, nome, regras, indicios=False)
        if any(fnmatch(arquivo.name, padrao) for padrao in ARQUIVOS_GERADOS):
            deteccoes = [d for d in deteccoes if d.categoria != IDENTIFICADOR]
        deteccoes, motivo = com_excecoes(nome, deteccoes, leitura.motivo, excecoes)
        resultado[nome] = (promover(deteccoes), motivo)
    ctx.__dict__[_GUARDADO] = resultado
    return resultado


# --------------------------------------------------------------------------
# Funções para quem chama o varredor
# --------------------------------------------------------------------------


def _ocorrencias(nome: str, deteccoes: list[Deteccao]) -> list[Ocorrencia]:
    """Ocorrências sem o trecho. Duas iguais na mesma linha contam uma vez."""
    unicas = dict.fromkeys(
        Ocorrencia(nome, d.local, d.nivel, d.categoria, d.tipo) for d in deteccoes
    )
    return list(unicas)


def varrer_texto(texto: str, nome: str = "", regras: Regras | None = None) -> list[Ocorrencia]:
    """Varre um texto e devolve as ocorrências, sem o valor de nenhuma.

    Serve ao programa que chama uma API de IA: varra o texto antes de montar o
    pedido e não envie se a lista vier com alguma ocorrência. Sem `regras`,
    valem as deste repositório.
    """
    regras = regras or regras_deste_repositorio()
    return _ocorrencias(nome, promover(examinar([Parte(None, texto)], nome, regras)))


def varrer_arquivo(
    caminho: Path | str, regras: Regras | None = None
) -> tuple[list[Ocorrencia], str | None]:
    """Varre um arquivo. Devolve as ocorrências e o que ficou sem ler, ou None.

    Com motivo, o arquivo não foi verificado, no todo ou em parte (as imagens
    de dentro de um documento, as páginas sem texto de um PDF). Não aplica as
    exceções do repositório: quem as aplica é a linha de comando.
    """
    caminho = Path(caminho)
    regras = regras or regras_deste_repositorio()
    nome = caminho.as_posix()
    dados, motivo = _ler(caminho)
    if dados is None:
        return _ocorrencias(nome, examinar([], nome, regras)), motivo
    deteccoes, motivo, _lido = examinar_bytes(dados, nome, regras)
    return _ocorrencias(nome, promover(deteccoes)), motivo


def _ler(caminho: Path) -> tuple[bytes | None, str | None]:
    try:
        if not caminho.is_file():
            return None, "não é um arquivo comum"
        if caminho.stat().st_size > TAMANHO_MAXIMO:
            megabytes = TAMANHO_MAXIMO // (1024 * 1024)
            return None, f"arquivo grande demais para o varredor (mais de {megabytes} MB)"
        return caminho.read_bytes(), None
    except OSError as erro:
        return None, f"não deu para abrir o arquivo ({type(erro).__name__})"


# --------------------------------------------------------------------------
# Linha de comando
# --------------------------------------------------------------------------


def _relativo(caminho: Path, raiz: Path) -> str | None:
    """Caminho dentro do repositório, com "/", ou None se o arquivo está fora dele."""
    try:
        return caminho.resolve().relative_to(raiz.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def _resultado(
    nome: str,
    no_repo: str | None,
    dados: bytes | None,
    motivo: str | None,
    regras: Regras,
    excecoes: Excecoes,
) -> Resultado:
    """Varre o conteúdo de um arquivo. Em arquivo do repositório, valem as exceções."""
    lido = False
    if dados is None:
        deteccoes = examinar([], nome, regras)
    else:
        deteccoes, motivo, lido = examinar_bytes(dados, nome, regras)
    if no_repo is not None:
        sem_ler = motivo
        deteccoes, motivo = com_excecoes(no_repo, deteccoes, motivo, excecoes)
        # A exceção do arquivo não lido registra que a pessoa responsável o conferiu.
        lido = lido or (sem_ler is not None and motivo is None)
    return Resultado(nome, _ocorrencias(nome, promover(deteccoes)), motivo, lido)


def _arquivos_de(caminho: Path) -> Iterator[Path]:
    """O arquivo, ou os arquivos da pasta e das pastas de dentro dela, em ordem."""
    if not caminho.is_dir():
        yield caminho
        return
    for pasta, pastas, arquivos in os.walk(caminho):
        pastas[:] = sorted(nome for nome in pastas if nome not in PASTAS_IGNORADAS)
        for nome in sorted(arquivos):
            arquivo = Path(pasta) / nome
            if arquivo.is_file():
                yield arquivo


def varrer_caminhos(caminhos: list[str], raiz: Path = RAIZ) -> list[Resultado]:
    """Varre os arquivos e as pastas pedidos, sem pular nenhum arquivo deles.

    Caminho que não existe é erro de uso. Numa pasta, só as PASTAS_IGNORADAS
    ficam de fora.
    """
    faltam = [caminho for caminho in caminhos if not Path(caminho).exists()]
    if faltam:
        raise ErroDeUso(f"caminho não encontrado: {', '.join(faltam)}")
    regras = regras_conferidas(raiz)
    excecoes = ler_as_excecoes(raiz)
    resultados = []
    for caminho in caminhos:
        for arquivo in _arquivos_de(Path(caminho)):
            dados, motivo = _ler(arquivo)
            no_repo = _relativo(arquivo, raiz)
            resultados.append(
                _resultado(arquivo.as_posix(), no_repo, dados, motivo, regras, excecoes)
            )
    return resultados


def _preparados(raiz: Path) -> list[tuple[str, bytes | None]]:
    """Nome e conteúdo, como está preparado, de cada arquivo que vai entrar no commit."""
    if not eh_repositorio_git(raiz):
        raise ErroDeUso("--preparados só funciona dentro de um repositório git")
    saida = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z", raiz=raiz)
    nomes = [nome for nome in saida.split("\0") if nome]
    pediveis = [nome for nome in nomes if "\n" not in nome]
    conteudos: dict[str, bytes | None] = dict.fromkeys(nomes)
    if pediveis:
        # Um processo só entrega o conteúdo de todos os arquivos, na ordem do pedido.
        pedido = "".join(f":{nome}\n" for nome in pediveis).encode("utf-8")
        processo = subprocess.run(
            ["git", "cat-file", "--batch"],
            cwd=raiz,
            input=pedido,
            capture_output=True,
            check=False,
        )
        saida_bruta = processo.stdout
        posicao = 0
        for nome in pediveis:
            fim = saida_bruta.find(b"\n", posicao)
            if fim < 0:
                break
            cabecalho = saida_bruta[posicao:fim].split(b" ")
            posicao = fim + 1
            if cabecalho[-1] == b"missing" or len(cabecalho) < 3 or not cabecalho[-1].isdigit():
                continue
            tamanho = int(cabecalho[-1])
            if cabecalho[-2] == b"blob":
                conteudos[nome] = saida_bruta[posicao : posicao + tamanho]
            posicao += tamanho + 1
    return list(conteudos.items())


def varrer_preparados(raiz: Path = RAIZ) -> list[Resultado]:
    """Varre o conteúdo preparado para o commit (o do índice do git), sem pular arquivo."""
    regras = regras_conferidas(raiz)
    excecoes = ler_as_excecoes(raiz)
    resultados = []
    for nome, dados in _preparados(raiz):
        motivo = None
        if dados is None:
            motivo = "o git não entregou o conteúdo preparado deste arquivo"
        elif len(dados) > TAMANHO_MAXIMO:
            megabytes = TAMANHO_MAXIMO // (1024 * 1024)
            dados, motivo = None, f"arquivo grande demais para o varredor (mais de {megabytes} MB)"
        resultados.append(_resultado(nome, nome, dados, motivo, regras, excecoes))
    return resultados


def varrer_entrada(raiz: Path = RAIZ) -> list[Resultado]:
    """Varre o texto da entrada padrão. Entrada vazia conta como não lida."""
    regras = regras_conferidas(raiz)
    fluxo = getattr(sys.stdin, "buffer", None)
    dados = fluxo.read() if fluxo is not None else sys.stdin.read().encode("utf-8")
    nome = "(entrada padrão)"
    texto = _texto_de(dados)
    if texto is None:
        return [Resultado(nome, [], FORMATO_NAO_LIDO, lido=False)]
    if not texto.strip():
        return [Resultado(nome, [], "a entrada padrão veio vazia", lido=False)]
    return [Resultado(nome, varrer_texto(texto, nome, regras), None)]


NADA_LIDO = "Nenhum arquivo foi lido: nada foi conferido."
NADA_PREPARADO = (
    "Nada preparado para o commit: nenhum arquivo foi lido. Rode o varredor depois do `git add`."
)


def relatorio(
    resultados: list[Resultado], so_achados: bool = False, nada_lido: str = NADA_LIDO
) -> str:
    """Texto da saída: uma linha por ocorrência e o resumo por categoria. Sem valores.

    `nada_lido` é a frase para quando nenhum arquivo foi lido.
    """
    linhas = []
    por_categoria: dict[str, Counter[str]] = {}
    for resultado in resultados:
        mostradas: Counter[tuple[str, str, str]] = Counter()
        for ocorrencia in resultado.ocorrencias:
            por_categoria.setdefault(ocorrencia.categoria, Counter())[ocorrencia.nivel] += 1
            grupo = (ocorrencia.nivel, ocorrencia.categoria, ocorrencia.tipo)
            mostradas[grupo] += 1
            if mostradas[grupo] <= LINHAS_POR_TIPO:
                linhas.append(
                    f"{ocorrencia.onde()}  {ocorrencia.nivel}  "
                    f"{ocorrencia.categoria}: {ocorrencia.tipo}"
                )
        for (nivel, categoria, tipo), total in mostradas.items():
            if total > LINHAS_POR_TIPO:
                resto = _quantos(total - LINHAS_POR_TIPO, "ocorrência", "ocorrências")
                linhas.append(
                    f"{resultado.nome}  {nivel}  {categoria}: {tipo} (mais {resto} neste arquivo)"
                )
        if resultado.motivo:
            linhas.append(f"{resultado.nome}  {NAO_LIDO}  {resultado.motivo}")

    sem_ler = sum(1 for resultado in resultados if resultado.motivo and not resultado.lido)
    em_parte = sum(1 for resultado in resultados if resultado.motivo and resultado.lido)
    arquivos = _quantos(len(resultados), "arquivo", "arquivos")
    if linhas:
        linhas.append("")
        linhas.append(f"Resumo ({arquivos}):")
        for categoria in (CREDENCIAL, IDENTIFICADOR, SENSIVEL, MENOR, SIGILO):
            contagem = por_categoria.get(categoria)
            if contagem:
                partes = []
                if contagem[ACHADO]:
                    partes.append(_quantos(contagem[ACHADO], "achado", "achados"))
                if contagem[INDICIO]:
                    partes.append(_quantos(contagem[INDICIO], "indício", "indícios"))
                linhas.append(f"  {categoria}: {', '.join(partes)}")
        if sem_ler:
            linhas.append(f"  {NAO_LIDO}: {_quantos(sem_ler, 'arquivo', 'arquivos')}")
        if em_parte:
            linhas.append(f"  lido só em parte: {_quantos(em_parte, 'arquivo', 'arquivos')}")
    if not any(resultado.lido for resultado in resultados):
        linhas.append(nada_lido)
    elif not linhas:
        linhas.append(f"Nada encontrado ({arquivos}).")
    if por_categoria or sem_ler or em_parte:
        linhas.append(
            "Com achado, indício ou arquivo não lido, não abra nem envie o conteúdo: siga a "
            f"skill proteger-dados ({PASTA_SKILLS}/proteger-dados/SKILL.md)."
        )
    if so_achados and any(contagem[INDICIO] for contagem in por_categoria.values()):
        linhas.append("Com --so-achados, os indícios não mudam o código de saída.")
    linhas.append(
        "O varredor ajuda, mas não substitui a leitura da pessoa: não vê nomes próprios, "
        "não entende o contexto e erra para os dois lados."
    )
    return "\n".join(linhas)


def codigo_de_saida(resultados: list[Resultado], so_achados: bool = False) -> int:
    """0 só quando algo foi lido e nada pede atenção.

    1 com achado, com indício (sem `so_achados`), com arquivo não lido, no todo
    ou em parte, e quando nenhum arquivo foi lido.
    """
    if not any(resultado.lido for resultado in resultados):
        return 1
    for resultado in resultados:
        if resultado.motivo:
            return 1
        for ocorrencia in resultado.ocorrencias:
            if ocorrencia.nivel == ACHADO or not so_achados:
                return 1
    return 0


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    analisador = argparse.ArgumentParser(
        description=(
            "Varre arquivos e textos atrás de dado pessoal, sensível ou sigiloso, "
            "sem mostrar o valor."
        ),
        epilog=(
            "Códigos de saída: 0 nada encontrado; 1 achado, indício, arquivo não lido ou "
            "nenhum arquivo lido; 2 erro de uso."
        ),
    )
    analisador.add_argument("caminhos", nargs="*", metavar="CAMINHO", help="arquivos e pastas")
    analisador.add_argument(
        "--preparados", action="store_true", help="varre o que está preparado para o commit"
    )
    analisador.add_argument("--stdin", action="store_true", help="varre o texto da entrada padrão")
    analisador.add_argument(
        "--so-achados",
        action="store_true",
        help="os indícios aparecem, mas não mudam o código de saída",
    )
    opcoes = analisador.parse_args(argv)

    try:
        modos = sum((bool(opcoes.caminhos), opcoes.preparados, opcoes.stdin))
        if modos != 1:
            raise ErroDeUso(
                "diga o que varrer, de um jeito só: um ou mais caminhos, --preparados ou --stdin"
            )
        if opcoes.preparados:
            resultados = varrer_preparados(raiz)
        elif opcoes.stdin:
            resultados = varrer_entrada(raiz)
        else:
            resultados = varrer_caminhos(opcoes.caminhos, raiz)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    nada_lido = NADA_PREPARADO if opcoes.preparados and not resultados else NADA_LIDO
    print(relatorio(resultados, opcoes.so_achados, nada_lido))
    return codigo_de_saida(resultados, opcoes.so_achados)


if __name__ == "__main__":
    raise SystemExit(main())
