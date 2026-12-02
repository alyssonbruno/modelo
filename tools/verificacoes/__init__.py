"""Verificações do repositório, uma por módulo.

Contrato de cada módulo (o executor é tools/verificar.py):

    NOME = "nome-curto"                 # o que --so e a saída mostram
    DESCRICAO = "o que ela confere"     # uma linha
    PRECISA_DE_BASE = False             # True: só roda com --base

    def verificar(ctx: Contexto) -> list[Achado]:
        ...

A função recebe um `tools.comum.Contexto` e devolve os achados, sem imprimir
nada e sem alterar arquivos. Módulos cujo nome começa com "_" não são
carregados.

Exceções de uma verificação ficam em tools/excecoes/<NOME>.txt, uma por linha,
no formato `chave | motivo` (ver `Contexto.excecoes`).
"""
