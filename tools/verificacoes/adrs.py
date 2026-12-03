"""Verificação `adrs`: o formato e a coerência das ADRs de docs/adr/.

O que confere, em cada arquivo `.md` da pasta (fora o README e o modelo):

- o nome `NNNN-titulo.md`, com o título dentro do teto de `adr_slug_max`;
- a numeração a partir de 0001, sem buracos nem números repetidos;
- a primeira linha `# ADR NNNN: Título`, com o número do nome;
- o `Status`: `Proposta`, `Aceita` ou `Revogada pela [ADR NNNN](arquivo.md)`, sem
  outra nota. A ADR que revoga existe, está `Aceita` e o link aponta o arquivo dela;
- a `Data` no formato AAAA-MM-DD;
- que nenhum campo do cabeçalho aparece duas vezes (as ferramentas leem e trocam
  só a primeira linha, e quem lê o arquivo pode ver a outra);
- as seções obrigatórias;
- que só a `Proposta` tem campo por preencher.

As regras estão na ADR 0001 (docs/adr/0001-registrar-decisoes-com-adrs.md).
"""

from __future__ import annotations

import datetime
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from tools.adr import linhas_com_marcador
from tools.comum import (
    PASTA_ADR,
    RE_ARQUIVO_ADR,
    RE_CAMPO,
    RE_STATUS_REVOGADA,
    RE_TITULO_ADR,
    REPROVOU,
    SECOES_DA_ADR,
    STATUS_ACEITA,
    STATUS_PROPOSTA,
    Achado,
    Contexto,
    campos,
    campos_repetidos,
    secoes,
)

NOME = "adrs"
DESCRICAO = "nome, numeração, título, status, data e seções das ADRs"

FORA = {"README.md", "template.md"}
TRES_STATUS = (
    f"`{STATUS_PROPOSTA}`, `{STATUS_ACEITA}` ou `Revogada pela [ADR NNNN](NNNN-titulo.md)`"
)
RE_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class _Registro:
    numero: int
    caminho: str
    texto: str
    campos: dict[str, str]

    @property
    def status(self) -> str:
        return self.campos.get("Status", "")


def _achado(arquivo: str, mensagem: str, conserto: str, linha: int | None = None) -> Achado:
    return Achado(
        nivel=REPROVOU,
        verificacao=NOME,
        arquivo=arquivo,
        mensagem=mensagem,
        linha=linha,
        conserto=conserto,
    )


def _linha_do_campo(texto: str, nome: str) -> int | None:
    """Número da linha do campo `- **Nome:**` no cabeçalho, ou None."""
    for numero, linha in enumerate(texto.split("\n"), start=1):
        if linha.startswith("## "):
            break
        achou = RE_CAMPO.match(linha)
        if achou and achou.group(1).strip() == nome:
            return numero
    return None


def _data_valida(valor: str) -> bool:
    if not RE_DATA.match(valor):
        return False
    try:
        datetime.date.fromisoformat(valor)
    except ValueError:
        return False
    return True


def _vigente(numero: int, por_numero: dict[int, _Registro]) -> _Registro | None:
    """Segue a cadeia de revogações até a ADR `Aceita`, ou None se não chega a uma."""
    for _ in range(len(por_numero) + 1):
        registro = por_numero.get(numero)
        if registro is None:
            return None
        if registro.status == STATUS_ACEITA:
            return registro
        achou = RE_STATUS_REVOGADA.match(registro.status)
        if not achou:
            return None
        numero = int(achou.group(1))
    return None


def _do_status(registro: _Registro, por_numero: dict[int, _Registro]) -> list[Achado]:
    linha = _linha_do_campo(registro.texto, "Status")
    status = registro.status
    if linha is None:
        return [
            _achado(
                registro.caminho,
                "falta o campo `- **Status:**` no cabeçalho",
                f"acrescente a linha `- **Status:**` com {TRES_STATUS}",
            )
        ]
    if status in (STATUS_PROPOSTA, STATUS_ACEITA):
        return []
    achou = RE_STATUS_REVOGADA.match(status)
    if not achou:
        return [
            _achado(
                registro.caminho,
                f"o status `{status}` não é um dos três aceitos",
                f"escreva só {TRES_STATUS}, sem outra nota na linha",
                linha,
            )
        ]
    numero, alvo = int(achou.group(1)), achou.group(2)
    outra = por_numero.get(numero)
    if outra is None:
        return [
            _achado(
                registro.caminho,
                f"o status diz que a ADR {numero:04d} a revoga, e essa ADR não existe",
                "corrija o número para o da ADR que a substitui",
                linha,
            )
        ]
    achados = []
    if outra.status != STATUS_ACEITA:
        vigente = _vigente(numero, por_numero)
        if vigente is not None and vigente.numero != registro.numero:
            nome = posixpath.basename(vigente.caminho)
            conserto = (
                "aponte a ADR que vale hoje: troque o status para "
                f"`Revogada pela [ADR {vigente.numero:04d}]({nome})`"
            )
        else:
            conserto = (
                f"a ADR que revoga precisa estar `{STATUS_ACEITA}`: peça o aceite da "
                f"{numero:04d} ou devolva esta ADR ao status anterior"
            )
        achados.append(
            _achado(
                registro.caminho,
                f"a ADR {numero:04d}, que a revoga, está com o status `{outra.status}`",
                conserto,
                linha,
            )
        )
    destino = posixpath.normpath(posixpath.join(PASTA_ADR, unquote(alvo)))
    if destino != outra.caminho:
        achados.append(
            _achado(
                registro.caminho,
                f"o link do status aponta `{alvo}`, que não é o arquivo da ADR {numero:04d}",
                f"troque o link para `{posixpath.basename(outra.caminho)}`",
                linha,
            )
        )
    return achados


def _do_conteudo(registro: _Registro, por_numero: dict[int, _Registro]) -> list[Achado]:
    achados = []
    primeira = registro.texto.split("\n", 1)[0].rstrip()
    titulo = RE_TITULO_ADR.match(primeira)
    if not titulo:
        achados.append(
            _achado(
                registro.caminho,
                "a primeira linha não segue o formato `# ADR NNNN: Título`",
                f"escreva `# ADR {registro.numero:04d}: <título da decisão>` na primeira linha",
                1,
            )
        )
    elif int(titulo.group(1)) != registro.numero:
        achados.append(
            _achado(
                registro.caminho,
                f"a primeira linha diz ADR {titulo.group(1)}, e o nome do arquivo diz "
                f"{registro.numero:04d}",
                f"use o número do nome do arquivo: `# ADR {registro.numero:04d}: ...`",
                1,
            )
        )

    for nome, linhas in campos_repetidos(registro.texto).items():
        lista = ", ".join(str(linha) for linha in linhas[:-1]) + f" e {linhas[-1]}"
        achados.append(
            _achado(
                registro.caminho,
                f"o campo `{nome}` aparece {len(linhas)} vezes no cabeçalho (linhas {lista}): "
                "as ferramentas leem e trocam só a primeira, e quem lê pode ver a outra",
                f"deixe uma linha só de `- **{nome}:**`, com o valor que vale",
                linhas[1],
            )
        )
    achados.extend(_do_status(registro, por_numero))

    data = registro.campos.get("Data")
    if data is None or not _data_valida(data):
        achados.append(
            _achado(
                registro.caminho,
                "falta o campo `- **Data:**` no cabeçalho"
                if data is None
                else f"a data `{data}` não é uma data válida no formato AAAA-MM-DD",
                "escreva a data da decisão, como em `- **Data:** 2026-01-15`",
                _linha_do_campo(registro.texto, "Data"),
            )
        )

    existentes = secoes(registro.texto)
    faltam = [nome for nome in SECOES_DA_ADR if nome not in existentes]
    if faltam:
        achados.append(
            _achado(
                registro.caminho,
                "faltam as seções: " + ", ".join(f"`## {nome}`" for nome in faltam),
                "acrescente-as na ordem do modelo (docs/adr/template.md)",
            )
        )

    pendentes = linhas_com_marcador(registro.texto)
    if pendentes and registro.status != STATUS_PROPOSTA:
        numeros = ", ".join(str(numero) for numero, _ in pendentes)
        achados.append(
            _achado(
                registro.caminho,
                f"a ADR não é `{STATUS_PROPOSTA}` e ainda tem campo por preencher "
                f"(linhas {numeros})",
                "preencha cada campo e apague o comentário: só a Proposta fica por preencher",
                pendentes[0][0],
            )
        )
    return achados


def _da_numeracao(registros: list[_Registro]) -> list[Achado]:
    achados = []
    por_numero: dict[int, list[_Registro]] = {}
    for registro in registros:
        por_numero.setdefault(registro.numero, []).append(registro)
    for numero, grupo in sorted(por_numero.items()):
        if len(grupo) > 1:
            nomes = ", ".join(posixpath.basename(r.caminho) for r in grupo)
            for registro in grupo[1:]:
                achados.append(
                    _achado(
                        registro.caminho,
                        f"o número {numero:04d} está em mais de um arquivo: {nomes}",
                        "dê à ADR mais nova o próximo número livre, no nome e na primeira "
                        "linha, e corrija os links que apontam para ela",
                    )
                )
    numeros = sorted(por_numero)
    faltam = [n for n in range(1, numeros[-1] + 1) if n not in por_numero] if numeros else []
    if faltam:
        depois = next(n for n in numeros if n > faltam[0])
        mostra = ", ".join(f"{n:04d}" for n in faltam[:5]) + (", ..." if len(faltam) > 5 else "")
        achados.append(
            _achado(
                por_numero[depois][0].caminho,
                f"a numeração tem buraco: falta {mostra}",
                "a numeração é seguida, a partir de 0001: renumere este arquivo e os "
                "seguintes, ou restaure a ADR que falta (ADR não se apaga: revoga-se)",
            )
        )
    return achados


def verificar(ctx: Contexto) -> list[Achado]:
    limite = int(str(ctx.config["adr_slug_max"]))
    achados: list[Achado] = []
    registros: list[_Registro] = []
    for caminho in ctx.arquivos():
        if caminho.parent != Path(PASTA_ADR) or caminho.suffix != ".md" or caminho.name in FORA:
            continue
        relativo = caminho.as_posix()
        nome = RE_ARQUIVO_ADR.match(caminho.name)
        if not nome:
            achados.append(
                _achado(
                    relativo,
                    "o nome do arquivo não segue o formato `NNNN-titulo.md` (quatro dígitos, "
                    "minúsculas sem acento, números e hífens)",
                    "renomeie o arquivo. Para criar uma ADR já com o nome certo: "
                    '`uv run python tools/adr.py nova "Título"`',
                )
            )
            continue
        if len(nome.group(2)) > limite:
            achados.append(
                _achado(
                    relativo,
                    f"o título no nome do arquivo tem {len(nome.group(2))} caracteres, e o teto "
                    f"de `adr_slug_max` é {limite}",
                    "encurte o nome do arquivo (o título inteiro fica na primeira linha) e "
                    "corrija os links que apontam para ele",
                )
            )
        texto = ctx.texto(caminho)
        if texto is None:
            achados.append(
                _achado(relativo, "o arquivo não é texto em UTF-8", "grave-o de novo em UTF-8")
            )
            continue
        texto = texto.replace("\r\n", "\n")
        registros.append(_Registro(int(nome.group(1)), relativo, texto, campos(texto)))

    por_numero: dict[int, _Registro] = {}
    for registro in registros:
        por_numero.setdefault(registro.numero, registro)
    for registro in registros:
        achados.extend(_do_conteudo(registro, por_numero))
    achados.extend(_da_numeracao(registros))
    return achados
