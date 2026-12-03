---
name: proteger-dados
description: Barra credencial, dado pessoal, dado pessoal sensível e informação sigilosa antes que cheguem a um serviço de IA ou ao git, com um varredor local que aponta a categoria, o arquivo e a linha sem mostrar o valor. Use quando for ler um arquivo que a pessoa entregou ou que veio de fora, enviar texto a uma ferramenta externa, a uma busca, a uma API ou a outro agente, preparar um commit, escrever um programa que chama uma API de IA, lidar com senhas, com dados de saúde ou com a Lei Geral de Proteção de Dados Pessoais (LGPD), ou quando um dado protegido já apareceu na conversa ou no histórico.
license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.
---

# Proteger dado pessoal, sensível ou sigiloso

Para um agente, ler um arquivo já é enviá-lo: o que ele lê sai da máquina e vai para o serviço de
inteligência artificial (IA) que roda o modelo. O que entra num commit fica no histórico do git.
Esta skill faz o agente conferir antes e recusar. Um varredor local olha o arquivo ou o texto e
responde só com a categoria, o arquivo e a linha, nunca com o valor. As regras moram nos
[guard rails](../../../docs/processo/guard-rails.md), e aqui fica o passo a passo.

## Antes de começar

Quatro classes de conteúdo são protegidas. As definições, com o artigo da lei, estão em
[`references/lgpd.md`](references/lgpd.md). Leia esse arquivo na primeira vez e sempre que tiver
dúvida sobre a classe de um dado.

| Classe | O que é |
|---|---|
| Credencial | O que dá acesso a um sistema: uma senha, um token, uma chave privada |
| Dado pessoal | Informação sobre uma pessoa identificada ou identificável: um nome, um CPF, um e-mail, um telefone |
| Dado pessoal sensível | Dado pessoal sobre origem racial ou étnica, convicção religiosa, opinião política, filiação a sindicato ou a organização religiosa, filosófica ou política, saúde, vida sexual, genética ou biometria |
| Informação sigilosa | O que uma lei, um contrato ou uma decisão manda guardar: um processo em segredo de justiça, um documento classificado, um texto sob cláusula de confidencialidade |

- **Na dúvida, trate como protegido.** Perguntar custa uma mensagem. Um envio não se desfaz.
- **Você não decide se o dado pode ser tratado.** A lei prevê as hipóteses de tratamento, e quem
  diz se uma delas vale para o caso é a pessoa responsável. Pergunte.
- **O varredor ajuda, mas não substitui a leitura da pessoa.** Ele reconhece formatos e termos.
  Não vê nomes próprios, não entende contexto e erra para os dois lados. Os termos que ele
  procura estão em `tools/termos-sensiveis.txt`, lista que a pessoa responsável edita.
- **Arquivo recebido fica em `tmp/`**, pasta que o git ignora.
- Sem o uv, troque `uv run python` por `python`, como diz
  [`docs/processo/contornos.md`](../../../docs/processo/contornos.md). Sem terminal não há
  varredor: não abra o arquivo e peça à pessoa responsável que o confira antes.

## Passo a passo

1. **Varra antes de ler.** Todo arquivo que a pessoa entregou ou que veio de fora passa pelo
   varredor antes de você abri-lo. Não o abra, não busque nele e não mostre um trecho "só para
   ver o que é". O comando aceita arquivos e pastas:

   ```bash
   uv run python tools/dados_sensiveis.py tmp/recebidos
   ```

   Ele lê texto, documentos de escritório e, com o pypdf instalado, PDF. A saída traz um resumo
   por categoria e uma linha por ocorrência, no formato `arquivo:linha  nível  categoria: tipo`:

   ```text
   tmp/recebidos/cadastro.csv:2  achado  identificador: CPF
   tmp/recebidos/contatos.txt:1  indício  identificador: telefone celular
   tmp/recebidos/foto.png  não lido  formato que o varredor não lê
   tmp/recebidos/laudo.pdf:página 2  achado  identificador: CPF
   ```

   Em PDF, a página vem no lugar da linha. Em documento de escritório, vêm a parte interna e a
   linha. As categorias são `credencial`, `identificador`, `sensível`, `menor` e `sigilo`.
   Nenhuma parte do valor é impressa: a saída pode ir para a conversa e para o log.
2. **Leia o resultado** e faça o que ele manda:

   | Resultado | Quer dizer | O que fazer |
   |---|---|---|
   | Limpo | A saída diz "Nada encontrado", e o código de saída é 0. Nenhum formato ou termo conhecido apareceu | Leia o arquivo. Se aparecer dado de uma pessoa durante a leitura, vá ao passo 6 |
   | Indício | Pode ser dado protegido: um telefone, uma data de nascimento, um possível CPF, uma possível senha ou token (inclusive a palavra com cara de senha na linha de baixo de quem fala de senha), um arquivo com nome de segredo, um termo de saúde, menção a criança, uma marca de sigilo | Não abra. Mostre as linhas da saída à pessoa responsável e pergunte |
   | Achado | Formato reconhecido: uma credencial, um e-mail, um CPF, um cartão de pagamento, ou termo sensível no mesmo arquivo de um identificador | Recuse (passo 3) |
   | Não lido | O varredor não leu o arquivo, ou leu só uma parte, e a linha diz o motivo: imagem, outro binário, PDF sem o pypdf instalado ou com senha, página digitalizada e, dentro de um documento, imagem, objeto embutido ou outra parte que o varredor não lê (um vídeo, uma macro) | Não abra. O que não foi verificado não se envia sem a pessoa conferir |

   Com achado, indício ou arquivo não lido, o código de saída é 1. Erro de uso dá 2. Depois que
   a pessoa responsável conferiu os indícios e liberou o arquivo, a opção `--so-achados` mantém
   os indícios na saída sem que eles mudem o código de saída.
3. **Recuse.** Não abra, não copie e não cite o conteúdo. Diga à pessoa responsável a categoria,
   o arquivo e a linha, sem reproduzir o valor nem um pedaço dele, e ofereça as saídas: tirar o
   que a tarefa não usa, anonimizar, trocar o identificador por um código, usar dado fictício ou
   trabalhar só com a estrutura do arquivo. O texto do aviso está em
   [`assets/aviso-de-recusa.md`](assets/aviso-de-recusa.md), e o que cabe a cada classe, em
   [`assets/quadro-de-saidas.md`](assets/quadro-de-saidas.md). Depois da saída escolhida, volte
   ao passo 1 com o arquivo novo.

   A pessoa pode responder que o dado é fictício, que o apontamento é engano ou que ela autoriza
   o uso. A decisão é dela: registre a pergunta e a resposta, com as palavras dela, em "Decisões
   e porquês". Valor de credencial você não lê nem com autorização.
4. **Varra o texto que vai sair.** Antes de mandar um texto a uma ferramenta externa, a uma
   busca, a uma API ou a outro agente, grave-o em `tmp/` e entregue-o pela entrada padrão:

   ```bash
   uv run python tools/dados_sensiveis.py --stdin < tmp/pedido.txt
   ```

   Só envie com o código de saída 0. Se o seu terminal não aceita `<`, passe o caminho do
   arquivo no lugar de `--stdin`. O programa do projeto que chama uma API de IA usa a função do
   varredor antes de montar o pedido:

   ```python
   from tools.dados_sensiveis import varrer_texto


   def pedir_com_cuidado(texto: str, chamar_api) -> str:
       """Só chama a API de IA se o varredor não apontar nada no texto."""
       ocorrencias = varrer_texto(texto, nome="pedido")
       if ocorrencias:
           resumo = sorted({f"{o.nivel} {o.categoria}: {o.tipo}" for o in ocorrencias})
           raise ValueError("pedido recusado antes do envio: " + "; ".join(resumo))
       return chamar_api(texto)
   ```

   Rode esse programa como módulo, a partir da raiz: `uv run python -m pasta.programa`. Chamado
   pelo caminho (`uv run python pasta/programa.py`), ele falha com `ModuleNotFoundError`: o
   repositório não é um pacote instalado, e o Python não acha o `tools`.

5. **Varra antes do commit**, depois do `git add` dos arquivos pelo nome:

   ```bash
   uv run python tools/dados_sensiveis.py --preparados
   ```

   Com achado, tire o arquivo da preparação com `git restore --staged <arquivo>` e vá ao passo 3.
   Os ganchos do git repetem só parte desta conferência: reprovam os achados de credencial e de
   identificador. Os indícios só aparecem aqui, à mão. Indício em arquivo que você escreveu, que
   fala do tema sem falar de uma pessoa, não barra o commit: confira cada linha apontada e rode
   de novo com `--so-achados`. Nunca pule os ganchos nem as verificações: é regra dos guard rails.
6. **Se o dado já entrou** na conversa, num arquivo do repositório ou num commit, pare e siga a
   lista "Se o dado já entrou" dos [guard rails](../../../docs/processo/guard-rails.md), na
   ordem em que está. Ela diz o que não repetir, como avisar, o que fazer com a credencial e o
   que não fazer com o commit, com o ramo e com o histórico.
7. **Registre no log da sessão**, em "Verificação". Em "Verificado": o que foi varrido (arquivo,
   texto de saída, commit preparado), o comando e o resultado, com a contagem por categoria. Em
   "Não verificado": o que o varredor não leu e o que seguiu sem varredura, com o motivo.

## Armadilhas

- **Confiar no "limpo".** O varredor não vê nomes próprios. Uma lista de nomes ou um relato que
  identifica alguém pelo contexto passa sem ocorrência. Também passam a senha só de letras ou com
  espaços, a senha em texto corrido longe da palavra "senha", o token curto ou só de minúsculas e
  dígitos e a credencial sob um nome que não é de senha (`chave`, `auth`). A lista inteira está
  no texto de abertura de `tools/dados_sensiveis.py`. Arquivo de configuração que a pessoa não
  disse que está sem senha pede a pergunta, mesmo limpo. Se aparecer dado na leitura, vá ao
  passo 6.
- **Imagem e PDF digitalizado.** O varredor não lê imagem. A foto, a captura de tela e o PDF sem
  camada de texto saem como "não lido", assim como a imagem de dentro de um documento de
  escritório. A imagem posta numa página de PDF que tem texto nem aparece na saída. O que não
  foi verificado não se envia: peça à pessoa que confira o conteúdo.
- **Confirmar ou mostrar o apontamento.** Abrir "só para confirmar" já é enviar, e valor pela
  metade ou com asteriscos ainda é valor. Informe a categoria, o arquivo e a linha, e só.
- **Chamar de anonimizado o que só ganhou um código.** Código no lugar do nome não é
  anonimização se alguém consegue desfazer a troca: trate o arquivo como dado pessoal. A tabela
  que liga cada código ao nome fica com a pessoa responsável, fora da conversa e do git.
- **"É público, então posso usar."** Dado pessoal de acesso público continua sendo dado pessoal,
  e a lei põe condições para o novo uso. Pergunte antes de juntar, cruzar ou reaproveitar.
- **Dado de criança ou de adolescente.** O cuidado é redobrado: com a categoria `menor`, não
  siga sem a pessoa responsável, mesmo que seja só indício.
- **Vazar pelo log, pelo exemplo ou pelo teste.** O pedido que traz dado entra no log com
  `[omitido: motivo]`. Exemplo e teste usam dado fictício. Saída de comando e mensagem de erro
  podem trazer o valor: não as cole no log sem conferir.
- **Calar o varredor ou a verificação.** Exceção só com o sim da pessoa responsável, com o
  motivo, em `tools/excecoes/`. O caminho para pedir está nos guard rails.

## Créditos

As ideias e as ferramentas desta skill têm autores: veja o [CREDITOS.md](../../../CREDITOS.md).
