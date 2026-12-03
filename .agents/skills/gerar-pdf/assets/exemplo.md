# Exemplo de documento

Este arquivo mostra o que o conversor da skill `gerar-pdf` sabe converter. Gere o PDF dele e
compare as duas versões: tudo o que está aqui tem de estar lá.

## Texto

Um parágrafo pode ter **negrito**, *itálico*, ***os dois juntos***, `código em linha` e um
[link externo](https://example.org/). Os acentos saem como no original: ação, coração, órgão,
ÀÁÂÃÉÊÍÓÔÕÚÜÇ, 1ª e 2º, “aspas curvas”, reticências… e o travessão: —.

Uma linha terminada em barra invertida\
continua na linha de baixo, dentro do mesmo parágrafo.

## Listas

- Item sem número.
- Item com sublista:
  - segundo nível;
  - segundo nível, com lista numerada:
    1. primeiro passo;
    2. segundo passo.
- Último item.

1. Lista numerada.
2. Item com mais de um parágrafo.

   O segundo parágrafo fica alinhado ao texto do item.

## Citação

> Uma citação sai recuada e em letra menor.
> Ela pode ter **destaque** e mais de uma linha.

## Tabela

| Etapa      | Situação  | Páginas |
|------------|:---------:|--------:|
| Rascunho   | concluída |      12 |
| Revisão    | em curso  |       7 |
| Publicação | pendente  |       0 |

A segunda coluna está centralizada, e a terceira, alinhada à direita.

## Código

```python
def saudacao(nome: str) -> str:
    """Devolve a saudação, com acento: Olá."""
    return f"Olá, {nome}!"
```

Uma linha longa de código não é cortada na margem. Ela quebra, e a continuação leva uma seta:

```bash
uv run python .agents/skills/gerar-pdf/scripts/gerar_pdf.py .agents/skills/gerar-pdf/assets/exemplo.md --conferir
```

## Imagem

![Três barras de alturas diferentes](figura.png)

---

Fim do exemplo.
