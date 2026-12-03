# Dado pessoal, dado sensível e sigilo: o que a lei diz

Este arquivo é um resumo para orientar o agente. Ele não substitui a leitura da lei nem a
orientação jurídica. Quem decide se um dado pode ser usado é a pessoa responsável, com quem a
orienta sobre proteção de dados, se houver.

## Fontes e data da conferência

| Lei | Texto lido | Conferido no endereço oficial em |
|---|---|---|
| [Lei nº 13.709, de 14 de agosto de 2018](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/L13709compilado.htm), a Lei Geral de Proteção de Dados Pessoais (LGPD) | Texto compilado | 3 de dezembro de 2026 |
| [Lei nº 12.527, de 18 de novembro de 2011](https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2011/lei/l12527.htm), a Lei de Acesso à Informação | Texto da página oficial | 3 de dezembro de 2026 |

Os trechos entre aspas são cópia literal desses textos, e `[…]` marca um corte. A lei muda: antes
de levar um trecho para um trabalho, abra o endereço oficial e confira a redação vigente, como
manda a skill [`pesquisar-com-fontes`](../../pesquisar-com-fontes/SKILL.md).

Cada item traz duas partes. **A lei** diz o que está no dispositivo citado. **O agente** diz o
procedimento deste repositório. Ele é regra de trabalho e não interpreta a lei.

## Lei Geral de Proteção de Dados Pessoais

### A quem a lei se dirige

- **A lei.** Ela "dispõe sobre o tratamento de dados pessoais, inclusive nos meios digitais, por
  pessoa natural ou por pessoa jurídica de direito público ou privado" (art. 1º). O art. 4º
  lista, nos incisos I a IV, os tratamentos a que ela não se aplica.
- **O agente.** Não conclui que o caso está fora da lei. Segue o passo a passo e pergunta.

### Dado pessoal

- **A lei.** É a "informação relacionada a pessoa natural identificada ou identificável"
  (art. 5º, I).
- **O agente.** Na dúvida sobre se um conjunto de informações identifica alguém, trata como dado
  pessoal e pergunta.

### Titular e controlador

- **A lei.** Titular é a "pessoa natural a quem se referem os dados pessoais que são objeto de
  tratamento" (art. 5º, V). Controlador é a "pessoa natural ou jurídica, de direito público ou
  privado, a quem competem as decisões referentes ao tratamento de dados pessoais" (art. 5º, VI).
- **O agente.** Não toma essas decisões nem diz quem é o controlador no caso. Pergunta à pessoa
  responsável.

### Dado pessoal sensível

- **A lei.** É o "dado pessoal sobre origem racial ou étnica, convicção religiosa, opinião
  política, filiação a sindicato ou a organização de caráter religioso, filosófico ou político,
  dado referente à saúde ou à vida sexual, dado genético ou biométrico, quando vinculado a uma
  pessoa natural" (art. 5º, II). O art. 11 tem regras próprias para esse dado, e o § 1º diz:
  "Aplica-se o disposto neste artigo a qualquer tratamento de dados pessoais que revele dados
  pessoais sensíveis e que possa causar dano ao titular, ressalvado o disposto em legislação
  específica."
- **O agente.** O varredor mostra os termos dessas categorias como indício, na categoria
  `sensivel`, e como achado quando o mesmo arquivo traz um identificador.

### Tratamento

- **A lei.** É "toda operação realizada com dados pessoais, como as que se referem a coleta,
  produção, recepção, classificação, utilização, acesso, reprodução, transmissão, distribuição,
  processamento, arquivamento, armazenamento, eliminação, avaliação ou controle da informação,
  modificação, comunicação, transferência, difusão ou extração" (art. 5º, X).
- **O agente.** Neste repositório, ler um arquivo, copiar um trecho, enviar um texto e gravar um
  commit contam como tratamento. Por isso a varredura vem antes da leitura.

### Finalidade, adequação e necessidade

- **A lei.** São três dos princípios do art. 6º:
  - finalidade: "realização do tratamento para propósitos legítimos, específicos, explícitos e
    informados ao titular, sem possibilidade de tratamento posterior de forma incompatível com
    essas finalidades" (inciso I);
  - adequação: "compatibilidade do tratamento com as finalidades informadas ao titular, de acordo
    com o contexto do tratamento" (inciso II);
  - necessidade: "limitação do tratamento ao mínimo necessário para a realização de suas
    finalidades, com abrangência dos dados pertinentes, proporcionais e não excessivos em relação
    às finalidades do tratamento de dados" (inciso III).
- **O agente.** Antes de receber um dado, pergunta se a tarefa precisa dele. O que a tarefa não
  usa sai do arquivo antes da leitura.

### Hipóteses de tratamento

- **A lei.** O tratamento de dados pessoais "somente poderá ser realizado nas seguintes
  hipóteses", que são os incisos I a X do art. 7º. O de dados pessoais sensíveis "somente poderá
  ocorrer nas seguintes hipóteses", que são os incisos I e II do art. 11. Este resumo não lista
  nem explica as hipóteses: leia-as na lei.
- **O agente.** Não escolhe a hipótese nem conclui que ela existe. Pergunta à pessoa responsável
  se o dado pode ser usado na tarefa e registra a resposta no log.

### Dado de acesso público

- **A lei.** "O tratamento de dados pessoais cujo acesso é público deve considerar a finalidade,
  a boa-fé e o interesse público que justificaram sua disponibilização." (art. 7º, § 3º). O § 4º
  dispensa a exigência do consentimento "para os dados tornados manifestamente públicos pelo
  titular, resguardados os direitos do titular e os princípios previstos nesta Lei". O § 7º trata
  do tratamento posterior desses dados para novas finalidades, com as condições que ele lista.
- **O agente.** Dado pessoal achado em página pública segue protegido. O agente não o junta, não
  o cruza nem o reaproveita sem perguntar.

### Anonimização e dado anonimizado

- **A lei.** Anonimização é a "utilização de meios técnicos razoáveis e disponíveis no momento do
  tratamento, por meio dos quais um dado perde a possibilidade de associação, direta ou indireta,
  a um indivíduo" (art. 5º, XI). Dado anonimizado é o "dado relativo a titular que não possa ser
  identificado, considerando a utilização de meios técnicos razoáveis e disponíveis na ocasião de
  seu tratamento" (art. 5º, III). O art. 12 diz: "Os dados anonimizados não serão considerados
  dados pessoais para os fins desta Lei, salvo quando o processo de anonimização ao qual foram
  submetidos for revertido, utilizando exclusivamente meios próprios, ou quando, com esforços
  razoáveis, puder ser revertido." O § 1º lista os fatores que definem o que é razoável, como o
  custo e o tempo para reverter o processo.
- **O agente.** Não declara que um arquivo está anonimizado. Descreve o que foi retirado, e quem
  conclui é a pessoa responsável.

### Pseudonimização

- **A lei.** A definição está no artigo sobre estudos em saúde pública e vale "Para os efeitos
  deste artigo": é "o tratamento por meio do qual um dado perde a possibilidade de associação,
  direta ou indireta, a um indivíduo, senão pelo uso de informação adicional mantida separadamente
  pelo controlador em ambiente controlado e seguro" (art. 13, § 4º).
- **O agente.** Trocar o nome por um código deixa uma tabela que desfaz a troca. Neste
  repositório, o arquivo com códigos continua tratado como dado pessoal enquanto essa tabela
  existir. A tabela fica com a pessoa responsável, fora da conversa e do git.

### Crianças e adolescentes

- **A lei.** "O tratamento de dados pessoais de crianças e de adolescentes deverá ser realizado
  em seu melhor interesse, nos termos deste artigo e da legislação pertinente." (art. 14). "O
  tratamento de dados pessoais de crianças deverá ser realizado com o consentimento específico e
  em destaque dado por pelo menos um dos pais ou pelo responsável legal." (art. 14, § 1º).
- **O agente.** Com indício de dado de criança ou de adolescente (categoria `menor`), não segue
  sem a pessoa responsável.

### Transferência internacional

- **A lei.** É a "transferência de dados pessoais para país estrangeiro ou organismo
  internacional do qual o país seja membro" (art. 5º, XV). Ela "somente é permitida nos seguintes
  casos", que são os incisos I a IX do art. 33.
- **O agente.** Um serviço de inteligência artificial (IA) pode guardar e processar os dados em
  outro país, e o agente não sabe dizer onde. Avisa disso a pessoa responsável antes de ela
  decidir sobre um envio.

### Segurança e incidente

- **A lei.** "Os agentes de tratamento devem adotar medidas de segurança, técnicas e
  administrativas aptas a proteger os dados pessoais de acessos não autorizados e de situações
  acidentais ou ilícitas de destruição, perda, alteração, comunicação ou qualquer forma de
  tratamento inadequado ou ilícito." (art. 46). "O controlador deverá comunicar à autoridade
  nacional e ao titular a ocorrência de incidente de segurança que possa acarretar risco ou dano
  relevante aos titulares." (art. 48).
- **O agente.** Se um dado pessoal entrou onde não devia (na conversa, num commit, num envio),
  avisa a pessoa responsável na hora. Quem avalia se o caso pede comunicação é ela.

## Lei de Acesso à Informação: sigilo e informação pessoal no setor público

A lei alcança os órgãos e as entidades listados no parágrafo único do art. 1º e, no que couber,
as entidades privadas sem fins lucrativos de que trata o art. 2º.

- **A lei.**
  - Uma das diretrizes da lei é a "observância da publicidade como preceito geral e do sigilo
    como exceção" (art. 3º, I).
  - Informação sigilosa é "aquela submetida temporariamente à restrição de acesso público em
    razão de sua imprescindibilidade para a segurança da sociedade e do Estado" (art. 4º, III).
    A informação em poder dos órgãos e das entidades públicas "poderá ser classificada como
    ultrassecreta, secreta ou reservada" (art. 24).
  - Informação pessoal é "aquela relacionada à pessoa natural identificada ou identificável"
    (art. 4º, IV).
  - Cabe aos órgãos e às entidades do poder público assegurar a "proteção da informação sigilosa
    e da informação pessoal, observada a sua disponibilidade, autenticidade, integridade e
    eventual restrição de acesso" (art. 6º, III).
  - "O acesso à informação classificada como sigilosa cria a obrigação para aquele que a obteve
    de resguardar o sigilo." (art. 25, § 2º).
  - As informações pessoais relativas à intimidade, à vida privada, à honra e à imagem "terão seu
    acesso restrito, independentemente de classificação de sigilo […], a agentes públicos
    legalmente autorizados e à pessoa a que elas se referirem" (art. 31, § 1º, I). "Aquele que
    obtiver acesso às informações de que trata este artigo será responsabilizado por seu uso
    indevido." (art. 31, § 2º).
  - Há outros sigilos além dos dela: "O disposto nesta Lei não exclui as demais hipóteses legais
    de sigilo e de segredo de justiça nem as hipóteses de segredo industrial decorrentes da
    exploração direta de atividade econômica pelo Estado ou por pessoa física ou entidade privada
    que tenha qualquer vínculo com o poder público." (art. 22).
- **O agente.** Não abre documento com marca de sigilo (categoria `sigilo` do varredor), de
  processo em segredo de justiça ou classificado. Não avalia se a marca ainda vale nem se o prazo
  do sigilo acabou: pergunta à pessoa responsável.

## O que este resumo não traz

- **Outros sigilos.** O sigilo de contrato, o sigilo profissional e o sigilo imposto por decisão
  não foram conferidos para este resumo. O procedimento do agente é o mesmo: a marca de sigilo ou
  o aviso da pessoa responsável bastam para não abrir.
- **O resto das duas leis.** Ficaram de fora, entre outros, os direitos do titular, o tratamento
  pelo poder público e as sanções. Leia a lei antes de escrever sobre eles.
- **As normas da autoridade nacional.** Vários dispositivos da Lei nº 13.709, de 2018, remetem a
  normas da autoridade nacional (art. 5º, XIX), como o art. 12, § 3º, e o art. 46, § 1º. Nenhuma
  dessas normas foi conferida para este resumo: não afirme o que a autoridade exige sem ler a
  fonte.
