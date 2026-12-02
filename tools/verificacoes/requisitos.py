"""Os arquivos de requisitos estão em dia com o uv.lock.

Os `requirements*.txt` são o caminho de quem não tem o uv
(docs/processo/contornos.md). São gerados do `uv.lock`: se ele muda e os
arquivos ficam para trás, quem instala com o `pip` recebe versões diferentes
das que foram testadas.
"""

from __future__ import annotations

from tools import requisitos
from tools.comum import REPROVOU, Achado, Contexto, ErroDeUso

NOME = "requisitos"
DESCRICAO = "os requirements*.txt trazem os pacotes e as versões do uv.lock"


def verificar(ctx: Contexto) -> list[Achado]:
    try:
        problemas = requisitos.diferencas(ctx.raiz)
    except ErroDeUso as erro:
        return [
            Achado(
                nivel=REPROVOU,
                verificacao=NOME,
                arquivo=requisitos.ARQUIVO_LOCK,
                mensagem=str(erro),
                conserto="uv lock",
            )
        ]
    return [
        Achado(
            nivel=REPROVOU,
            verificacao=NOME,
            arquivo=arquivo,
            mensagem=problema,
            conserto="uv run python tools/requisitos.py (gera os dois arquivos do uv.lock)",
        )
        for arquivo, problema in problemas
    ]
