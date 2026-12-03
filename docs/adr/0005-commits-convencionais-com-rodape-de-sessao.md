# ADR 0005: Commits convencionais com rodapé de sessão

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, que aceitou a proposta do agente em resposta à pergunta da sessão; a pergunta e a resposta estão no log

## Contexto

O histórico de commits é lido por pessoas e por programas. A [ADR 0002](0002-trabalhar-em-sessoes-com-log-e-painel-de-estado.md)
liga cada commit a uma sessão pelo ID, e essa ligação precisa estar na mensagem. Nos projetos
anteriores do autor do modelo, o formato da mensagem estava só na instrução escrita. Nenhum
gancho o conferia, e o rodapé da sessão, que um programa lia, podia faltar sem ninguém notar. O
prompt inicial não tratou do formato da mensagem. Por isso esta ADR nasceu como proposta do agente.

## Opções consideradas

- **Mensagem livre.** Não há o que aprender. O histórico não diz o tipo da mudança nem a sessão.
- **Formato só escrito na instrução.** É barato. Ninguém confere, e o formato se perde.
- **Formato conferido por gancho e pela integração contínua.** O erro aparece na hora, com o
  conserto. Pede que os ganchos estejam instalados. Escolhida.

## Decisão

A mensagem de commit segue este formato:

```text
tipo(escopo): descrição em português, sem ponto final

Corpo opcional, que diz o porquê.

Sessao: AAAA-MM-DD-NN
ADR: NNNN
```

- O `tipo` é um dos de `tipos_de_commit`. O escopo é opcional. Um `!` antes dos dois-pontos
  marca mudança incompatível. A primeira linha cabe no teto de `commit_primeira_linha_max`.
- O rodapé `Sessao:` é obrigatório. O rodapé `ADR:` entra quando o commit cria ou aplica uma
  ADR. As chaves dos rodapés não levam acento.
- A mensagem não leva marca que desliga a integração contínua do envio, como `[skip ci]`.
- As mensagens que o próprio git gera, como as de merge e de reversão, passam sem conferência.
- Quem confere é o gancho `commit-msg`, de [`tools/ganchos.py`](../../tools/ganchos.py), e a
  verificação `commits`, que a integração contínua roda sobre cada commit do PR.

## Consequências

- Uma busca no histórico acha todos os commits de uma sessão ou de uma ADR.
- Quem contribui precisa aprender o formato. A mensagem de erro traz o conserto e um exemplo.
- O gancho só age onde foi instalado. A integração contínua pega o que escapou.
- Mensagem fora do formato que já foi enviada não se conserta reescrevendo o histórico: pede uma
  exceção, com o motivo, à pessoa responsável ([guard rails](../processo/guard-rails.md)).

## Referências

- [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/), especificação sob
  CC BY 3.0: a primeira linha com tipo, escopo opcional e descrição, o `!` e os rodapés no
  formato do git. Mudanças feitas aqui: a descrição em português, os tipos num campo de
  configuração e os rodapés `Sessao:` e `ADR:`, o primeiro obrigatório.
- A [página "About" do mesmo sítio](https://www.conventionalcommits.org/en/about/) diz que a
  especificação se inspira nas [diretrizes de commit do projeto Angular](https://github.com/angular/angular/blob/22b96b9/CONTRIBUTING.md#-commit-message-guidelines)
  e se baseia muito nelas. As diretrizes estão sob MIT.
- Os rodapés de sessão e de ADR são prática do autor do modelo
  ([CREDITOS.md](../../CREDITOS.md)). Como fazer: skill [`git-e-pr`](../../.agents/skills/git-e-pr/SKILL.md).
