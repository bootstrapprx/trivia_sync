# Athena — algoritmo de dificuldade de questões

**Versão candidata:** question-stars-2.0-draft · **Anterior:** pesos 1.1  
**Estado:** contrato proposto; não substitui a política do runtime sem aprovação.

## 1. Objetivo e elegibilidade

Estimar a dificuldade de questões objetivas, especialmente de concursos, em uma escala decimal de 0,00 a 5,00. Avaliar a demanda legítima para um público de referência com pré-requisitos definidos, não qualidade, profundidade, importância da disciplina ou valor do aluno. Classificação ausente é distinta de zero.

Somente questões válidas para o uso proposto recebem classificação ativa. Questões anuladas, ambíguas, materialmente erradas ou com chave indefensável exigem revisão; preservar histórico quando existente. A revisão segue [QUESTION_REVIEW.md](QUESTION_REVIEW.md).

## 2. Dimensões e pesos

Os seis pesos da versão anterior são preservados. Cada dimensão varia de 0 a 100 e precisa de justificativa.

| Dimensão | Peso | O que medir |
|---|---:|---|
| Cognitiva (C) | 25% | Operações mentais necessárias |
| Conteúdo (K) | 20% | Especialização, abstração e integração de conceitos |
| Textual (T) | 15% | Processamento linguístico necessário ao objetivo |
| Operacional (O) | 15% | Etapas, cálculos, regras e inferências |
| Distratores (D) | 15% | Demanda para distinguir alternativas plausíveis |
| Exceções (E) | 10% | Condições restritivas, exceções e interpretação fina |

A dimensão de distratores mede demanda discriminativa, não mérito editorial. A dimensão E contribui positivamente; não é penalidade. Defeitos linguísticos não elevam T ou E. Evitar contar a mesma operação várias vezes sem justificar aspectos distintos.

### Âncoras editoriais (preservadas da versão 1.1)

| Pontos | Cognitiva | Conteúdo | Operacional |
|---:|---|---|---|
| 10 | Recordar fato direto | Introdutório, recorrente | Reconhecimento direto |
| 30 | Identificar/explicar conceito | Básico, alguma especificidade | Uma operação/inferência |
| 50 | Aplicar regra a caso simples | Intermediário/múltiplos conceitos | Duas ou três etapas |
| 75 | Integrar informações/regras | Especializado ou abstrato | Etapas encadeadas |
| 95 | Analisar, comparar, avaliar | Muito específico, interdisciplinar ou controverso | Solução longa, risco intermediário |

Distratores: 10 claramente discrepantes; 25 alternativa correta evidente; 50 parcialmente plausíveis; 75 próximos, exigindo distinção técnica; 95 plausíveis com diferenças sutis.

Textual: 10–25 direto; 30–50 contexto relevante; 55–75 várias condições; 80–95 processamento denso ou restritivo necessário. Exceções: 0 nenhuma; 25 detalhe relevante; 50 condição importante; 75 várias exceções/negativa complexa necessária; 100 combinação de ressalvas. Âncoras orientam, não são únicos valores permitidos. Pontos intermediários e extremos exigem justificativa. Não exigir número fixo de alternativas.

## 3. Fórmula e faixas

$$I = 0{,}25C+0{,}20K+0{,}15T+0{,}15O+0{,}15D+0{,}10E$$

$$S = \operatorname{roundHalfUp}(I/20, 2)$$

| Estrelas publicadas | Faixa |
|---|---|
| [0, 1) | Muito fácil |
| [1, 2) | Fácil |
| [2, 3) | Média |
| [3, 4) | Difícil |
| [4, 5] | Muito difícil |

Calcular com aritmética decimal e arredondamento metade para cima. Determinar a faixa pelo valor publicado. Para C=75, K=70, T=55, O=60, D=80, E=50, I=67,00 e S=3,35 (Difícil). Para I=68,5, S=3,43.

A revisão candidata rejeita dimensão ausente, extra, booleana, não numérica, não finita ou fora de 0–100 antes da aprovação; a versão 1.1 fazia recorte com aviso. A mudança evita classificação artificial a partir de entradas inválidas, mas exige aprovação e compatibilidade com o runtime. Nenhum registro existente deve ser modificado por esta edição.

## 4. Avaliadores e divergência

Preferir dois avaliadores independentes; validar todas as pontuações antes de calcular médias. A versão 1.1 usava desvio padrão populacional por dimensão superior a 20. Com dois avaliadores isso significa diferença superior a 40. O algoritmo de aulas usa diferença absoluta superior a 20.

**Proposta 2.0:** usar amplitude por dimensão (máximo menos mínimo) superior a 20 como gatilho comum de revisão, inclusive com mais de dois avaliadores. Com diferença exatamente 20, não há gatilho automático; o docente ainda pode revisar. Não confundir esse gatilho heurístico com coeficiente científico de concordância. Após resolver divergências, usar a média dos escores validados. Guardar avaliações originais, divergência e decisão. Não substituir a política vigente sem ratificação.

## 5. Calibração com desempenho observado

Preservar a fórmula candidata original:

$$I_e=100(1-p),\quad c=\frac{n}{n+100},\quad I_{sugerido}=(1-c)I_{editorial}+cI_e$$

p é a proporção de acertos e n o número de observações válidas. Proposta de coleta: uma primeira resposta válida por aluno em condições comparáveis, antes de revelar a chave; separar versão, público, modo de avaliação, apoios e exposição prévia. Não contar reenvios como novas observações independentes nem ausência como erro. Para n=0, manter I editorial sem inventar p.

Exemplo: p=0,40, n=400, c=0,80, I editorial=67, I sugerido=61,4, estrelas sugeridas=3,07. Volume não elimina viés de seleção, diferença de habilidade ou problemas de ensino/avaliação. O fator não é intervalo de confiança. Com muitos dados c aproxima-se de 1; manter esse comportamento original como candidato explícito, diferente do teto das aulas. Calibração é proposta ao editor, nunca publicação automática.

## 6. Registro e governança

Contrato mínimo: ID da questão e versão, seis dimensões, justificativas, público, índice bruto, estrelas, faixa, método, versão dos pesos e política, avaliadores, data, decisão e histórico. Para calibração, guardar n, p, critérios de elegibilidade, período e versão. Analisar distribuições por disciplina, assunto e tipo de competência; não tratar avaliações de públicos distintos como diretamente equivalentes.

Exemplo de saída conceitual:

```json
{
  "id": "Q001",
  "indice_bruto": "67.00",
  "nota_dificuldade": "3.35",
  "faixa": "Difícil",
  "metodo": "avaliação ponderada",
  "versao_pesos": "1.1",
  "versao_politica": "question-stars-2.0-draft"
}
```

As strings decimais são escolha do código de referência para evitar imprecisão de transporte; o runtime anterior devolvia números. Não alterar contratos de API sem compatibilidade. A versão 1.1 dos pesos é preservada; a versão de política distingue as novas regras de validação e concordância.

## 7. Compatibilidade e testes

O relato atual menciona rating existente de 1–5 estrelas. A escala canônica candidata continua 0–5. Verificar se o campo atual corresponde à dificuldade, se admite decimais, como representa ausência e se possui histórico. Não assumir conversão linear ou alterar registros automaticamente. Testar limites, arredondamento, faixa, inputs inválidos, média, divergência e calibração. O código isolado em [reference/](reference/README.md) não valida questões semanticamente nem substitui integração Frappe.
