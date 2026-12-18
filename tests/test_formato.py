"""Testes da verificação `formato` (tools/verificacoes/formato.py).

Cada regra tem o caso que reprova e o vizinho legítimo que passa. As marcas de
conflito e os espaços no fim da linha são montados aqui, em tempo de execução:
este arquivo também é lido pela verificação e não pode trazê-los escritos.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import RAIZ, escrever, so_se_ligada

from tools import verificar
from tools.comum import REPROVOU, Achado, Contexto
from tools.verificacoes import formato

ABRE = "<" * 7
MEIO = "=" * 7
FECHA = ">" * 7
CONFLITO = f"antes\n{ABRE} HEAD\nmeu\n{MEIO}\ndeles\n{FECHA} sessao/x\ndepois\n"


def _verificar(raiz: Path, **config: object) -> list[Achado]:
    contexto = Contexto(raiz=raiz)
    contexto.config.update(config)
    return formato.verificar(contexto)


def _mensagens(achados: list[Achado]) -> str:
    return "\n".join(f"{a.arquivo}:{a.linha}: {a.mensagem}" for a in achados)


def test_contrato_do_modulo() -> None:
    assert formato.NOME == "formato"
    assert formato.DESCRICAO
    assert not getattr(formato, "PRECISA_DE_BASE", False)
    assert "formato" in [modulo.NOME for modulo in verificar.modulos()]


def test_arquivos_bem_formados_passam(tmp_path: Path) -> None:
    escrever(tmp_path, "texto.txt", "uma linha\noutra linha\n")
    escrever(tmp_path, "vazio.txt", "")
    escrever(tmp_path, "dados.json", '{"a": [1, 2]}\n')
    escrever(tmp_path, "config.toml", '[tabela]\nchave = "valor"\n')
    escrever(tmp_path, "fluxo.yml", "a:\n  - 1\n  - 2\n---\nb: 2\n")
    escrever(tmp_path, "codigo.py", "x = 1\n")
    assert _verificar(tmp_path) == []


# --------------------------------------------------------------------------
# Espaço no fim da linha e fim do arquivo
# --------------------------------------------------------------------------


def test_espaco_no_fim_da_linha_reprova_e_diz_as_linhas(tmp_path: Path) -> None:
    escrever(tmp_path, "texto.txt", "boa\nruim \nboa\nruim\t\n")
    (achado,) = _verificar(tmp_path)
    assert achado.nivel == REPROVOU and achado.verificacao == "formato"
    assert achado.arquivo == "texto.txt" and achado.linha == 2
    assert "espaço no fim da linha" in achado.mensagem and "2, 4" in achado.mensagem
    assert achado.conserto


def test_em_markdown_o_espaco_no_fim_da_linha_e_quebra_de_linha(tmp_path: Path) -> None:
    escrever(tmp_path, "texto.md", "primeira linha  \nsegunda linha\n")
    assert _verificar(tmp_path) == []


def test_fim_de_linha_do_windows_nao_conta_como_espaco(tmp_path: Path) -> None:
    (tmp_path / "texto.txt").write_bytes(b"uma linha\r\noutra linha\r\n")
    assert _verificar(tmp_path) == []


def test_espaco_antes_do_fim_de_linha_do_windows_reprova(tmp_path: Path) -> None:
    (tmp_path / "texto.txt").write_bytes(b"a \r\nb\r\n")
    (achado,) = _verificar(tmp_path)
    assert "espaço no fim da linha (linhas 1)" in achado.mensagem
    (tmp_path / "texto.txt").write_bytes(b"a\r\nb\r\n")
    assert _verificar(tmp_path) == []


def test_linha_longa_de_espacos_nao_trava_a_verificacao(tmp_path: Path) -> None:
    """A conferência do fim da linha custa o tamanho da linha, e não o quadrado dele."""
    linha = " " * 200_000 + "x"
    escrever(tmp_path, "texto.txt", f"{linha}\n")
    comeco = time.perf_counter()
    assert _verificar(tmp_path) == []
    assert formato._fim_de_linha("texto.txt", [linha, ""], False) == []
    assert time.perf_counter() - comeco < 1, "uma linha de 200 mil espaços levou mais de 1 s"
    (achado,) = formato._fim_de_linha("texto.txt", [linha + " \t", ""], False)
    assert achado.linha == 1


def test_arquivo_que_nao_termina_com_quebra_de_linha_reprova(tmp_path: Path) -> None:
    escrever(tmp_path, "texto.txt", "uma linha\noutra linha")
    escrever(tmp_path, "nota.md", "# Título")
    achados = _verificar(tmp_path)
    assert {achado.arquivo for achado in achados} == {"texto.txt", "nota.md"}
    for achado in achados:
        assert achado.nivel == REPROVOU and "não termina com uma quebra de linha" in achado.mensagem
    assert {a.arquivo: a.linha for a in achados} == {"texto.txt": 2, "nota.md": 1}


def test_marca_bom_no_comeco_do_arquivo_reprova_uma_vez_so(tmp_path: Path) -> None:
    """Achado t15: com a marca, a primeira linha parece certa e as ferramentas não a leem."""
    bom = "\ufeff".encode()
    (tmp_path / "nota.md").write_bytes(bom + "# Título\n".encode())
    (tmp_path / "dados.json").write_bytes(bom + b'{"a": 1}\n')
    achados = _verificar(tmp_path)
    assert sorted(achado.arquivo for achado in achados) == ["dados.json", "nota.md"]
    for achado in achados:
        assert achado.nivel == REPROVOU and achado.linha == 1
        assert "marca BOM" in achado.mensagem and "sem BOM" in achado.conserto
    # O vizinho legítimo: o mesmo caractere no meio do texto não é a marca.
    (tmp_path / "nota.md").write_bytes("# Título\n".encode() + bom + b"\n")
    (tmp_path / "dados.json").unlink()
    assert _verificar(tmp_path) == []


def test_arquivo_binario_fica_fora_das_regras_de_texto(tmp_path: Path) -> None:
    (tmp_path / "imagem.bin").write_bytes(b"\xff\xfe\x00 \n \xff")
    assert _verificar(tmp_path) == []


# --------------------------------------------------------------------------
# Marcas de conflito de merge
# --------------------------------------------------------------------------


@pytest.mark.parametrize("nome", ["codigo.py", "texto.txt", "nota.md", "dados.csv"])
def test_marca_de_conflito_reprova(tmp_path: Path, nome: str) -> None:
    escrever(tmp_path, nome, CONFLITO)
    achados = [a for a in _verificar(tmp_path) if "conflito" in a.mensagem]
    assert [achado.linha for achado in achados] == [2, 4, 6], _mensagens(achados)
    assert all(achado.nivel == REPROVOU for achado in achados)
    assert "resolva o conflito" in achados[0].conserto


def test_marca_de_conflito_com_fim_de_linha_do_windows_reprova(tmp_path: Path) -> None:
    (tmp_path / "texto.txt").write_bytes(CONFLITO.replace("\n", "\r\n").encode())
    achados = [a for a in _verificar(tmp_path) if "conflito" in a.mensagem]
    assert [achado.linha for achado in achados] == [2, 4, 6], _mensagens(achados)


def test_linha_com_mais_de_sete_sinais_nao_e_marca_de_conflito(tmp_path: Path) -> None:
    """O git escreve sete sinais e um espaço (ou o fim da linha): oito ou mais é enfeite."""
    escrever(tmp_path, "texto.txt", f"{'<' * 8}\nenfeite\n{'>' * 10}\n{ABRE}sem espaço\n")
    assert _verificar(tmp_path) == []


def test_em_markdown_a_marca_dentro_de_bloco_de_codigo_e_exemplo(tmp_path: Path) -> None:
    """Os documentos ensinam a resolver conflito e mostram as marcas."""
    escrever(tmp_path, "guia.md", f"# Guia\n\n```text\n{CONFLITO}```\n\nFim.\n")
    assert _verificar(tmp_path) == []
    escrever(tmp_path, "guia.md", f"# Guia\n\n```text\nexemplo\n```\n\n{CONFLITO}")
    assert [a.linha for a in _verificar(tmp_path)] == [8, 10, 12]


def test_linha_de_sinais_de_igual_sozinha_nao_e_conflito(tmp_path: Path) -> None:
    """É o sublinhado de um título, em Markdown e em outros formatos de texto."""
    escrever(tmp_path, "nota.md", f"Título\n{MEIO}\n\nTexto.\n")
    escrever(tmp_path, "nota.rst", f"Título\n{MEIO}\n\nTexto.\n")
    escrever(tmp_path, "codigo.py", f'x = "{ABRE} no meio da linha não é marca"\n')
    assert _verificar(tmp_path) == []


# --------------------------------------------------------------------------
# Sintaxe de TOML, de JSON e de YAML
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("nome", "texto"),
    [
        ("config.toml", "[tabela\nchave = 1\n"),
        ("dados.json", '{"a": 1,}\n'),
        ("dados.json", ""),
    ],
)
def test_sintaxe_invalida_reprova(tmp_path: Path, nome: str, texto: str) -> None:
    escrever(tmp_path, nome, texto)
    (achado,) = _verificar(tmp_path)
    assert achado.nivel == REPROVOU and achado.arquivo == nome
    assert "não é" in achado.mensagem and "válido" in achado.mensagem
    assert achado.conserto


def test_yaml_invalido_reprova_quando_o_pyyaml_esta_instalado(tmp_path: Path) -> None:
    pytest.importorskip("yaml", reason="o PyYAML não está instalado neste Python")
    for nome in ("fluxo.yml", "fluxo.yaml"):
        escrever(tmp_path, nome, "a: [1, 2\nb: 3\n")
    achados = _verificar(tmp_path)
    assert sorted(achado.arquivo for achado in achados) == ["fluxo.yaml", "fluxo.yml"]
    assert all("YAML válido" in achado.mensagem and achado.linha for achado in achados)


def test_sem_o_pyyaml_o_yaml_nao_e_conferido_e_o_resto_segue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(sys.modules, "yaml", None)  # o import passa a falhar
    escrever(tmp_path, "fluxo.yml", "a: [1, 2\n")
    escrever(tmp_path, "dados.json", "{\n")
    (achado,) = _verificar(tmp_path)
    assert achado.arquivo == "dados.json"


def test_a_verificacao_roda_com_o_python_puro(tmp_path: Path) -> None:
    """Sem nenhum pacote instalado (-I -S), como no primeiro passo da integração contínua."""
    resultado = subprocess.run(
        [sys.executable, "-I", "-S", "tools/verificar.py", "--so", "formato"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert "a verificação quebrou" not in resultado.stdout, resultado.stdout
    assert resultado.returncode in (0, 1), resultado.stdout + resultado.stderr


# --------------------------------------------------------------------------
# Arquivo grande
# --------------------------------------------------------------------------


def test_arquivo_maior_que_o_teto_reprova(tmp_path: Path) -> None:
    (tmp_path / "grande.bin").write_bytes(b"\x00\xff" * 1024)  # 2 KB
    (tmp_path / "no-teto.bin").write_bytes(b"\x00\xff" * 512)  # 1 KB: no teto, passa
    (achado,) = _verificar(tmp_path, arquivo_grande_max_kb=1)
    assert achado.nivel == REPROVOU and achado.arquivo == "grande.bin"
    assert "2 KB" in achado.mensagem and "1 KB" in achado.mensagem
    assert "arquivo_grande_max_kb" in achado.mensagem
    assert _verificar(tmp_path, arquivo_grande_max_kb=2) == []


def test_o_teto_tem_padrao_e_o_valor_torto_nao_desliga_a_regra(tmp_path: Path) -> None:
    (tmp_path / "grande.bin").write_bytes(b"\xff" * (formato.ARQUIVO_GRANDE_MAX_KB * 1024 + 1))
    assert len(_verificar(tmp_path)) == 1
    for torto in ("muito", True, 0, -3, None):
        achados = _verificar(tmp_path, arquivo_grande_max_kb=torto)
        assert any(achado.arquivo == "grande.bin" for achado in achados), torto


# --------------------------------------------------------------------------
# Exceções e o repositório de verdade
# --------------------------------------------------------------------------


def test_excecao_pelo_caminho_com_motivo(tmp_path: Path) -> None:
    escrever(tmp_path, "docs/exemplo.json", "{\n")
    escrever(tmp_path, "outro.json", "{\n")
    assert len(_verificar(tmp_path)) == 2
    escrever(
        tmp_path,
        "tools/excecoes/formato.txt",
        "docs/exemplo.json | exemplo de arquivo inválido, usado numa aula\nsem-motivo.json\n",
    )
    (achado,) = _verificar(tmp_path)
    assert achado.arquivo == "outro.json"


def test_o_arquivo_de_excecoes_existe_e_explica_o_formato() -> None:
    texto = (RAIZ / "tools" / "excecoes" / "formato.txt").read_text(encoding="utf-8")
    assert "tools/verificacoes/formato.py" in texto and "| motivo" in texto


def test_o_repositorio_de_verdade_passa() -> None:
    so_se_ligada("formato")
    achados = formato.verificar(Contexto(raiz=RAIZ))
    assert achados == [], (
        "a verificação `formato` reprova arquivos do repositório. Conserte cada arquivo (o "
        "achado diz como) ou, se ele tem de ficar assim, a pessoa responsável registra a exceção "
        f"em tools/excecoes/formato.txt:\n{_mensagens(achados)}"
    )


def test_o_teto_do_pyproject_e_um_inteiro_positivo() -> None:
    teto = Contexto(raiz=RAIZ).config.get("arquivo_grande_max_kb")
    assert isinstance(teto, int) and not isinstance(teto, bool) and teto > 0, (
        "`arquivo_grande_max_kb`, em [tool.modelo] do pyproject.toml, tem de ser um número "
        f"inteiro maior que zero, e está como `{teto!r}`"
    )
