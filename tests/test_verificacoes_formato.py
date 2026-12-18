"""Testes das verificações de formato: estrutura, instrucoes, skills, links e excecoes.

Cada verificação roda sobre um repositório montado em pasta temporária, com um
caso que passa e os casos que reprovam, e o nível do achado é conferido. No
fim, as cinco rodam sobre o repositório de verdade (`RAIZ`), só para leitura.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from tests.conftest import RAIZ, escrever, so_se_ligada
from tools import verificar as executor
from tools.comum import (
    ARQUIVO_ESTADO,
    ARQUIVO_INSTRUCOES,
    PADROES,
    PASTA_SKILLS,
    REPROVOU,
    Achado,
    Contexto,
    configuracao,
    eh_repositorio_git,
)
from tools.verificacoes import estrutura, excecoes, instrucoes, links, skills

SKILL = """---
name: exemplo
description: Faz um exemplo. Use quando precisar testar o formato de uma skill.
---

# Fazer um exemplo

Leia o [material de consulta](references/consulta.md) quando o exemplo falhar.
"""

INSTRUCOES = """# AGENTS.md

Leia o painel em `docs/sessoes/ESTADO.md` e a pasta `docs/adr/`.

| Tarefa | Skill |
|---|---|
| Fazer um exemplo | [`exemplo`](.agents/skills/exemplo/SKILL.md) |
"""


def montar(raiz: Path, arquivos: dict[str, str]) -> Path:
    for caminho, texto in arquivos.items():
        escrever(raiz, caminho, texto)
    return raiz


def montar_skill(raiz: Path, nome: str = "exemplo", texto: str = SKILL) -> Path:
    escrever(raiz, f"{PASTA_SKILLS}/{nome}/SKILL.md", texto)
    escrever(raiz, f"{PASTA_SKILLS}/{nome}/references/consulta.md", "# Consulta\n")
    return raiz


def limites(raiz: Path, **valores: int) -> None:
    """Grava um pyproject.toml de teste com tetos pequenos em [tool.modelo]."""
    linhas = [f"{chave} = {valor}" for chave, valor in valores.items()]
    escrever(raiz, "pyproject.toml", "[tool.modelo]\n" + "\n".join(linhas) + "\n")


def reprovacoes(achados: list[Achado], nome: str) -> list[Achado]:
    """Confere o contrato de cada achado e devolve a lista."""
    for achado in achados:
        assert achado.nivel == REPROVOU
        assert achado.verificacao == nome
        assert achado.arquivo and "\\" not in achado.arquivo
        assert not Path(achado.arquivo).is_absolute()
        assert achado.mensagem and achado.conserto
    return achados


# --------------------------------------------------------------------------
# estrutura
# --------------------------------------------------------------------------


def montar_estrutura(raiz: Path) -> Path:
    """Cria tudo o que a verificação `estrutura` cobra."""
    for caminho, _, _ in estrutura.ARQUIVOS:
        texto = '[project]\nname = "teste"\n' if caminho == "pyproject.toml" else "x\n"
        escrever(raiz, caminho, texto)
    return montar_skill(raiz)


@pytest.fixture
def completo(tmp_path: Path) -> Path:
    return montar_estrutura(tmp_path)


def test_estrutura_passa_com_tudo_no_lugar(completo: Path) -> None:
    assert estrutura.verificar(Contexto(raiz=completo)) == []


def test_estrutura_cobra_o_que_o_modelo_promete() -> None:
    cobrados = {caminho for caminho, _, _ in estrutura.ARQUIVOS}
    assert {
        "AGENTS.md",
        "README.md",
        "LICENSE",
        "CREDITOS.md",
        "pyproject.toml",
        "uv.lock",
        "requirements.txt",
        "requirements-dev.txt",
        "docs/adr/README.md",
        "docs/adr/template.md",
        "docs/sessoes/README.md",
        "docs/sessoes/template.md",
        "docs/sessoes/ESTADO.md",
        "docs/processo/guard-rails.md",
        "docs/processo/contornos.md",
    } <= cobrados
    assert [caminho for caminho, _, _ in estrutura.PASTAS] == [".agents/skills"]


@pytest.mark.parametrize("caminho", [caminho for caminho, _, _ in estrutura.ARQUIVOS])
def test_estrutura_reprova_arquivo_ausente(completo: Path, caminho: str) -> None:
    (completo / caminho).unlink()
    achados = reprovacoes(estrutura.verificar(Contexto(raiz=completo)), "estrutura")
    assert [a.arquivo for a in achados] == [caminho]
    assert f"falta `{caminho}`" in achados[0].mensagem


def test_estrutura_reprova_pasta_de_skills_sem_arquivo(completo: Path) -> None:
    shutil.rmtree(completo / PASTA_SKILLS)
    (completo / PASTA_SKILLS).mkdir()  # a pasta vazia existe no disco, mas o git não a guarda
    achados = reprovacoes(estrutura.verificar(Contexto(raiz=completo)), "estrutura")
    assert [a.arquivo for a in achados] == [PASTA_SKILLS]
    assert "não tem nenhum arquivo" in achados[0].mensagem


def test_estrutura_reprova_nome_com_outra_caixa(completo: Path) -> None:
    (completo / "README.md").rename(completo / "Readme.md")
    achados = reprovacoes(estrutura.verificar(Contexto(raiz=completo)), "estrutura")
    assert [a.arquivo for a in achados] == ["README.md"]
    assert achados[0].conserto == "git mv Readme.md README.md"


def test_estrutura_reprova_arquivo_que_o_git_ignora(repo: Path) -> None:
    montar_estrutura(repo)
    assert estrutura.verificar(Contexto(raiz=repo)) == []
    escrever(repo, ".gitignore", "uv.lock\n")
    achados = reprovacoes(estrutura.verificar(Contexto(raiz=repo)), "estrutura")
    assert [a.arquivo for a in achados] == ["uv.lock"]
    assert "fora do repositório" in achados[0].mensagem
    assert "git check-ignore" in achados[0].conserto


def _com_configuracao(raiz: Path, linhas: str) -> list[Achado]:
    escrever(raiz, "pyproject.toml", f'[project]\nname = "teste"\n\n[tool.modelo]\n{linhas}')
    return estrutura.verificar(Contexto(raiz=raiz))


@pytest.mark.parametrize(
    ("linha", "trecho"),
    [
        ("ramos_protegidos = [1, 2]", "uma lista de textos"),
        ("tipos_de_commit = 7", "uma lista de textos"),
        ("pastas_de_trabalho = true", "uma lista de textos"),
        ('pastas_descartaveis = [".venv", 1]', "uma lista de textos"),
        ("comandos_de_mesclar = false", "uma lista de textos"),
        ("marcas_que_desligam_a_ci = 0", "uma lista de textos"),
        ("dominios_de_exemplo = 7", "uma lista de textos"),
        ('commit_primeira_linha_max = "100"', "um número inteiro maior que zero"),
        ("estado_max_linhas = true", "um número inteiro maior que zero"),
        ("arquivo_grande_max_kb = 0", "um número inteiro maior que zero"),
        ("adr_slug_max = 60.5", "um número inteiro maior que zero"),
        ('prefixo_do_ramo_de_sessao = ["sessao/"]', "um texto"),
    ],
)
def test_estrutura_reprova_chave_da_configuracao_com_o_tipo_errado(
    completo: Path, linha: str, trecho: str
) -> None:
    """Achado f4: o valor no tipo errado desligava a proteção sem nenhuma verificação acusar."""
    chave = linha.split(" = ")[0]
    (achado,) = reprovacoes(_com_configuracao(completo, f"# comentário\n{linha}\n"), "estrutura")
    assert achado.arquivo == "pyproject.toml" and achado.linha == 6
    assert f"`{chave}`" in achado.mensagem and trecho in achado.mensagem
    assert f"{chave} = " in achado.conserto, "o conserto mostra um valor válido"


def test_estrutura_aceita_a_configuracao_com_os_tipos_certos(completo: Path) -> None:
    linhas = (
        'ramos_protegidos = ["main", "producao"]\n'
        "tipos_de_commit = []\n"
        "commit_primeira_linha_max = 72\n"
        'prefixo_do_ramo_de_sessao = "trabalho/"\n'
        'marcas_que_desligam_a_ci = ["***SEM-CI***"]\n'
        "arquivo_grande_max_kb = 2000\n"
        'chave_de_outro_repositorio = {qualquer = "coisa"}\n'
    )
    assert _com_configuracao(completo, linhas) == []


def test_estrutura_aceita_texto_como_lista_de_um_item(completo: Path) -> None:
    """A mesma regra das ferramentas (`lista_de_textos`): o texto vale como lista de um item."""
    linhas = 'ramos_protegidos = "main"\ntipos_de_commit = "feat"\npastas_de_trabalho = "tmp"\n'
    assert _com_configuracao(completo, linhas) == []


def test_aceitam_texto_so_as_listas_que_as_ferramentas_leem_por_lista_de_textos() -> None:
    """Na lista lida de outro jeito, o texto vira uma letra por item (`dominios_de_exemplo`).

    Se a ferramenta passar a ler a chave por `lista_de_textos`, a chave entra em
    `LISTAS_QUE_ACEITAM_TEXTO`, e este teste avisa.
    """
    padrao = re.compile(r'lista_de_textos\(\s*[^,()]+,\s*"([a-z_]+)"')
    lidas = {
        chave
        for arquivo in (RAIZ / "tools").rglob("*.py")
        for chave in padrao.findall(arquivo.read_text(encoding="utf-8"))
    }
    listas = {chave for chave, valor in PADROES.items() if isinstance(valor, list | tuple)}
    assert lidas & listas == estrutura.LISTAS_QUE_ACEITAM_TEXTO


def test_a_configuracao_do_repositorio_de_verdade_tem_os_tipos_certos() -> None:
    achados = [a for a in estrutura.verificar(Contexto(raiz=RAIZ)) if a.arquivo == "pyproject.toml"]
    assert achados == [], "\n".join(f"{a.mensagem} Conserto: {a.conserto}" for a in achados)


def test_estrutura_reprova_nome_de_arquivo_que_nao_e_utf8(completo: Path) -> None:
    """Achado t05: o nome em outra codificação some de quem clona em outro sistema."""
    # "relatório" em Latin-1, como o Python o representa num sistema de arquivos em bytes. O
    # texto é montado direto: no Windows, `os.fsdecode` recusa esses bytes.
    torto = Path("docs/relat\udcf3rio.md")
    contexto = Contexto(raiz=completo)
    contexto._arquivos = [*contexto.arquivos(), torto, Path("docs/relatório.md")]
    (achado,) = reprovacoes(estrutura.verificar(contexto), "estrutura")
    assert "não é UTF-8" in achado.mensagem and "git mv" in achado.conserto
    assert achado.arquivo.isprintable() and "relat" in achado.arquivo


def test_estrutura_aceita_excecao_com_motivo(completo: Path) -> None:
    (completo / "requirements.txt").unlink()
    (completo / "CREDITOS.md").unlink()
    escrever(
        completo,
        "tools/excecoes/estrutura.txt",
        "requirements.txt | este repositório de teste só usa o uv\nCREDITOS.md\n",
    )
    achados = reprovacoes(estrutura.verificar(Contexto(raiz=completo)), "estrutura")
    assert [a.arquivo for a in achados] == ["CREDITOS.md"]  # exceção sem motivo não vale


# --------------------------------------------------------------------------
# instrucoes
# --------------------------------------------------------------------------


@pytest.fixture
def com_instrucoes(tmp_path: Path) -> Path:
    montar_skill(tmp_path)
    return montar(
        tmp_path,
        {
            ARQUIVO_INSTRUCOES: INSTRUCOES,
            ARQUIVO_ESTADO: "# Estado\n",
            "docs/adr/README.md": "# ADRs\n",
        },
    )


def test_instrucoes_passa(com_instrucoes: Path) -> None:
    assert instrucoes.verificar(Contexto(raiz=com_instrucoes)) == []


def test_instrucoes_reprova_arquivo_ausente(tmp_path: Path) -> None:
    achados = reprovacoes(instrucoes.verificar(Contexto(raiz=tmp_path)), "instrucoes")
    assert [a.arquivo for a in achados] == [ARQUIVO_INSTRUCOES]


def test_instrucoes_reprova_acima_do_teto_de_bytes(com_instrucoes: Path) -> None:
    tamanho = len(INSTRUCOES.encode("utf-8"))
    limites(com_instrucoes, instrucoes_max_bytes=tamanho)
    assert instrucoes.verificar(Contexto(raiz=com_instrucoes)) == []
    limites(com_instrucoes, instrucoes_max_bytes=tamanho - 1)
    achados = reprovacoes(instrucoes.verificar(Contexto(raiz=com_instrucoes)), "instrucoes")
    assert len(achados) == 1
    assert f"{tamanho} bytes" in achados[0].mensagem
    assert "instrucoes_max_bytes" in achados[0].mensagem


def test_instrucoes_conta_bytes_e_colunas_do_jeito_certo(com_instrucoes: Path) -> None:
    # "ação" tem 4 letras e 6 bytes: o teto de bytes conta bytes, o de colunas conta letras.
    texto = INSTRUCOES + "ação\n"
    escrever(com_instrucoes, ARQUIVO_INSTRUCOES, texto)
    limites(com_instrucoes, instrucoes_max_bytes=len(texto) + 1)
    achados = instrucoes.verificar(Contexto(raiz=com_instrucoes))
    assert [a.linha for a in achados] == [None]
    assert f"{len(texto) + 2} bytes" in achados[0].mensagem


def test_instrucoes_reprova_linha_acima_do_teto_de_colunas(com_instrucoes: Path) -> None:
    maior = max(len(linha) for linha in INSTRUCOES.split("\n"))
    limites(com_instrucoes, instrucoes_max_colunas=maior)
    assert instrucoes.verificar(Contexto(raiz=com_instrucoes)) == []
    limites(com_instrucoes, instrucoes_max_colunas=maior - 1)
    achados = reprovacoes(instrucoes.verificar(Contexto(raiz=com_instrucoes)), "instrucoes")
    assert [a.linha for a in achados] == [7]
    assert f"{maior} colunas" in achados[0].mensagem


def test_instrucoes_reprova_skill_sem_link(com_instrucoes: Path) -> None:
    montar_skill(com_instrucoes, "esquecida", SKILL.replace("name: exemplo", "name: esquecida"))
    achados = reprovacoes(instrucoes.verificar(Contexto(raiz=com_instrucoes)), "instrucoes")
    assert len(achados) == 1
    assert "a skill `esquecida` não tem link" in achados[0].mensagem
    assert "(.agents/skills/esquecida/SKILL.md)" in achados[0].conserto


def test_instrucoes_reprova_link_para_skill_que_nao_existe(com_instrucoes: Path) -> None:
    texto = INSTRUCOES + "| Sumir | [`sumida`](.agents/skills/sumida/SKILL.md) |\n"
    escrever(com_instrucoes, ARQUIVO_INSTRUCOES, texto)
    achados = reprovacoes(instrucoes.verificar(Contexto(raiz=com_instrucoes)), "instrucoes")
    assert [(a.linha, "skill que não existe" in a.mensagem) for a in achados] == [(8, True)]


def test_instrucoes_nao_aceita_pasta_de_skill_sem_o_arquivo(com_instrucoes: Path) -> None:
    """O link tem de apontar o SKILL.md: a pasta da skill sem ele não conta."""
    (com_instrucoes / PASTA_SKILLS / "exemplo" / "SKILL.md").unlink()
    achados = reprovacoes(instrucoes.verificar(Contexto(raiz=com_instrucoes)), "instrucoes")
    assert [a.linha for a in achados] == [7]


def test_instrucoes_reprova_caminho_entre_crases_que_nao_existe(com_instrucoes: Path) -> None:
    texto = (
        INSTRUCOES
        + "\nRode `tools/sumiu.py`, leia `docs/adr/` e `NAO-EXISTE.md`, e veja `docs/vazia/`.\n"
        + "\n```text\ndocs/tambem-nao-existe.md  dentro de bloco de código\n```\n"
        + "\n<!-- `docs/comentado.md` -->\n"
    )
    escrever(com_instrucoes, ARQUIVO_INSTRUCOES, texto)
    achados = reprovacoes(instrucoes.verificar(Contexto(raiz=com_instrucoes)), "instrucoes")
    assert [a.linha for a in achados] == [9, 9, 9]
    citados = [a.mensagem.split("`")[1] for a in achados]
    assert citados == ["tools/sumiu.py", "NAO-EXISTE.md", "docs/vazia/"]


def test_instrucoes_le_o_codigo_em_linha_antes_do_comentario(com_instrucoes: Path) -> None:
    """Um `<!--` entre crases é texto: o que vem depois continua sendo conferido."""
    texto = INSTRUCOES + "\nTire o `<!-- preencher` e rode `tools/sumiu.py`. <!-- `a/b.md` -->\n"
    escrever(com_instrucoes, ARQUIVO_INSTRUCOES, texto)
    achados = reprovacoes(instrucoes.verificar(Contexto(raiz=com_instrucoes)), "instrucoes")
    assert [(a.linha, a.mensagem.split("`")[1]) for a in achados] == [(9, "tools/sumiu.py")]


def test_instrucoes_aceita_nome_sem_pasta_de_arquivo_que_existe(com_instrucoes: Path) -> None:
    escrever(com_instrucoes, ARQUIVO_INSTRUCOES, INSTRUCOES + "\nReescreva o `ESTADO.md`.\n")
    assert instrucoes.verificar(Contexto(raiz=com_instrucoes)) == []


def test_instrucoes_aceita_excecao_com_motivo(com_instrucoes: Path) -> None:
    texto = INSTRUCOES + "\nA ficha fica em `docs/projeto/ficha.md` e em `docs/outra.md`.\n"
    escrever(com_instrucoes, ARQUIVO_INSTRUCOES, texto)
    escrever(
        com_instrucoes,
        "tools/excecoes/instrucoes.txt",
        "docs/projeto/ficha.md | a ficha só nasce no primeiro uso\n",
    )
    achados = reprovacoes(instrucoes.verificar(Contexto(raiz=com_instrucoes)), "instrucoes")
    assert ["docs/outra.md" in a.mensagem for a in achados] == [True]
    assert "docs/outra.md" in achados[0].conserto  # a chave da exceção vem pronta


NA_RAIZ = {"docs", "tools", ".agents", "AGENTS.md", "pyproject.toml"}


@pytest.mark.parametrize(
    ("trecho", "esperado"),
    [
        # Parecem caminho do repositório.
        ("docs/processo/guard-rails.md", ("docs/processo/guard-rails.md", True)),
        ("./AGENTS.md", ("AGENTS.md", True)),
        ("docs/adr/", ("docs/adr", True)),
        (".agents/skills/", (".agents/skills", True)),
        ("tools/verificar.py:12", ("tools/verificar.py", True)),
        ("docs/adr/README.md#regras", ("docs/adr/README.md", True)),
        ("pasta-nova/arquivo.toml", ("pasta-nova/arquivo.toml", True)),
        ("ESTADO.md", ("ESTADO.md", False)),
        ("uv.lock", ("uv.lock", False)),
        (".exemplo-de-config.yaml", (".exemplo-de-config.yaml", False)),
        # Não parecem: comando, opção, marcador, curinga, endereço, nome de fora.
        ("uv run python tools/sessao.py abrir <tema>", None),
        ("--base", None),
        ("-m", None),
        ("tools/<ferramenta>.py", None),
        ("docs/sessoes/AAAA-MM-DD-NN-tema.md", None),
        ("docs/adr/NNNN-titulo.md", None),
        ("tools/*.py", None),
        ("{{ID}}.md", None),
        ("https://example.com/pagina.md", None),
        ("/tmp/arquivo.md", None),
        ("~/notas.md", None),
        ("../fora.md", None),
        ("origin/main", None),
        ("sessao/", None),
        ("e/ou", None),
        ("Aceita", None),
        ("tipo(escopo): descrição", None),
        ("Sessao:", None),
        ("pessoa@example.com", None),
        ("example.com", None),
        (".env", None),
        ("3.11", None),
        ("", None),
    ],
)
def test_caminho_citado(trecho: str, esperado: tuple[str, bool] | None) -> None:
    assert instrucoes.caminho_citado(trecho, NA_RAIZ) == esperado


def test_instrucoes_nao_cobra_pasta_de_trabalho(com_instrucoes: Path) -> None:
    """`tmp/` saiu de `pastas_descartaveis`, mas continua fora do git: o caminho vale."""
    escrever(com_instrucoes, "pyproject.toml", '[tool.modelo]\npastas_de_trabalho = ["tmp"]\n')
    texto = INSTRUCOES + "\nA entrega chega em `tmp/entrada.pdf`.\n"
    escrever(com_instrucoes, ARQUIVO_INSTRUCOES, texto)
    assert instrucoes.verificar(Contexto(raiz=com_instrucoes)) == []
    escrever(com_instrucoes, "pyproject.toml", "[tool.modelo]\npastas_de_trabalho = []\n")
    achados = reprovacoes(instrucoes.verificar(Contexto(raiz=com_instrucoes)), "instrucoes")
    assert [a.mensagem.split("`")[1] for a in achados] == ["tmp/entrada.pdf"]


@pytest.mark.parametrize(
    "linha",
    [
        "pastas_de_trabalho = 7",
        "pastas_descartaveis = [1]",
        'instrucoes_max_bytes = "muito"',
        "instrucoes_max_colunas = [160]",
    ],
)
def test_instrucoes_com_a_chave_do_tipo_errado_segue_com_o_valor_de_fabrica(
    com_instrucoes: Path, linha: str
) -> None:
    """A `estrutura` aponta a chave. A `instrucoes` não sai como "quebrou", que manda mexer
    no código: confere com o valor de fábrica."""
    escrever(com_instrucoes, "pyproject.toml", f"[tool.modelo]\n{linha}\n")
    texto = INSTRUCOES + "\nA entrega chega em `tmp/entrada.pdf`.\n"
    escrever(com_instrucoes, ARQUIVO_INSTRUCOES, texto)
    assert instrucoes.verificar(Contexto(raiz=com_instrucoes)) == []
    ((_nome, _descricao, achados),), _puladas = executor.rodar(com_instrucoes, so=["instrucoes"])
    assert not any("quebrou" in achado.mensagem for achado in achados)


def test_instrucoes_nao_cobra_pasta_descartavel(com_instrucoes: Path) -> None:
    descartavel = configuracao(com_instrucoes)["pastas_descartaveis"][0]
    escrever(com_instrucoes, ARQUIVO_INSTRUCOES, INSTRUCOES + f"\nSai em `{descartavel}/a.pdf`.\n")
    assert instrucoes.verificar(Contexto(raiz=com_instrucoes)) == []


# --------------------------------------------------------------------------
# skills
# --------------------------------------------------------------------------


def achados_da_skill(raiz: Path, texto: str, nome: str = "exemplo") -> list[Achado]:
    montar_skill(raiz, nome, texto)
    return reprovacoes(skills.verificar(Contexto(raiz=raiz)), "skills")


def test_skills_passa(tmp_path: Path) -> None:
    assert achados_da_skill(tmp_path, SKILL) == []


def test_skills_passa_sem_nenhuma_skill(tmp_path: Path) -> None:
    assert skills.verificar(Contexto(raiz=tmp_path)) == []


def test_skills_passa_com_os_campos_opcionais(tmp_path: Path) -> None:
    texto = SKILL.replace(
        "---\n\n",
        "license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.\n"
        "compatibility: Precisa do git e de acesso à rede.\n"
        "allowed-tools: ler escrever\n"
        'metadata:\n  origem: modelo\n  versao: "1"\n'
        "---\n\n",
        1,
    )
    assert achados_da_skill(tmp_path, texto) == []


def test_skills_aceita_descricao_em_bloco(tmp_path: Path) -> None:
    texto = SKILL.replace(
        "description: Faz um exemplo. Use quando precisar testar o formato de uma skill.",
        "description: >-\n  Faz um exemplo.\n  Use quando precisar testar: o formato, o nome.",
    )
    assert achados_da_skill(tmp_path, texto) == []


def trocar(antigo: str, novo: str) -> str:
    assert antigo in SKILL
    return SKILL.replace(antigo, novo, 1)


DESCRICAO = "description: Faz um exemplo. Use quando precisar testar o formato de uma skill."

SKILLS_QUE_REPROVAM = [
    ("sem cabeçalho", SKILL.split("---\n", 2)[2], 1, "não abre com o cabeçalho"),
    ("cabeçalho aberto", SKILL.replace("---\n\n# Fazer", "\n# Fazer"), 1, "não fecha"),
    ("yaml inválido", trocar("name: exemplo", "name: exemplo\n- solto"), 1, "mapa YAML válido"),
    ("cabeçalho vazio", "---\n---\n\n# Fazer\n", 1, "mapa YAML válido"),
    ("sem name", trocar("name: exemplo\n", ""), 1, "falta o campo `name`"),
    ("name de outra pasta", trocar("name: exemplo", "name: outra"), 2, "têm de ser iguais"),
    ("sem description", trocar(DESCRICAO + "\n", ""), 1, "falta o campo `description`"),
    ("description vazia", trocar(DESCRICAO, 'description: ""'), 3, "ele está vazio"),
    ("sem gatilho", trocar("Use quando precisar", "Serve para"), 3, "não diz quando usar"),
    (
        "description longa",
        trocar("Faz um exemplo.", "Faz um exemplo" + " muito longo" * 100 + "."),
        3,
        f"teto da especificação é {skills.DESCRICAO_MAX}",
    ),
    ("campo de fora", trocar("---\n\n", "versao: 2\n---\n\n"), 4, "o campo `versao` não é"),
    ("license vazia", trocar("---\n\n", "license:\n---\n\n"), 4, "`license` precisa ser"),
    (
        "compatibility longa",
        trocar("---\n\n", "compatibility: " + "x" * (skills.COMPATIBILIDADE_MAX + 1) + "\n---\n\n"),
        4,
        f"teto da especificação é {skills.COMPATIBILIDADE_MAX}",
    ),
    ("link quebrado", trocar("references/consulta.md", "references/sumiu.md"), 8, "não existe"),
    ("link absoluto", trocar("references/consulta.md", "/references/consulta.md"), 8, "absoluto"),
]


@pytest.mark.parametrize(
    ("texto", "linha", "trecho"),
    [caso[1:] for caso in SKILLS_QUE_REPROVAM],
    ids=[caso[0] for caso in SKILLS_QUE_REPROVAM],
)
def test_skills_reprova(tmp_path: Path, texto: str, linha: int, trecho: str) -> None:
    achados = achados_da_skill(tmp_path, texto)
    assert len(achados) == 1, [a.mensagem for a in achados]
    assert achados[0].arquivo == ".agents/skills/exemplo/SKILL.md"
    assert achados[0].linha == linha
    assert trecho in achados[0].mensagem


def test_skills_reprova_pasta_sem_skill_md(tmp_path: Path) -> None:
    escrever(tmp_path, f"{PASTA_SKILLS}/vazia/references/consulta.md", "# Consulta\n")
    achados = reprovacoes(skills.verificar(Contexto(raiz=tmp_path)), "skills")
    assert [a.arquivo for a in achados] == [".agents/skills/vazia/SKILL.md"]
    assert "não tem `SKILL.md`" in achados[0].mensagem


def test_skills_reprova_skill_md_com_outra_caixa(tmp_path: Path) -> None:
    escrever(tmp_path, f"{PASTA_SKILLS}/exemplo/skill.md", SKILL)
    achados = reprovacoes(skills.verificar(Contexto(raiz=tmp_path)), "skills")
    assert len(achados) == 1
    assert achados[0].conserto.startswith("git mv .agents/skills/exemplo/skill.md ")


@pytest.mark.parametrize(
    "nome",
    ["Exemplo", "com_sublinhado", "dois--hifens", "-comeca", "termina-", "x" * 65],
)
def test_skills_reprova_nome_fora_da_regra(tmp_path: Path, nome: str) -> None:
    achados = achados_da_skill(tmp_path, SKILL.replace("name: exemplo", f"name: {nome}"), nome)
    assert len(achados) == 1, [a.mensagem for a in achados]
    assert "fora da regra" in achados[0].mensagem
    assert achados[0].linha == 2
    assert "git mv" in achados[0].conserto


@pytest.mark.parametrize("nome", ["a", "x" * skills.NOME_MAX, "ler-pdf", "v2", "2-fatores"])
def test_skills_aceita_nome_dentro_da_regra(tmp_path: Path, nome: str) -> None:
    assert achados_da_skill(tmp_path, SKILL.replace("name: exemplo", f"name: {nome}"), nome) == []


def test_skills_reprova_corpo_acima_do_teto(tmp_path: Path) -> None:
    linhas_do_corpo = len(SKILL.split("---\n", 2)[2].strip("\n").split("\n"))
    limites(tmp_path, skill_max_linhas=linhas_do_corpo)
    assert achados_da_skill(tmp_path, SKILL) == []
    limites(tmp_path, skill_max_linhas=linhas_do_corpo - 1)
    achados = achados_da_skill(tmp_path, SKILL)
    assert len(achados) == 1
    assert f"o corpo tem {linhas_do_corpo} linhas" in achados[0].mensagem
    assert "skill_max_linhas" in achados[0].mensagem


def test_skills_junta_os_problemas_de_uma_skill(tmp_path: Path) -> None:
    texto = "---\nname: outra\ndescription: Faz.\nextra: 1\n---\n\n[x](sumiu.md)\n"
    achados = achados_da_skill(tmp_path, texto)
    assert [a.linha for a in achados] == [2, 3, 4, 7]


def test_skills_usa_as_excecoes_dos_links(tmp_path: Path) -> None:
    texto = trocar("references/consulta.md", "../../../docs/projeto/ficha.md")
    assert len(achados_da_skill(tmp_path, texto)) == 1
    escrever(
        tmp_path,
        "tools/excecoes/links.txt",
        ".agents/skills/exemplo/SKILL.md:../../../docs/projeto/ficha.md | nasce no primeiro uso\n",
    )
    assert skills.verificar(Contexto(raiz=tmp_path)) == []


def test_skills_da_o_mesmo_resultado_sem_o_pyyaml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sem o PyYAML, quem lê o cabeçalho é o leitor de reserva de tools/comum.py."""
    monkeypatch.setitem(sys.modules, "yaml", None)  # faz `import yaml` falhar
    assert achados_da_skill(tmp_path, SKILL) == []
    achados = achados_da_skill(tmp_path, trocar("name: exemplo", "name: outra"))
    assert [(a.linha, "têm de ser iguais" in a.mensagem) for a in achados] == [(2, True)]


@pytest.mark.parametrize("com_pyyaml", [True, False], ids=["com o PyYAML", "sem o PyYAML"])
def test_skills_reprova_metadata_que_nao_e_mapa_de_um_nivel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, com_pyyaml: bool
) -> None:
    """Os dois leitores de YAML reprovam, cada um com a mensagem dele."""
    if com_pyyaml:
        pytest.importorskip("yaml")
    else:
        monkeypatch.setitem(sys.modules, "yaml", None)
    achados = achados_da_skill(tmp_path, trocar("---\n\n", "metadata:\n  - a\n  - b\n---\n\n"))
    assert len(achados) == 1
    esperado = (4, "`metadata` precisa ser um mapa") if com_pyyaml else (1, "mapa YAML válido")
    assert (achados[0].linha, esperado[1] in achados[0].mensagem) == (esperado[0], True)


def test_skills_trata_numero_e_data_como_texto(tmp_path: Path) -> None:
    """O PyYAML converte `2026` em número; a skill de nome `2026` vale do mesmo jeito."""
    assert achados_da_skill(tmp_path, SKILL.replace("name: exemplo", "name: 2026"), "2026") == []


# --------------------------------------------------------------------------
# links
# --------------------------------------------------------------------------

COM_LINKS_BONS = """# Guia

Veja o [vizinho](vizinho.md), a [pasta](../docs/), a [raiz](..), a [seção](#guia),
o [arquivo com âncora](vizinho.md#parte), a ![figura](figuras/f.png "Figura"),
o [endereço](https://example.com/nao-conferido.md) e o [e-mail](mailto:pessoa@example.com).

`[em linha](nao-existe-1.md)`

```markdown
[em bloco](nao-existe-2.md)
```

<!-- [em comentário](nao-existe-3.md) -->
"""


@pytest.fixture
def com_links(tmp_path: Path) -> Path:
    return montar(
        tmp_path,
        {
            "docs/guia.md": COM_LINKS_BONS,
            "docs/vizinho.md": "# Vizinho\n",
            "docs/figuras/f.png": "imagem de mentira\n",
            "LEIA.md": "# Leia\n\nVeja o [guia](docs/guia.md).\n",
        },
    )


def achados_dos_links(raiz: Path) -> list[Achado]:
    return reprovacoes(links.verificar(Contexto(raiz=raiz)), "links")


def test_links_passa(com_links: Path) -> None:
    assert achados_dos_links(com_links) == []


@pytest.mark.parametrize(
    ("alvo", "trecho"),
    [
        ("sumiu.md", "`docs/sumiu.md`, que não existe"),
        ("sumiu.md#parte", "`docs/sumiu.md`, que não existe"),
        ("figuras/", "a pasta `docs/figuras`, que não tem arquivo no repositório"),
        ("../../fora.md", "sai da raiz do repositório"),
        ("/docs/vizinho.md", "caminho absoluto"),
        ("C:/Users/pessoa/vizinho.md", "caminho absoluto"),
        ("C:\\Users\\pessoa\\vizinho.md", "caminho absoluto"),
        ("file:///home/pessoa/vizinho.md", "`file://`"),
        ("FILE:///home/pessoa/vizinho.md", "`file://`"),
        ("Vizinho.md", "maiúsculas e minúsculas contam"),
        ("..\\LEIA.md", "separa as pastas com `\\`"),
    ],
)
def test_links_reprova(com_links: Path, alvo: str, trecho: str) -> None:
    if alvo == "figuras/":
        (com_links / "docs/figuras/f.png").unlink()
        escrever(com_links, "docs/guia.md", "# Guia\n")
    escrever(com_links, "docs/novo.md", f"# Novo\n\nTexto.\n\nVeja [isto]({alvo}).\n")
    achados = achados_dos_links(com_links)
    assert [(a.arquivo, a.linha) for a in achados] == [("docs/novo.md", 5)]
    assert trecho in achados[0].mensagem
    assert f"`docs/novo.md:{alvo}`" in achados[0].conserto  # a chave da exceção vem pronta


@pytest.mark.parametrize("alvo", ["a%00b.md", "x" * 300 + ".md", "%E0%A4%A.md", "a%20b.md"])
def test_links_reprova_alvo_estranho_sem_quebrar(com_links: Path, alvo: str) -> None:
    escrever(com_links, "docs/novo.md", f"[isto]({alvo})\n")
    assert [a.linha for a in achados_dos_links(com_links)] == [1]


def test_links_sugere_o_caminho_relativo_no_lugar_do_absoluto(com_links: Path) -> None:
    escrever(com_links, "docs/novo.md", "[isto](/LEIA.md)\n")
    assert "troque por `../LEIA.md`" in achados_dos_links(com_links)[0].conserto


def test_links_acha_cada_link_quebrado_com_a_linha(com_links: Path) -> None:
    escrever(com_links, "docs/novo.md", "[a](a.md) e [b](vizinho.md)\n\n![c](c.png)\n")
    assert [(a.linha, a.mensagem.split("`")[1]) for a in achados_dos_links(com_links)] == [
        (1, "a.md"),
        (3, "c.png"),
    ]


def test_links_so_le_markdown(com_links: Path) -> None:
    escrever(com_links, "docs/notas.txt", "[isto](sumiu.md)\n")
    escrever(com_links, "tools/exemplo.py", '"""Veja [isto](sumiu.md)."""\n')
    assert achados_dos_links(com_links) == []


def test_links_pula_copia_de_skills_marcada_com_ponte(com_links: Path) -> None:
    escrever(com_links, ".ferramenta/skills/exemplo/SKILL.md", "[isto](../../../sumiu.md)\n")
    assert len(achados_dos_links(com_links)) == 1
    escrever(com_links, ".ferramenta/skills/.ponte", "cópia de .agents/skills\n")
    assert achados_dos_links(com_links) == []


def test_links_aceita_excecao_com_motivo(com_links: Path) -> None:
    escrever(com_links, "docs/modelo.md", "[adr](../adr/README.md) e [outro](sumiu.md)\n")
    escrever(
        com_links,
        "tools/excecoes/links.txt",
        "docs/modelo.md:../adr/README.md | modelo: o link vale na pasta para onde é copiado\n",
    )
    assert [a.mensagem.split("`")[1] for a in achados_dos_links(com_links)] == ["sumiu.md"]


def test_links_reprova_alvo_que_o_git_ignora(repo: Path) -> None:
    montar(repo, {"guia.md": "[saída](saida/relatorio.pdf)\n", "saida/relatorio.pdf": "x\n"})
    assert achados_dos_links(repo) == []
    escrever(repo, ".gitignore", "saida/\n")
    achados = achados_dos_links(repo)
    assert [(a.arquivo, a.linha) for a in achados] == [("guia.md", 1)]
    assert "existe no disco, mas fica fora do repositório" in achados[0].mensagem


def test_links_nao_segue_link_simbolico(repo: Path) -> None:
    montar(repo, {"docs/guia.md": "[quebrado](sumiu.md)\n"})
    try:
        (repo / "atalho").symlink_to("docs", target_is_directory=True)
    except OSError:
        pytest.skip("o sistema não deixa criar link simbólico")
    assert [a.arquivo for a in achados_dos_links(repo)] == ["docs/guia.md"]


# --------------------------------------------------------------------------
# excecoes
# --------------------------------------------------------------------------


def achados_das_excecoes(raiz: Path) -> list[Achado]:
    return reprovacoes(excecoes.verificar(Contexto(raiz=raiz)), "excecoes")


def test_excecoes_passa(tmp_path: Path) -> None:
    montar(
        tmp_path,
        {
            "tools/excecoes/README.md": "# Exceções\n\nTexto livre | sem motivo\n",
            "tools/excecoes/links.txt": "# cabeçalho\n\ndocs/a.md:b.md | modelo copiado\n",
            "tools/excecoes/estrutura.txt": "# só o cabeçalho\n",
        },
    )
    assert achados_das_excecoes(tmp_path) == []


def test_excecoes_passa_sem_a_pasta(tmp_path: Path) -> None:
    assert achados_das_excecoes(tmp_path) == []


def test_excecoes_reprova_linha_sem_motivo(tmp_path: Path) -> None:
    texto = "# cabeçalho\ndocs/a.md:b.md | motivo\ndocs/c.md:d.md\ndocs/e.md:f.md |\n| motivo\n"
    escrever(tmp_path, "tools/excecoes/links.txt", texto)
    achados = achados_das_excecoes(tmp_path)
    assert [a.arquivo for a in achados] == ["tools/excecoes/links.txt"] * 3
    assert [a.linha for a in achados] == [3, 4, 5]
    assert all("sem motivo" in a.mensagem for a in achados)


def test_excecoes_reprova_arquivo_de_verificacao_que_nao_existe(tmp_path: Path) -> None:
    escrever(tmp_path, "tools/excecoes/inventada.txt", "chave | motivo\n")
    achados = achados_das_excecoes(tmp_path)
    assert [(a.arquivo, a.linha) for a in achados] == [("tools/excecoes/inventada.txt", None)]
    assert "não existe a verificação `inventada`" in achados[0].mensagem
    assert "tools/verificar.py --lista" in achados[0].conserto


def test_excecoes_reprova_arquivo_que_nao_e_texto(tmp_path: Path) -> None:
    (tmp_path / "tools/excecoes").mkdir(parents=True)
    (tmp_path / "tools/excecoes/links.txt").write_bytes(b"chave | motivo \xff\xfe\n")
    achados = achados_das_excecoes(tmp_path)
    assert ["UTF-8" in a.mensagem for a in achados] == [True]


def test_excecoes_conhece_os_nomes_do_executor() -> None:
    assert excecoes.nomes_das_verificacoes() == [modulo.NOME for modulo in executor.modulos()]
    assert {"estrutura", "excecoes", "instrucoes", "links", "skills"} <= set(
        excecoes.nomes_das_verificacoes()
    )


# --------------------------------------------------------------------------
# O repositório de verdade
# --------------------------------------------------------------------------


def _nunca_entrou_no_git(caminho: str) -> bool:
    """True para o arquivo que ainda não tem commit: o repositório está sendo montado."""
    try:
        resultado = subprocess.run(
            ["git", "log", "--oneline", "-1", "--", caminho],
            cwd=RAIZ,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False
    return resultado.returncode == 0 and not resultado.stdout.strip()


@pytest.mark.parametrize(
    "modulo", [estrutura, excecoes, instrucoes, links, skills], ids=lambda m: m.NOME
)
def test_o_repositorio_passa(modulo: ModuleType) -> None:
    """O modelo cumpre as próprias regras de formato.

    Só pula enquanto falta um arquivo prometido que nunca teve commit (o
    repositório ainda está sendo montado). Arquivo que já existiu e sumiu reprova.
    """
    so_se_ligada(modulo.NOME)
    em_montagem = [
        caminho
        for caminho, _, _ in estrutura.ARQUIVOS
        if not (RAIZ / caminho).is_file() and _nunca_entrou_no_git(caminho)
    ]
    if em_montagem:
        pytest.skip(f"repositório em montagem: ainda sem commit de {', '.join(em_montagem)}")
    achados = modulo.verificar(Contexto(raiz=RAIZ))
    assert achados == [], "\n".join(f"{a.onde()}: {a.mensagem}" for a in achados)


def test_o_teste_do_repositorio_usa_o_git_de_verdade() -> None:
    """O AGENTS.md tem commit; um arquivo inventado, não."""
    if not eh_repositorio_git(RAIZ):
        pytest.skip("esta cópia do modelo não é um repositório git")
    assert not _nunca_entrou_no_git(ARQUIVO_INSTRUCOES)
    assert _nunca_entrou_no_git("arquivo-que-nunca-existiu.md")
