# Proteger o ramo principal

Este é o passo a passo da regra que a pessoa responsável configura no serviço de hospedagem do
repositório. Ela é a fronteira dos [guard rails](guard-rails.md): as outras proteções evitam o
acidente, e esta impede o envio.

## Por que a regra do servidor é a fronteira

- **O agente costuma usar a sua credencial.** Para o servidor, o envio do agente e o seu são
  iguais. Uma regra que vale "para os outros" não segura o agente.
- **As proteções locais podem faltar.** Os ganchos só existem no clone em que foram instalados,
  a guarda de comandos só age onde foi ligada, e as duas podem ser puladas.
- **Só o servidor vê todo envio**, venha de que máquina e de que ferramenta vier.

O porquê de proteger só o ramo principal está na
[ADR 0004](../adr/0004-um-ramo-por-sessao-e-so-o-ramo-principal-protegido.md).

## Antes de começar

- Faça você, com uma conta que administra o repositório. O agente não muda regra do servidor.
- O ramo a proteger é o de `ramos_protegidos`, no [`pyproject.toml`](../../pyproject.toml). Se
  você mudar o nome lá, mude a regra aqui.
- A integração contínua precisa ter rodado uma vez: o servidor só oferece como exigência a
  verificação que já viu rodar. O envio ao ramo principal já a dispara. Se o resultado `Portão`
  não aparecer na lista, ligue os outros itens e volte ao passo 4 depois de abrir o primeiro PR.
- Os nomes dos menus mudam de um serviço para outro: "regras de ramo", "ramos protegidos",
  "conjunto de regras". O que importa é o efeito de cada item da tabela.

## Passo a passo

Nas configurações do repositório, crie uma regra para o ramo principal e ligue estes itens:

| Passo | O que ligar | Por quê |
|---|---|---|
| 1 | **Exigir PR** para mudar o ramo, sem envio direto | Toda mudança passa pela revisão antes de entrar |
| 2 | **Bloquear o envio forçado** | O histórico do ramo principal nunca é reescrito |
| 3 | **Bloquear a remoção do ramo** | Ninguém apaga o ramo por engano |
| 4 | **Exigir a verificação da integração contínua**: o resultado `Portão`, de [`verificar.yml`](../../.github/workflows/verificar.yml) | O servidor só libera o merge depois que os testes e as verificações passam em Linux, macOS e Windows, e também num ambiente sem o uv |
| 5 | **Permitir só o merge com commit de merge**, desligando os outros métodos | Cada sessão entra como um commit de merge, e um `git revert` a desfaz inteira |
| 6 | **Não abrir exceção para administradores** | Se a sua credencial contorna a regra, o agente que a usa também contorna |

Três observações:

- **Você trabalha só?** No passo 1, não exija a aprovação de outra pessoa: quem abre o PR não pode
  aprová-lo, e o merge ficaria travado. A revisão é a sua leitura antes de mesclar. Em equipe,
  exija uma aprovação.
- **O resultado `Portão` resume os outros.** Ele só fica verde quando todos os trabalhos do fluxo
  de integração contínua terminam em sucesso. Trabalho é cada etapa do fluxo que roda numa
  máquina separada. Exija só o `Portão`: a lista de trabalhos pode mudar sem você mexer na regra.
- **Exigir o ramo atualizado antes do merge é opcional.** A opção pega o conflito entre duas
  sessões que passaram separadas. Em troca, cada sessão traz o ramo principal por merge antes de
  entrar.

## Conferir que a regra vale

1. Abra a página da regra e confira que ela cita o ramo principal e está ativa.
2. Abra um PR de teste. O botão de mesclar tem de esperar o resultado `Portão` e oferecer só o
   commit de merge.
3. Se quiser a prova direta, tente você um envio direto ao ramo principal com um commit vazio.
   Faça a prova num clone novo, sem instalar os ganchos: no clone em que eles estão instalados,
   quem recusa é o gancho, antes de o servidor ver o envio. O servidor tem de recusar. Se ele
   aceitar, a regra não está valendo: confira a configuração. O commit vazio não muda arquivo
   nenhum e fica no histórico. Não peça essa prova ao agente. A guarda de comandos bloqueia o
   comando, e o teste seria da guarda.

Anote no log da sessão a data em que a regra foi ligada e o que você conferiu.

## O que a regra não faz

- **Não lê o conteúdo.** Um PR com tudo verde pode estar errado. Quem julga o trabalho é você.
- **Não protege os outros ramos.** O ramo de sessão pode ser corrigido e, depois do merge,
  apagado.
- **Não segura quem pode mudar a regra.** Por isso a credencial do agente não administra o
  repositório ([guard rails](guard-rails.md), seção 6).

## Desfazer uma sessão que já entrou

Com o commit de merge, a volta é um commit novo, feito numa sessão nova. Nada do histórico é
apagado:

```bash
git revert -m 1 <commit de merge da sessão>
```

O log de cada sessão repete esse comando na seção "Como desfazer", com o que mais a sessão fez
fora do repositório.

## Sem terminal

Quem trabalha sem terminal não tem ganchos nem guarda de comandos
([`contornos.md`](contornos.md)). A regra do servidor e a integração contínua continuam valendo.
Configure-as no primeiro dia.

## Créditos

O fluxo de ramo curto com PR e a proteção em camadas são ideias com autores. Veja o
[CREDITOS.md](../../CREDITOS.md).
