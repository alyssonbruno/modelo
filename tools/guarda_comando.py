"""Guarda de comandos: diz se um agente pode rodar um comando de shell, sem executá-lo.

Uso:
    uv run python tools/guarda_comando.py --comando "git push --force"
    uv run python tools/guarda_comando.py -- git push --force
    uv run python tools/guarda_comando.py --stdin                (lê o comando da entrada padrão)
    uv run python tools/guarda_comando.py --stdin --campo a.b    (a entrada é JSON; o comando
                                                                  está no campo "b" de "a")
    opções: --ramo NOME (padrão: o ramo atual)

O que faz: separa o comando em trechos (nos operadores `&&`, `||`, `;`, `|` e
nas quebras de linha, respeitando as aspas) e olha o programa e os argumentos de
cada trecho. Texto entre aspas não bloqueia: uma mensagem de commit pode citar
um comando proibido. O que o shell executaria por dentro também é avaliado:
`sh -c "..."`, `$(...)` e crases, mesmo entre aspas duplas. Não executa nada e
não altera nenhum arquivo.

Códigos de saída: 0 = liberado, sem imprimir nada; 2 = bloqueado, com `motivo:`
e `alternativa:` em stderr. Erro de uso também sai com 2: na dúvida, a guarda
fecha.

As regras, cada uma com motivo e alternativa segura:
    reescrita-de-historico   envio forçado, rebase, filter-branch e filter-repo
    perda-de-trabalho        reset --hard, clean -f, descartar tudo, apagar ramo, etiqueta e stash
    ramo-protegido           commit, envio e merge em ramo de `ramos_protegidos`
    contorno-das-protecoes   --no-verify, core.hooksPath, mexer em .git/hooks
    mesclar-pr               os comandos de `comandos_de_mesclar`
    apagar-em-massa          remoção recursiva fora de `pastas_descartaveis` e da pasta temporária
    segredos                 ler o `.env` e as variantes dele (o `.env.example` pode)
    baixar-e-executar        saída de curl ou de wget entregue a um interpretador

As listas entre crases moram em [tool.modelo] do pyproject.toml.

Limites: é cinto de segurança contra acidente, não fronteira. A guarda só vê o
comando que recebe. Não vê o que um script faz por dentro, não resolve apelidos
nem variáveis do shell, e a ferramenta de editar arquivos não passa por ela. A
leitura segue as regras do shell POSIX (aspas, escapes, operadores): em outros
shells, como os do Windows, ela pega menos. A fronteira é a regra do servidor
(docs/processo/proteger-o-ramo-principal.md). Como ligar a guarda a uma
ferramenta: docs/processo/guard-rails.md.
"""

from __future__ import annotations

import argparse
import dataclasses
import itertools
import json
import posixpath
import re
import shlex
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.comum import RAIZ, ErroDeUso, configuracao, ramo_atual


@dataclass(frozen=True)
class Bloqueio:
    """Por que um comando não roda e o que fazer no lugar."""

    regra: str
    motivo: str
    alternativa: str


# --------------------------------------------------------------------------
# Leitura do comando: do texto para os trechos
# --------------------------------------------------------------------------


@dataclass
class Trecho:
    """Um comando simples: o que fica entre dois operadores do shell."""

    palavras: list[str] = field(default_factory=list)  # programa e argumentos, sem as aspas
    saidas: list[str] = field(default_factory=list)  # arquivos que recebem a saída (>, >>)
    entradas: list[str] = field(default_factory=list)  # arquivos lidos pela entrada (<)
    internos: list[str] = field(default_factory=list)  # comandos de $(...), de crases e de <(...)
    corpo: str = ""  # texto entregue pela entrada com <<MARCA
    liga: str = ""  # operador que vem depois: "|", "&&", ";"...


_SEPARADORES = ("&&", "||", ";;", "|&", ";", "|", "&", "(", ")")
_REDIRECOES = ("&>>", "&>", ">>", ">&", ">|", "<<<", "<<-", "<<", "<&", "<>", ">", "<")
# O que a palavra depois de cada redireção é. As que faltam aqui são arquivos de saída.
_PAPEIS = {"<": "entrada", "<<": "marca", "<<-": "marca-com-tabs", "<<<": "texto", "<&": "texto"}


def _comeca_com(texto: str, posicao: int, opcoes: tuple[str, ...]) -> str:
    return next((opcao for opcao in opcoes if texto.startswith(opcao, posicao)), "")


def _fecha_parentese(texto: str, posicao: int) -> int:
    """Posição do ")" que fecha o parêntese aberto antes de `posicao`, pulando as aspas."""
    nivel = 1
    while posicao < len(texto):
        letra = texto[posicao]
        if letra == "\\":
            posicao += 2
            continue
        if letra == "'":
            fim = texto.find("'", posicao + 1)
            posicao = len(texto) if fim < 0 else fim + 1
            continue
        if letra == '"':
            posicao += 1
            while posicao < len(texto) and texto[posicao] != '"':
                posicao += 2 if texto[posicao] == "\\" else 1
        elif letra == "(":
            nivel += 1
        elif letra == ")":
            nivel -= 1
            if nivel == 0:
                return posicao
        posicao += 1
    return len(texto)


class _Leitor:
    """Lê o comando letra a letra, como o shell: aspas, escapes, operadores e redireções."""

    def __init__(self, texto: str) -> None:
        self.texto = texto
        self.posicao = 0
        self.trechos = [Trecho()]
        self.palavra: str | None = None  # None: fora de palavra
        self.papel = ""  # o que a próxima palavra é ("" = argumento)
        self.marcas: list[tuple[Trecho, str, bool]] = []  # <<MARCA à espera do fim da linha

    def ler(self) -> list[Trecho]:
        texto = self.texto
        while self.posicao < len(texto):
            letra = texto[self.posicao]
            if letra == "'":
                fim = texto.find("'", self.posicao + 1)
                fim = len(texto) if fim < 0 else fim
                self._junta(texto[self.posicao + 1 : fim])
                self.posicao = fim + 1
            elif letra == '"':
                self._aspas_duplas()
            elif letra == "\\":
                seguinte = texto[self.posicao + 1 : self.posicao + 2]
                if seguinte != "\n":  # barra no fim da linha: o comando continua na outra
                    self._junta(seguinte)
                self.posicao += 2
            elif letra == "`" or texto.startswith(("$(", "<(", ">("), self.posicao):
                self._interno()
            elif letra == "#" and self.palavra is None:
                fim = texto.find("\n", self.posicao)
                self.posicao = len(texto) if fim < 0 else fim
            elif letra == "\n":
                self._separa("\n")
                self.posicao += 1
                self._pula_corpos()
            elif letra in " \t\r":
                self._fecha_palavra()
                self.posicao += 1
            elif redirecao := _comeca_com(texto, self.posicao, _REDIRECOES):
                if self.palavra is not None and self.palavra.isdigit():
                    self.palavra = None  # o número colado antes de ">" é o descritor
                self._fecha_palavra()
                self.papel = _PAPEIS.get(redirecao, "descritor" if redirecao == ">&" else "saida")
                self.posicao += len(redirecao)
            elif separador := _comeca_com(texto, self.posicao, _SEPARADORES):
                self._separa(separador)
                self.posicao += len(separador)
            else:
                self._junta(letra)
                self.posicao += 1
        self._fecha_palavra()
        return [t for t in self.trechos if t.palavras or t.saidas or t.entradas or t.internos]

    def _junta(self, pedaco: str) -> None:
        self.palavra = (self.palavra or "") + pedaco

    def _fecha_palavra(self) -> None:
        if self.palavra is None:
            return
        palavra, papel = self.palavra, self.papel
        self.palavra, self.papel = None, ""
        trecho = self.trechos[-1]
        if papel == "saida" or (papel == "descritor" and not (palavra.isdigit() or palavra == "-")):
            trecho.saidas.append(palavra)
        elif papel == "entrada":
            trecho.entradas.append(palavra)
        elif papel.startswith("marca"):
            self.marcas.append((trecho, palavra, papel.endswith("tabs")))
        elif not papel:
            trecho.palavras.append(palavra)

    def _separa(self, operador: str) -> None:
        self._fecha_palavra()
        self.papel = ""
        self.trechos[-1].liga = operador
        self.trechos.append(Trecho())

    def _aspas_duplas(self) -> None:
        texto = self.texto
        self.posicao += 1
        self._junta("")
        while self.posicao < len(texto) and texto[self.posicao] != '"':
            letra = texto[self.posicao]
            seguinte = texto[self.posicao + 1 : self.posicao + 2]
            if letra == "\\" and seguinte and seguinte in '"\\$`\n':
                if seguinte != "\n":
                    self._junta(seguinte)
                self.posicao += 2
            elif letra == "`" or texto.startswith("$(", self.posicao):
                self._interno()  # o shell executa a substituição mesmo entre aspas duplas
            else:
                self._junta(letra)
                self.posicao += 1
        self.posicao += 1

    def _interno(self) -> None:
        """Guarda o comando de uma substituição (crases, `$(...)`, `<(...)`), avaliado à parte."""
        texto = self.texto
        if texto[self.posicao] == "`":
            inicio = fim = self.posicao + 1
            while fim < len(texto) and texto[fim] != "`":
                fim += 2 if texto[fim] == "\\" else 1
        else:
            inicio = self.posicao + 2
            fim = _fecha_parentese(texto, inicio)
        self.trechos[-1].internos.append(texto[inicio:fim])
        self._junta("$()")
        self.posicao = fim + 1

    def _pula_corpos(self) -> None:
        """Depois da quebra de linha, guarda o texto de cada `<<MARCA` até a linha da marca."""
        texto = self.texto
        for trecho, marca, tira_tabs in self.marcas:
            linhas = []
            while self.posicao < len(texto):
                fim = texto.find("\n", self.posicao)
                fim = len(texto) if fim < 0 else fim
                linha = texto[self.posicao : fim]
                self.posicao = min(fim + 1, len(texto))
                if (linha.lstrip("\t") if tira_tabs else linha) == marca:
                    break
                linhas.append(linha)
            trecho.corpo += "\n".join(linhas) + "\n"
        self.marcas.clear()


def separar(comando: str) -> list[Trecho]:
    """Separa o comando em trechos, respeitando aspas, escapes e redireções."""
    return _Leitor(comando).ler()


# --------------------------------------------------------------------------
# Programa e argumentos de um trecho
# --------------------------------------------------------------------------

_RE_ATRIBUICAO = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_RE_PYTHON = re.compile(r"^(?:python[\d.]*|py)$")
_PALAVRAS_DO_SHELL = {"{", "}", "!", "if", "then", "elif", "else", "do", "while", "until", "time"}
# Programas que só rodam outro programa: o que interessa vem depois deles.
_ENVOLTORIOS = {"sudo", "command", "builtin", "exec", "nohup", "env", "nice", "xargs"}
_SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "pwsh", "powershell"}
_INTERPRETADORES = {"perl", "ruby", "node", "php"}
_EXECUTAM_SEMPRE = {"iex", "invoke-expression"}
_BAIXADORES = {"curl", "wget", "iwr", "irm", "invoke-webrequest", "invoke-restmethod"}
_LEITORES = {
    "cat", "tac", "nl", "less", "more", "head", "tail", "type", "get-content", "bat", "strings",
    "xxd", "od", "base64",
}  # fmt: skip
_SO_LEEM = {
    "ls", "dir", "cat", "head", "tail", "less", "more", "file", "stat", "wc", "test", "[", "echo",
    "printf", "grep", "diff",
}  # fmt: skip
_REMOVEDORES = {"rm", "rmdir", "rd", "del", "erase", "remove-item", "ri"}
_VARIAVEIS_DE_CONTORNO = {"SKIP", "PRE_COMMIT_ALLOW_NO_CONFIG"}
_VARIAVEIS_DE_TEMPORARIO = (
    "$TMPDIR", "${TMPDIR}", "$TEMP", "${TEMP}", "$TMP", "${TMP}", "%TEMP%", "%TMP%", "$env:TEMP",
    "$env:TMP",
)  # fmt: skip
# Pathspecs do git que querem dizer "tudo".
_TUDO = {".", "./", "*", ":/", ":/.", ":/*"}

_GIT_GLOBAIS_COM_VALOR = {
    "-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env",
}  # fmt: skip
# Opções do git cujo valor é a palavra seguinte. O valor não conta como opção nem como alvo.
_GIT_LONGAS_COM_VALOR = {
    "--message", "--file", "--author", "--date", "--trailer", "--fixup", "--reuse-message",
    "--reedit-message", "--template", "--cleanup", "--push-option", "--repo", "--receive-pack",
    "--exec", "--strategy", "--strategy-option", "--source", "--pathspec-from-file", "--exclude",
    "--local-user", "--into-name",
}  # fmt: skip
_GIT_CURTAS_COM_VALOR = {
    "commit": "mFcCt",
    "merge": "mFsX",
    "pull": "sX",
    "tag": "mFu",
    "push": "o",
    "stash": "m",
    "clean": "e",
    "restore": "s",
    "branch": "u",
    "revert": "m",
    "cherry-pick": "m",
}

_NIVEL_MAXIMO = 5  # profundidade de comandos dentro de comandos (sh -c, $(...))


def _nome(palavra: str) -> str:
    """Nome do programa: sem a pasta, sem `.exe` e em minúsculas."""
    return palavra.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")


def _programa(palavras: list[str]) -> tuple[str, list[str], list[str]]:
    """Devolve (programa, argumentos, o que veio antes: variáveis e envoltórios)."""
    antes: list[str] = []
    indice = 0
    while indice < len(palavras):
        palavra = palavras[indice]
        if palavra in _PALAVRAS_DO_SHELL or _RE_ATRIBUICAO.match(palavra):
            antes.append(palavra)
        elif _nome(palavra) in _ENVOLTORIOS:
            antes.append(_nome(palavra))
            while indice + 1 < len(palavras) and palavras[indice + 1].startswith("-"):
                indice += 1  # opções do envoltório
        else:
            return _nome(palavra), palavras[indice + 1 :], antes
        indice += 1
    return "", [], antes


def _subcomando(args: list[str]) -> tuple[str, list[str], list[str]]:
    """Subcomando do git e os argumentos dele, pulando as opções globais.

    Devolve também as chaves de configuração passadas por `-c chave=valor`.
    """
    chaves: list[str] = []
    indice = 0
    while indice < len(args):
        argumento = args[indice]
        if argumento in _GIT_GLOBAIS_COM_VALOR:
            if argumento == "-c" and indice + 1 < len(args):
                chaves.append(args[indice + 1].split("=", 1)[0].lower())
            indice += 2
        elif argumento.startswith("-"):
            indice += 1
        else:
            return argumento, args[indice + 1 :], chaves
    return "", [], chaves


def _argumentos(
    resto: list[str], curtas_com_valor: str = ""
) -> tuple[set[str], list[str], list[str]]:
    """Separa (opções, posicionais, o que vem depois de `--`).

    As opções saem sem o valor: `--force-with-lease=x` vira `--force-with-lease`,
    e `-am texto` vira `-a` e `-m`. O valor de uma opção não entra em nenhuma das
    listas: é assim que a mensagem de um commit nunca bloqueia.
    """
    opcoes: set[str] = set()
    posicionais: list[str] = []
    indice = 0
    while indice < len(resto):
        argumento = resto[indice]
        indice += 1
        if argumento == "--":
            return opcoes, posicionais, resto[indice:]
        if argumento.startswith("--"):
            nome = argumento.split("=", 1)[0]
            opcoes.add(nome)
            if "=" not in argumento and nome in _GIT_LONGAS_COM_VALOR:
                indice += 1
        elif argumento.startswith("-") and len(argumento) > 1:
            for lugar, letra in enumerate(argumento[1:], start=1):
                opcoes.add(f"-{letra}")
                if letra in curtas_com_valor:
                    if lugar == len(argumento) - 1:
                        indice += 1  # o valor é a palavra seguinte
                    break  # senão, o valor é o resto desta palavra
        else:
            posicionais.append(argumento)
    return opcoes, posicionais, []


# --------------------------------------------------------------------------
# Regras
# --------------------------------------------------------------------------

_SEM_FORCAR = "traga o ramo remoto por merge (`git pull --no-rebase`) e envie de novo, sem forçar"
_ENVIE_O_RAMO = "envie o ramo da sessão (`git push -u origin <ramo da sessão>`) e abra o PR"
_CONSERTE = (
    "conserte o que o gancho apontou. Se o gancho errou, registre no log da sessão e proponha o "
    "ajuste (docs/processo/guard-rails.md)"
)


def _historico(motivo: str, alternativa: str) -> Bloqueio:
    return Bloqueio("reescrita-de-historico", motivo, alternativa)


def _perda(motivo: str, alternativa: str) -> Bloqueio:
    return Bloqueio("perda-de-trabalho", motivo, alternativa)


def _protegido(motivo: str, alternativa: str) -> Bloqueio:
    return Bloqueio("ramo-protegido", motivo, alternativa)


def _contorno(motivo: str, alternativa: str = _CONSERTE) -> Bloqueio:
    return Bloqueio("contorno-das-protecoes", motivo, alternativa)


def _lista(config: Mapping[str, object], chave: str) -> list[str]:
    valor = config.get(chave, [])
    return [str(item) for item in valor] if isinstance(valor, list | tuple) else []


def _push(
    opcoes: set[str], posicionais: list[str], ramo: str, protegidos: list[str]
) -> Bloqueio | None:
    if opcoes & {"-n", "--dry-run"}:
        return None  # ensaio: o git mostra o que enviaria e não envia
    destinos = posicionais[1:]  # o primeiro posicional é o repositório remoto
    forcado = opcoes & {"-f", "--force", "--force-with-lease", "--force-if-includes"}
    if forcado or any(destino.startswith("+") for destino in destinos):
        return _historico(
            "o envio forçado troca o histórico do servidor pelo local e apaga os commits que "
            "outras sessões já enviaram",
            _SEM_FORCAR,
        )
    todos = sorted(opcoes & {"--all", "--mirror", "--branches"})
    if todos:
        return _protegido(
            f"`{todos[0]}` envia todos os ramos de uma vez, inclusive os protegidos", _ENVIE_O_RAMO
        )
    for destino in destinos:
        alvo = destino.rpartition(":")[2]
        if alvo in ("HEAD", "@"):
            alvo = ramo
        alvo = alvo.removeprefix("refs/heads/")
        if alvo in protegidos or "*" in alvo:
            return _protegido(
                f"o envio mudaria o ramo protegido `{alvo}`, que só muda por PR mesclado pela "
                "pessoa responsável",
                _ENVIE_O_RAMO,
            )
    if not destinos and ramo in protegidos and "--tags" not in opcoes:
        return _protegido(
            f"sem destino, o envio vai para o ramo atual, `{ramo}`, que é protegido", _ENVIE_O_RAMO
        )
    return None


def _git(
    args: list[str], antes: list[str], ramo: str, config: Mapping[str, object]
) -> Bloqueio | None:
    subcomando, resto, chaves = _subcomando(args)
    opcoes, posicionais, caminhos = _argumentos(resto, _GIT_CURTAS_COM_VALOR.get(subcomando, ""))
    protegidos = _lista(config, "ramos_protegidos")
    alvos = [*posicionais, *caminhos]

    # Contorno das proteções.
    if "core.hookspath" in chaves:
        return _contorno("`-c core.hooksPath=...` desliga os ganchos instalados neste comando")
    desliga = [a.split("=", 1)[0] for a in antes if a.split("=", 1)[0] in _VARIAVEIS_DE_CONTORNO]
    if desliga:
        return _contorno(f"a variável `{desliga[0]}` desliga ganchos do pre-commit")
    # O git aceita a opção abreviada, desde que não se confunda com outra.
    sem_ganchos = any("--no-verify".startswith(opcao) and len(opcao) >= 9 for opcao in opcoes)
    if sem_ganchos or (subcomando == "commit" and "-n" in opcoes):
        return _contorno("a opção pula os ganchos, que são as verificações deste repositório")
    muda_os_ganchos = any(posicional.lower() == "core.hookspath" for posicional in posicionais)
    so_le = "--get" in opcoes or posicionais[:1] == ["get"]
    if subcomando == "config" and muda_os_ganchos and not so_le:
        return _contorno(
            "mudar `core.hooksPath` desliga os ganchos instalados",
            "para só ler o valor, use `git config --get core.hooksPath`. Os ganchos mudam pelo "
            "`.pre-commit-config.yaml`, a pedido da pessoa responsável",
        )

    # Reescrita de histórico.
    if subcomando == "push":
        return _push(opcoes, posicionais, ramo, protegidos)
    if subcomando == "rebase" and not opcoes & {"--abort", "--quit"}:
        return _historico(
            "o rebase reescreve commits: quem já os recebeu fica com outro histórico, e o envio "
            "seguinte só passaria forçado",
            "para trazer outro ramo, `git merge <ramo>`. Para desfazer um commit, "
            "`git revert <commit>`",
        )
    com_rebase = opcoes & {"-r", "--rebase"} and "--rebase=false" not in resto
    if subcomando == "pull" and com_rebase:
        return _historico(
            "`git pull` com rebase reescreve os commits locais",
            "use `git pull --no-rebase`, que traz o ramo remoto por merge",
        )
    if subcomando in ("filter-branch", "filter-repo"):
        return _historico(
            f"`git {subcomando}` reescreve o histórico inteiro do repositório",
            "diga à pessoa responsável o que precisa sair do histórico. Se foi um segredo, o "
            "primeiro passo é trocá-lo",
        )

    # Perda de trabalho.
    if subcomando == "reset" and "--hard" in opcoes:
        return _perda(
            "`git reset --hard` descarta as alterações sem commit e não deixa registro",
            "guarde as alterações com `git stash` ou faça um commit. Para desfazer um commit, "
            "`git revert <commit>`",
        )
    if subcomando == "clean" and opcoes & {"-f", "--force"} and not opcoes & {"-n", "--dry-run"}:
        return _perda(
            "`git clean` com `-f` apaga arquivos que o git não acompanha e não recupera",
            "rode `git clean -n` para ver a lista e apague pelo nome só o que conferiu",
        )
    descarta_tudo = any(alvo in _TUDO for alvo in alvos)
    so_tira_do_indice = bool(opcoes & {"--staged", "-S"}) and not opcoes & {"--worktree", "-W"}
    if (subcomando == "checkout" and descarta_tudo) or (
        subcomando == "restore" and descarta_tudo and not so_tira_do_indice
    ):
        return _perda(
            "o comando descarta todas as alterações sem commit da pasta",
            "restaure arquivo por arquivo (`git restore <arquivo>`) ou guarde tudo com `git stash`",
        )
    if subcomando in ("checkout", "switch") and opcoes & {"-f", "--force", "--discard-changes"}:
        return _perda(
            "a troca de ramo forçada descarta as alterações sem commit",
            "faça um commit ou guarde as alterações com `git stash` antes de trocar de ramo",
        )
    if subcomando == "branch" and (
        "-D" in opcoes or (opcoes & {"-d", "--delete"} and opcoes & {"-f", "--force"})
    ):
        return _perda(
            "`git branch -D` apaga o ramo mesmo sem merge, e os commits dele ficam sem referência",
            "`git branch -d <ramo>` só apaga o que já foi mesclado. O resto fica para a pessoa "
            "responsável",
        )
    if subcomando == "tag" and opcoes & {"-d", "--delete"}:
        return _perda(
            "apagar uma etiqueta remove um ponto de referência do histórico",
            "peça à pessoa responsável, com o nome da etiqueta e o motivo",
        )
    if subcomando == "stash" and posicionais[:1] in (["drop"], ["clear"]):
        return _perda(
            f"`git stash {posicionais[0]}` apaga trabalho guardado, sem volta",
            "veja o que há com `git stash list` e recupere com `git stash apply`",
        )

    # Ramo protegido.
    if subcomando == "commit" and ramo in protegidos:
        return _protegido(
            f"o ramo `{ramo}` é protegido: ele só muda por PR mesclado pela pessoa responsável",
            "leve as alterações para um ramo próprio com `git switch -c <ramo>` e faça o commit "
            "nele. A skill `sessao` abre o ramo e o log",
        )
    if subcomando == "merge" and ramo in protegidos and not opcoes & {"--abort", "--quit"}:
        return _protegido(
            f"o merge no ramo protegido `{ramo}` é feito pela pessoa responsável, no PR",
            "deixe o PR pronto e avise. Para atualizar o ramo local, use `git pull --ff-only`",
        )
    return None


def _ramo_depois(nome: str, args: list[str], ramo: str) -> str:
    """Ramo em que o próximo trecho roda: muda depois de `git switch` e de `git checkout`."""
    if nome != "git":
        return ramo
    subcomando, resto, _ = _subcomando(args)
    if subcomando not in ("switch", "checkout"):
        return ramo
    opcoes, posicionais, caminhos = _argumentos(resto)
    cria = bool(opcoes & {"-b", "-B", "-c", "-C", "--create", "--force-create", "--orphan"})
    if not posicionais:
        return ramo
    if posicionais[0] == "-" or opcoes & {"-d", "--detach"}:
        return ""  # volta ao ramo anterior ou solta o HEAD: a guarda não sabe qual é
    if subcomando == "checkout" and not cria and (caminhos or len(posicionais) > 1):
        return ramo  # restaura arquivos, não troca de ramo
    return posicionais[0]


def _mescla_pr(nome: str, args: list[str], config: Mapping[str, object]) -> Bloqueio | None:
    sem_opcoes = [nome, *(a for a in args if not a.startswith("-"))]
    for comando in _lista(config, "comandos_de_mesclar"):
        partes = shlex.split(comando)
        if partes and sem_opcoes[: len(partes)] == partes:
            return Bloqueio(
                "mesclar-pr",
                f"`{comando}` mescla um PR, e quem mescla é a pessoa responsável, depois de "
                "revisar",
                "tire o PR do rascunho, diga na conversa o que foi verificado e espere",
            )
    return None


def _raizes_do_temporario() -> set[str]:
    """Pastas temporárias do sistema, em minúsculas e sem a barra do fim."""
    daqui = tempfile.gettempdir().replace("\\", "/")
    return {raiz.rstrip("/").lower() for raiz in ("/tmp", "/var/tmp", "/private/tmp", daqui)}


def _descartavel(alvo: str, pastas: list[str]) -> bool:
    """O alvo fica dentro de uma pasta descartável ou da pasta temporária do sistema?"""
    caminho = alvo.replace("\\", "/")
    for variavel in _VARIAVEIS_DE_TEMPORARIO:
        if caminho.startswith(f"{variavel}/"):
            resto = posixpath.normpath(caminho[len(variavel) + 1 :])
            return resto != "." and not resto.startswith("..")
    normal = posixpath.normpath(caminho)
    partes = [parte for parte in normal.split("/") if parte]
    temporarios = _raizes_do_temporario()
    if ".." in partes or normal.lower() in temporarios:
        return False  # sai da pasta, ou é a pasta temporária inteira
    if any(normal.lower().startswith(f"{raiz}/") for raiz in temporarios):
        return True
    return any(parte in pastas for parte in partes)


def _apaga_em_massa(
    nome: str, args: list[str], antes: list[str], config: Mapping[str, object]
) -> Bloqueio | None:
    if nome not in _REMOVEDORES:
        return None
    recursivo = False
    alvos: list[str] = []
    so_alvos = False
    for argumento in args:
        chave_do_windows = nome != "rm" and re.fullmatch(r"/[A-Za-z]", argumento)
        if so_alvos or not (argumento.startswith("-") or chave_do_windows):
            alvos.append(argumento)
        elif argumento == "--":
            so_alvos = True
        else:
            agrupadas = re.fullmatch(r"-[rRfivIdP]+", argumento) and set(argumento) & {"r", "R"}
            por_extenso = argumento == "--recursive" or argumento.lower() in ("/s", "-recurse")
            recursivo = recursivo or bool(agrupadas) or por_extenso
    if not recursivo:
        return None
    pastas = _lista(config, "pastas_descartaveis")
    fora = [alvo for alvo in alvos if not _descartavel(alvo, pastas)]
    if "xargs" in antes and not alvos:
        fora = ["o que chegar pela entrada"]
    if not fora:
        return None
    return Bloqueio(
        "apagar-em-massa",
        f"a remoção recursiva de `{fora[0]}` apaga uma pasta inteira, fora das pastas que se "
        "recriam (`pastas_descartaveis`, no pyproject.toml) e da pasta temporária do sistema",
        "se o conteúdo é versionado, use `git rm -r <pasta>` e faça o commit, que guarda a "
        "volta. Se não é, mostre o comando exato à pessoa responsável e deixe que ela o rode",
    )


def _le_segredo(nome: str, args: list[str], entradas: list[str]) -> Bloqueio | None:
    if nome not in _LEITORES:
        return None
    for argumento in [*args, *entradas]:
        arquivo = argumento.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if (arquivo == ".env" or arquivo.startswith(".env.")) and arquivo != ".env.example":
            return Bloqueio(
                "segredos",
                f"`{argumento}` guarda valores de segredos, e o agente não lê nem exibe segredo",
                "os nomes das variáveis estão no `.env.example`. Para saber se uma delas está "
                "preenchida, pergunte à pessoa responsável",
            )
    return None


def _executa_a_entrada(nome: str, args: list[str]) -> bool:
    """O programa vai executar como código o que chegar pela entrada padrão?"""
    if nome in _EXECUTAM_SEMPRE:
        return True
    if nome not in _SHELLS and nome not in _INTERPRETADORES and not _RE_PYTHON.match(nome):
        return False
    posicionais = [a for a in args if a == "-" or not a.startswith("-")]
    le_da_entrada = nome in _SHELLS and any(re.fullmatch(r"-[a-z]*s[a-z]*", a) for a in args)
    return not posicionais or posicionais[0] == "-" or le_da_entrada


def _baixa_e_executa(trecho: Trecho, nome: str, seguintes: list[Trecho]) -> Bloqueio | None:
    bloqueio = Bloqueio(
        "baixar-e-executar",
        "o comando executa um programa baixado da rede sem que ninguém o tenha lido",
        "baixe para um arquivo em `tmp/`, leia, mostre à pessoa responsável e só então execute",
    )
    if nome in _BAIXADORES:
        liga = trecho.liga
        for outro in seguintes:
            if liga not in ("|", "|&"):
                break
            nome_do_outro, args_do_outro, _ = _programa(outro.palavras)
            if _executa_a_entrada(nome_do_outro, args_do_outro):
                return bloqueio
            liga = outro.liga
    if nome in _SHELLS or nome in ("eval", "source", "."):
        for interno in trecho.internos:
            if any(_programa(t.palavras)[0] in _BAIXADORES for t in separar(interno)):
                return bloqueio
    return None


def _dos_ganchos(palavra: str) -> bool:
    """A palavra é um caminho dentro de `.git/hooks`?"""
    if any(letra.isspace() for letra in palavra):
        return False
    partes = palavra.replace("\\", "/").split("/")
    return (".git", "hooks") in itertools.pairwise(partes)


def _mexe_nos_ganchos(trecho: Trecho, nome: str, args: list[str]) -> Bloqueio | None:
    alternativa = (
        "os ganchos mudam pelo `.pre-commit-config.yaml`, a pedido da pessoa responsável. Para "
        "reinstalar os que faltam, `uv run pre-commit install`"
    )
    grava = any(_dos_ganchos(saida) for saida in trecho.saidas)
    altera = nome not in _SO_LEEM and any(_dos_ganchos(argumento) for argumento in args)
    if grava or altera:
        return _contorno("o comando mexe em `.git/hooks`, onde ficam os ganchos", alternativa)
    palavras = [_nome(palavra) for palavra in trecho.palavras]
    for anterior, atual in itertools.pairwise(palavras):
        if anterior in ("pre-commit", "pre_commit") and atual == "uninstall" and nome != "echo":
            return _contorno("o comando remove os ganchos instalados", alternativa)
    return None


def _codigo_entregue(
    trecho: Trecho, nome: str, args: list[str], seguinte: Trecho | None
) -> list[str]:
    """Texto que o trecho entrega a um shell para executar.

    Cobre `sh -c "..."`, `eval "..."`, `sh <<MARCA` e o texto que entra num shell
    pelo `|` (`cat <<MARCA | sh`, `echo "..." | sh`).
    """
    if nome == "eval":
        return [" ".join(args)]
    if nome in _SHELLS:
        for indice, argumento in enumerate(args[:-1]):
            if re.fullmatch(r"-[A-Za-z]*c", argumento) or argumento.lower() == "-command":
                return [args[indice + 1]]
        return [trecho.corpo] if trecho.corpo else []
    if seguinte is not None and trecho.liga in ("|", "|&"):
        nome_do_seguinte, args_do_seguinte, _ = _programa(seguinte.palavras)
        if nome_do_seguinte in _SHELLS and _executa_a_entrada(nome_do_seguinte, args_do_seguinte):
            if trecho.corpo:
                return [trecho.corpo]
            if nome in ("echo", "printf"):
                return [" ".join(args)]
    return []


def _avaliar(comando: str, ramo: str, config: Mapping[str, object], nivel: int) -> Bloqueio | None:
    if nivel > _NIVEL_MAXIMO:
        return None
    trechos = separar(comando)
    for indice, trecho in enumerate(trechos):
        for interno in trecho.internos:
            bloqueio = _avaliar(interno, ramo, config, nivel + 1)
            if bloqueio:
                return dataclasses.replace(
                    bloqueio,
                    motivo=f"{bloqueio.motivo} (o trecho está em crases ou em `$( )`, e o shell "
                    "o executa mesmo entre aspas duplas)",
                    alternativa=f"{bloqueio.alternativa}. Se era só texto, use aspas simples",
                )
        nome, args, antes = _programa(trecho.palavras)
        if nome == "git-filter-repo":  # o mesmo programa, instalado fora do git
            nome, args = "git", ["filter-repo", *args]
        if nome == "git":
            bloqueio = _git(args, antes, ramo, config)
        else:
            bloqueio = (
                _mescla_pr(nome, args, config)
                or _apaga_em_massa(nome, args, antes, config)
                or _le_segredo(nome, args, trecho.entradas)
                or _baixa_e_executa(trecho, nome, trechos[indice + 1 :])
                or _mexe_nos_ganchos(trecho, nome, args)
            )
        if bloqueio:
            return bloqueio
        seguinte = trechos[indice + 1] if indice + 1 < len(trechos) else None
        for codigo in _codigo_entregue(trecho, nome, args, seguinte):
            bloqueio = _avaliar(codigo, ramo, config, nivel + 1)
            if bloqueio:
                return bloqueio
        ramo = _ramo_depois(nome, args, ramo)
    return None


def avaliar(
    comando: str, ramo: str = "", config: Mapping[str, object] | None = None
) -> Bloqueio | None:
    """Avalia um comando de shell sem executá-lo.

    Devolve None se o comando pode rodar, ou o `Bloqueio` da primeira regra que
    ele fere. `ramo` é o ramo em que o comando vai rodar ("" se não se sabe: as
    regras que dependem do ramo ficam de fora). `config` são os valores de
    [tool.modelo]; sem ele, a função lê o pyproject.toml.
    """
    return _avaliar(comando, ramo, configuracao() if config is None else config, nivel=0)


# --------------------------------------------------------------------------
# Linha de comando
# --------------------------------------------------------------------------


def _campo_do_json(texto: str, caminho: str) -> str:
    try:
        valor = json.loads(texto)
    except json.JSONDecodeError as erro:
        raise ErroDeUso(f"com --campo, a entrada padrão tem de ser JSON ({erro})") from erro
    for chave in caminho.split("."):
        if not isinstance(valor, dict) or chave not in valor:
            raise ErroDeUso(
                f"o campo `{caminho}` não está no JSON da entrada. Confira o nome do campo em que "
                "a ferramenta entrega o comando e ligue a guarda só à execução de comandos"
            )
        valor = valor[chave]
    if not isinstance(valor, str):
        raise ErroDeUso(f"o campo `{caminho}` do JSON da entrada não é um texto")
    return valor


def _comando_pedido(opcoes: argparse.Namespace, depois_do_traco: list[str] | None) -> str:
    fontes = [
        opcoes.comando is not None,
        depois_do_traco is not None,
        opcoes.stdin,
    ]
    if sum(fontes) != 1:
        raise ErroDeUso(
            "informe o comando de uma destas três formas, e só de uma: "
            '--comando "texto"; -- seguido do comando; ou --stdin'
        )
    if opcoes.campo and not opcoes.stdin:
        raise ErroDeUso("--campo só vale junto com --stdin")
    if opcoes.comando is not None:
        return opcoes.comando
    if depois_do_traco is not None:
        return shlex.join(depois_do_traco)
    texto = sys.stdin.read()
    return _campo_do_json(texto, opcoes.campo) if opcoes.campo else texto


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    argumentos = list(sys.argv[1:] if argv is None else argv)
    depois_do_traco = None
    if "--" in argumentos:
        corte = argumentos.index("--")
        argumentos, depois_do_traco = argumentos[:corte], argumentos[corte + 1 :]
    analisador = argparse.ArgumentParser(
        description="Avalia um comando de shell, sem executá-lo, e diz se um agente pode rodá-lo.",
        epilog="Códigos de saída: 0 liberado; 2 bloqueado (motivo e alternativa em stderr) ou "
        "erro de uso. Também aceita o comando depois de `--`.",
    )
    analisador.add_argument("--comando", help="o comando, num texto só")
    analisador.add_argument("--stdin", action="store_true", help="lê o comando da entrada padrão")
    analisador.add_argument(
        "--campo",
        metavar="CAMINHO",
        help="com --stdin: a entrada é JSON, e o comando está neste campo (níveis com ponto)",
    )
    analisador.add_argument("--ramo", help="ramo em que o comando vai rodar (padrão: o ramo atual)")
    opcoes = analisador.parse_args(argumentos)

    try:
        comando = _comando_pedido(opcoes, depois_do_traco)
        ramo = opcoes.ramo if opcoes.ramo is not None else ramo_atual(raiz)
        bloqueio = avaliar(comando, ramo, configuracao(raiz))
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    if bloqueio is None:
        return 0
    print(f"bloqueado pela guarda de comandos (regra: {bloqueio.regra})", file=sys.stderr)
    print(f"motivo: {bloqueio.motivo}", file=sys.stderr)
    print(f"alternativa: {bloqueio.alternativa}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
