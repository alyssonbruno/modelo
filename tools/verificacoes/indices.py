"""Verificação `indices`: as tabelas geradas dos índices estão em dia.

O que confere: a tabela de docs/adr/README.md e a de docs/sessoes/README.md são as
que `tools/indices.py` geraria agora. Usa a mesma função de
`uv run python tools/indices.py --conferir`, sem gravar nada.
"""

from __future__ import annotations

from tools import indices as gerador
from tools.comum import REPROVOU, Achado, Contexto

NOME = "indices"
DESCRICAO = "as tabelas geradas dos índices de ADRs e de sessões estão em dia"

CONSERTO = "rode `uv run python tools/indices.py` e inclua o arquivo no commit"


def verificar(ctx: Contexto) -> list[Achado]:
    try:
        desatualizados = gerador.gerar(ctx.raiz, conferir=True)
    except gerador.ErroDeIndice as erro:
        return [
            Achado(
                nivel=REPROVOU,
                verificacao=NOME,
                arquivo=erro.arquivo,
                mensagem=f"o índice não pode ser gerado: {erro}",
                conserto=f"corrija o arquivo e {CONSERTO}",
            )
        ]
    return [
        Achado(
            nivel=REPROVOU,
            verificacao=NOME,
            arquivo=caminho,
            mensagem="a tabela gerada do índice está desatualizada",
            conserto=CONSERTO,
        )
        for caminho in desatualizados
    ]
