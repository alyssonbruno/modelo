# Quadro de saídas

O que fazer com cada classe de conteúdo que o varredor aponta, e as saídas que o agente oferece
no lugar de ler, enviar ou gravar o dado. As regras de cada classe estão nos
[guard rails](../../../../docs/processo/guard-rails.md), e as definições, em
[`references/lgpd.md`](../references/lgpd.md).

## Por classe

| Classe | Categoria no varredor | O que o agente faz | Saída recomendada |
|---|---|---|---|
| Credencial | `credencial` | Não lê o valor, nem com autorização. Não envia e não grava | A pessoa tira o valor do arquivo e deixa o nome da variável. Se o valor já circulou, ela troca a credencial |
| Dado pessoal | `identificador` | Recusa e pergunta. Dado real não entra no git | Tirar o que a tarefa não usa. Se o resto ainda identifica, anonimizar ou usar dado fictício |
| Dado pessoal sensível | `sensivel` | Não abre e pergunta. Sem identificador no arquivo, aparece como indício, e quem confirma que o arquivo não identifica ninguém é a pessoa responsável | Trabalhar com totais por grupo ou com dado fictício |
| Dado de criança ou de adolescente | `menor` | Não segue sem a pessoa responsável, mesmo que seja só indício | Dado fictício, ou só a estrutura |
| Informação sigilosa | `sigilo` | Não abre. Não avalia se o sigilo ainda vale | Trabalhar com a parte pública, ou com um resumo sem o conteúdo sigiloso, escrito pela pessoa responsável |
| Arquivo não lido | "não lido" | Não abre: o que não foi verificado não se envia | A pessoa confere o conteúdo, ou entrega uma versão em texto |

## As saídas

| Saída | O que é | Quando serve | Cuidado |
|---|---|---|---|
| Tirar o que não é necessário | A pessoa apaga as colunas, os campos e os trechos que a tarefa não usa | É a primeira a tentar, em quase todo caso | O que sobra ainda pode identificar alguém |
| Anonimizar | Tirar ou generalizar tudo o que liga o dado a uma pessoa (nome, documento, contato, data exata, lugar), sem guardar o caminho de volta | Análise do conjunto, estatística, exemplo | Grupo pequeno e caso raro identificam mesmo sem nome. Quem conclui que o arquivo está anonimizado é a pessoa responsável |
| Trocar por código | Cada titular (a pessoa a quem o dado se refere) vira um código, e a tabela que liga o código ao titular fica com a pessoa responsável | O resultado precisa voltar para cada titular | Enquanto a tabela existir, trate o arquivo como dado pessoal. A tabela nunca vai para a conversa nem para o git |
| Usar dado fictício | Dados inventados, com a mesma forma dos reais | Escrever e testar um programa, montar um exemplo ou um modelo de documento | Não tire o fictício de um caso real. Para e-mail, use os domínios de `dominios_de_exemplo`, do `pyproject.toml` |
| Trabalhar só com a estrutura | A pessoa informa os nomes das colunas, os tipos e o número de linhas. O agente escreve o programa, e ela o roda nos dados | Planilha, base de dados, formulário | A saída do programa também pode trazer dado. Ela só volta para a conversa depois de varrida |

## Depois da saída

1. Varra o arquivo novo antes de abri-lo, como no passo 1 da skill. A transformação pode ter
   deixado algo para trás.
2. Registre no log da sessão a saída escolhida, quem a aplicou e o resultado da nova varredura,
   sem o dado.
3. Se nenhuma saída serve à tarefa, diga isso à pessoa responsável. A tarefa espera a decisão
   dela.
