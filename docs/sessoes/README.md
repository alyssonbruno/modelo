# Sessões de trabalho

Todo trabalho neste repositório acontece em **sessões**. Cada sessão é um período com começo,
objetivo e fim, identificado por `AAAA-MM-DD-NN` (a data e o número da sessão no dia).

| Documento | Papel | Quando muda |
|---|---|---|
| **Log** (`AAAA-MM-DD-NN-tema.md`) | O diário: o que foi pedido, o que a sessão fez, por quê e o que ficou pendente | Escrito durante a sessão. Depois do merge, não se reescreve |
| **[ESTADO.md](ESTADO.md)** | O painel: onde o projeto está agora | Reescrito ao fim de cada sessão |

- **As regras** estão na [ADR 0002](../adr/0002-trabalhar-em-sessoes-com-log-e-painel-de-estado.md).
- **Como abrir, registrar e encerrar** está na skill [`sessao`](../../.agents/skills/sessao/SKILL.md).
- **O modelo** de um log novo é o [`template.md`](template.md).

A tabela abaixo é gerada. Não a edite: rode `uv run python tools/indices.py`.

<!-- indice:inicio -->

| Sessão | Tema | Situação |
|--------|------|----------|
| [2026-12-02-01](2026-12-02-01-fundacao-do-modelo.md) | Fundação do modelo | encerrada |
| [2026-12-03-01](2026-12-03-01-ajustes-da-integracao.md) | Ajustes da integração contínua | encerrada |
| [2026-12-17-01](2026-12-17-01-revisao-do-modelo.md) | Revisão do modelo: verificações opcionais e simplificação | encerrada |

<!-- indice:fim -->
