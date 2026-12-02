"""Dados pessoais fora do repositório: e-mails de verdade e sequências com formato de CPF.

O que confere, em cada arquivo de texto:

- endereço de e-mail cujo domínio não está em `dominios_de_exemplo`, de
  `[tool.modelo]` no pyproject.toml. Um item da lista que começa com "." vale
  como terminação; os outros valem para o domínio e para os subdomínios dele;
- sequência com o formato de CPF: três grupos de três dígitos separados por
  ponto, um hífen e dois dígitos.

Os dois reprovam. A conferência é só do formato: ela não sabe se o endereço ou
o número pertence a alguém. Também não reconhece nome, telefone nem endereço
residencial; para nomes, existe a verificação `termos`. A regra inteira sobre
dados pessoais está em docs/processo/guard-rails.md.

Ficam de fora: `uv.lock` e `requirements*.txt` (gerados, só com nomes de
pacotes), a pasta tools/excecoes/ (as chaves repetem os trechos aceitos) e as
pastas com um arquivo `.ponte` (cópias feitas por tools/pontes.py).

Exceções em tools/excecoes/privacidade.txt, com a chave `arquivo:trecho`.
"""

from __future__ import annotations

import re
import string
from fnmatch import fnmatch
from pathlib import Path

from tools.comum import PASTA_EXCECOES, REPROVOU, Achado, Contexto

NOME = "privacidade"
DESCRICAO = "nenhum e-mail fora dos domínios de exemplo nem sequência com formato de CPF"

# Gerados a partir das dependências: trazem só nomes de pacotes.
ARQUIVOS_GERADOS = ("uv.lock", "requirements*.txt")

# O domínio se acha a partir do "@"; a parte de antes se lê de trás para a frente.
# Assim uma linha muito longa sem "@" não custa nada.
_RE_DOMINIO = re.compile(r"@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})")
_LETRAS_DO_USUARIO = frozenset(string.ascii_letters + string.digits + "._%+-")
_USUARIO_MAX = 64  # tamanho máximo da parte de antes do "@" num endereço
# "git@servidor" é o usuário de conexão dos serviços de hospedagem: não identifica uma pessoa.
_USUARIOS_DE_SERVICO = frozenset({"git"})

_RE_CPF = re.compile(r"(?<![\d.])\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")

# Quantas linhas a mensagem lista quando o mesmo trecho se repete no arquivo.
_LINHAS_NA_MENSAGEM = 5


def dominio_de_exemplo(dominio: str, aceitos: list[str]) -> bool:
    """Diz se o domínio é um dos reservados para exemplos."""
    dominio = dominio.lower()
    for aceito in aceitos:
        aceito = aceito.lower()
        if aceito.startswith("."):
            if dominio.endswith(aceito):
                return True
        elif dominio == aceito or dominio.endswith("." + aceito):
            return True
    return False


def emails(linha: str) -> list[tuple[str, str]]:
    """Endereços de e-mail de uma linha, como pares (endereço, domínio)."""
    achados = []
    for achou in _RE_DOMINIO.finditer(linha):
        inicio = achou.start()
        limite = max(0, inicio - _USUARIO_MAX)
        while inicio > limite and linha[inicio - 1] in _LETRAS_DO_USUARIO:
            inicio -= 1
        usuario = linha[inicio : achou.start()]
        if inicio > 0 and linha[inicio - 1] == "\\":
            # Em código, "\n@arquivo.md" não é endereço: o "n" é da sequência de escape.
            usuario = usuario[1:]
        usuario = usuario.lstrip("._%+-")
        if usuario and usuario not in _USUARIOS_DE_SERVICO:
            achados.append((usuario + achou.group(0), achou.group(1)))
    return achados


def cpfs(linha: str) -> list[str]:
    """Sequências com o formato de CPF de uma linha."""
    return [achou.group(0) for achou in _RE_CPF.finditer(linha)]


def _arquivos_de_conteudo(ctx: Contexto) -> list[Path]:
    """Arquivos do repositório, menos as cópias de skills feitas por tools/pontes.py."""
    arquivos = ctx.arquivos()
    pontes = {arquivo.parent for arquivo in arquivos if arquivo.name == ".ponte"}
    return [arquivo for arquivo in arquivos if not pontes.intersection(arquivo.parents)]


def _fica_de_fora(arquivo: Path) -> bool:
    if arquivo.as_posix().startswith(PASTA_EXCECOES + "/"):
        return True
    return any(fnmatch(arquivo.name, padrao) for padrao in ARQUIVOS_GERADOS)


def _onde_mais(linhas: list[int]) -> str:
    """Complemento da mensagem quando o trecho aparece em mais de uma linha."""
    if len(linhas) < 2:
        return ""
    mostradas = ", ".join(str(numero) for numero in linhas[:_LINHAS_NA_MENSAGEM])
    resto = "..." if len(linhas) > _LINHAS_NA_MENSAGEM else ""
    return f" (em {len(linhas)} linhas deste arquivo: {mostradas}{resto})"


def _achado(tipo: str, arquivo: str, trecho: str, linhas: list[int]) -> Achado:
    excecao = (
        f"proponha à pessoa responsável a linha `{arquivo}:{trecho} | motivo` "
        "em tools/excecoes/privacidade.txt"
    )
    if tipo == "e-mail":
        mensagem = f"endereço de e-mail fora dos domínios de exemplo: {trecho}"
        conserto = (
            "troque por um endereço fictício num domínio de exemplo, como pessoa@example.com "
            "(a lista é `dominios_de_exemplo`, no pyproject.toml). Se o endereço é público e "
            f"precisa ficar, {excecao}"
        )
    else:
        mensagem = f"sequência com formato de CPF: {trecho}"
        conserto = (
            "apague o número ou mostre só o formato, com letras no lugar dos dígitos "
            f"(ddd.ddd.ddd-dd). Se não é CPF, {excecao}"
        )
    return Achado(
        nivel=REPROVOU,
        verificacao=NOME,
        arquivo=arquivo,
        linha=linhas[0],
        mensagem=mensagem + _onde_mais(linhas),
        conserto=conserto,
    )


def verificar(ctx: Contexto) -> list[Achado]:
    aceitos = [str(dominio) for dominio in ctx.config.get("dominios_de_exemplo") or []]
    excecoes = ctx.excecoes(NOME)
    achados = []
    for arquivo in _arquivos_de_conteudo(ctx):
        if _fica_de_fora(arquivo):
            continue
        texto = ctx.texto(arquivo)
        if not texto:
            continue
        nome = arquivo.as_posix()
        # (tipo, trecho) -> linhas: o mesmo trecho repetido no arquivo vira um achado só.
        vistos: dict[tuple[str, str], list[int]] = {}
        for numero, linha in enumerate(texto.split("\n"), start=1):
            trechos = [("cpf", cpf) for cpf in cpfs(linha)]
            if "@" in linha:
                trechos += [
                    ("e-mail", endereco)
                    for endereco, dominio in emails(linha)
                    if not dominio_de_exemplo(dominio, aceitos)
                ]
            for chave in dict.fromkeys(trechos):
                vistos.setdefault(chave, []).append(numero)
        for (tipo, trecho), linhas in vistos.items():
            if f"{nome}:{trecho}" not in excecoes:
                achados.append(_achado(tipo, nome, trecho, linhas))
    return achados
