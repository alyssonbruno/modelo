# Sessão 2026-12-02-01: Fundação do modelo

- **Data:** 2026-12-02
- **Situação:** encerrada
- **Ramo:** o que o ambiente da sessão impôs; o nome não é repetido aqui porque leva o nome da ferramenta
- **Commit base:** `ac573ea02cf5`
- **Log anterior:** nenhum (primeira sessão)
- **Participantes:** a pessoa responsável, nomeada no pedido 1, e um agente de IA de programação, que coordenou outros agentes; o rodapé dos commits identifica a ferramenta

Os commits desta sessão levam o rodapé `Sessao: 2026-12-02-01`.

## Pedidos

1. Prompt inicial do prof. Alysson Bruno.

   O texto não é transcrito, a pedido da pessoa responsável: este primeiro log é a exceção à regra de registrar
   os pedidos com as palavras de quem pediu
   ([ADR 0002](../adr/0002-trabalhar-em-sessoes-com-log-e-painel-de-estado.md)).

2. Durante a sessão, com o trabalho em andamento:

   > Crie um contorno para o caso do uv nem o terminal estarem disponíveis

3. Mais adiante, ainda durante a sessão:

   > Inclua uma skill de verificar possível violação à LGPD ou dado sensível ou sigiloso (como
   > senhas, informações de saúde etc), o agente deve recusar antes de enviar para a API da GenAI
   > ou para o Git

As respostas da pessoa responsável às perguntas da sessão estão em "Decisões e porquês".

## Objetivo

Fundar este repositório modelo, um molde para trabalhar com agentes de IA em projetos de código
ou de texto, como pede o prompt inicial. O [`README.md`](../../README.md) diz o que o molde traz.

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
- **Verificações**, dezessete, em [`tools/verificacoes/`](../../tools/verificacoes/): estrutura,
  instruções, skills, links, exceções, ADRs, ADR aceita que não muda, sessões, índices, commits,
  privacidade, segredos, termos vetados, licenças, requisitos, formato e histórico.
- **Guard rails.** O documento [`guard-rails.md`](../processo/guard-rails.md), os ganchos do git
  próprios, a guarda de comandos, o fluxo de integração contínua em três sistemas e o guia para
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
- **Revisão independente e correções.** Oito revisores, um por dimensão (condições do autor,
  créditos, coerência, código das ferramentas, ataque aos guard rails, skills em uso, adoção e
  contornos, e linguagem), sobre uma cópia parada do conjunto. Cada achado passou por um
  verificador que tentou refutá-lo. Dos 134 achados, 3 não procederam. Os de texto foram
  corrigidos pelo agente coordenador. Os de código, em seis lotes (guarda de comandos, varredor
  de dados, ganchos próprios, registros, scripts de PDF e acertos finais), cada um com um dono
  por arquivo e um revisor que atacou o conserto. Uma conferência final, em quatro partes,
  conferiu achado por achado no estado final e apontou o que ainda faltava, que também foi
  corrigido. As mudanças mais visíveis:
  - os ganchos do git passaram a ser próprios, sem rede nem pacote, e saíram nove pacotes;
  - a guarda de comandos passou a barrar 169 dos 207 comandos de ataque da revisão (antes, 53);
  - o varredor passou a ver a senha e o token sem aspas e o CPF em tabela;
  - entraram as verificações `formato` e `historico`;
  - os textos ganharam o que faltava para quem adota em Windows e para quem segue as skills do
    zero.

## Em andamento

Nada.

## Decisões e porquês

### Decisões da pessoa responsável

Cada pergunta foi feita na conversa, com as opções abaixo. A resposta está como a pessoa responsável a escolheu.

| Pergunta | Opções oferecidas | Resposta | Onde ficou |
|---|---|---|---|
| Licença do modelo | MIT + CC BY 4.0 (recomendada); MIT-0 + CC0 1.0; Apache-2.0 + CC BY 4.0 | "MIT + CC BY 4.0 (Recomendado)" | [ADR 0010](../adr/0010-licencas-do-modelo-mit-e-cc-by.md) |
| Como publicar, com o repositório vazio e sem ramo principal | Criar o ramo principal vazio e abrir PR (recomendada); enviar só o ramo da sessão | "Criar a main vazia e abrir PR (Recomendado)" | Um único envio ao ramo principal, com o commit inicial vazio, e o PR em rascunho |
| Ferramentas que não leem o formato neutro | Script neutro que cria a ponte (recomendada); incluir as pontes de uma ferramenta; só documentar | "Script neutro que cria a ponte (Recomendado)" | [ADR 0011](../adr/0011-pontes-para-ferramentas-por-script-neutro.md) |
| Como gerar PDF a partir de Markdown | reportlab com markdown-it-py (recomendada); compilador de tipografia, que não lê Markdown; HTML com impressão pelo navegador | "reportlab + markdown-it-py (Recomendado)" | [ADR 0008](../adr/0008-pdf-com-pypdf-e-reportlab.md) |
| Skills opcionais, com mais de uma resposta | Pesquisar com fontes conferidas; revisar com independência; escrever em linguagem simples; planejar projeto com IA | As quatro | As quatro skills |
| Modelo de ramos | Só o ramo principal protegido (recomendada); um ramo de integração e o principal | "Só a main protegida (Recomendado)" | [ADR 0004](../adr/0004-um-ramo-por-sessao-e-so-o-ramo-principal-protegido.md) |

As perguntas seguintes nasceram da revisão independente, no fim da sessão.

| Pergunta | Opções oferecidas | Resposta | Onde ficou |
|---|---|---|---|
| Aceite das ADRs que nasceram como proposta do agente e que as ferramentas já aplicavam, com mais de uma resposta | Uma opção por ADR, com a decisão em uma frase: 0005, 0009, 0012 e 0013 | "0005 Formato dos commits,0009 Guard rails em camadas,0012 Contornos sem uv/terminal,0013 Barrar dado protegido" | As ADRs [0005](../adr/0005-commits-convencionais-com-rodape-de-sessao.md), [0009](../adr/0009-guard-rails-em-camadas.md), [0012](../adr/0012-contornos-para-trabalhar-sem-o-uv-e-sem-terminal.md) e [0013](../adr/0013-barrar-dado-protegido-antes-do-servico-de-ia-e-do-git.md), agora `Aceita` |
| O gerenciador de ganchos instalava um pacote que embute uma biblioteca sob LGPL. O que fazer com os ganchos do git | Ganchos próprios, só com a biblioteca padrão (recomendada); manter o gerenciador e declarar a ressalva | "Ganchos próprios (Recomendado)" | [`tools/ganchos.py`](../../tools/ganchos.py) e a [ADR 0007](../adr/0007-so-dependencias-de-licenca-permissiva.md) |
| Aceite da ADR 0007, com quatro ressalvas: componentes sob MPL-2.0 em binários, um arquivo de fonte sob GPL que não é usado, o pacote do grupo opcional de tabelas, e o git e o bash como programas separados | Aceitar com as ressalvas (recomendada); aceitar sem o grupo de tabelas; ainda não | "Aceito com as ressalvas (Recomendado)" | [ADR 0007](../adr/0007-so-dependencias-de-licenca-permissiva.md), agora `Aceita` |
| A skill de planejamento e três arquivos de apoio aproveitam, quase com as mesmas frases, o material de um curso do autor, e aqui o texto sai sob a CC BY 4.0 | Reescrever com outras palavras (recomendada); publicar como está | "Pode publicar como está" | A skill [`planejar-projeto`](../../.agents/skills/planejar-projeto/SKILL.md) e o [`CREDITOS.md`](../../CREDITOS.md) |
| A marca que, na mensagem do commit, desliga a integração contínua do envio | Recusar no gancho, com exceção registrada para os commits desta sessão que já a trazem (recomendada); só documentar | "Recusar no gancho (Recomendado)" | [ADR 0005](../adr/0005-commits-convencionais-com-rodape-de-sessao.md) e [`tools/excecoes/commits.txt`](../../tools/excecoes/commits.txt) |
| A atualização automática de dependências, cujos PRs nascem reprovados e servem de aviso | Manter como aviso (recomendada); remover | "Manter como aviso (Recomendado)" | [`.github/dependabot.yml`](../../.github/dependabot.yml) |
| O que fazer com a ADR proposta que a pessoa responsável recusa | Reescrever e aceitar (recomendada); apagar ou substituir; criar um quarto status | "Reescrever e aceitar (Recomendado)" | [ADR 0001](../adr/0001-registrar-decisoes-com-adrs.md) e a skill [`adr`](../../.agents/skills/adr/SKILL.md) |
| A mudança pedida num PR depois de a sessão encerrar | Sessão seguinte no mesmo ramo (recomendada); reabrir o mesmo log | "Sessão seguinte no mesmo ramo (Recomendado)" | A skill [`sessao`](../../.agents/skills/sessao/SKILL.md), passo 17 |

### Escolhas do agente

Estas escolhas não foram perguntadas. São de quem implementou, e a pessoa responsável pode
mudá-las.

- **ADRs propostas.** As ADRs 0005, 0007, 0009, 0012 e 0013 nasceram como `Proposta`, com o
  desenho do agente, e as ferramentas já as aplicavam antes do aceite. Nas quatro últimas, o
  pedido é da pessoa responsável. A 0005 foi iniciativa do agente. A resposta a cada uma está na
  tabela acima. As outras nasceram `Aceita`, por serem pedido direto ou resposta a uma pergunta.
- **Leitura de PDF.** A pergunta sobre PDF tratou só de gerar. A biblioteca de leitura foi
  escolha do agente ([ADR 0008](../adr/0008-pdf-com-pypdf-e-reportlab.md)).
- **Nome dos logs.** `AAAA-MM-DD-NN-tema.md`, o formato mais usado nos projetos do autor.
- **Pedidos literais.** O log ganhou a seção "Pedidos", com as palavras de quem pediu.
- **Só Python nas ferramentas.** Sem scripts de shell e sem executor de receitas, para rodar
  também no Windows.
- **Índices gerados.** As tabelas de ADRs e de sessões saem de um script, e uma verificação
  confere se estão em dia.
- **Integração contínua em três sistemas**, com um trabalho que roda tudo sem o uv.
- **Adoção.** Os logs e as ADRs do modelo ficam no repositório de quem adota, e a adoção é a
  primeira sessão do repositório novo.
- **Imagem solta não vira aviso** na verificação de privacidade: um aviso por figura ensinaria a
  ignorar os avisos.
- **Código nos PDF em fonte não embutida.** Embutir pediria guardar um arquivo de fonte no
  repositório.
- **Pontos de salvamento.** Os commits "registra o andamento" existem porque o ambiente da
  sessão é descartável. Vários levaram a marca que desliga a integração contínua, para ela não
  rodar sobre um conjunto ainda em montagem. Depois a pessoa responsável decidiu proibir a marca
  (tabela acima), e esses commits ganharam exceção registrada.
- **Ramo sem o nome no cabeçalho.** O ambiente da sessão impôs o nome do ramo, sem o prefixo de
  `prefixo_do_ramo_de_sessao` nem o ID. A
  [ADR 0004](../adr/0004-um-ramo-por-sessao-e-so-o-ramo-principal-protegido.md) manda o log
  registrar esse nome. Este log não o repete, porque o nome leva o da ferramenta: ele está nas
  versões anteriores deste arquivo, no histórico do git. Por isso o encerramento avisa que o
  campo `Ramo` difere do ramo atual.
- **Revisão dentro da sessão.** A revisão independente foi feita nesta sessão, por agentes que
  não escreveram os arquivos nem viram a conversa da autoria, e não em sessão própria, como pede
  a skill `revisar`: o conjunto ainda não tinha chegado ao ramo principal.

## Verificação

**Verificado**

- `uv run pytest`, no commit `f426a14`: 2.594 aprovados, nenhum reprovado.
- `uv run ruff check .` e `uv run ruff format --check .`: sem apontamentos.
- `uv run python tools/verificar.py --base origin/main`: 17 verificações, 0 reprovações, 0
  avisos.
- A verificação `historico` passou pelos commits do ramo e não achou dado protegido gravado.
- As verificações `privacidade` e `segredos`, que usam o varredor sobre todos os arquivos do
  repositório: nenhum achado, sem exceção nova.
- Os 34 trechos de lei entre aspas do resumo da skill `proteger-dados` estão no texto vigente
  dos dois endereços oficiais, abertos em 3 de dezembro de 2026.
- Quatro fontes de créditos novas foram abertas na origem nesta sessão: o guia de estilo das
  skills do labctl, a dica do livro sobre informação num lugar só, a página de segurança dos
  fluxos de integração contínua e o guia da SciELO.
- A guarda de comandos passou por 207 comandos de ataque e 70 legítimos da revisão. 38 ataques
  passam: são limites que o texto da guarda declara ou casos fora dos achados. Um legítimo é
  barrado, de propósito: apagar a pasta `tmp/` inteira.
- A integração contínua em Linux, macOS e Windows passou no commit `2d72ce5`, antes da revisão.
  O resultado na ponta do ramo é conferido no envio do encerramento.

**Não verificado**

- Nada rodou em Windows nem em macOS fora da integração contínua. Os ganchos próprios, o lançador
  em `sh` e a ponte copiada foram exercitados de ponta a ponta só no Linux.
- Os ganchos próprios não foram instalados no clone desta sessão: a sessão usou as verificações
  e a conferência das mensagens à mão.
- A regra de proteção do ramo principal no servidor não foi ligada: é passo da pessoa
  responsável.
- Não houve Python 3.10 para conferir a mensagem de versão antiga: foi conferida simulando a
  falta do leitor de TOML.
- As duas referências de uso de IA copiadas do guia do curso não foram abertas na origem.
- O varredor não vê nome próprio, imagem nem contexto. O que mais ele não vê está no texto de
  abertura de `tools/dados_sensiveis.py`.
- A tabela de PDF com milhares de linhas continua lenta no gerador.

## Problemas e lições

- **Só dois agentes por vez.** O orquestrador de fluxos desta máquina roda dois agentes de cada
  vez. Os dez agentes de escrita foram relançados em paralelo, por outro caminho. Lição: medir o
  paralelismo antes de planejar o tempo.
- **O ambiente reiniciou duas vezes.** Na primeira, nada se perdeu, porque o trabalho já estava
  no remoto. Na segunda, a revisão independente rodava e se perdeu inteira: os revisores só
  entregariam os achados no fim. Ela foi relançada com cada revisor gravando os achados em
  arquivo a cada confirmação. Lição: enviar cedo e sempre, e não deixar resultado longo só na
  memória de um agente.
- **A integração contínua achou o que a máquina da sessão não mostra.** No Windows, as mensagens
  dos ganchos saíam com os acentos trocados, e um script mostrava o caminho com barra invertida.
  Os dois foram corrigidos.
- **Testes de quem não escreveu o código acharam defeitos nele.** Cinco na biblioteca comum,
  todos corrigidos: bloco de código aninhado, comentário entre crases, arquivo que é todo bloco
  de código, leitor de YAML de reserva que achatava mapa de dois níveis e raiz que é link
  simbólico.
- **Usar a ferramenta de verdade achou o que os testes não viam.** O agente que escreveu a skill
  de proteção de dados rodou o varredor e achou três defeitos: lista de termos ausente passava
  em silêncio, "nenhum arquivo lido" contava como sucesso, e imagem dentro de documento não era
  avisada.
- **O git tem licença GPL.** A regra "nenhum programa externo com essa licença" seria falsa. A
  [ADR 0007](../adr/0007-so-dependencias-de-licenca-permissiva.md) traz a ressalva, que a pessoa
  responsável aceitou.
- **Licença declarada não é a licença de tudo o que o pacote traz.** A verificação de licenças
  lê só o que cada pacote declara. A revisão abriu os pacotes e achou uma biblioteca sob LGPL
  dentro de um pacote que vinha com o gerenciador de ganchos. A saída foi tirar o gerenciador.
- **A sessão construiu em cima de ADRs ainda `Proposta`.** Ganchos, verificações e textos já
  aplicavam cinco decisões que esperavam aceite, o que a skill `adr` dá como armadilha. Se uma
  fosse recusada, esse trabalho se perderia. Lição: a pergunta de aceite vem antes da peça que
  aplica a decisão.
- **Data de conferência copiada.** As datas de conferência das duas leis vieram do cabeçalho de
  uma cópia antiga dos textos. A revisão apontou, e os endereços oficiais foram abertos nesta
  sessão. Lição: "conferido em" só se escreve com a data em que a fonte foi aberta.
- **A integração contínua ficou vermelha durante a montagem.** Cada ponto de salvamento
  disparava uma execução sobre um conjunto incompleto, e cada envio novo cancelava a anterior,
  que aparecia como falha. Há um comentário no PR que explica isso. No fim, o agente deixou de
  acompanhar os avisos do PR enquanto os lotes de correção rodavam, e voltou a conferir a ponta
  do ramo no encerramento.
- **Um commit de salvamento levou trabalho pela metade.** O commit do varredor de dados levou
  junto uma versão incompleta da guarda de comandos, que outro agente ainda editava. O commit
  seguinte da guarda corrigiu. Lição: no salvamento com vários agentes trabalhando, o commit
  intermediário não é conferido, e só o último de cada lote vale.
- **Revisor também erra.** Dos 134 achados, 3 não procederam: o verificador mostrou que eram
  escolha declarada ou leitura mais ampla de uma condição do que a pessoa responsável deu. E
  vários consertos propostos estavam incompletos ou errados, como o que mandava o agente rodar
  um comando que a própria guarda barra.
- **Uma especificação única, com um dono por arquivo,** deixou dez agentes escreverem ao mesmo
  tempo sem conflito. Os dois pedidos novos entraram como seções novas dela.

## Pendências

- [ ] (responsável) Ligar a proteção do ramo principal no servidor
  ([`proteger-o-ramo-principal.md`](../processo/proteger-o-ramo-principal.md)) e anotar a data
  no log da sessão seguinte.
- [ ] (responsável) Revisar e mesclar o PR desta sessão.
- [ ] (agente) Tornar linear o gerador de PDF diante de tabela com milhares de linhas, dividindo
  a tabela com o cabeçalho repetido em cada página.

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
