"""Cria as pontes entre o formato neutro do repositório e a ferramenta em uso.

Uso:
    uv run python tools/pontes.py --instrucoes ferramenta.md
    uv run python tools/pontes.py --instrucoes ferramenta.md --conteudo "texto"
    uv run python tools/pontes.py --skills .ferramenta/skills
    uv run python tools/pontes.py --skills .ferramenta/skills --copiar

O que faz: as instruções deste repositório ficam no AGENTS.md e as skills em
.agents/skills/. Para a ferramenta que procura outro nome de arquivo ou outra
pasta, este script cria a ponte, com os nomes que você informar:

- --instrucoes cria um arquivo de duas linhas: um comentário que o marca como
  ponte e a frase que manda ler o AGENTS.md. --conteudo troca a frase, para a
  ferramenta que tem sintaxe própria de inclusão.
- --skills cria um link simbólico relativo da pasta informada para
  .agents/skills. Com --copiar, copia a pasta e grava nela o arquivo .ponte, que
  marca a cópia como gerada. A cópia não acompanha a origem: rode o mesmo
  comando de novo depois de mudar uma skill.

Os caminhos são relativos à raiz do repositório e têm de ficar dentro dela. O
script só grava por cima do que ele mesmo gerou (o arquivo com o comentário de
ponte, a pasta com o arquivo .ponte). Diante de outro arquivo ou de outra pasta,
ele para, explica e não grava nada.

O link simbólico entra no commit como link. Numa cópia do repositório que não
cria links, o git grava no lugar dele um arquivo de texto com o alvo. O script
reconhece esse arquivo e diz o que fazer: apagá-lo e rodar de novo com --copiar.

Como desfazer: apague o arquivo de ponte, o link ou a pasta copiada. Os três
são gerados: o AGENTS.md e a pasta .agents/skills não mudam.

Códigos de saída: 0 = feito (ou já estava feito); 2 = erro de uso.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    # Chamado como script: põe a raiz no caminho para `import tools...` funcionar.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.comum import (
    ARQUIVO_INSTRUCOES,
    PASTA_SKILLS,
    RAIZ,
    ErroDeUso,
    gravar_texto,
    ler_texto,
)

COMANDO = "uv run python tools/pontes.py"
# Começo da primeira linha de todo arquivo de ponte: é por ele que o script
# reconhece o que pode regravar.
MARCA_DE_PONTE = "<!-- ponte: gerado por tools/pontes.py"
COMENTARIO = f"{MARCA_DE_PONTE}; as instruções estão no {ARQUIVO_INSTRUCOES} -->"
FRASE = (
    "Leia e siga o arquivo [{nome}]({link}) deste repositório. Ele é a única fonte de instruções."
)
# Arquivo que marca uma pasta como cópia gerada por --copiar.
ARQUIVO_PONTE = ".ponte"
# Acima deste tamanho (em bytes), um arquivo não é o alvo de um link gravado pelo git.
TAMANHO_MAXIMO_DE_ALVO = 4096


def _relativo(raiz: Path, caminho: Path) -> str:
    """Caminho relativo à raiz, com "/", para mostrar e para gravar."""
    return caminho.relative_to(raiz).as_posix()


def _destino(raiz: Path, informado: str, opcao: str) -> Path:
    """Caminho absoluto do destino de uma ponte, que tem de ficar dentro da raiz.

    Segue os links das pastas-mãe, mas não o do próprio destino: a ponte de
    skills é um link, e quem chama precisa enxergá-lo como link.
    """
    if not informado.strip():
        raise ErroDeUso(f"{opcao} pede um caminho. Exemplo: {COMANDO} {opcao} ferramenta")
    bruto = Path(os.path.normpath(raiz / informado))
    destino = bruto.parent.resolve() / bruto.name
    if destino == raiz or not destino.is_relative_to(raiz):
        raise ErroDeUso(
            f"{opcao} {informado}: o caminho fica fora do repositório ({raiz}). "
            "Informe um caminho relativo à raiz, sem sair dela."
        )
    # Sem diferenciar maiúsculas: em alguns sistemas de arquivos, `.GIT` é a mesma pasta.
    if destino.relative_to(raiz).parts[0].casefold() == ".git":
        raise ErroDeUso(f"{opcao} {informado}: a pasta .git é do git. Escolha outro caminho.")
    for pai in destino.parents:
        if pai == raiz:
            break
        if pai.exists() and not pai.is_dir():
            raise ErroDeUso(
                f"{opcao} {informado}: {_relativo(raiz, pai)} é um arquivo, e não uma pasta. "
                "Escolha outro caminho."
            )
    return destino


def criar_instrucoes(raiz: Path, nome: str, conteudo: str | None = None) -> str:
    """Cria ou atualiza o arquivo de ponte das instruções. Devolve a frase do que fez."""
    raiz = raiz.resolve()
    origem = raiz / ARQUIVO_INSTRUCOES
    if not origem.is_file():
        raise ErroDeUso(
            f"não achei o {ARQUIVO_INSTRUCOES} em {raiz}: a ponte não teria o que apontar. "
            "Rode o comando numa cópia inteira do repositório."
        )
    destino = _destino(raiz, nome, "--instrucoes")
    relativo = _relativo(raiz, destino)
    if relativo.casefold() == ARQUIVO_INSTRUCOES.casefold():
        raise ErroDeUso(
            f"{relativo} é a fonte das instruções, e não uma ponte. "
            f"Informe o nome do arquivo que a sua ferramenta lê. Exemplo: "
            f"{COMANDO} --instrucoes ferramenta.md"
        )
    if destino.is_symlink():
        raise ErroDeUso(
            f"{relativo} é um link simbólico, e gravar nele mudaria o arquivo de destino. "
            "Apague o link e rode de novo."
        )
    if destino.is_dir():
        raise ErroDeUso(f"{relativo} é uma pasta. Informe o nome de um arquivo.")

    if conteudo is None:
        link = Path(os.path.relpath(origem, destino.parent)).as_posix()
        corpo = FRASE.format(nome=ARQUIVO_INSTRUCOES, link=link)
    else:
        corpo = conteudo.strip()
        if not corpo:
            raise ErroDeUso(
                "--conteudo veio vazio. Informe o texto que a sua ferramenta espera, "
                "ou tire a opção para usar a frase padrão."
            )
    texto = f"{COMENTARIO}\n{corpo}\n"

    if not destino.exists():
        gravar_texto(destino, texto)
        return f"{relativo}: ponte criada. Ela manda ler o {ARQUIVO_INSTRUCOES}."
    atual = ler_texto(destino)
    if atual is None or not atual.startswith(MARCA_DE_PONTE):
        raise ErroDeUso(
            f"{relativo} já existe e não é uma ponte (falta o comentário "
            f'"{MARCA_DE_PONTE} ..." na primeira linha). O script não o substitui. '
            f"Se o conteúdo dele são instruções, leve-as para o {ARQUIVO_INSTRUCOES} ou para "
            "uma skill, apague o arquivo e rode de novo."
        )
    if atual == texto:
        return f"{relativo}: a ponte já estava em dia."
    gravar_texto(destino, texto)
    return f"{relativo}: ponte atualizada."


def _origem_e_destino(raiz: Path, pasta: str) -> tuple[Path, Path]:
    """A pasta das skills e o destino da ponte, já conferidos um contra o outro."""
    origem = (raiz / PASTA_SKILLS).resolve()
    if not origem.is_dir():
        raise ErroDeUso(
            f"não achei a pasta {PASTA_SKILLS} em {raiz}: a ponte não teria o que apontar. "
            "Rode o comando numa cópia inteira do repositório."
        )
    destino = _destino(raiz, pasta, "--skills")
    if destino == origem or destino.is_relative_to(origem) or origem.is_relative_to(destino):
        raise ErroDeUso(
            f"--skills {pasta}: o destino é a própria pasta {PASTA_SKILLS}, fica dentro dela "
            "ou a contém. Informe a pasta em que a sua ferramenta procura as skills. "
            f"Exemplo: {COMANDO} --skills .ferramenta/skills"
        )
    return origem, destino


def _link_gravado_como_arquivo(destino: Path, origem: Path) -> bool:
    """Diz se o destino é o link para as skills que o git gravou como arquivo de texto.

    No clone que não cria links simbólicos (o padrão de alguns sistemas, ou a
    configuração `core.symlinks=false`), o git grava no lugar do link um arquivo
    cujo conteúdo é o alvo dele.
    """
    if destino.is_symlink() or not destino.is_file():
        return False
    if destino.stat().st_size > TAMANHO_MAXIMO_DE_ALVO:
        return False
    alvo = (ler_texto(destino) or "").removesuffix("\n").removesuffix("\r")
    if not alvo or "\n" in alvo or "\0" in alvo:
        return False
    try:
        return (destino.parent / alvo).resolve() == origem
    except (OSError, ValueError):
        return False


def _erro_de_link_gravado(relativo: str) -> ErroDeUso:
    return ErroDeUso(
        f"{relativo} é um link simbólico que o git gravou como arquivo de texto, porque esta "
        "cópia do repositório não cria links (acontece em alguns sistemas sem uma permissão "
        "a mais, ou com a configuração `core.symlinks=false` do git). A ferramenta não acha "
        f"as skills por ele. Para ter a pasta de verdade, apague o arquivo {relativo} e rode: "
        f"{COMANDO} --skills {relativo} --copiar. A cópia não acompanha a origem: refaça-a "
        "com o mesmo comando depois de mudar uma skill. Se a equipe usa sistemas que não "
        "criam links, leve a cópia para o commit no lugar do link."
    )


def ligar_skills(raiz: Path, pasta: str) -> str:
    """Cria o link simbólico relativo de `pasta` para as skills. Devolve o que fez."""
    raiz = raiz.resolve()
    origem, destino = _origem_e_destino(raiz, pasta)
    relativo = _relativo(raiz, destino)
    alvo = os.path.relpath(origem, destino.parent)
    refeito = False
    if destino.is_symlink():
        atual = os.readlink(destino)
        if destino.resolve() != origem:
            raise ErroDeUso(
                f"{relativo} já é um link simbólico, mas aponta para {atual}, e não para "
                f"{PASTA_SKILLS}. Apague o link e rode de novo."
            )
        if not os.path.isabs(atual):
            return f"{relativo}: o link para {PASTA_SKILLS} já existia."
        # Link absoluto para o lugar certo: quebraria em outra cópia do repositório.
        destino.unlink()
        refeito = True
    elif destino.exists():
        if _link_gravado_como_arquivo(destino, origem):
            raise _erro_de_link_gravado(relativo)
        if (destino / ARQUIVO_PONTE).is_file():
            raise ErroDeUso(
                f"{relativo} é uma cópia feita com --copiar. Para refazer a cópia, rode "
                f"{COMANDO} --skills {relativo} --copiar. Para trocá-la por um link, apague a "
                "pasta e rode de novo sem --copiar."
            )
        raise ErroDeUso(
            f"{relativo} já existe e não é uma ponte. O script não o substitui. "
            f"Se há skills suas nele, leve-as para {PASTA_SKILLS}, apague-o e rode de novo."
        )
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(alvo, destino, target_is_directory=True)
    except (OSError, NotImplementedError) as erro:
        raise ErroDeUso(
            f"o sistema não deixou criar o link simbólico em {relativo} ({erro}). Alguns "
            "sistemas pedem uma permissão a mais para isso (no Windows, o modo de "
            "desenvolvedor ou um terminal de administrador). Para copiar a pasta em vez de "
            f"ligá-la, rode: {COMANDO} --skills {relativo} --copiar. A cópia não acompanha a "
            "origem: refaça-a com o mesmo comando depois de mudar uma skill."
        ) from erro
    mostra = Path(alvo).as_posix()
    if refeito:
        return f"{relativo}: o link era absoluto e foi refeito como relativo ({mostra})."
    return f"{relativo}: link criado para {PASTA_SKILLS} ({mostra})."


def _trocar_pela_nova(nova: Path, destino: Path) -> None:
    """Põe a pasta `nova` no lugar de `destino`. Se a troca falha, a antiga volta."""
    if not destino.exists():
        nova.rename(destino)
        return
    velha = Path(tempfile.mkdtemp(prefix=f".{destino.name}.antiga-", dir=destino.parent))
    velha.rmdir()  # só o nome, livre: o `rename` não grava por cima de pasta
    destino.rename(velha)
    try:
        nova.rename(destino)
    except OSError:
        velha.rename(destino)
        raise
    shutil.rmtree(velha, ignore_errors=True)


def copiar_skills(raiz: Path, pasta: str) -> str:
    """Copia as skills para `pasta` e marca a cópia com o arquivo .ponte."""
    raiz = raiz.resolve()
    origem, destino = _origem_e_destino(raiz, pasta)
    relativo = _relativo(raiz, destino)
    comando = f"{COMANDO} --skills {relativo} --copiar"
    if destino.is_symlink():
        raise ErroDeUso(
            f"{relativo} é um link simbólico. Para trocá-lo por uma cópia, apague o link e "
            "rode de novo."
        )
    refeita = False
    if destino.exists():
        if _link_gravado_como_arquivo(destino, origem):
            raise _erro_de_link_gravado(relativo)
        if not (destino.is_dir() and (destino / ARQUIVO_PONTE).is_file()):
            raise ErroDeUso(
                f"{relativo} já existe e não tem o arquivo {ARQUIVO_PONTE}: não foi este "
                "script que o criou, e ele não o substitui. Se há skills suas nele, leve-as "
                f"para {PASTA_SKILLS}, apague-o e rode de novo."
            )
        refeita = True
    destino.parent.mkdir(parents=True, exist_ok=True)
    # A cópia nova nasce numa pasta ao lado e só no fim toma o lugar da antiga: se ela falha
    # no meio, a antiga fica inteira, com o .ponte, e o comando seguinte a reconhece.
    nova = Path(tempfile.mkdtemp(prefix=f".{destino.name}.copiando-", dir=destino.parent))
    try:
        shutil.copytree(
            origem,
            nova,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            dirs_exist_ok=True,
        )
        gravar_texto(
            nova / ARQUIVO_PONTE,
            f"Cópia de {PASTA_SKILLS} gerada por tools/pontes.py. Não edite aqui: mude a origem "
            f'e refaça a cópia com "{comando}".\n',
        )
        _trocar_pela_nova(nova, destino)
    except (OSError, shutil.Error) as erro:
        shutil.rmtree(nova, ignore_errors=True)
        anterior = "a cópia anterior ficou como estava" if refeita else "nada foi gravado"
        raise ErroDeUso(
            f"a cópia para {relativo} falhou ({erro}), e {anterior}. Confira o espaço em disco "
            f"e a permissão de escrita em {_relativo(raiz, destino.parent)} e rode {comando} "
            "de novo."
        ) from erro
    feito = "cópia refeita" if refeita else "cópia criada"
    return (
        f"{relativo}: {feito} a partir de {PASTA_SKILLS}. Ela não acompanha a origem: "
        "rode o mesmo comando depois de mudar uma skill."
    )


def main(argv: list[str] | None = None, raiz: Path = RAIZ) -> int:
    analisador = argparse.ArgumentParser(
        description=(
            f"Cria as pontes para a ferramenta que não lê o {ARQUIVO_INSTRUCOES} "
            f"ou a pasta {PASTA_SKILLS}."
        ),
        epilog=(
            "exemplos:\n"
            f"  {COMANDO} --instrucoes ferramenta.md\n"
            f"  {COMANDO} --skills .ferramenta/skills\n"
            f"  {COMANDO} --skills .ferramenta/skills --copiar\n\n"
            "Os caminhos são relativos à raiz do repositório.\n"
            "Códigos de saída: 0 feito ou já estava feito, 2 erro de uso."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    analisador.add_argument(
        "--instrucoes",
        metavar="NOME.md",
        help=f"cria o arquivo que manda a ferramenta ler o {ARQUIVO_INSTRUCOES}",
    )
    analisador.add_argument(
        "--conteudo",
        metavar="TEXTO",
        help="com --instrucoes: troca a frase padrão (para sintaxe própria de inclusão)",
    )
    analisador.add_argument(
        "--skills",
        metavar="PASTA",
        help=f"cria o link simbólico relativo de PASTA para {PASTA_SKILLS}",
    )
    analisador.add_argument(
        "--copiar",
        action="store_true",
        help="com --skills: copia a pasta em vez de ligá-la (onde o sistema não cria links)",
    )
    opcoes = analisador.parse_args(argv)

    try:
        if opcoes.conteudo is not None and opcoes.instrucoes is None:
            raise ErroDeUso("--conteudo só vale junto com --instrucoes NOME.md")
        if opcoes.copiar and opcoes.skills is None:
            raise ErroDeUso("--copiar só vale junto com --skills PASTA")
        if opcoes.instrucoes is None and opcoes.skills is None:
            raise ErroDeUso(
                "diga qual ponte criar: --instrucoes NOME.md, --skills PASTA ou as duas. "
                f"Exemplo: {COMANDO} --instrucoes ferramenta.md"
            )
        if opcoes.instrucoes is not None:
            print(criar_instrucoes(raiz, opcoes.instrucoes, opcoes.conteudo))
        if opcoes.skills is not None:
            acao = copiar_skills if opcoes.copiar else ligar_skills
            print(acao(raiz, opcoes.skills))
    except ErroDeUso as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
