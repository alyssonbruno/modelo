"""Abre, mostra e encerra a sessão de trabalho.

Uso:
    uv run python tools/sessao.py abrir <tema> [--titulo "Título"] [--ramo-atual]
                                              [--sem-commit] [--sem-ganchos]
    uv run python tools/sessao.py situacao
    uv run python tools/sessao.py encerrar [--rapido] [--sem-commit]

O que faz:
    abrir     dá à sessão o ID AAAA-MM-DD-NN (a data de hoje e o próximo número do
              dia), cria o ramo da sessão a partir do commit atual, cria o log em
              docs/sessoes/ a partir do modelo, refaz os índices, instala os ganchos
              do git se faltarem e faz o commit de abertura. Com --ramo-atual, fica
              no ramo em que está (para ambientes que impõem o nome do ramo).
    situacao  mostra a sessão aberta e o que falta para encerrá-la. Não grava nada.
    encerrar  confere o log, o painel de estado, os arquivos sem commit, as
              verificações ligadas (tools/verificar.py) e, sem --rapido, o ruff e os
              testes.
              Junta todas as falhas e as lista. Se nada falha, marca o log como
              encerrado, refaz os índices e faz o commit de encerramento. Se algo
              falha, não altera nenhum arquivo.

Os dois comandos que gravam exigem um repositório git. `abrir` exige a árvore sem
alterações fora de commit. Nenhum deles envia o ramo: enviar é passo de quem roda.

As regras da sessão estão na ADR 0002
(docs/adr/0002-trabalhar-em-sessoes-com-log-e-painel-de-estado.md) e o passo a
passo, na skill `sessao` (.agents/skills/sessao/SKILL.md).

Como desfazer:
    abrir     volte ao ramo de partida com `git switch <ramo>`. O ramo da sessão, com
              o log e o commit de abertura, fica para trás e não muda o ramo
              principal. Apagá-lo é decisão da pessoa responsável. Com --ramo-atual,
              desfaça o commit de abertura com `git revert <commit>`. Os ganchos
              ficam instalados: tirá-los é decisão da pessoa responsável.
    encerrar  `git revert <commit de encerramento>` reabre o log e desfaz o resto do que
              esse commit levou: o texto do log e do painel gravado nele e os índices.

Códigos de saída: 0 = feito; 1 = há o que consertar (ou não há sessão aberta, em
`situacao`); 2 = erro de uso.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import ganchos, indices, verificar
from tools.comum import (
    ARQUIVO_ESTADO,
    INDICE_ADR,
    INDICE_SESSOES,
    MARCADOR,
    MODELO_LOG,
    PASTA_SESSOES,
    PASTA_SKILLS,
    RAIZ,
    RE_TEMA,
    REPROVOU,
    ErroDeUso,
    Log,
    arvore_limpa,
    configuracao,
    eh_repositorio_git,
    git,
    gravar_texto,
    hoje,
    ler_texto,
    lista_de_textos,
    logs_de_sessao,
    ramo_atual,
    secoes,
    sem_comentarios,
    sessao_aberta,
    slug,
    trocar_campo,
)

SECAO_EM_ANDAMENTO = "Em andamento"
NADA_EM_ANDAMENTO = "Nada."
LINHA_DO_ESTADO = "**Última atualização:**"
SEM_LOG_ANTERIOR = "nenhum (primeira sessão)"
# Tipos dos commits que a ferramenta faz: têm de estar em `tipos_de_commit`.
TIPO_DA_ABERTURA = "docs"
TIPO_DO_ENCERRAMENTO = "chore"
COMO_INSTALAR = "rode `uv sync` ou `python -m pip install -r requirements-dev.txt`"
RE_CAMPO_DO_MODELO = re.compile(r"\{\{([^{}\n]*)\}\}")

# O que o encerramento roda além das verificações: (como se chama, módulo, argumentos).
PROGRAMAS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("ruff check .", "ruff", ("check", ".")),
    ("ruff format --check .", "ruff", ("format", "--check", ".")),
    ("pytest -q", "pytest", ("-q",)),
)


# --------------------------------------------------------------------------
# Regras do log e do painel (as mesmas na verificação `sessoes`)
# --------------------------------------------------------------------------


def linhas_com_marcador(texto: str) -> list[tuple[int, str]]:
    """Linhas (número e conteúdo) que ainda têm o marcador de campo por preencher."""
    return [
        (numero, linha.strip())
        for numero, linha in enumerate(texto.split("\n"), start=1)
        if MARCADOR in linha
    ]


def em_andamento(texto: str) -> str | None:
    """Conteúdo da seção "Em andamento", sem comentários, ou None se ela não existe."""
    conteudo = secoes(texto).get(SECAO_EM_ANDAMENTO)
    return None if conteudo is None else sem_comentarios(conteudo).strip()


def linha_do_estado(texto: str) -> tuple[int, str] | None:
    """Número e conteúdo da linha `**Última atualização:**` do painel, ou None."""
    for numero, linha in enumerate(texto.split("\n"), start=1):
        if linha.strip().startswith(LINHA_DO_ESTADO):
            return numero, linha.strip()
    return None


# --------------------------------------------------------------------------
# Apoio
# --------------------------------------------------------------------------


def _aviso(texto: str) -> None:
    print(f"aviso: {texto}", file=sys.stderr)


def _rodar_modulo(raiz: Path, modulo: str, *args: str) -> tuple[int | None, str]:
    """Roda `python -m modulo args` na raiz. Devolve (código, saída).

    O código é None quando o módulo não está instalado neste Python.
    """
    if importlib.util.find_spec(modulo) is None:
        return None, ""
    resultado = subprocess.run(
        [sys.executable, "-m", modulo, *args],
        cwd=raiz,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    saida = (resultado.stdout + resultado.stderr).strip()
    if resultado.returncode != 0 and f"No module named {modulo}" in resultado.stderr:
        return None, saida
    return resultado.returncode, saida


def _alteracoes(raiz: Path) -> list[str]:
    """Caminhos com alteração sem commit, inclusive os arquivos novos."""
    saida = git("status", "--porcelain=v1", "-z", "--untracked-files=all", raiz=raiz)
    entradas = saida.split("\0")
    caminhos: set[str] = set()
    indice = 0
    while indice < len(entradas):
        entrada = entradas[indice]
        indice += 1
        if len(entrada) < 4:
            continue
        caminhos.add(entrada[3:])
        if "R" in entrada[:2] or "C" in entrada[:2]:
            # Renomeado ou copiado: a entrada seguinte é o caminho de origem.
            if indice < len(entradas) and entradas[indice]:
                caminhos.add(entradas[indice])
            indice += 1
    return sorted(caminhos)


def _conferir_o_tipo(config: dict[str, object], tipo: str, comando: str) -> None:
    """Recusa, com erro de uso, o commit cujo tipo `tipos_de_commit` não aceita.

    Roda antes de a ferramenta gravar qualquer arquivo: o gancho de mensagem e a
    verificação `commits` recusariam o commit no fim, com a sessão pela metade.
    """
    tipos = lista_de_textos(config, "tipos_de_commit")
    if tipo not in tipos:
        aceitos = ", ".join(f"`{aceito}`" for aceito in tipos) or "nenhum"
        raise ErroDeUso(
            f"o commit que `{comando}` faz é do tipo `{tipo}`, e `tipos_de_commit`, em "
            f"[tool.modelo] do pyproject.toml, não o tem (aceita {aceitos}). Nada foi gravado. "
            f"Acrescente `{tipo}` a `tipos_de_commit`, ou rode com --sem-commit e faça o commit "
            "com um tipo da lista"
        )


def _commit(raiz: Path, arquivos: list[str], assunto: str, identificador: str) -> None:
    """Commit só dos arquivos dados, com o rodapé da sessão."""
    git("add", "--", *arquivos, raiz=raiz)
    git(
        "commit",
        "--quiet",
        "-m",
        assunto,
        "-m",
        f"Sessao: {identificador}",
        "--",
        *arquivos,
        raiz=raiz,
    )


def _restaurar(raiz: Path, originais: dict[str, bytes]) -> None:
    """Devolve cada arquivo ao conteúdo que tinha, byte a byte."""
    for caminho, conteudo in originais.items():
        arquivo = raiz / caminho
        if not arquivo.is_file() or arquivo.read_bytes() != conteudo:
            arquivo.write_bytes(conteudo)


def _abertos(raiz: Path) -> list[Log]:
    return [log for log in logs_de_sessao(raiz) if log.situacao == "aberta"]


def _descrever_abertos(abertos: list[Log]) -> str:
    return "\n".join(
        f"  {log.id}  ramo {log.campos.get('Ramo', '(sem ramo)')}  {log.caminho.as_posix()}"
        for log in abertos
    )


# --------------------------------------------------------------------------
# abrir
# --------------------------------------------------------------------------


def _proximo_numero(raiz: Path, data: str, prefixo: str) -> int:
    """Próximo NN do dia, olhando os logs da pasta e os ramos locais e remotos."""
    usados = {0}
    pasta = raiz / PASTA_SESSOES
    do_log = re.compile(rf"^{re.escape(data)}-(\d{{2}})(?!\d)")
    if pasta.is_dir():
        for arquivo in pasta.iterdir():
            achou = do_log.match(arquivo.name)
            if achou:
                usados.add(int(achou.group(1)))
    do_ramo = re.compile(rf"(?:^|/){re.escape(prefixo + data)}-(\d{{2}})(?!\d)")
    for referencia in git("branch", "-a", "--format=%(refname)", raiz=raiz).splitlines():
        achou = do_ramo.search(referencia)
        if achou:
            usados.add(int(achou.group(1)))
    proximo = max(usados) + 1
    if proximo > 99:
        raise ErroDeUso(f"o dia {data} já tem 99 sessões: não há número livre")
    return proximo


def _texto_do_log(raiz: Path, valores: dict[str, str]) -> str:
    """O modelo do log com os campos `{{NOME}}` trocados."""
    arquivo = raiz / MODELO_LOG
    modelo = ler_texto(arquivo) if arquivo.is_file() else None
    if modelo is None:
        raise ErroDeUso(f"`{MODELO_LOG}` não existe ou não é texto: sem o modelo não há log")
    modelo = modelo.replace("\r\n", "\n")
    estranhos = sorted(set(RE_CAMPO_DO_MODELO.findall(modelo)) - set(valores))
    if estranhos:
        raise ErroDeUso(
            f"`{MODELO_LOG}` tem campo que a ferramenta não conhece: "
            f"{', '.join('{{' + nome + '}}' for nome in estranhos)}. "
            f"Os que ela troca: {', '.join('{{' + nome + '}}' for nome in valores)}"
        )
    return RE_CAMPO_DO_MODELO.sub(lambda achou: valores[achou.group(1)], modelo)


def _instalar_ganchos(raiz: Path) -> dict[Path, bytes | None]:
    """Instala os ganchos do git que faltam (tools/ganchos.py), sem rede e sem o uv.

    Devolve o que a instalação gravou, para desfazê-la se a abertura falhar.
    Gancho que não é desta ferramenta fica como está: a abertura avisa e segue.
    """
    try:
        gravados = ganchos.instalar(raiz)
    except ErroDeUso as erro:
        _aviso(f"os ganchos do git não foram instalados: {erro}")
        return {}
    except OSError as erro:
        _aviso(
            f"não consegui gravar os ganchos do git ({erro}), e eles ficaram desligados. "
            "Rode `uv run python tools/ganchos.py instalar` para ver o erro"
        )
        return {}
    if gravados:
        print("Ganchos do git instalados.")
    return gravados


def abrir(opcoes: argparse.Namespace, raiz: Path) -> int:
    tema = opcoes.tema
    if not RE_TEMA.fullmatch(tema):
        try:
            sugestao = f" Sugestão: {slug(tema)}"
        except ErroDeUso:
            sugestao = ""
        raise ErroDeUso(
            f"o tema {tema!r} está fora do formato: use minúsculas sem acento, números e "
            f"hífens, como em `ajuste-do-relatorio`.{sugestao}"
        )
    if opcoes.titulo is None:
        titulo = tema.replace("-", " ").capitalize()
    else:
        titulo = " ".join(opcoes.titulo.split())
        if not titulo:
            raise ErroDeUso("o --titulo está vazio: escreva o título ou tire a opção")
    if not eh_repositorio_git(raiz):
        raise ErroDeUso(
            "esta pasta não é um repositório git: rode `git init`, faça o primeiro commit e "
            "abra a sessão de novo"
        )
    commit = git("rev-parse", "--verify", "--quiet", "HEAD", raiz=raiz, conferir=False)
    if not commit:
        raise ErroDeUso(
            "o repositório ainda não tem commit: faça o primeiro commit no ramo principal e "
            "abra a sessão de novo"
        )
    if not arvore_limpa(raiz):
        sujos = "\n".join(f"  {caminho}" for caminho in _alteracoes(raiz))
        raise ErroDeUso(
            f"há alterações sem commit:\n{sujos}\n"
            "Faça o commit delas (ou guarde-as fora do repositório) e abra a sessão de novo"
        )

    config = configuracao(raiz)
    protegidos = lista_de_textos(config, "ramos_protegidos")
    if not opcoes.sem_commit:
        _conferir_o_tipo(config, TIPO_DA_ABERTURA, "abrir")
    prefixo = str(config["prefixo_do_ramo_de_sessao"])
    data = hoje().isoformat()
    identificador = f"{data}-{_proximo_numero(raiz, data, prefixo):02d}"
    partida = ramo_atual(raiz)
    if opcoes.ramo_atual:
        if not partida:
            raise ErroDeUso(
                "o HEAD está solto, sem ramo: entre num ramo ou rode sem --ramo-atual, para a "
                "ferramenta criar o ramo da sessão"
            )
        if partida in protegidos:
            raise ErroDeUso(
                f"`{partida}` é ramo protegido e a sessão não trabalha nele: rode sem "
                "--ramo-atual, para a ferramenta criar o ramo da sessão"
            )
        ramo = partida
    else:
        ramo = f"{prefixo}{identificador}-{tema}"

    caminho = Path(PASTA_SESSOES) / f"{identificador}-{tema}.md"
    if (raiz / caminho).exists():
        raise ErroDeUso(f"`{caminho.as_posix()}` já existe: a ferramenta nunca sobrescreve um log")
    anteriores = logs_de_sessao(raiz)
    if anteriores:
        ultimo = anteriores[-1]
        log_anterior = f"[{ultimo.id} ({ultimo.tema})]({ultimo.caminho.name})"
    else:
        log_anterior = SEM_LOG_ANTERIOR
    texto = _texto_do_log(
        raiz,
        {
            "ID": identificador,
            "TITULO": titulo,
            "DATA": data,
            "RAMO": ramo,
            "COMMIT_BASE": commit[:12],
            "LOG_ANTERIOR": log_anterior,
        },
    )
    indices.gerar(raiz, conferir=True)  # recusa antes de gravar se o índice não puder ser refeito

    for aberto in _abertos(raiz):
        _aviso(
            f"a sessão {aberto.id} continua aberta em `{aberto.caminho.as_posix()}`: "
            "encerre-a no ramo dela"
        )
    if not opcoes.ramo_atual and partida not in protegidos:
        origem = f"`{partida}`" if partida else "um commit solto, sem ramo"
        _aviso(
            f"a sessão parte de {origem}. Em geral se parte do ramo principal atualizado "
            f"({', '.join(protegidos)})"
        )

    arquivos = [caminho.as_posix(), INDICE_ADR, INDICE_SESSOES]
    originais = {nome: (raiz / nome).read_bytes() for nome in (INDICE_ADR, INDICE_SESSOES)}
    if not opcoes.ramo_atual:
        git("switch", "--quiet", "-c", ramo, raiz=raiz)
    gravar_texto(raiz / caminho, texto)
    indices.gerar(raiz)
    ganchos_gravados = {} if opcoes.sem_ganchos else _instalar_ganchos(raiz)
    if not opcoes.sem_commit:
        try:
            _commit(
                raiz,
                arquivos,
                f"{TIPO_DA_ABERTURA}(sessao): abre a sessão {identificador} ({tema})",
                identificador,
            )
        except ErroDeUso as erro:
            # Abertura pela metade confunde mais do que ajuda: volta tudo ao que era.
            git("reset", "--quiet", "--", *arquivos, raiz=raiz, conferir=False)
            (raiz / caminho).unlink(missing_ok=True)
            _restaurar(raiz, originais)
            if not opcoes.ramo_atual:
                volta = [partida] if partida else ["--detach", commit]
                git("switch", "--quiet", *volta, raiz=raiz, conferir=False)
                git("branch", "--quiet", "-d", ramo, raiz=raiz, conferir=False)
            # Os ganchos que esta chamada gravou saem junto: o clone volta ao que era.
            ganchos.desfazer_instalacao(ganchos_gravados)
            dos_ganchos = (
                " Os ganchos do git que esta chamada instalou também foram retirados."
                if ganchos_gravados
                else ""
            )
            raise ErroDeUso(
                f"o commit de abertura falhou, e a abertura foi desfeita.{dos_ganchos} {erro}\n"
                "Conserte o que o commit apontou e abra de novo. Para abrir sem o commit e "
                "fazê-lo depois, use --sem-commit"
            ) from erro

    print(f"Sessão {identificador} aberta no ramo `{ramo}`.")
    print(f"Log: {caminho.as_posix()}")
    if opcoes.sem_commit:
        print(
            "Sem commit: inclua o log e os índices no seu primeiro commit, com o rodapé "
            f"`Sessao: {identificador}`."
        )
    print('1. Preencha "Pedidos" e "Objetivo" no log.')
    print(f"2. Envie o ramo (`git push -u origin {ramo}`) e abra o PR em rascunho.")
    print(f"3. Siga a skill `sessao`: {PASTA_SKILLS}/sessao/SKILL.md")
    return 0


# --------------------------------------------------------------------------
# situacao e encerrar
# --------------------------------------------------------------------------


def _falhas_do_log(log: Log) -> list[str]:
    """O que impede marcar o log como encerrado."""
    falhas = []
    pendentes = linhas_com_marcador(log.texto)
    if pendentes:
        lista = "\n".join(f"    linha {numero}: {linha[:90]}" for numero, linha in pendentes)
        falhas.append(
            f"o log `{log.caminho.as_posix()}` tem {len(pendentes)} campo(s) por preencher "
            f"(linhas com `{MARCADOR}`):\n{lista}\n"
            '    Preencha cada um, ou escreva "Nenhum." onde não houver o que dizer, e apague '
            "o comentário."
        )
    andamento = em_andamento(log.texto)
    if andamento is None:
        falhas.append(
            f'o log não tem a seção "## {SECAO_EM_ANDAMENTO}". Recrie-a com o conteúdo '
            f'"{NADA_EM_ANDAMENTO}"'
        )
    elif andamento != NADA_EM_ANDAMENTO:
        falhas.append(
            f'a seção "{SECAO_EM_ANDAMENTO}" do log não é "{NADA_EM_ANDAMENTO}". Termine o que '
            'está nela ou passe para "Pendências", e deixe só '
            f'"{NADA_EM_ANDAMENTO}"'
        )
    return falhas


def _falhas_do_estado(raiz: Path, log: Log) -> list[str]:
    arquivo = raiz / ARQUIVO_ESTADO
    texto = ler_texto(arquivo) if arquivo.is_file() else None
    if texto is None:
        return [f"`{ARQUIVO_ESTADO}` não existe ou não é texto: recrie o painel de estado"]
    achou = linha_do_estado(texto)
    if achou is None:
        return [
            f"`{ARQUIVO_ESTADO}` não tem a linha `{LINHA_DO_ESTADO}`. Reescreva o painel e "
            f"ponha nela a data e a sessão {log.id}"
        ]
    numero, linha = achou
    if log.id not in linha:
        return [
            f"a linha `{LINHA_DO_ESTADO}` de `{ARQUIVO_ESTADO}` (linha {numero}) não cita a "
            f"sessão {log.id}. Reescreva o painel com o estado ao fim desta sessão e ponha o "
            "ID nessa linha"
        ]
    return []


def _falhas_dos_arquivos(raiz: Path, log: Log) -> list[str]:
    do_encerramento = {log.caminho.as_posix(), ARQUIVO_ESTADO, INDICE_ADR, INDICE_SESSOES}
    alheios = [caminho for caminho in _alteracoes(raiz) if caminho not in do_encerramento]
    if not alheios:
        return []
    lista = "\n".join(f"    {caminho}" for caminho in alheios)
    return [
        f"há {len(alheios)} arquivo(s) com alteração sem commit:\n{lista}\n"
        "    O commit de encerramento só leva o log, o painel e os índices: faça antes o "
        "commit do resto."
    ]


def pendencias(raiz: Path, log: Log) -> list[str]:
    """O que falta para encerrar, sem rodar as verificações nem os testes."""
    return [*_falhas_do_log(log), *_falhas_do_estado(raiz, log), *_falhas_dos_arquivos(raiz, log)]


def base_de_comparacao(raiz: Path) -> str | None:
    """A referência remota do ramo protegido (por exemplo `origin/main`), se ela existir.

    Com ela, o encerramento roda também as verificações que comparam o ramo com
    a base: as mensagens dos commits da sessão e a regra de que ADR aceita não se
    edita. Sem remoto, devolve None, e essas duas ficam para a integração contínua.
    """
    for ramo in lista_de_textos(configuracao(raiz), "ramos_protegidos"):
        referencia = f"refs/remotes/origin/{ramo}"
        if git("rev-parse", "--verify", "--quiet", referencia, raiz=raiz, conferir=False):
            return f"origin/{ramo}"
    return None


def _falhas_das_verificacoes(raiz: Path) -> tuple[list[str], int]:
    """Roda as verificações. Devolve as falhas e o número de avisos, que não reprovam."""
    resultados, _puladas = verificar.rodar(raiz=raiz, base=base_de_comparacao(raiz))
    todos = [achado for _, _, achados in resultados for achado in achados]
    reprovados = [achado for achado in todos if achado.nivel == REPROVOU]
    avisos = len(todos) - len(reprovados)
    if not reprovados:
        return [], avisos
    linhas = [f"as verificações reprovaram ({len(reprovados)}):"]
    for achado in reprovados:
        linhas.append(f"    [{achado.verificacao}] {achado.onde()}: {achado.mensagem}")
        if achado.conserto:
            linhas.append(f"      conserto: {achado.conserto}")
    linhas.append("    Para rodá-las de novo: `uv run python tools/verificar.py`")
    return ["\n".join(linhas)], avisos


def _falhas_dos_programas(raiz: Path) -> list[str]:
    falhas = []
    for nome, modulo, args in PROGRAMAS:
        codigo, saida = _rodar_modulo(raiz, modulo, *args)
        if codigo is None:
            falhas.append(
                f"`{nome}` não rodou: {modulo} não instalado: {COMO_INSTALAR}, ou use "
                "`--rapido` e registre em 'Não verificado'"
            )
        elif codigo != 0:
            fim = "\n".join(f"    {linha}" for linha in saida.splitlines()[-15:])
            falhas.append(
                f"`uv run {nome}` falhou (código {codigo}). O fim da saída:\n{fim}".rstrip()
            )
    return falhas


def _achar_sessao(raiz: Path) -> Log:
    """O log aberto desta sessão. ErroDeUso se não há nenhum ou se há dúvida."""
    log = sessao_aberta(raiz)
    if log:
        return log
    abertos = _abertos(raiz)
    if not abertos:
        raise ErroDeUso(
            "não há sessão aberta: nenhum log de docs/sessoes/ está com a situação `aberta`. "
            "Abra uma com `uv run python tools/sessao.py abrir <tema>`"
        )
    raise ErroDeUso(
        f"há {len(abertos)} logs abertos e não dá para saber qual é o desta sessão, porque "
        f"nenhum cita o ramo atual (`{ramo_atual(raiz) or 'sem ramo'}`):\n"
        f"{_descrever_abertos(abertos)}\n"
        "Entre no ramo da sessão que quer encerrar e rode de novo"
    )


def situacao(raiz: Path) -> int:
    try:
        log = _achar_sessao(raiz)
    except ErroDeUso as erro:
        print(str(erro))
        return 1
    ramo = ramo_atual(raiz)
    do_log = log.campos.get("Ramo", "").strip("`")
    print(f"Sessão {log.id}: {log.titulo or log.tema}")
    if do_log == ramo:
        print(f"  ramo: {do_log}")
    else:
        atual = f"o ramo atual é `{ramo}`" if ramo else "você não está em nenhum ramo"
        print(f"  ramo: {do_log} ({atual})")
    print(f"  log:  {log.caminho.as_posix()}")
    falhas = pendencias(raiz, log) if eh_repositorio_git(raiz) else _falhas_do_log(log)
    if not falhas:
        print("Nada falta no log, no painel nem nos arquivos.")
    else:
        print("Falta para encerrar:")
        for numero, falha in enumerate(falhas, start=1):
            print(f"{numero}. {falha}")
    print(
        "O encerramento roda também as verificações e os testes: "
        "`uv run python tools/sessao.py encerrar`"
    )
    return 0


def encerrar(opcoes: argparse.Namespace, raiz: Path) -> int:
    if not eh_repositorio_git(raiz):
        raise ErroDeUso("esta pasta não é um repositório git: não há sessão para encerrar")
    log = _achar_sessao(raiz)
    config = configuracao(raiz)
    protegidos = lista_de_textos(config, "ramos_protegidos")
    ramo = ramo_atual(raiz)
    do_log = log.campos.get("Ramo", "").strip("`")
    if not ramo:
        raise ErroDeUso(f"o HEAD está solto, sem ramo: entre no ramo da sessão (`{do_log}`)")
    if ramo in protegidos:
        raise ErroDeUso(
            f"`{ramo}` é ramo protegido e não recebe commit: entre no ramo da sessão "
            f"(`{do_log}`) e rode de novo"
        )
    if not opcoes.sem_commit:
        _conferir_o_tipo(config, TIPO_DO_ENCERRAMENTO, "encerrar")
    if do_log != ramo:
        _aviso(f"o log da sessão {log.id} cita o ramo `{do_log}`, e o ramo atual é `{ramo}`")
    indices.gerar(raiz, conferir=True)  # recusa antes de gravar se o índice não puder ser refeito

    arquivos = [log.caminho.as_posix(), ARQUIVO_ESTADO, INDICE_ADR, INDICE_SESSOES]
    falhas_do_log = _falhas_do_log(log)
    falhas = [*falhas_do_log, *_falhas_do_estado(raiz, log), *_falhas_dos_arquivos(raiz, log)]
    originais: dict[str, bytes] = {}
    try:
        if not falhas_do_log:
            # As verificações precisam enxergar o log já encerrado e os índices refeitos.
            # Com o log por preencher não há o que encerrar: elas rodam sobre o que existe.
            originais = {
                nome: (raiz / nome).read_bytes()
                for nome in (log.caminho.as_posix(), INDICE_ADR, INDICE_SESSOES)
            }
            texto = trocar_campo(log.texto.replace("\r\n", "\n"), "Situação", "encerrada")
            gravar_texto(raiz / log.caminho, texto)
            indices.gerar(raiz)
        das_verificacoes, avisos = _falhas_das_verificacoes(raiz)
        falhas += das_verificacoes
        if not opcoes.rapido:
            falhas += _falhas_dos_programas(raiz)
    except BaseException:
        _restaurar(raiz, originais)
        raise

    if falhas:
        _restaurar(raiz, originais)
        print(f"A sessão {log.id} não foi encerrada. Falta:\n", file=sys.stderr)
        for numero, falha in enumerate(falhas, start=1):
            print(f"{numero}. {falha}", file=sys.stderr)
        print(
            "\nNenhum arquivo foi alterado. Conserte e rode de novo: "
            "`uv run python tools/sessao.py encerrar`",
            file=sys.stderr,
        )
        return 1

    assunto = f"{TIPO_DO_ENCERRAMENTO}(sessao): encerra a sessão {log.id}"
    if opcoes.sem_commit:
        print(f"Log da sessão {log.id} encerrado e índices refeitos, sem commit. Para registrar:")
        print(f"  git add -- {' '.join(arquivos)}")
        print(f'  git commit -m "{assunto}" -m "Sessao: {log.id}"')
    else:
        try:
            _commit(raiz, arquivos, assunto, log.id)
        except ErroDeUso as erro:
            git("reset", "--quiet", "--", *arquivos, raiz=raiz, conferir=False)
            _restaurar(raiz, originais)
            raise ErroDeUso(
                f"o commit de encerramento falhou, e o log voltou a `aberta`. {erro}\n"
                "Conserte o que o commit apontou e rode de novo"
            ) from erro
        print(f"Sessão {log.id} encerrada: {log.caminho.as_posix()}")
    if avisos:
        print(
            f"As verificações deixaram {avisos} aviso(s), que pedem o julgamento de uma pessoa: "
            "`uv run python tools/verificar.py`"
        )
    if opcoes.rapido:
        print(
            "Com --rapido, o ruff e os testes não rodaram: registre isso em 'Não verificado' "
            "ou rode-os antes de enviar."
        )
    print(f"1. Envie o ramo: `git push -u origin {ramo}`")
    print("2. Tire o PR do rascunho.")
    print("3. Avise a pessoa responsável: só ela mescla.")
    return 0


# --------------------------------------------------------------------------
# Linha de comando
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    analisador = argparse.ArgumentParser(
        prog="sessao.py",
        description="Abre, mostra e encerra a sessão de trabalho.",
        epilog="Códigos de saída: 0 feito, 1 há o que consertar, 2 erro de uso.",
    )
    comandos = analisador.add_subparsers(dest="comando", required=True, metavar="comando")
    abre = comandos.add_parser("abrir", help="cria o ramo e o log da sessão")
    abre.add_argument("tema", help="tema curto: minúsculas sem acento, números e hífens")
    abre.add_argument("--titulo", help="título do log (padrão: o tema, com espaços)")
    abre.add_argument(
        "--ramo-atual",
        action="store_true",
        help="fica no ramo em que está, para ambientes que impõem o nome do ramo",
    )
    abre.add_argument("--sem-commit", action="store_true", help="não faz o commit de abertura")
    abre.add_argument("--sem-ganchos", action="store_true", help="não instala os ganchos do git")
    comandos.add_parser("situacao", help="mostra a sessão aberta e o que falta para encerrar")
    encerra = comandos.add_parser("encerrar", help="confere tudo e encerra a sessão")
    encerra.add_argument(
        "--rapido",
        action="store_true",
        help="não roda o ruff nem os testes (registre em 'Não verificado')",
    )
    encerra.add_argument(
        "--sem-commit", action="store_true", help="não faz o commit de encerramento"
    )
    try:
        opcoes = analisador.parse_args(argv)
    except SystemExit as saida:
        return saida.code if isinstance(saida.code, int) else 2

    try:
        if opcoes.comando == "abrir":
            return abrir(opcoes, raiz)
        if opcoes.comando == "situacao":
            return situacao(raiz)
        return encerrar(opcoes, raiz)
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
