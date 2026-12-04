# Código de referência — dificuldade e XP

Python 3, biblioteca padrão. Os nomes de dimensões são identificadores do exemplo, não campos Frappe confirmados. O módulo implementa as políticas candidatas de `QUESTION_DIFFICULTY.md` e `LESSON_DIFFICULTY_XP.md`, preservando pesos e fórmulas, com validação estrita e regra de amplitude proposta.

Executar a partir deste diretório:

```bash
python -m unittest -v
```

O relatório `TEST_RESULTS.txt` contém a execução local desta entrega. O código utiliza `Decimal`, mantém o índice sem arredondamento prévio e arredonda estrelas e orçamento conforme os documentos; as strings decimais de saída podem ter diferentes números de casas para o índice bruto. O arredondamento de estrelas é sempre para duas casas. Não é uma API pública nem substitui a política publicada. `reviewer_consensus` produz média diagnóstica e sinalizador de revisão, não aprovação. `calibrate` produz sugestão. `advance_target` calcula apenas o complemento após validação externa.

Não implementa autorização, verificação semântica, elegibilidade do item, revisão editorial, validação de evidências, equivalência de objetivos, banco, concorrência, publicação, interface ou transações. Esses requisitos permanecem nos contratos e devem ser testados no sistema integrado.
