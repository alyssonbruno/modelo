# Modelo de skill

Copie o conteúdo do bloco abaixo para `.agents/skills/<nome>/SKILL.md` e troque tudo o que está
entre `<` e `>`. O passo a passo está na skill [`criar-skill`](../SKILL.md), e as regras do
formato, em [`formato.md`](../references/formato.md).

O link dos créditos já está certo para o lugar de destino: da pasta da skill até a raiz são três
níveis.

~~~markdown
---
name: <nome>
description: <O que a skill faz, em uma frase>. Use quando <os verbos e as situações do pedido>.
license: Texto sob CC BY 4.0 e scripts sob MIT; ver LICENSE e LICENSE-TEXTOS.md na raiz.
---

# <Título no infinitivo, dizendo o que a skill faz>

<Um parágrafo: que problema a skill resolve e por que ela existe. Se as regras moram numa ADR,
ponha o link aqui.>

## Antes de começar

- <O que precisa existir ou estar feito antes.>
- <O que ler primeiro, com o link, e quando ler cada arquivo de apoio.>
- <O que a skill não faz. Os cuidados com segredos e dados pessoais, se houver.>

## Passo a passo

1. <O primeiro passo, com o comando exato.>

   ```bash
   uv run python tools/<ferramenta>.py <argumentos>
   ```

   <O resultado esperado, e o que fazer se vier outro.>
2. <O passo seguinte.>
3. Confira: <o comando ou a leitura que mostra que deu certo>.
4. Registre no log da sessão: <o que entra em "O que foi feito" e em "Verificação">.

## Armadilhas

- **<O erro conhecido.>** Sintoma: <como ele aparece>. <O que fazer.>

## Créditos

As ideias e as ferramentas desta skill têm autores: veja o [CREDITOS.md](../../../CREDITOS.md).
~~~
