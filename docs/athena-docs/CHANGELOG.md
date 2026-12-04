# Registro de revisão documental — 2026-12-04

## Fontes e destino

| Texto anterior | Destino nesta edição |
|---|---|
| Metodologia Dioscuri: o mesmo conhecimento, três profundidades e formas de aprender | DIOSCURI.md; ATHENA_CANON.md |
| Guia Analítico de Revisão de Questões — Aprova+ / Atheneum | QUESTION_REVIEW.md; EVALUATION_PROTOCOL.md |
| Algoritmo de classificação de dificuldade de questões para concursos públicos | QUESTION_DIFFICULTY.md; reference/athena_scoring.py |
| Algoritmo — dificuldade das aulas em estrelas e XP por aprendizagem | LESSON_DIFFICULTY_XP.md; ASSESSMENT_AND_XP.md; reference/athena_scoring.py |
| Athena Pedagogical Methodology | ATHENA_CANON.md; KNOWLEDGE_MODEL.md; COURSE_ENGINEERING.md; IMPLEMENTATION.md; EVALUATION_PROTOCOL.md; audits/ |

## Decisões editoriais

- Nomenclatura institucional Athena/A.T.H.E.N.A.; Dioscuri permanece a metodologia de profundidades. MAIS, 180 e 360 são preservados. Nomes antigos de registros não são presumidos como DocTypes atuais.
- Documentação em português, nomes de arquivos e identificadores técnicos em inglês, para manter consistência entre os antigos textos e o relato técnico.
- Separação entre cânone, contratos, estado de implementação e evidência histórica. Os documentos foram reescritos e consolidados, não copiados literalmente.
- Separação de nota Athena, comentário docente e justificativa de alternativa conforme relato recente. A espinha de raciocínio continua flexível.
- Elaboração de referência 360 primeiro permanece orientação para um conjunto de versões; não bloqueia geração de uma única profundidade.
- Exigência de objetivos persistentes, família conceitual opcional, equivalência editorial de ofertas, proveniência e composição de atividades são propostas a confirmar; não declarações de implementação.
- A rubrica 0–3 e limiar candidato do protocolo de avaliação são novos, não resultados empíricos.

## Divergências e decisões que requerem ratificação

| Tema | Antes/relato atual | Proposta nesta edição |
|---|---|---|
| Escala | Relato atual: 1–5 estrelas existentes; algoritmos antigos: 0–5 decimais | Preservar 0–5 como política candidata; inventariar campo atual antes de converter |
| Entradas inválidas | Questões 1.1: recorte com aviso; aulas: rejeição | Rejeitar antes de aprovação em ambos; sem migração automática |
| Concordância | Questões: desvio padrão populacional >20; aulas: diferença absoluta >20 para dois avaliadores | Amplitude >20 por dimensão em ambos, inclusive >2 avaliadores; política candidata |
| Calibração | Questões c=n/(n+100); aulas c=0,5n/(n+100) | Preservar diferença, esclarecer que é heurística; sugestão editorial, não alteração automática |
| Observações válidas | Questões: respostas válidas; aulas: primeira avaliação válida por aluno | Propor primeira resposta válida por aluno em condições comparáveis, sem duplicação |
| Precisão | Questões: float intermediário e saída numérica; aulas: Decimal | Decimal e strings no código isolado; não alterar API vigente sem plano |
| XP compartilhado | Mesmo objetivo em diferentes ofertas | Preservar complemento; explicitar equivalência editorial e distinguir família conceitual de objetivo |

Os pesos de ambas as classificações, as faixas, a fórmula de XP (20+16S), os marcos 30%/100%, o padrão candidato de 80% e as fórmulas de calibração foram preservados. A alteração de versão documental não aprova uma nova política no runtime.

## Limites e validação

Não houve nova inspeção de `trivia_sync`, análise de dados reais, execução de Frappe ou LMS, alteração de produção ou migração. Os exemplos do documento recente permanecem evidências relatadas. A entrega inclui código de referência isolado e autotestes executados localmente, sem pretensão de integração. Esta revisão não determina se o runtime já possui todos os campos ou contratos propostos.
