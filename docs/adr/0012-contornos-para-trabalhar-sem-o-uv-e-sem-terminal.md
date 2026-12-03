# ADR 0012: Contornos para trabalhar sem o uv e sem terminal

- **Status:** Aceita
- **Data:** 2026-12-02
- **Sessão:** [2026-12-02-01](../sessoes/2026-12-02-01-fundacao-do-modelo.md)
- **Quem decidiu:** a pessoa responsável pediu o contorno durante a sessão (o pedido está no log, em "Pedidos"); o desenho em três degraus é proposta do agente, que ela aceitou em resposta à pergunta da sessão; a resposta está no log

## Contexto

O caminho padrão deste repositório pede um terminal e o uv
([ADR 0006](0006-ambiente-python-gerenciado-pelo-uv.md)). Nem todo ambiente tem os dois: a
máquina de laboratório em que não se instala nada, o agente que roda numa conversa e só lê e
grava arquivos, a pessoa que edita pela página do serviço de hospedagem.

Sem um contorno escrito, a sessão para ou improvisa. O improviso costuma pular o log, as ADRs e
as verificações, que são o que este modelo existe para garantir.

## Opções consideradas

- **Não fazer nada e exigir o uv e o terminal.** É o mais simples de manter. Deixa de fora quem
  não tem os dois, e parte do público do modelo são pessoas em máquinas que não controlam.
- **Trocar o uv pelo `pip` como caminho padrão.** Haveria um caminho só. Perde-se o que a ADR
  0006 buscou: a versão do Python gerenciada, a trava de versões para todos os sistemas e o
  comando único.
- **Empacotar o ambiente num contêiner.** É reproduzível, mas pede ainda mais do ambiente do que
  o uv pede.
- **Degraus de contorno sobre o mesmo formato de arquivos.** O caminho padrão não muda, e quem
  não o alcança desce um degrau sem sair do processo. Escolhida.

## Decisão

O uv continua sendo o caminho padrão. Quando falta o uv ou o terminal, a sessão usa o degrau
mais alto que o ambiente permite, e os três degraus estão descritos num lugar só,
[`docs/processo/contornos.md`](../processo/contornos.md):

1. **Terminal e uv:** o caminho padrão.
2. **Terminal sem o uv:** as ferramentas de processo rodam com o Python puro, e o resto se
   instala com o `pip`, pelos arquivos de requisitos.
3. **Sem terminal:** a mão faz o que o script faria, no mesmo formato, e a conferência fica com
   a integração contínua e com a pessoa responsável.

Para os degraus valerem de verdade:

- as ferramentas de `tools/` importam só a biblioteca padrão do Python, e um teste confere isso;
- os arquivos `requirements.txt` e `requirements-dev.txt` são gerados do `uv.lock` por
  `tools/requisitos.py`, e a verificação `requisitos` reprova quando eles divergem;
- os ganchos do git são próprios, rodam só com a biblioteca padrão e não pedem o uv nem a rede;
- a integração contínua tem um trabalho que roda os testes e as verificações sem o uv;
- o log registra o degrau usado e, em "Não verificado", o que não rodou.

## Consequências

- Quem não tem o uv ou o terminal trabalha dentro do processo, com log, ADRs e verificações.
- As ferramentas de processo rodam em qualquer máquina com o Python na versão pedida.
- Passa a haver dois arquivos gerados para manter. Toda mudança de dependência regrava os
  requisitos, e uma atualização automática do `uv.lock` chega com eles atrasados: a verificação
  acusa, e alguém com o uv roda o comando.
- A documentação do uv recomenda não manter o `uv.lock` e os arquivos de requisitos
  juntos. Aqui eles ficam juntos de propósito, gerados e conferidos, porque o contorno depende
  deles.
- As ferramentas de `tools/` não podem usar bibliotecas externas. O leitor de YAML de reserva
  cobre só o que os cabeçalhos das skills usam.
- No degrau 3, nada é conferido no lado de quem trabalha, e os guard rails automáticos (ganchos e
  guarda de comandos) não existem. Sem integração contínua, a conferência é só humana.

## Referências

- [`docs/processo/contornos.md`](../processo/contornos.md): o procedimento de cada degrau.
- [ADR 0006](0006-ambiente-python-gerenciado-pelo-uv.md) e
  [ADR 0009](0009-guard-rails-em-camadas.md): o caminho padrão e as camadas de proteção.
- [Documentação do uv, página sobre a exportação do `uv.lock`](https://docs.astral.sh/uv/concepts/projects/export/),
  que traz a recomendação citada em "Consequências".
- A prática de gerar os arquivos de requisitos a partir do `uv.lock` e de testar a sincronia vem de
  um projeto anterior do autor do modelo.
