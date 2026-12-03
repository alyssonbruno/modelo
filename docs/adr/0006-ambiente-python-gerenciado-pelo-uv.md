# ADR 0006: Ambiente Python gerenciado pelo uv

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, no prompt inicial da sessão. O prompt pediu a estrutura
  de skills, de ADRs e de logs de sessão que ela já usa e uma skill de uv, sem nada específico de
  uma ferramenta de IA

## Contexto

As ferramentas deste modelo são scripts em Python com poucas dependências. Quem copia o modelo
precisa montar o mesmo ambiente em Linux, macOS e Windows, com as mesmas versões na própria
máquina e na integração contínua. Isso pede quatro coisas: obter a versão do Python que o
projeto usa, declarar as dependências, travar as versões exatas e rodar os comandos dentro do
ambiente. Nos projetos anteriores do autor do modelo, o uv já faz as quatro, e o prompt inicial
pediu uma skill para ele. Nem todo ambiente tem o uv, e alguns agentes trabalham sem terminal.

## Opções consideradas

- **`pip` com `venv` e arquivos de requisitos.** Dispensa instalar o uv. Não instala a versão do
  Python, e manter a trava de versões fica por conta de quem edita os arquivos. Fica como
  contorno, com os arquivos de requisitos gerados a partir do `uv.lock`.
- **Outro gerenciador de projetos.** Faria o mesmo trabalho. Seria mais uma ferramenta a
  aprender, sem ganho conhecido sobre a que a pessoa responsável já usa.
- **O uv como caminho padrão.** Uma ferramenta para as quatro coisas. Precisa ser instalada, e é
  mantida por uma empresa. Escolhida.

## Decisão

O uv é o caminho padrão para o ambiente Python deste repositório.

- **Versão do Python:** o arquivo `.python-version` e o campo `requires-python`.
- **Dependências:** o [`pyproject.toml`](../../pyproject.toml), com um grupo de desenvolvimento
  instalado por padrão e grupos opcionais. Elas mudam por `uv add` e `uv remove`.
- **Trava:** o `uv.lock`, versionado e nunca editado à mão.
- **Execução:** `uv run`, que põe o ambiente em dia antes de rodar o comando.
- **Integração contínua:** `uv sync --locked`, que falha quando o `uv.lock` está em desacordo
  com o `pyproject.toml`.
- **Versão do uv:** o mínimo fica em `required-version`, na seção `[tool.uv]`.

Quem não tem o uv ou não tem terminal segue os contornos, que são assunto da
[ADR 0012](0012-contornos-para-trabalhar-sem-o-uv-e-sem-terminal.md).

## Consequências

- Um comando, `uv sync`, monta o ambiente. A pasta `.venv` não entra no git.
- A máquina de quem trabalha e a integração contínua usam as mesmas versões.
- Editar o `pyproject.toml` à mão e esquecer o `uv lock` reprova a integração contínua.
- O uv é mantido por uma empresa, e o rumo dele pode mudar. Para reduzir o risco, o
  `pyproject.toml` declara as dependências no formato padrão do Python, e o `uv.lock` se exporta
  para o formato de requisitos, que o `pip` instala.

## Referências

- [uv](https://pypi.org/project/uv/), sob licença MIT ou Apache-2.0. A
  [documentação do uv](https://docs.astral.sh/uv/) traz os comandos.
- Como fazer: skill [`uv`](../../.agents/skills/uv/SKILL.md).
- As licenças do uv e das dependências estão no [CREDITOS.md](../../CREDITOS.md).
