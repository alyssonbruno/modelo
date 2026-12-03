# Créditos

Este arquivo diz de quem são as ideias, os formatos e os programas que este modelo usa. Nomes de
autores, de projetos e de organizações aparecem só aqui e na seção "Referências" das ADRs. Nos
outros arquivos, quem usa uma ideia de terceiros aponta para cá.

As ideias de terceiros foram escritas com palavras próprias, sem copiar nem traduzir o texto das
fontes. O que aparece como está na origem é citação: os trechos de lei, entre aspas e com o
dispositivo, no resumo da skill `proteger-dados` e na ADR 0013, e os trechos de mensagens de
programas, em letra de código, nas skills `uv` e `git-e-pr`. O `LICENSE` traz o texto padrão da
licença MIT.

As fontes das tabelas foram conferidas na página de origem em 2 de dezembro de 2026, salvo onde
este arquivo diz o contrário.

## Como citar o modelo

O código está sob a licença MIT ([LICENSE](LICENSE)), e os textos estão sob a CC BY 4.0
([LICENSE-TEXTOS.md](LICENSE-TEXTOS.md)). Quem copia o modelo mantém o arquivo `LICENSE`, com o
aviso de copyright, e dá o crédito dos textos. O `LICENSE-TEXTOS.md` traz o exemplo de linha de
crédito.

## Ideias e formatos de terceiros

A coluna "Licença do texto" vale para o texto da fonte. Fonte sem licença aberta, ou com licença
do tipo "compartilha igual", entrou só como ideia.

| Ideia | Autores | Ano | Fonte | Licença do texto | Como entra aqui |
|---|---|---|---|---|---|
| Registro de decisão (ADR): um arquivo curto e numerado por decisão, guardado no repositório | Michael Nygard | 2011 | [Documenting Architecture Decisions](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions) | CC0 1.0 | O formato das ADRs e a regra de não apagar a decisão substituída ([ADR 0001](docs/adr/0001-registrar-decisoes-com-adrs.md)) |
| Sítio de referência sobre ADRs: definições e lista de modelos | Organização "adr"; o sítio não nomeia pessoas | 2017 a 2026 | [adr.github.io](https://adr.github.io/) | CC BY 4.0 (textos das páginas) | A afirmação de que o artigo de 2011 popularizou o formato (ADR 0001) |
| Modelo de ADR em Markdown, com opções consideradas e prós e contras | Oliver Kopp, Anita Armbruster e Olaf Zimmermann | 2017 a 2024 | [Markdown Architectural Decision Records (MADR)](https://adr.github.io/madr/) | MIT OR CC0-1.0 | A seção "Opções consideradas" do [modelo de ADR](docs/adr/template.md) |
| Caderno de laboratório em projeto computacional: registro datado do que se fez, do que se concluiu e das ideias para depois | William Stafford Noble | 2009 | [A Quick Guide to Organizing Computational Biology Projects](https://doi.org/10.1371/journal.pcbi.1000424), PLoS Computational Biology 5(7): e1000424 | Creative Commons Attribution (a página não indica a versão) | O log de sessão ([ADR 0002](docs/adr/0002-trabalhar-em-sessoes-com-log-e-painel-de-estado.md)) |
| Dez regras de registro para o caderno de laboratório de quem trabalha só no computador | Santiago Schnell | 2015 | [Ten Simple Rules for a Computational Biologist's Laboratory Notebook](https://doi.org/10.1371/journal.pcbi.1004385), PLoS Computational Biology 11(9): e1004385 | CC BY 4.0 | A data e o contexto em cada log, o índice dos logs e o log que não se apaga (ADR 0002) |
| Tratar a documentação como se trata o código: versionada, revisada e testada junto com ele | Eric Holscher e a comunidade Write the Docs | Sem data na página | [Docs as code](https://www.writethedocs.org/guide/docs-as-code/) | CC BY-NC-SA 4.0 | Só a ideia: os documentos ficam em Markdown, no git, entram por PR e passam por verificações |
| Mensagem de commit com tipo, escopo opcional e descrição | A especificação não nomeia autores; o titular no arquivo de licença do repositório é "Conventional Changelog" | Sem data na página; o arquivo de licença diz 2018 | [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) | CC BY 3.0 | O formato da mensagem ([ADR 0005](docs/adr/0005-commits-convencionais-com-rodape-de-sessao.md)). Mudanças: descrição em português, tipos num campo de configuração e os rodapés `Sessao:` e `ADR:` |
| Diretrizes de mensagem de commit, origem da especificação acima | Projeto Angular; o titular no arquivo de licença é Google LLC | Não conferido | [CONTRIBUTING.md do projeto](https://github.com/angular/angular/blob/22b96b9/CONTRIBUTING.md#-commit-message-guidelines) | MIT | Só a menção de origem (ADR 0005) |
| Ramo curto com PR e revisão de outra pessoa antes do merge | Scott Chacon | 2011 | [GitHub Flow](https://scottchacon.com/2011/08/31/github-flow/) | Não informada | Só a ideia ([ADR 0004](docs/adr/0004-um-ramo-por-sessao-e-so-o-ramo-principal-protegido.md)) |
| Um ramo principal e ramos de vida curta | Paul Hammant, com contribuições de terceiros | 2017 a 2020 | [trunkbaseddevelopment.com](https://trunkbaseddevelopment.com/) | Direitos reservados | Só a ideia (ADR 0004) |
| Arquivo de instruções para agentes, em Markdown, na raiz do repositório | Segundo o sítio, esforço conjunto que inclui OpenAI Codex, Amp, Jules (Google), Cursor e Factory, mantido hoje pela Agentic AI Foundation, da Linux Foundation. Segundo o [comunicado da fundação](https://www.linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation), lançado pela OpenAI em 2025 | 2025 | [agents.md](https://agents.md/) | MIT | O nome e o lugar do `AGENTS.md` ([ADR 0003](docs/adr/0003-instrucoes-no-agents-md-e-skills-em-pasta-neutra.md)) |
| Formato aberto de skills: uma pasta com um `SKILL.md` e material lido sob demanda | Desenvolvido pela Anthropic; mantido pelo projeto Agent Skills na Agentic AI Foundation, da Linux Foundation | 2025 | [Agent Skills: especificação](https://agentskills.io/specification) | Apache-2.0 (especificação e código); CC BY 4.0 (documentação) | O formato das skills e as regras que a verificação `skills` confere (ADR 0003) |
| Pasta neutra para skills de um projeto | Projeto Agent Skills | 2025 e 2026 | [How to add skills support to your agent](https://agentskills.io/client-implementation/adding-skills-support) | CC BY 4.0 | A pasta `.agents/skills/` (ADR 0003) |
| Recomendações para quem escreve skills | Projeto Agent Skills | 2025 e 2026 | [Best practices for skill creators](https://agentskills.io/skill-creation/best-practices) | CC BY 4.0 | Adaptadas, com palavras próprias, na skill [`criar-skill`](.agents/skills/criar-skill/SKILL.md): partir de uma tarefa feita de verdade, escrever só o que o agente erraria sem a instrução, dar um padrão, ser prescritivo só na operação frágil, registrar as armadilhas, dizer quando ler cada arquivo e refinar a skill com o uso real |
| Estudo sobre arquivos de contexto de repositório | Thibaud Gloaguen, Niels Mündler-Sasahara, Mark Niklas Müller, Veselin Raychev e Martin Vechev | 2026 | [Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?](https://arxiv.org/abs/2602.11988), arXiv:2602.11988 | CC BY 4.0 | Sustenta instrução específica e sem redundância. Não sustenta "curto é melhor" (ADR 0003) |
| Origem do termo "injeção de prompt" | Simon Willison, a partir de exemplos de Riley Goodside | 2022 | [Prompt injection attacks against GPT-3](https://simonwillison.net/2022/Sep/12/prompt-injection/) | Não informada | Só a ideia: conteúdo externo é dado ([ADR 0009](docs/adr/0009-guard-rails-em-camadas.md)) |
| A combinação de dados privados, conteúdo não confiável e canal de saída | Simon Willison | 2025 | [The lethal trifecta for AI agents: private data, untrusted content, and external communication](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/) | Não informada | Só a ideia: tirar uma das três capacidades (ADR 0009) |
| Riscos de aplicações com modelos de linguagem: injeção de prompt e agência excessiva | OWASP GenAI Security Project (OWASP Foundation) | 2026 | [LLM01:2026 Prompt Injection](https://genai.owasp.org/llm2026/llm012026-prompt-injection/) e [LLM03:2026 Excessive Agency](https://genai.owasp.org/llm2026/llm032026-excessive-agency/), do OWASP Top 10 for Large Language Model Applications (Version 2026) | CC BY-SA 4.0 | Só em paráfrase: a proteção em camadas, a confirmação antes do irreversível e o acesso mínimo para o agente (ADR 0009) |
| Princípio do privilégio mínimo | Jerome H. Saltzer e Michael D. Schroeder | 1975 | [The Protection of Information in Computer Systems](https://doi.org/10.1109/PROC.1975.9939), Proceedings of the IEEE, v. 63, n. 9, p. 1278-1308 | Sem licença aberta | Só a ideia (ADR 0009) |
| Referencial de gestão de risco de IA | NIST; autora no registro da publicação: Elham Tabassi | 2023 | [Artificial Intelligence Risk Management Framework (AI RMF 1.0)](https://doi.org/10.6028/NIST.AI.100-1), NIST AI 100-1 | Sem direito autoral nos EUA; no exterior, o NIST concede o direito de republicar e de adaptar, com a citação | A supervisão humana como parte da gestão do risco (ADR 0009) |
| Perfil de IA generativa do mesmo referencial | NIST; autores no registro: Chloe Autio, Reva Schwartz, Jesse Dunietz, Shomik Jain, Martin Stanley, Elham Tabassi, Patrick Hall e Kamie Roberts | 2024 | [Artificial Intelligence Risk Management Framework: Generative Artificial Intelligence Profile](https://doi.org/10.6028/NIST.AI.600-1), NIST AI 600-1 | A mesma do item anterior | Os riscos próprios da IA generativa, entre eles a injeção de prompt (ADR 0009) |
| Técnicas de linguagem simples | República Federativa do Brasil | 2025 | [Lei nº 15.263, de 14 de novembro de 2025](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15263.htm), que institui a Política Nacional de Linguagem Simples | Texto de lei, sem proteção autoral (Lei nº 9.610/1998, art. 8º, IV) | As técnicas da skill [`escrever-claro`](.agents/skills/escrever-claro/SKILL.md), menos as duas que a skill acrescenta: uma ideia por frase e um nome para cada conceito. A lei obriga a administração pública; o modelo as adota por escolha |
| Regras de estilo contra clichês de texto gerado, cada uma com exemplo do que evitar e do que preferir | Projeto labctl, da iximiuz Labs; o arquivo não nomeia pessoas | Sem data no arquivo | [General Style Guides](https://raw.githubusercontent.com/iximiuz/labctl/main/skills/authoring/rules/general-style-guides.md), regra de escrita das skills do labctl, conferida em 3 de dezembro de 2026 | Apache-2.0 (arquivo de licença do repositório do projeto) | Só a ideia, em três linhas da tabela de clichês da skill `escrever-claro`: "X, não Y", o travessão e "Não é só X, é Y". Os exemplos são próprios. As outras linhas da tabela foram escritas nesta sessão, sem fonte conferida |
| Cada informação num lugar só, com os outros lugares apontando para ele | David Thomas e Andrew Hunt | 2019 (edição de 20 anos do livro) | [The Pragmatic Programmer, 20th Anniversary Edition](https://pragprog.com/titles/tpp20/the-pragmatic-programmer-20th-anniversary-edition/), dica 15 da [lista de dicas do livro](https://pragprog.com/tips/), conferida em 3 de dezembro de 2026 | Direitos reservados | Só a ideia: cada regra mora por extenso num lugar só ([ADR 0003](docs/adr/0003-instrucoes-no-agents-md-e-skills-em-pasta-neutra.md)) |
| Medidas de segurança para o fluxo de integração contínua: ação fixada pelo hash do commit, permissão mínima e entrada não confiável passada por variável de ambiente | GitHub, na documentação do serviço | Sem data na página | [Secure use reference](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions), conferida em 3 de dezembro de 2026 | CC BY 4.0 (arquivo de apresentação do repositório da documentação) | Só as ideias, no fluxo [`verificar.yml`](.github/workflows/verificar.yml). A opção de não guardar a credencial depois de baixar o repositório vem do arquivo de apresentação da ação usada para isso |
| Definições de dado pessoal, de dado pessoal sensível e de anonimização, e as regras de tratamento | República Federativa do Brasil | 2018 | [Lei nº 13.709, de 14 de agosto de 2018](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/L13709compilado.htm) (Lei Geral de Proteção de Dados Pessoais), texto compilado, conferido em 3 de dezembro de 2026 | Texto de lei, sem proteção autoral | O resumo [`references/lgpd.md`](.agents/skills/proteger-dados/references/lgpd.md) da skill `proteger-dados` e a [ADR 0013](docs/adr/0013-barrar-dado-protegido-antes-do-servico-de-ia-e-do-git.md) |
| Informação sigilosa e informação pessoal no setor público | República Federativa do Brasil | 2011 | [Lei nº 12.527, de 18 de novembro de 2011](https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2011/lei/l12527.htm) (Lei de Acesso à Informação), conferida em 3 de dezembro de 2026 | Texto de lei, sem proteção autoral | A parte de sigilo do mesmo resumo |
| Declaração de uso de IA num trabalho, com a pessoa respondendo pelo conteúdo | International Committee of Medical Journal Editors (ICMJE) | 2026 | [Recommendations for the Conduct, Reporting, Editing, and Publication of Scholarly Work in Medical Journals](https://www.icmje.org/recommendations/) | Direitos reservados | Só a ideia: a nota de uso de IA da skill `escrever-claro` |
| Arquivo de estilo de edição comum a vários editores | EditorConfig Team | 2019 | [EditorConfig Specification](https://spec.editorconfig.org/) | BSD-2-Clause | O arquivo `.editorconfig`, escrito para este modelo |

## Práticas do autor do modelo

Estas práticas nasceram em projetos do autor do modelo, feitos com apoio de agentes de IA. Elas
não têm autor externo.

- **Três status de ADR, com substituição por inteiro.** A ADR nova que desmente uma aceita a
  substitui inteira (ADR 0001).
- **Sessão com log e painel de estado.** O ID da sessão liga o log, o ramo, os rodapés dos
  commits e o PR (ADR 0002 e ADR 0005).
- **Decisões perguntadas na conversa, com opções.** A recomendada vem primeiro, e cada opção
  traz a consequência (skill [`sessao`](.agents/skills/sessao/SKILL.md)).
- **Marcas de conferência de fontes.** O que foi conferido na fonte fica separado do que foi só
  localizado por busca (skill [`pesquisar-com-fontes`](.agents/skills/pesquisar-com-fontes/SKILL.md)).
- **Listas de exceção com motivo.** Cada exceção de uma verificação diz por que existe
  ([`tools/excecoes/`](tools/excecoes/README.md)).
- **Oito etapas de planejamento.** Da necessidade ao encerramento, com um ponto de controle em
  cada etapa (skill [`planejar-projeto`](.agents/skills/planejar-projeto/SKILL.md)).
- **O pedido literal no log, e "verificado" separado de "não verificado".** O log guarda as
  palavras de quem pediu e diz o que ficou sem conferência (skill `sessao`).
- **Revisão por quem não escreveu.** Os achados saem em três níveis, cada apontamento recebido é
  conferido antes de mudar o texto, e a correção de um ponto vale para os casos iguais (skill
  [`revisar`](.agents/skills/revisar/SKILL.md)).
- **Material de terceiros fora do git.** O repositório guarda uma nota em paráfrase, com a
  identificação do arquivo, e a fonte se relê antes de cada citação (skill
  `pesquisar-com-fontes`).
- **Nota fiel de uso de IA.** A nota diz o que a ferramenta fez e o que a pessoa conferiu (skill
  [`escrever-claro`](.agents/skills/escrever-claro/SKILL.md)).
- **Arquivos de requisitos gerados do `uv.lock`, com conferência.** É o que sustenta o trabalho
  sem o uv ([ADR 0012](docs/adr/0012-contornos-para-trabalhar-sem-o-uv-e-sem-terminal.md)).

As oito etapas, as perguntas de conferência de uma fonte e os modelos de nota de uso de IA vêm
do material de um curso do autor, de 2026. As oito etapas estão no "Guia de projetos com
inteligência artificial". O guia apresenta o processo como síntese própria e indica duas fontes
para os princípios em que ele se apoia: a supervisão por uma pessoa, a transparência e a
responsabilidade de quem usa a IA. Os modelos de nota vêm dos "Modelos de declaração de uso de
IA" do mesmo curso, que se apoiam nessas duas fontes e num guia da SciELO.

- European Commission. [Living guidelines on the responsible use of generative AI in research](https://research-and-innovation.ec.europa.eu/document/download/2b6cf7e5-36ac-41cb-aab5-0d32050143dc_en).
  4th version. Luxembourg: Publications Office of the European Union, Oct. 2026.
- Flemyng, E. et al. [Position statement on artificial intelligence (AI) use in evidence synthesis across Cochrane, the Campbell Collaboration, JBI and the Collaboration for Environmental Evidence 2025](https://doi.org/10.1186/s13750-025-00374-5).
  Environmental Evidence, v. 14, art. 20, 2025.
- SciELO. [Guia de uso de ferramentas e recursos de Inteligência Artificial na comunicação de pesquisas na Rede SciELO](https://www.scielo.org/documents/30/Guia-de-uso-de-ferramentas-e-recursos-de-IA-20230914.pdf).
  Versão preliminar de 14 de setembro de 2023.

Os dados das duas primeiras referências foram copiados do guia do curso. Elas não foram
conferidas de novo na fonte para este arquivo. O guia da SciELO foi lido em 3 de dezembro de 2026.

## Programas e bibliotecas

O repositório usa estes programas e não traz o código de nenhum deles. As licenças das
bibliotecas e do uv foram conferidas no índice de pacotes e, em parte dos projetos, também no
arquivo de licença. Os autores são os que o índice de pacotes informa, salvo onde a linha diz
outra origem. O link de cada nome leva à página do pacote ou do projeto.

| Programa ou pacote | Autores | Função aqui | Licença |
|---|---|---|---|
| [git](https://www.kernel.org/pub/software/scm/git/) | Não conferidos | Controle de versão: ramos, commits e ganchos | GPL, versão 2 (ver a ressalva 4) |
| [uv](https://pypi.org/project/uv/) | Astral Software Inc. | Ambiente Python: versão do Python, dependências, trava e execução. A skill [`uv`](.agents/skills/uv/SKILL.md) foi escrita com base na [documentação do uv](https://docs.astral.sh/uv/), com palavras próprias | MIT OR Apache-2.0 |
| [pytest](https://pypi.org/project/pytest/) | Brianna Laugher, Bruno Oliveira, Floris Bruynooghe, Freya Bruhin, Holger Krekel, Ronny Pfannschmidt e outros (arquivo de autores do projeto) | Testes | MIT |
| [ruff](https://pypi.org/project/ruff/) | Astral Software Inc. | Lint e formatação do código Python | MIT |
| [pypdf](https://pypi.org/project/pypdf/) | Mathieu Fenniak | Ler PDF: texto por página, metadados e páginas | BSD-3-Clause |
| [pdfplumber](https://pypi.org/project/pdfplumber/) (grupo opcional) | Jeremy Singer-Vine | Ler tabelas de PDF | MIT |
| [pypdfium2](https://pypi.org/project/pypdfium2/) (vem com o pdfplumber) | pypdfium2-team | Ver uma página de PDF como imagem, na skill `ler-pdf` | BSD-3-Clause, Apache-2.0 e as licenças das bibliotecas que ele embute (ver a ressalva 3) |
| [reportlab](https://pypi.org/project/reportlab/) | Andy Robinson, Robin Becker, a equipe do ReportLab e a comunidade | Gerar PDF | BSD-3-Clause |
| Bitstream Vera, fontes que acompanham o [reportlab](https://pypi.org/project/reportlab/) | Bitstream, Inc., segundo o aviso de copyright das fontes | Fonte embutida nos PDF gerados | Bitstream Vera Fonts Copyright, permissiva |
| [markdown-it-py](https://pypi.org/project/markdown-it-py/) | Chris Sewell | Ler o Markdown em tokens, para gerar PDF | MIT |
| [PyYAML](https://pypi.org/project/PyYAML/) | Kirill Simonov | Ler o cabeçalho YAML das skills | MIT |

Esses pacotes instalam outros, que o `uv.lock` lista:

- com o reportlab e o markdown-it-py: pillow (MIT-CMU), charset-normalizer (MIT) e mdurl (MIT);
- com o pytest: iniconfig (MIT), packaging (Apache-2.0 OR BSD-2-Clause), pluggy (MIT), pygments
  (BSD-2-Clause) e, no Windows, colorama (BSD);
- com o pdfplumber: pdfminer.six (MIT), pypdfium2 (BSD-3-Clause, Apache-2.0 e as licenças das
  bibliotecas que ele embute), cryptography (Apache-2.0 OR BSD-3-Clause), cffi (MIT-0) e
  pycparser (BSD-3-Clause).

### Ressalvas de licença

A [ADR 0007](docs/adr/0007-so-dependencias-de-licenca-permissiva.md) traz a regra de licenças e
o tratamento destas ressalvas, que a pessoa responsável aceitou.

1. **Componentes sob MPL-2.0 dentro de binários.** O uv 0.13.12 embute astral-pubgrub,
   astral-version-ranges e option-ext, sob MPL-2.0, e priority-queue, de licença dupla
   (LGPL-3.0-or-later OR MPL-2.0). O ruff 0.17.6 embute colored, option-ext e version-ranges, sob
   MPL-2.0. A lista veio do inventário de componentes que acompanha cada pacote.
2. **Arquivo de fonte sob GPL no reportlab.** O pacote instalado do reportlab 5.1.3 traz a fonte
   "Dark Garden", sob GPL-2.0-or-later com exceção para embutir em documentos. Só um módulo de
   teste do próprio reportlab a cita. O modelo não a usa, e ela não entra no repositório.
3. **Bibliotecas embutidas no pypdfium2.** Ele vem com o pdfplumber, que é opcional. O pacote
   embute o PDFium e as bibliotecas dele, com as licenças numa pasta própria. O arquivo de
   apresentação do projeto avisa que parte das compilações pode ligar com a libgcc, que tem
   licença GPL com exceção de runtime.
4. **O git e o bash têm licença GPL.** As licenças foram lidas no arquivo de copyright de cada
   pacote, na máquina da sessão. O fluxo de integração contínua roda os comandos no bash. O
   modelo chama os dois como programas separados e não traz código deles.

O sexto caso da ADR 0007 saiu do modelo. O gerenciador de ganchos usado no começo da sessão instalava um
pacote que trazia dentro uma biblioteca sob LGPL. A pessoa responsável decidiu trocá-lo por
ganchos próprios, e os nove pacotes que vinham com ele saíram do `uv.lock`. A lista das
conferências básicas da verificação `formato` segue a de um conjunto de ganchos de terceiros
muito usado, de Anthony Sottile, sob MIT: só a ideia, com código próprio.

O varredor de dados protegidos (`tools/dados_sensiveis.py`) usa três técnicas conhecidas, escritas
de memória e não conferidas numa fonte nesta sessão: o algoritmo de Luhn, que valida números de
cartão; a regra dos dígitos verificadores do CPF; e o formato do código da classificação de
doenças (CID). Também foram escritos de memória, sem fonte conferida, os formatos do token
assinado (JWT), do cabeçalho de autorização (`Bearer` e `Basic`), do endereço com usuário e
senha e dos nomes de arquivo de credencial.

Dois itens ficaram fora da tabela, porque a licença deles não foi conferida na fonte: o
interpretador do Python e a ação que o fluxo de integração contínua usa para baixar o
repositório.

## Como este modelo foi feito

O modelo foi escrito em sessões de trabalho com um agente de IA, a pedido e sob revisão do
autor, que responde pelo resultado. O [log de cada sessão](docs/sessoes/README.md) diz o que foi
pedido, o que foi feito e o que ficou sem verificação.
