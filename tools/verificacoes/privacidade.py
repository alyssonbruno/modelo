"""Dados pessoais fora do repositório: e-mail, CPF e cartão de pagamento.

O que confere: os identificadores pessoais do nível "achado" do varredor
tools/dados_sensiveis.py, em cada arquivo do repositório:

- endereço de e-mail cujo domínio não está em `dominios_de_exemplo`, de
  `[tool.modelo]` no pyproject.toml;
- CPF com os dois dígitos verificadores certos;
- número de cartão de pagamento.

A regra de detecção mora no varredor, e aqui se decide o que reprova: os três
reprovam. Quando o arquivo reprovado também traz termo sensível, a mensagem diz
que há dado sensível vinculado a pessoa identificada. A mensagem nunca mostra o
valor: diz o tipo e o lugar.

Lê texto, documentos de escritório e, com o pypdf instalado, PDF. O documento
que o varredor deveria ler e não leu, no todo ou em parte, vira aviso: o PDF
sem o pypdf, a página digitalizada, a imagem de dentro de um documento, o
pacote estragado. A pessoa responsável confere o arquivo e registra a exceção.

A imagem solta e os outros formatos que o varredor nunca lê não viram aviso
aqui: um aviso por figura, para sempre, ensinaria a ignorar os avisos. Eles são
conferidos pela pessoa, como diz docs/processo/guard-rails.md, e o varredor
chamado pelo nome continua dizendo "não lido".

Os indícios do varredor (telefone, termo de saúde, marca de sigilo) não entram
aqui, porque os próprios documentos do repositório falam desses temas. Nome de
pessoa o varredor não vê: para nomes, existe a verificação `termos`. A regra
inteira sobre dados pessoais está em docs/processo/guard-rails.md.

Ficam de fora os identificadores de `uv.lock` e `requirements*.txt` (gerados) e
o que está em `FORA_DA_CONFERENCIA`, no varredor: a lista de exceções desta
verificação, em que as chaves repetem os trechos aceitos. A pasta com um arquivo
`.ponte` é lida como as outras: a marca de cópia vale para as verificações de
formato, e aqui ela esconderia uma pasta de dados.

Esta verificação lê os arquivos como estão agora. O dado gravado num commit e
apagado no seguinte é assunto da verificação `historico`.

Exceções em tools/excecoes/privacidade.txt, com a chave `arquivo:trecho` (para
o arquivo que não deu para ler, só o caminho dele).
"""

from __future__ import annotations

from tools import dados_sensiveis
from tools.comum import AVISO, REPROVOU, Achado, Contexto
from tools.dados_sensiveis import (
    ACHADO,
    ARQUIVO_DE_TERMOS,
    IDENTIFICADOR,
    SENSIVEL,
    TIPO_CARTAO,
    TIPO_CPF,
    TIPO_EMAIL,
)

NOME = "privacidade"
DESCRICAO = "nenhum e-mail fora dos domínios de exemplo, CPF ou cartão de pagamento"

ARQUIVO_DE_EXCECOES = "tools/excecoes/privacidade.txt"

# Tipo do varredor -> (o que a mensagem diz, o que fazer).
_TEXTOS = {
    TIPO_EMAIL: (
        "endereço de e-mail fora dos domínios de exemplo",
        "troque por um endereço fictício num domínio de exemplo, como pessoa@example.com "
        "(a lista é `dominios_de_exemplo`, no pyproject.toml)",
    ),
    TIPO_CPF: (
        "CPF com os dígitos verificadores certos",
        "apague o número ou mostre só o formato, com letras no lugar dos dígitos (ddd.ddd.ddd-dd)",
    ),
    TIPO_CARTAO: (
        "número de cartão de pagamento",
        "apague o número ou mostre só o formato, com letras no lugar dos dígitos",
    ),
}

# Quantos lugares a mensagem lista quando o mesmo trecho se repete no arquivo.
_LUGARES_NA_MENSAGEM = 5


def _lugares(locais: list[int | str | None]) -> str:
    """Os lugares de um trecho no arquivo: "linha 3", "linhas 3, 8", "página 2"."""
    unicos = list(dict.fromkeys(local for local in locais if local is not None))
    mostrados = ", ".join(str(local) for local in unicos[:_LUGARES_NA_MENSAGEM])
    resto = "..." if len(unicos) > _LUGARES_NA_MENSAGEM else ""
    if all(isinstance(local, int) for local in unicos):
        return ("linha " if len(unicos) == 1 else "linhas ") + mostrados + resto
    return mostrados + resto


def _linha(locais: list[int | str | None]) -> int | None:
    return locais[0] if isinstance(locais[0], int) else None


def verificar(ctx: Contexto) -> list[Achado]:
    achados = []
    for numero, problema in dados_sensiveis.ler_termos(ctx.raiz / ARQUIVO_DE_TERMOS)[1]:
        achados.append(
            Achado(
                nivel=REPROVOU,
                verificacao=NOME,
                arquivo=ARQUIVO_DE_TERMOS,
                linha=numero,
                mensagem=f"linha que não vale na lista de termos: {problema}",
                conserto="escreva a linha no formato `categoria | termo`, com uma das categorias "
                "que o cabeçalho do arquivo lista",
            )
        )

    # Com as cópias: um `.ponte` criado à mão não esconde uma pasta de dados.
    varredura = dados_sensiveis.varrer_repositorio(ctx.com_as_copias())
    for nome, (deteccoes, motivo) in varredura.items():
        if motivo and motivo != dados_sensiveis.FORMATO_NAO_LIDO:
            achados.append(
                Achado(
                    nivel=AVISO,
                    verificacao=NOME,
                    arquivo=nome,
                    mensagem=f"arquivo não conferido: {motivo}",
                    conserto=(
                        "confira o arquivo à mão ou troque-o por um formato que o varredor leia. "
                        "Depois que a pessoa responsável conferir, a linha "
                        f"`{nome} | motivo` em {ARQUIVO_DE_EXCECOES} registra a conferência"
                    ),
                )
            )
        # (tipo, trecho) -> lugares: o mesmo trecho repetido no arquivo vira um achado só.
        pessoais: dict[tuple[str, str], list[int | str | None]] = {}
        for deteccao in deteccoes:
            if deteccao.categoria == IDENTIFICADOR and deteccao.nivel == ACHADO:
                pessoais.setdefault((deteccao.tipo, deteccao.trecho), []).append(deteccao.local)
        if not pessoais:
            continue
        sensiveis = [d.local for d in deteccoes if d.categoria == SENSIVEL]
        vinculado = (
            f". O arquivo também traz termo sensível ({_lugares(sensiveis)}): é dado sensível "
            "vinculado a pessoa identificada"
            if sensiveis
            else ""
        )
        for (tipo, _trecho), locais in pessoais.items():
            o_que, o_que_fazer = _TEXTOS.get(tipo, (tipo, "apague o dado"))
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=nome,
                    linha=_linha(locais),
                    mensagem=f"{o_que} ({_lugares(locais)}){vinculado}",
                    conserto=(
                        f"{o_que_fazer}. Se o dado é público e precisa ficar, ou se é falso "
                        "positivo, a pessoa responsável escreve a linha "
                        f"`{nome}:<o trecho como está no arquivo> | motivo` em "
                        f"{ARQUIVO_DE_EXCECOES}. A verificação não mostra o trecho"
                    ),
                )
            )
    return achados
