"""Segredos fora do repositório: chaves privadas, valores com cara de senha e arquivos .env.

O que confere: as credenciais do nível "achado" que o varredor
tools/dados_sensiveis.py acha em cada arquivo do repositório. São, entre
outras:

- cabeçalho de chave privada (`-----BEGIN ... PRIVATE KEY-----`);
- valor atribuído a um nome de credencial (`senha`, `password`, `token`,
  `secret`, `segredo`, `api_key`...), quando o valor parece segredo;
- arquivo `.env`, `.env.<algo>` ou de nome terminado em `.env` no repositório. O
  `.env.example` pode: ele leva só nomes e valores fictícios.

A regra de detecção mora no varredor, e a lista inteira dos formatos está na
docstring dele. Aqui se decide o que reprova: toda credencial do nível achado.
Os indícios do varredor, que pedem o julgamento de uma pessoa, não reprovam.

É cinto de segurança, não varredor completo: deixa passar o segredo sem formato
conhecido e o que está em arquivo que o varredor não lê. O que protege de
verdade é não gravar segredo em arquivo: a regra está em
docs/processo/guard-rails.md. O achado nunca mostra o valor.

Esta verificação lê os arquivos como estão agora. O segredo gravado num commit
e apagado no seguinte é assunto da verificação `historico`.

Fica de fora o que está em `FORA_DA_CONFERENCIA`, no varredor: a lista de
exceções da verificação `privacidade`, em que as chaves repetem os trechos
aceitos. A pasta com um arquivo `.ponte` é lida como as outras: a marca de
cópia vale para as verificações de formato, e aqui ela esconderia um segredo.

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
