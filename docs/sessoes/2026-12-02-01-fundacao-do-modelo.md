# Sessão 2026-12-02-01: Fundação do modelo

- **Data:** 2026-12-02
- **Situação:** aberta
- **Ramo:** `claude/modelo-repo-structure-8lc6il`
- **Commit base:** `ac573ea02cf5`
- **Log anterior:** nenhum (primeira sessão)
- **Participantes:** prof. Alysson Bruno (pessoa responsável) e um agente de IA de programação, que coordenou outros agentes; o rodapé dos commits identifica a ferramenta

Os commits desta sessão levam o rodapé `Sessao: 2026-12-02-01`.

## Pedidos

1. Prompt inicial do prof. Alysson Bruno.

   O texto não é transcrito, a pedido dele: este primeiro log é a exceção à regra de registrar
   os pedidos com as palavras de quem pediu
   ([ADR 0002](../adr/0002-trabalhar-em-sessoes-com-log-e-painel-de-estado.md)).

2. Durante a sessão, com o trabalho em andamento:

   > Crie um contorno para o caso do uv nem o terminal estarem disponíveis

3. Mais adiante, ainda durante a sessão:

   > Inclua uma skill de verificar possível violação à LGPD ou dado sensível ou sigiloso (como
   > senhas, informações de saúde etc), o agente deve recusar antes de enviar para a API da GenAI
   > ou para o Git

As respostas dele às perguntas da sessão estão em "Decisões e porquês".

## Objetivo

Criar o repositório modelo: a estrutura de skills, de ADRs e de logs de sessão, um `AGENTS.md`
enxuto, testes e guard rails, sem nada específico de uma ferramenta de IA e com crédito aos
autores das ideias.

## Contexto herdado

O repositório estava vazio, sem ramo principal. A sessão leu, só para consulta, os outros
repositórios do autor, para tirar deles o que já funciona e o que deu errado:

- **O que funciona**: sessão com log e painel de estado; ADR com três status; decisão perguntada
  na conversa; skill fina que aponta o procedimento; "verificado" separado de "não verificado";
  fonte conferida separada de fonte só localizada.
- **O que deu errado**: arquivo de instruções que incha e repete as ADRs; a mesma regra em
  vários lugares, que passam a divergir; painel de estado que vira histórico; nenhum teste da
  própria estrutura; mensagem de commit sem conferência; nenhuma regra geral para conteúdo que
  vem de fora.

## O que foi feito

<!-- preencher: lista objetiva das entregas, com links para os arquivos e as ADRs. Atualize a cada entrega. -->

## Em andamento

<!-- preencher: o que ainda está sendo feito. Ao encerrar, escreva "Nada." -->

## Decisões e porquês

<!-- preencher -->

## Verificação

<!-- preencher -->

## Problemas e lições

<!-- preencher -->

## Pendências

<!-- preencher -->

## Como desfazer

A sessão entra no ramo principal por um commit de merge. Para desfazê-la, numa sessão nova:

```bash
git revert -m 1 <commit de merge desta sessão>
```

Isso cria um commit de reversão. Nada do histórico é apagado.

<!-- preencher: operações com efeito fora do repositório -->
