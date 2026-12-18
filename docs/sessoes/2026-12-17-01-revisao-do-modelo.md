# Sessão 2026-12-17-01: Revisão do modelo: verificações opcionais e simplificação

- **Data:** 2026-12-17
- **Situação:** aberta
- **Ramo:** `sessao/2026-12-17-01-revisao-do-modelo`
- **Commit base:** `6859c609bf87`
- **Log anterior:** [2026-12-03-01 (ajustes-da-integracao)](2026-12-03-01-ajustes-da-integracao.md)
- **Participantes:** a pessoa responsável e um agente de IA de programação (Claude Opus 5.5, no Claude Code)

Os commits desta sessão levam o rodapé `Sessao: 2026-12-17-01`.

## Pedidos

1. > Revise este modelo: (a) deixe as verificações do repositório desativdas por default, oriente
   > a sessão inaugural a perguntar quais e como ligar; (b) verifique um erro que era apontado
   > pelas sessões que usam este modelo, sobre aceitar qualquer hash fixo do actions/checkout;
   > (c) procurar formas de simplificar o modelo, sem perder os requisitos.

## Objetivo

Deixar as verificações do repositório desligadas por padrão, com a sessão inaugural perguntando
quais ligar; consertar o teste que só aceitava um hash do `actions/checkout`; e simplificar o
modelo sem perder o que as ADRs aceitas exigem.

## Contexto herdado

O painel deixou duas pendências da pessoa responsável: ligar a proteção do ramo principal no
servidor e mesclar o PR da fundação (já mesclado, PR #1). Depois do merge, a atualização automática
trocou o `actions/checkout` da v6.1.0 para a v7.0.1 (PR #2, já mesclado). Ao abrir, `uv run pytest`
no ramo principal reprovava em `tests/test_ci.py::test_o_repositorio_e_baixado_sem_guardar_a_credencial`:
o teste exigia o hash antigo da ação. As verificações passavam (14 passaram, 3 puladas sem `--base`).

## O que foi feito

<!-- preencher: lista objetiva das entregas, com links para os arquivos e as ADRs. Atualize a cada entrega. -->

## Em andamento

<!-- preencher: o que ainda está sendo feito. Ao encerrar, escreva "Nada." -->

## Decisões e porquês

### Decisões da pessoa responsável

| Pergunta | Opções oferecidas | Resposta | Onde ficou |
|---|---|---|---|
| Seis ADRs aceitas citam uma verificação como mecanismo, e a regra 3 da ADR 0001 manda substituir a ADR desmentida por inteiro. Como registrar as verificações desligadas por padrão | ADR 0014 sem substituir (recomendada); ADR 0014 que substitui as seis; só no log, sem ADR | "ADR 0014 sem substituir (Recomendado)" | [ADR 0014](../adr/0014-verificacoes-ligadas-por-lista-vazia-no-modelo.md), aceita com a resposta |
| Simplificações que não mudam decisão aceita, quase todas em arquivos de guard rails, com mais de uma resposta | Configuração e exceções; conferências repetidas; textos repetidos; funções duplicadas | "Configuração e exceções, Textos repetidos, Funções duplicadas" | "O que foi feito" |
| Cortes maiores, que tiram cobertura, com mais de uma resposta | Nenhum agora (recomendada); encolher a guarda de comandos; encolher o varredor de dados; termos no motor do varredor e sem o teste da skill `uv` | "Nenhum agora (Recomendado)" | "Pendências" |

### Escolhas do agente

- **Sem a chave, todas rodam** (escolha do agente). O repositório adotado antes desta mudança
  não perde nenhuma verificação ao atualizar as ferramentas, e a configuração que falta não
  desliga proteção sem ninguém ver, como já faz `lista_de_textos`.
- **`--so` escolhe entre as ligadas, e `--todas` entre todas** (escolha do agente). Assim as
  skills que chamam `--so <nome>` e o trabalho sem o uv da integração contínua respeitam a
  escolha da pessoa responsável sem mudar de texto.
- **Os ganchos mantêm as conferências próprias** (escolha do agente): o ramo protegido e a
  mensagem de commit. São da ADR 0004 e da ADR 0005 pelos ganchos, e não são verificações de
  `tools/verificacoes/`.
- **A pergunta da sessão inaugural mora no guia de adoção**, com um ponteiro no passo 3 da skill
  `sessao` (escolha do agente). O painel de estado é reescrito a cada sessão, e a skill é lida
  por toda sessão.
- **O levantamento das simplificações** foi feito por um agente auxiliar, só em leitura. As
  contagens dele foram conferidas por amostra antes de cada mudança.

## Verificação

<!-- preencher: em "Verificado", o que foi conferido, como e com que resultado (comando e contagem). Em "Não verificado", o que ficou sem conferir e por quê. -->

**Verificado**

-

**Não verificado**

-

## Problemas e lições

<!-- preencher: erros, bloqueios e surpresas, com o contorno, e o que a próxima sessão deve saber. Escreva "Nenhum." se não houve. -->

## Pendências

<!-- preencher: itens "- [ ] (responsável) ..." ou "- [ ] (agente) ...". A pergunta que espera decisão leva "(perguntar)" e é feita no começo da sessão seguinte. Escreva "Nenhuma." se não houver. -->

## Como desfazer

A sessão entra no ramo principal por um commit de merge. Para desfazê-la, numa sessão nova:

```bash
git revert -m 1 <commit de merge desta sessão>
```

Isso cria um commit de reversão. Nada do histórico é apagado.

<!-- preencher: operações com efeito fora do repositório (publicar, enviar, gastar, apagar) e como reverter cada uma, ou "Nenhuma operação externa." -->
