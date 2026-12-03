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

- **Instruções.** O [`AGENTS.md`](../../AGENTS.md), que é só a porta: diz onde ler e o que vale
  sempre, com teto de tamanho testado.
- **Skills.** Doze, no formato aberto, em [`.agents/skills/`](../../.agents/skills/): de processo
  (`sessao`, `adr`, `git-e-pr`, `criar-skill`), de ambiente (`uv`), de PDF (`ler-pdf`,
  `gerar-pdf`), de proteção de dados (`proteger-dados`) e de conhecimento
  (`pesquisar-com-fontes`, `revisar`, `escrever-claro`, `planejar-projeto`).
- **Decisões.** Treze ADRs, o modelo e o [índice gerado](../adr/README.md).
- **Sessões.** O modelo de log, o [índice gerado](README.md), o [painel de estado](ESTADO.md) e
  este log.
- **Ferramentas**, em [`tools/`](../../tools/): abrir e encerrar a sessão, criar, aceitar e
  revogar ADRs, gerar os índices, rodar as verificações, guardar comandos, os ganchos do git,
  as pontes para outras ferramentas, os arquivos de requisitos e o varredor de dados protegidos.
- **Verificações**, quinze, em [`tools/verificacoes/`](../../tools/verificacoes/): estrutura,
  instruções, skills, links, exceções, ADRs, ADR aceita que não muda, sessões, índices, commits,
  privacidade, segredos, termos vetados, licenças e requisitos.
- **Guard rails.** O documento [`guard-rails.md`](../processo/guard-rails.md), a configuração dos
  ganchos, o fluxo de integração contínua em três sistemas e o guia para
  [proteger o ramo principal](../processo/proteger-o-ramo-principal.md).
- **Contornos**, a pedido (pedido 2): [`contornos.md`](../processo/contornos.md), com os três
  degraus, as ferramentas rodando só com a biblioteca padrão e os arquivos de requisitos gerados
  do `uv.lock`.
- **Proteção de dados**, a pedido (pedido 3): o varredor `tools/dados_sensiveis.py`, a skill
  `proteger-dados` e a regra de recusa nos guard rails.
- **Adoção e créditos.** O [`README.md`](../../README.md), o guia
  [`adotar-o-modelo.md`](../processo/adotar-o-modelo.md), o [`CREDITOS.md`](../../CREDITOS.md) e
  as duas licenças.
- **Testes**, em [`tests/`](../../tests/), das ferramentas e da própria estrutura.

## Em andamento

- A revisão independente do conjunto e as correções que ela pedir.
- O preenchimento da seção "Verificação" e das pendências, com os números finais.

## Decisões e porquês

### Decisões da pessoa responsável

Cada pergunta foi feita na conversa, com as opções abaixo. A resposta está como ele a escolheu.

| Pergunta | Opções oferecidas | Resposta | Onde ficou |
|---|---|---|---|
| Licença do modelo | MIT + CC BY 4.0 (recomendada); MIT-0 + CC0 1.0; Apache-2.0 + CC BY 4.0 | "MIT + CC BY 4.0 (Recomendado)" | [ADR 0010](../adr/0010-licencas-do-modelo-mit-e-cc-by.md) |
| Como publicar, com o repositório vazio e sem ramo principal | Criar o ramo principal vazio e abrir PR (recomendada); enviar só o ramo da sessão | "Criar a main vazia e abrir PR (Recomendado)" | Um único envio ao ramo principal, com o commit inicial vazio, e o PR em rascunho |
| Ferramentas que não leem o formato neutro | Script neutro que cria a ponte (recomendada); incluir as pontes de uma ferramenta; só documentar | "Script neutro que cria a ponte (Recomendado)" | [ADR 0011](../adr/0011-pontes-para-ferramentas-por-script-neutro.md) |
| Como gerar PDF a partir de Markdown | reportlab com markdown-it-py (recomendada); typst; HTML com impressão pelo navegador | "reportlab + markdown-it-py (Recomendado)" | [ADR 0008](../adr/0008-pdf-com-pypdf-e-reportlab.md) |
| Skills opcionais, com mais de uma resposta | Pesquisar com fontes conferidas; revisar com independência; escrever em linguagem simples; planejar projeto com IA | As quatro | As quatro skills |
| Modelo de ramos | Só o ramo principal protegido (recomendada); um ramo de integração e o principal | "Só a main protegida (Recomendado)" | [ADR 0004](../adr/0004-um-ramo-por-sessao-e-so-o-ramo-principal-protegido.md) |

### Escolhas do agente

Estas escolhas não foram perguntadas. São de quem implementou, e a pessoa responsável pode
mudá-las.

- **ADRs propostas.** As ADRs 0005, 0007, 0009, 0012 e 0013 nasceram como `Proposta`: o pedido
  é da pessoa responsável, e o desenho é do agente. As outras nasceram `Aceita`, por serem pedido
  direto ou resposta a uma pergunta.
- **Nome dos logs.** `AAAA-MM-DD-NN-tema.md`, o formato mais usado nos projetos do autor.
- **Pedidos literais.** O log ganhou a seção "Pedidos", com as palavras de quem pediu.
- **Só Python nas ferramentas.** Sem scripts de shell e sem executor de receitas, para rodar
  também no Windows.
- **Índices gerados.** As tabelas de ADRs e de sessões saem de um script, e uma verificação
  confere se estão em dia.
- **Integração contínua em três sistemas**, com um trabalho que roda tudo sem o uv.
- **Adoção.** Os logs e as ADRs do modelo ficam no repositório de quem adota, e a adoção é a
  primeira sessão dele.
- **Recusa de dado protegido.** Vale até a pessoa responsável responder. Valor de credencial não
  se lê nem com autorização.
- **Imagem solta não vira aviso** na verificação de privacidade: um aviso por figura ensinaria a
  ignorar os avisos.
- **Código nos PDF em fonte não embutida.** Embutir pediria guardar um arquivo de fonte no
  repositório.
- **Atualização automática de dependências como aviso.** Os PRs que ela abre não trazem o rodapé
  de sessão nem os requisitos em dia, e a atualização de verdade entra por uma sessão.
- **Pontos de salvamento.** Os commits "registra o andamento" existem porque o ambiente da
  sessão é descartável. Os últimos levam a marca que dispensa a integração contínua, para ela
  não rodar sobre um conjunto ainda em montagem.

## Verificação

<!-- preencher -->

## Problemas e lições

- **Só dois agentes por vez.** O orquestrador de fluxos desta máquina roda dois agentes de cada
  vez. Os dez agentes de escrita foram relançados em paralelo, por outro caminho. Lição: medir o
  paralelismo antes de planejar o tempo.
- **O ambiente reiniciou no meio da sessão.** Nada se perdeu, porque o trabalho já estava no
  remoto. Lição: enviar cedo e sempre.
- **A integração contínua achou o que a máquina da sessão não mostra.** No Windows, as mensagens
  dos ganchos saíam com os acentos trocados, e um script mostrava o caminho com barra invertida.
  Os dois foram corrigidos.
- **Testes de quem não escreveu o código acharam defeitos nele.** Quatro na biblioteca comum,
  todos corrigidos: bloco de código aninhado, comentário entre crases, arquivo que é todo bloco
  de código e raiz que é link simbólico.
- **Usar a ferramenta de verdade achou o que os testes não viam.** O agente que escreveu a skill
  de proteção de dados rodou o varredor e achou três defeitos: lista de termos ausente passava
  em silêncio, "nenhum arquivo lido" contava como sucesso, e imagem dentro de documento não era
  avisada.
- **O git tem licença GPL.** A regra "nenhum programa externo com essa licença" seria falsa. A
  [ADR 0007](../adr/0007-so-dependencias-de-licenca-permissiva.md) traz a ressalva, para a pessoa
  responsável decidir.
- **A integração contínua ficou vermelha durante a montagem.** Cada ponto de salvamento
  disparava uma execução sobre um conjunto incompleto. Há um comentário no PR que explica isso.
- **Uma especificação única, com um dono por arquivo,** deixou dez agentes escreverem ao mesmo
  tempo sem conflito. Os dois pedidos novos entraram como seções novas dela.

## Pendências

<!-- preencher -->

## Como desfazer

A sessão entra no ramo principal por um commit de merge. Para desfazê-la, numa sessão nova:

```bash
git revert -m 1 <commit de merge desta sessão>
```

Isso cria um commit de reversão. Nada do histórico é apagado.

Operações com efeito fora do repositório, todas no serviço de hospedagem:

- **Criação do ramo principal**, com um commit vazio, autorizada pela pessoa responsável. Para
  desfazer, ela apaga o ramo ou o repositório.
- **Abertura do PR nº 1**, em rascunho. Para desfazer, basta fechá-lo.
- **Um comentário no PR nº 1**, que explica por que a integração contínua ficou vermelha durante
  a montagem. Para desfazer, basta apagá-lo.

Não houve gasto com serviço pago.
