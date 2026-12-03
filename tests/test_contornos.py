"""Testes dos contornos: trabalhar sem o uv e sem terminal.

O contorno só vale enquanto for verdade. Estes testes conferem as três
promessas de docs/processo/contornos.md: as ferramentas de tools/ rodam só com
a biblioteca padrão; os arquivos de requisitos acompanham o uv.lock; e o
procedimento à mão produz arquivos que as verificações aceitam.
"""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import RAIZ, escrever
from tools import comum, ganchos, requisitos
from tools.comum import REPROVOU, Contexto

FERRAMENTAS = sorted(p for p in (RAIZ / "tools").rglob("*.py") if "__pycache__" not in p.parts)


# --------------------------------------------------------------------------
# Degrau 2: as ferramentas rodam com o Python puro
# --------------------------------------------------------------------------


def _imports_do_modulo(arvore: ast.Module) -> list[tuple[int, str]]:
    """Imports feitos ao carregar o módulo (fora de funções e de classes)."""
    achados = []
    pendentes: list[ast.AST] = list(arvore.body)
    while pendentes:
        no = pendentes.pop()
        if isinstance(no, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            continue
        if isinstance(no, ast.Import):
            achados.extend((no.lineno, nome.name.split(".")[0]) for nome in no.names)
        elif isinstance(no, ast.ImportFrom):
            if no.level == 0 and no.module:
                achados.append((no.lineno, no.module.split(".")[0]))
        else:
            pendentes.extend(ast.iter_child_nodes(no))
    return achados


@pytest.mark.parametrize("arquivo", FERRAMENTAS, ids=lambda p: p.relative_to(RAIZ).as_posix())
def test_ferramenta_so_importa_a_biblioteca_padrao(arquivo: Path) -> None:
    arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    de_fora = [
        f"linha {linha}: {modulo}"
        for linha, modulo in _imports_do_modulo(arvore)
        if modulo not in sys.stdlib_module_names and modulo != "tools"
    ]
    assert not de_fora, (
        f"{arquivo.relative_to(RAIZ).as_posix()} importa biblioteca externa ao carregar "
        f"({', '.join(de_fora)}). As ferramentas de tools/ rodam sem instalação "
        "(docs/processo/contornos.md): use a biblioteca padrão ou importe dentro da função, "
        "com um caminho de reserva."
    )


def _python_puro(*argumentos: str) -> subprocess.CompletedProcess[str]:
    """Roda uma ferramenta com o Python isolado, sem nenhum pacote instalado (-I -S)."""
    return subprocess.run(
        [sys.executable, "-I", "-S", *argumentos],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def test_verificar_lista_com_python_puro() -> None:
    resultado = _python_puro("tools/verificar.py", "--lista")
    assert resultado.returncode == 0, resultado.stderr
    assert "requisitos" in resultado.stdout


def test_verificacoes_de_formato_rodam_com_python_puro() -> None:
    """As verificações de formato não podem quebrar por falta de pacote (código 2)."""
    nomes = ["adrs", "sessoes", "indices", "skills", "links", "requisitos", "formato"]
    lista = _python_puro("tools/verificar.py", "--lista").stdout
    existentes = [nome for nome in nomes if f"{nome}:" in lista or f"{nome} (" in lista]
    resultado = _python_puro("tools/verificar.py", "--so", ",".join(existentes))
    assert resultado.returncode in (0, 1), resultado.stdout + resultado.stderr
    assert "a verificação quebrou" not in resultado.stdout


@pytest.mark.parametrize(
    "ferramenta", ["sessao.py", "adr.py", "indices.py", "pontes.py", "ganchos.py"]
)
def test_ajuda_das_ferramentas_com_python_puro(ferramenta: str) -> None:
    if not (RAIZ / "tools" / ferramenta).is_file():
        pytest.skip(f"tools/{ferramenta} ainda não existe")
    resultado = _python_puro(f"tools/{ferramenta}", "--help")
    assert resultado.returncode == 0, resultado.stderr


# --------------------------------------------------------------------------
# O leitor de YAML de reserva dá o mesmo resultado que o PyYAML
# --------------------------------------------------------------------------

CABECALHOS = [
    "name: uv\ndescription: Faz X. Use quando Y.\n",
    "name: uv\ndescription: >-\n  Faz X\n  e mais.\n\n  Use quando Y.\nlicense: Ver LICENSE.\n",
    "name: a\ndescription: |\n  linha 1\n  linha 2\n",
    "name: a\ndescription: >\n  dobrado\n  com fim\n",
    'name: a\ndescription: "com: dois pontos"\n',
    "name: a\ndescription: com: dois pontos\n",
    "name: a\ndescription: texto que\n  continua aqui\n",
    'name: a\nmetadata:\n  origem: modelo\n  versao: "1"\n',
    "name: a\ndescription: 'aspas ''simples'' dentro'\n",
    "- lista\n- no topo\n",
    "name: a\nname: b\n",
    "name: a   # comentário\ndescription: b\n",
    "",
    "name: a\nallowed-tools: x y z\n",
    "name:\ndescription: b\n",
]


def _com_pyyaml(bruto: str) -> dict[str, object] | None:
    yaml = pytest.importorskip("yaml")
    try:
        dados = yaml.safe_load(bruto)
    except yaml.YAMLError:
        return None
    return dados if isinstance(dados, dict) else None


@pytest.mark.parametrize("bruto", CABECALHOS)
def test_leitor_de_reserva_igual_ao_pyyaml(bruto: str) -> None:
    assert comum.yaml_simples(bruto) == _com_pyyaml(bruto)


def test_leitor_de_reserva_le_as_skills_do_repositorio() -> None:
    skills = sorted((RAIZ / comum.PASTA_SKILLS).glob("*/SKILL.md"))
    if not skills:
        pytest.skip("nenhuma skill no repositório ainda")
    for arquivo in skills:
        linhas = arquivo.read_text(encoding="utf-8").split("\n")
        if linhas[0].strip() != "---" or "---" not in [x.strip() for x in linhas[1:]]:
            continue  # sem cabeçalho: a verificação `skills` acusa
        fim = [x.strip() for x in linhas[1:]].index("---") + 1
        bruto = "\n".join(linhas[1:fim])
        assert comum.yaml_simples(bruto) == _com_pyyaml(bruto), arquivo.as_posix()


def test_frontmatter_funciona_sem_o_pyyaml(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "yaml", None)  # faz `import yaml` falhar
    dados, corpo, linha = comum.frontmatter(
        "---\nname: x\ndescription: Faz. Use quando Y.\n---\n# T\n"
    )
    assert dados == {"name": "x", "description": "Faz. Use quando Y."}
    assert corpo.startswith("# T")
    assert linha == 5


# --------------------------------------------------------------------------
# Os arquivos de requisitos acompanham o uv.lock
# --------------------------------------------------------------------------


def test_requisitos_em_dia_no_repositorio() -> None:
    assert requisitos.diferencas(RAIZ) == [], "rode: uv run python tools/requisitos.py"


@pytest.mark.parametrize("arquivo", [requisitos.ARQUIVO_USO, requisitos.ARQUIVO_TUDO])
def test_o_cabecalho_dos_requisitos_e_o_que_o_gerador_grava(arquivo: str) -> None:
    """O uv repete o comando na segunda linha: se ela difere, o arquivo não veio do gerador."""
    segunda_linha = (RAIZ / arquivo).read_text(encoding="utf-8").split("\n")[1]
    esperado = " ".join(requisitos.comando(arquivo))
    assert segunda_linha.strip("# ") == esperado, (
        f"{arquivo} não é o arquivo que `tools/requisitos.py` gera: quem rodar o gerador vai "
        "vê-lo mudar sem ter mexido em dependência. Rode `uv run python tools/requisitos.py` e "
        "inclua os dois arquivos no commit"
    )


@pytest.fixture
def copia_dos_requisitos(tmp_path: Path) -> Path:
    for nome in (requisitos.ARQUIVO_LOCK, requisitos.ARQUIVO_USO, requisitos.ARQUIVO_TUDO):
        shutil.copy2(RAIZ / nome, tmp_path / nome)
    return tmp_path


def test_requisitos_acusa_versao_falta_e_sobra(copia_dos_requisitos: Path) -> None:
    raiz = copia_dos_requisitos
    arquivo = raiz / requisitos.ARQUIVO_USO
    linhas = arquivo.read_text(encoding="utf-8").split("\n")
    pacotes = [x for x in linhas if "==" in x and not x.startswith(("#", " "))]
    trocado = pacotes[0].split("==")[0] + "==0.0.0"
    retirado = pacotes[1]
    novo = [trocado if x == pacotes[0] else x for x in linhas if x != retirado]
    novo.append("pacote-de-mentira==1.0")
    escrever(raiz, requisitos.ARQUIVO_USO, "\n".join(novo))

    problemas = [p for a, p in requisitos.diferencas(raiz) if a == requisitos.ARQUIVO_USO]
    assert any("0.0.0" in p for p in problemas)
    assert any(p.startswith("falta o pacote") for p in problemas)
    assert any("pacote-de-mentira" in p and "sobra" in p for p in problemas)
    assert requisitos.main(["--conferir"], raiz=raiz) == 1


def test_requisitos_acusa_arquivo_ausente(copia_dos_requisitos: Path) -> None:
    (copia_dos_requisitos / requisitos.ARQUIVO_TUDO).unlink()
    problemas = requisitos.diferencas(copia_dos_requisitos)
    assert (requisitos.ARQUIVO_TUDO, "o arquivo não existe") in problemas


def test_verificacao_requisitos_reprova_e_passa(copia_dos_requisitos: Path) -> None:
    from tools.verificacoes import requisitos as verificacao

    raiz = copia_dos_requisitos
    assert verificacao.verificar(Contexto(raiz=raiz)) == []
    (raiz / requisitos.ARQUIVO_USO).write_text("# vazio\n", encoding="utf-8")
    achados = verificacao.verificar(Contexto(raiz=raiz))
    assert achados and all(a.nivel == REPROVOU for a in achados)
    assert all("tools/requisitos.py" in a.conserto for a in achados)


def test_gerar_requisitos_sem_o_uv_explica(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(shutil, "which", lambda nome: None)
    assert requisitos.main([], raiz=tmp_path) == 2


def test_comandos_dos_requisitos_usam_arquivo_de_saida() -> None:
    """Redirecionar com `>` grava em outra codificação em alguns terminais."""
    for arquivo in requisitos.OPCOES:
        comando = requisitos.comando(arquivo)
        assert comando[:2] == ["uv", "export"]
        assert comando[-2:] == ["--output-file", arquivo]
        assert "--frozen" in comando


# --------------------------------------------------------------------------
# Os ganchos e a integração contínua não dependem do uv
# --------------------------------------------------------------------------


def test_ganchos_nao_chamam_o_uv() -> None:
    """O lançador que `tools/ganchos.py instalar` grava só chama o git, o sh e o Python."""
    for gancho in ganchos.GANCHOS:
        lancador = ganchos.texto_do_lancador(gancho)
        comandos = [linha for linha in lancador.split("\n") if not linha.startswith(("#", "echo"))]
        com_uv = [linha for linha in comandos if re.search(r"\buvx?\b", linha)]
        assert not com_uv, (
            f"o gancho {gancho} depende do uv ({com_uv}): ele tem de funcionar onde o uv não "
            "está (docs/processo/contornos.md). Chame o Python direto"
        )


def test_o_instalador_dos_ganchos_roda_com_python_puro(tmp_path: Path) -> None:
    """Sem nenhum pacote instalado (-I -S) e sem rede: grava e confere os ganchos."""
    if shutil.which("git") is None:
        pytest.skip("o git não está instalado")
    clone = tmp_path / "clone"
    (clone / "tools").mkdir(parents=True)
    for nome in ("__init__.py", "comum.py", "ganchos.py"):
        shutil.copy2(RAIZ / "tools" / nome, clone / "tools" / nome)
    subprocess.run(["git", "init", "--quiet", str(clone)], check=True)
    # Uma configuração global de ganchos não pode desviar o teste.
    pasta = (clone / ".git" / "hooks").as_posix()
    subprocess.run(["git", "-C", str(clone), "config", "core.hooksPath", pasta], check=True)
    for argumentos, esperado in ((["--conferir"], 1), ([], 0), (["--conferir"], 0)):
        resultado = subprocess.run(
            [sys.executable, "-I", "-S", "tools/ganchos.py", "instalar", *argumentos],
            cwd=clone,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        assert resultado.returncode == esperado, resultado.stdout + resultado.stderr


def test_integracao_continua_tem_trabalho_sem_o_uv() -> None:
    arquivo = RAIZ / ".github" / "workflows" / "verificar.yml"
    if not arquivo.is_file():
        pytest.skip("o fluxo de integração contínua ainda não existe")
    yaml = pytest.importorskip("yaml")
    dados = yaml.safe_load(arquivo.read_text(encoding="utf-8"))
    trabalho = dados["jobs"].get("sem-uv")
    assert trabalho, "falta o trabalho `sem-uv`, que prova o degrau 2 dos contornos"
    comandos = "\n".join(passo.get("run", "") for passo in trabalho["steps"])
    assert "uv " not in comandos and "pipx install" not in comandos
    assert "requirements-dev.txt" in comandos
    assert "pytest" in comandos and "tools/verificar.py" in comandos


# --------------------------------------------------------------------------
# Degrau 3: o documento acompanha os modelos, e o que se faz à mão é aceito
# --------------------------------------------------------------------------

CONTORNOS = RAIZ / "docs" / "processo" / "contornos.md"


def test_contornos_cita_todos_os_campos_dos_modelos() -> None:
    import re

    texto = CONTORNOS.read_text(encoding="utf-8")
    modelo_log = (RAIZ / comum.MODELO_LOG).read_text(encoding="utf-8")
    for campo in sorted(set(re.findall(r"\{\{[A-Z_]+\}\}", modelo_log))):
        assert campo in texto, f"contornos.md não diz o que pôr em {campo}"
    for trecho in ("`NNNN`", "`Título da decisão`", "`AAAA-MM-DD`", "`SESSAO`"):
        assert trecho in texto, f"contornos.md não cita {trecho} do modelo de ADR"
    assert comum.INDICE_INICIO in texto and comum.INDICE_FIM in texto
    assert comum.MARCADOR in texto


def _tabelas_do_documento() -> dict[str, str]:
    """Cabeçalhos das tabelas de índice como o documento os ensina."""
    texto = CONTORNOS.read_text(encoding="utf-8")
    assert "| Sessão | Tema | Situação |" in texto
    assert "| Nº | Decisão | Status | Data |" in texto
    return {
        "sessoes": "| Sessão | Tema | Situação |\n|--------|------|----------|",
        "adrs": "| Nº | Decisão | Status | Data |\n|----|---------|--------|------|",
    }


def _trocar_indice(raiz: Path, caminho: str, tabela: str) -> None:
    arquivo = raiz / caminho
    texto = arquivo.read_text(encoding="utf-8")
    antes, resto = texto.split(comum.INDICE_INICIO, 1)
    _, depois = resto.split(comum.INDICE_FIM, 1)
    miolo = f"{comum.INDICE_INICIO}\n\n{tabela}\n\n{comum.INDICE_FIM}"
    escrever(raiz, caminho, antes + miolo + depois)


def test_procedimento_a_mao_passa_nas_verificacoes(modelo: Path) -> None:
    """Segue o degrau 3 de contornos.md sem usar as ferramentas e confere o resultado."""
    indices = pytest.importorskip("tools.indices")
    verificar = pytest.importorskip("tools.verificar")
    cabecalhos = _tabelas_do_documento()

    # Abrir a sessão à mão.
    sessao, tema, titulo = "2026-01-15-01", "primeira-sessao", "Primeira sessão"
    log = (modelo / comum.MODELO_LOG).read_text(encoding="utf-8")
    trocas = {
        "{{ID}}": sessao,
        "{{TITULO}}": titulo,
        "{{DATA}}": "2026-01-15",
        "{{RAMO}}": f"sessao/{sessao}-{tema}",
        "{{COMMIT_BASE}}": "desconhecido",
        "{{LOG_ANTERIOR}}": "nenhum (primeira sessão)",
    }
    for campo, valor in trocas.items():
        log = log.replace(campo, valor)
    escrever(modelo, f"{comum.PASTA_SESSOES}/{sessao}-{tema}.md", log)
    linha_log = f"| [{sessao}]({sessao}-{tema}.md) | {titulo} | aberta |"
    _trocar_indice(modelo, comum.INDICE_SESSOES, cabecalhos["sessoes"] + "\n" + linha_log)

    # Registrar uma ADR à mão.
    adr = (modelo / comum.MODELO_ADR).read_text(encoding="utf-8")
    adr = adr.replace("NNNN", "0001", 1).replace("Título da decisão", "Usar o modelo")
    adr = adr.replace("AAAA-MM-DD", "2026-01-15", 1)
    adr = adr.replace("SESSAO", f"[{sessao}](../sessoes/{sessao}-{tema}.md)")
    escrever(modelo, f"{comum.PASTA_ADR}/0001-usar-o-modelo.md", adr)
    linha_adr = "| 0001 | [Usar o modelo](0001-usar-o-modelo.md) | Proposta | 2026-01-15 |"
    _trocar_indice(modelo, comum.INDICE_ADR, cabecalhos["adrs"] + "\n" + linha_adr)

    assert indices.gerar(modelo, conferir=True) == [], "o índice feito à mão difere do gerado"
    resultados, _ = verificar.rodar(raiz=modelo, so=["adrs", "sessoes", "indices"])
    reprovacoes = [a for _, _, achados in resultados for a in achados if a.nivel == REPROVOU]
    assert not reprovacoes, "\n".join(f"{a.onde()}: {a.mensagem}" for a in reprovacoes)
