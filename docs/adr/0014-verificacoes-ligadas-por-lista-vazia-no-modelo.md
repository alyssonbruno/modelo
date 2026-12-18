# ADR 0014: Verificações ligadas por lista, vazia no modelo

- **Status:** Aceita
- **Data:** 2026-12-17
- **Sessão:** [2026-12-17-01](../sessoes/2026-12-17-01-revisao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável, que pediu a mudança e escolheu esta forma de registrá-la; o pedido e a resposta estão no log

## Contexto

O modelo trazia as dezessete verificações de `tools/verificacoes/` sempre ligadas. Elas rodam nos
ganchos do git, no `encerrar` da sessão e na integração contínua. Num repositório recém-criado a
partir do modelo, algumas reprovam o que o projeto ainda não tem, ou cobram regras que ele não
quer. A pessoa responsável pediu que as verificações viessem desligadas e que a sessão inaugural
perguntasse quais ligar e como.

Seis ADRs aceitas citam uma verificação como o mecanismo de uma regra: a
[0001](0001-registrar-decisoes-com-adrs.md) (`adr_imutavel`), a
[0003](0003-instrucoes-no-agents-md-e-skills-em-pasta-neutra.md) (`instrucoes` e `skills`), a
[0005](0005-commits-convencionais-com-rodape-de-sessao.md) (`commits`), a
[0007](0007-so-dependencias-de-licenca-permissiva.md) (`licencas`), a
[0012](0012-contornos-para-trabalhar-sem-o-uv-e-sem-terminal.md) (`requisitos`) e a
[0013](0013-barrar-dado-protegido-antes-do-servico-de-ia-e-do-git.md) (`privacidade` e
`segredos`).

## Opções consideradas

- **Não fazer nada.** Tudo continua ligado, e cada repositório novo desliga o que não quer
  apagando o módulo, com uma ADR. Contraria o pedido.
- **Uma ADR que substitui as seis.** Segue à letra a regra 3 da ADR 0001, mas repete seis
  decisões inteiras só para dizer que o mecanismo delas pode estar desligado.
- **Só registrar no log, como valor de configuração.** É o mais barato, mas nenhuma ADR diria
  que o padrão mudou, e as seis continuariam prometendo o que o padrão não entrega.
- **Esta ADR, sem substituir as outras.** Ela cria o interruptor e diz como ele se aplica ao
  mecanismo das outras. Escolhida pela pessoa responsável.

## Decisão

Só rodam as verificações listadas em `verificacoes_ligadas`, em `[tool.modelo]` do
`pyproject.toml`, e o modelo traz a lista vazia.

- A mesma lista vale para `tools/verificar.py`, para os ganchos do git, para o `encerrar` da
  sessão, para a integração contínua e para os testes que rodam uma verificação sobre o próprio
  repositório.
- Sem a chave, todas rodam: configuração que falta não desliga proteção sem ninguém ver. Nome
  que não é de verificação nenhuma é erro de uso.
- `tools/verificar.py --todas` roda também as desligadas, para conferir uma vez.
- Na primeira sessão de um repositório criado a partir do modelo, o agente roda todas uma vez,
  pergunta à pessoa responsável quais ligar e grava a resposta na lista. O procedimento mora em
  [`adotar-o-modelo.md`](../processo/adotar-o-modelo.md#ligar-as-verificações).
- Ligar ou desligar uma verificação depois disso é mudar um valor, sem ADR nova. A lista faz
  parte dos guard rails: o agente só a muda a pedido da pessoa responsável.
- Onde uma ADR aceita diz que uma verificação confere ou reprova algo, isso vale quando a
  verificação está ligada. O resto dessas ADRs não muda. Esta ADR se apoia na regra 6 da
  ADR 0001: a ADR diz o mecanismo, e o valor mora no `pyproject.toml`.
- Os ganchos do git continuam recusando, com qualquer lista, o commit e o envio no ramo
  protegido e a mensagem de commit fora do formato. Essas conferências são dos ganchos, não das
  verificações.

## Consequências

- O repositório novo começa sem verificação reprovando o que ele ainda não tem, e cada uma que
  se liga é uma escolha registrada no log.
- Enquanto a lista estiver vazia, as camadas 3, 4 e 5 dos [guard rails](../processo/guard-rails.md)
  só têm o ruff, os testes e as conferências próprias dos ganchos. A barreira da ADR 0013 antes
  do git fica só no varredor chamado pelo agente.
- O próprio modelo também roda com a lista vazia. A sessão que o muda confere as verificações
  com `--todas` e registra o resultado no log.
- Fica uma brecha na leitura estrita da regra 3 da ADR 0001: as seis ADRs citadas acima não
  foram substituídas, mas o mecanismo delas pode estar desligado. Quem lê uma delas encontra
  aqui como a lista se aplica.

## Referências

- As ADRs [0001](0001-registrar-decisoes-com-adrs.md) (regras 3 e 6),
  [0009](0009-guard-rails-em-camadas.md) e as seis citadas no Contexto.
- O log da sessão [2026-12-17-01](../sessoes/2026-12-17-01-revisao-do-modelo.md): o pedido e
  a resposta da pessoa responsável.
