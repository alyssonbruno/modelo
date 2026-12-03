"""A pasta tools/excecoes/ só traz listas de exceções, com motivo, de verificação que existe.

Uso:
    uv run python tools/verificar.py --so excecoes

O que confere:

- a pasta `tools/excecoes/` só traz o README.md e os arquivos `<NOME>.txt`, sem
  subpastas. Outro arquivo ali não é lido por verificação nenhuma como lista, e
  a pasta não é lugar de guardar dado;

e, em cada `.txt` de `tools/excecoes/`:

- o nome do arquivo é o `NOME` de uma verificação. Um arquivo de verificação
  que não existe (apagada, renomeada, nome digitado errado) é uma lista que
  ninguém lê: a exceção parece valer e não vale;
- toda linha útil tem a forma `chave | motivo`. Linha sem motivo não vale
  (`tools.comum.ler_excecoes` a descarta), e o caso que ela queria liberar
  continua reprovado. O motivo é o que permite apagar a exceção um dia.

Esta verificação não tem arquivo de exceções. O formato dos arquivos está em
tools/excecoes/README.md.
"""

from __future__ import annotations

from tools.comum import PASTA_EXCECOES, REPROVOU, Achado, Contexto, ler_excecoes

NOME = "excecoes"
DESCRICAO = "toda exceção tem motivo e todo arquivo de exceções é de uma verificação que existe"

# O único arquivo da pasta que não é lista de exceções.
ARQUIVO_DE_APRESENTACAO = "README.md"


def nomes_das_verificacoes() -> list[str]:
    """Os `NOME` das verificações que o executor carrega."""
    # Importado aqui, dentro da função: o executor é quem importa este módulo.
    from tools import verificar as executor

    return [modulo.NOME for modulo in executor.modulos()]


def verificar(ctx: Contexto) -> list[Achado]:
    nomes = nomes_das_verificacoes()
    achados = []
    for caminho in ctx.arquivos(com_copias=True):
        arquivo = caminho.as_posix()
        if not arquivo.startswith(PASTA_EXCECOES + "/"):
            continue
        na_pasta = caminho.parent.as_posix() == PASTA_EXCECOES
        if na_pasta and caminho.name == ARQUIVO_DE_APRESENTACAO:
            continue
        if not na_pasta or caminho.suffix != ".txt":
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=arquivo,
                    mensagem="o arquivo não é lista de exceções: nenhuma verificação o lê como "
                    "lista, e a pasta não guarda outra coisa",
                    conserto=(
                        f"tire o arquivo de {PASTA_EXCECOES}/. A pasta só traz o "
                        f"{ARQUIVO_DE_APRESENTACAO} e um `<nome-da-verificação>.txt` por "
                        "verificação, sem subpastas"
                    ),
                )
            )
            continue
        if caminho.stem not in nomes:
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=arquivo,
                    mensagem=f"não existe a verificação `{caminho.stem}`: ninguém lê este arquivo",
                    conserto=(
                        "dê ao arquivo o nome de uma verificação "
                        "(`uv run python tools/verificar.py --lista` mostra os nomes) ou apague-o"
                    ),
                )
            )
        if ctx.texto(caminho) is None:
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=arquivo,
                    mensagem="o arquivo não é texto em UTF-8: nenhuma exceção dele vale",
                    conserto="grave o arquivo de novo em UTF-8",
                )
            )
            continue
        _, sem_motivo = ler_excecoes(ctx.raiz / caminho)
        for linha in sem_motivo:
            achados.append(
                Achado(
                    nivel=REPROVOU,
                    verificacao=NOME,
                    arquivo=arquivo,
                    linha=linha,
                    mensagem="exceção sem motivo: a linha não vale",
                    conserto="escreva a linha na forma `chave | motivo`, ou apague-a",
                )
            )
    return achados
