"""Segredos fora do repositório: chaves privadas, valores com cara de senha e arquivos .env.

O que confere: as credenciais que o varredor tools/dados_sensiveis.py acha em
cada arquivo do repositório:

- cabeçalho de chave privada (`-----BEGIN ... PRIVATE KEY-----`);
- valor entre aspas atribuído a um nome que contém `senha`, `password`,
  `token`, `secret`, `segredo` ou `api_key`, quando o valor parece segredo;
- arquivo `.env` ou `.env.<algo>` no repositório. O `.env.example` pode: ele
  leva só nomes e valores fictícios.

A regra de detecção mora no varredor (o que é "valor que parece segredo" está
em `parece_segredo`, lá), e aqui se decide o que reprova: os três reprovam.

É cinto de segurança, não varredor completo. Pega o descuido mais comum e
deixa passar o segredo sem aspas, o que só tem letras e o que está em formato
que o varredor não lê. O que protege de verdade é não gravar segredo em
arquivo: a regra está em docs/processo/guard-rails.md. O achado nunca mostra o
valor.

Ficam de fora os arquivos da lista `FORA_DA_CONFERENCIA`, do varredor. A pasta
com um arquivo `.ponte` é lida como as outras: a marca de cópia vale para as
verificações de formato, e aqui ela esconderia um segredo.

Exceções em tools/excecoes/segredos.txt, com a chave `arquivo:linha` (para um
arquivo `.env`, só o caminho dele).
"""

from __future__ import annotations

from tools import dados_sensiveis
from tools.comum import REPROVOU, Achado, Contexto
from tools.dados_sensiveis import (
    ARQUIVO_DE_AMBIENTE_DE_EXEMPLO,
    CREDENCIAL,
    TIPO_ARQUIVO_ENV,
    TIPO_CHAVE_PRIVADA,
)

NOME = "segredos"
DESCRICAO = "nenhuma chave privada, valor com cara de senha ou arquivo .env no repositório"

ARQUIVO_DE_EXCECOES = "tools/excecoes/segredos.txt"

_TROCAR = (
    "Se o valor já foi enviado ao servidor, considere-o vazado e troque-o na origem: "
    "apagar o arquivo não o tira do histórico."
)


def _do_arquivo_de_ambiente(nome: str) -> Achado:
    return Achado(
        nivel=REPROVOU,
        verificacao=NOME,
        arquivo=nome,
        mensagem="arquivo de ambiente no repositório: ele costuma guardar segredos",
        conserto=(
            f"tire-o do git com `git rm --cached {nome}`, confira que o .gitignore o cobre e "
            f"versione só um `{ARQUIVO_DE_AMBIENTE_DE_EXEMPLO}`, com nomes e valores "
            f"fictícios. {_TROCAR} Se o arquivo não guarda segredo e precisa ficar, proponha "
            f"à pessoa responsável a linha `{nome} | motivo` em {ARQUIVO_DE_EXCECOES}."
        ),
    )


def _do_conteudo(nome: str, local: int | str | None, tipo: str) -> Achado:
    onde = nome if local is None else f"{nome}:{local}"
    if tipo == TIPO_CHAVE_PRIVADA:
        mensagem = tipo
    else:
        mensagem = f"{tipo}: o valor parece segredo e não é mostrado aqui"
    if isinstance(local, str):
        mensagem += f" ({local})"
    return Achado(
        nivel=REPROVOU,
        verificacao=NOME,
        arquivo=nome,
        linha=local if isinstance(local, int) else None,
        mensagem=mensagem,
        conserto=(
            "tire o valor do arquivo: guarde-o fora do repositório e leia-o de uma variável "
            "de ambiente. Num exemplo, escreva um valor que se veja que é falso, como "
            f'"<seu-token>". {_TROCAR} Se é falso positivo, proponha à pessoa responsável a '
            f"linha `{onde} | motivo` em {ARQUIVO_DE_EXCECOES}."
        ),
    )


def verificar(ctx: Contexto) -> list[Achado]:
    achados = []
    # Com as cópias: um `.ponte` criado à mão não esconde um segredo.
    varredura = dados_sensiveis.varrer_repositorio(ctx.com_as_copias())
    for nome, (deteccoes, _motivo) in varredura.items():
        # Duas credenciais do mesmo tipo na mesma linha viram um achado só.
        credenciais = dict.fromkeys(
            (deteccao.local, deteccao.tipo)
            for deteccao in deteccoes
            if deteccao.categoria == CREDENCIAL
        )
        for local, tipo in credenciais:
            if tipo == TIPO_ARQUIVO_ENV:
                achados.append(_do_arquivo_de_ambiente(nome))
            else:
                achados.append(_do_conteudo(nome, local, tipo))
    return achados
