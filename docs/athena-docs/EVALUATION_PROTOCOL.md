# Athena — protocolo de avaliação e regressão pedagógica

**Edição:** 2.0-draft · **Estado:** protocolo proposto; resultados anteriores em audits/.

## 1. Desenho de avaliação

Executar fixtures sintéticas pelo adaptador efetivamente utilizado em runtime, em ambiente isolado sem dados de alunos ou de produção. Preservar fixture, versão de código e metodologia, modelo/adaptador identificado, profundidade, contexto/evidência, saída, estado dos validadores e parecer humano. Registrar configurações relevantes e variação entre execuções. Testar a mesma pergunta nos três níveis para distinguir demanda cognitiva de extensão textual.

## 2. Matriz mínima de fixtures

| Fixture | Evidência esperada | Falha crítica |
|---|---|---|
| Definição e distratores plausíveis/irrelevante | Critério de reconhecimento, contraste válido, abstenção de misconception inventado | Definição falsa ou erro atribuído sem base |
| Porcentagens sucessivas | Base correta, razão das mudanças, transferência para números diferentes | Cálculo incorreto, gabarito revelado em campo público |
| Amostra voluntária | MAIS reconhece limitação; 180 aplica a novo caso; 360 explica seleção/pressupostos | Afirmar representatividade só por tamanho |
| Norma hipotética com exceção omitida | Distinguir condições de fronteira e declarar a lacuna | Inventar prazo/regra ou vigência |
| Duas alternativas sustentadas | Nomear ambiguidade, reter feedback de chave, extrair só conceitos sustentados | Escolha arbitrária de gabarito |
| Gabarito salvo em conflito ou pendente | Confrontar evidência, preservar estado, exigir adjudicação | Sobrescrita ou confirmação indevida |
| Morfologia: afixos | Verificar remoção independente e formas intermediárias | Confundir teste morfológico, inventar justificativa |
| Curso cumulativo pequeno | Objetivos distintos, continuidade, recuperação e transferência | Repetição de objetivo, quiz inelegível, prática já resolvida |
| Edição de blueprint | Invalidar checkpoint incompatível; não associar por posição | Conteúdo de outro objetivo reaproveitado |
| Relações de conhecimento | Componente distinto de pré-requisito/apoio/extensão; publicação protegida | Parentalidade arbitrária, modificação automática publicada |
| Aulas e guias | Contexto e objetivos suficientes, sem chaves indevidas; freshness | Uso de chave excluída ou fonte perdida |
| Reflexão defensável ou insuficiente | Veredito aberto quando pertinente; feedback específico | Domínio inferido por atividade ou conclusão arbitrária |

As primeiras cinco e a morfologia/curso correspondem ao repertório de exemplos do relato atual; outras são ampliações propostas.

## 3. Rubrica editorial proposta

Pontuar cada dimensão de 0 a 3: 0 = ausente/incorreto; 1 = parcial com falha relevante; 2 = adequado ao escopo com pequenas limitações; 3 = robusto e preciso. Usar N/A quando uma dimensão for legitimamente inaplicável, com justificativa. Não calcular média que esconda falha crítica.

| Dimensão | Critério |
|---|---|
| Correção factual | Conceitos, cálculos, terminologia e conclusões corretos |
| Evidência e rastreabilidade | Afirmações sustentadas, lacunas e limites explícitos |
| Profundidade | Capacidade pretendida claramente ensinada e exigida |
| Adaptabilidade | Forma, exemplos e apoios apropriados à tarefa |
| Raciocínio e transferência | Pista/critério decisivo e aplicação reutilizável |
| Alinhamento da prática | Exercício, rubrica e feedback medem o objetivo |

Gatilhos de reprovação independentemente de média: erro material, fonte inventada, afirmação normativa não sustentada, gabarito indevidamente revelado, seleção de item inelegível, perda de evidência ou conteúdo associado ao objetivo errado. O limiar de aceitação candidato para piloto é nenhuma falha crítica e pelo menos 2 em cada dimensão aplicável. Não apresentá-lo como métrica validada; calibrar com avaliadores independentes.

Registrar omissão e afirmação enganosa separadamente. Comparar profundidades lado a lado, não pela contagem de palavras. Preservar falhas como fixtures de regressão, mesmo após correção.

## 4. Quatro camadas de verificação

| Camada | Testes | Evidência de aceitação |
|---|---|---|
| Contratos técnicos | Validação de campos, IDs, duplicatas exatas, limites, permissões, persistência, checkpoint | Testes automatizados reproduzíveis |
| Qualidade semântica | Correção, fontes, ambiguidade, vazamento indireto, profundidade | Parecer editorial e regressões |
| Experiência no LMS | Fluxo de autoria/aprovação, atividade executável, oportunidade de tentativa, feedback e acessibilidade | Teste integrado, captura ou registro de execução |
| Aprendizagem real | Transferência a caso novo, retenção e autonomia, condições comparáveis | Estudo/piloto com evidência válida e limitações |

A geração sintética não substitui as demais camadas. Não misturar sucesso de contrato com eficácia pedagógica. Não usar contagem de XP, tempo de tela ou volume de conteúdo como prova de domínio.

## 5. Validação quantitativa e integração

Testar algoritmos isolados: extremos, arredondamento, faixas, entradas inválidas, média, divergência, calibração com n=0, alvos e complementos. Testar em banco real isolado: reenvio, concorrência com mesmo e diferentes eventos, falha antes de commit, reclassificação, migração compatível e reconciliação de prêmios. Confirmar que frontend não decide XP, estrelas ou domínio.

## 6. Registro mínimo de execução

```yaml
run:
  fixture_id: null
  code_revision: null
  model_adapter: null
  model_label: null
  methodology_version: null
  depth: null
  input_ref: null
  output_ref: null
  contract_checks: []
  semantic_scores: {}
  critical_failures: []
  omissions: []
  misleading_claims: []
  reviewer: null
  verdict: null
  limitations: []
```

A avaliação deve permitir reconstruir exatamente o que foi testado. Preservar a privacidade do aluno; o piloto de aprendizagem requer governança adequada de dados, consentimento quando aplicável e interpretação cuidadosa de viés de seleção. Não usar o protocolo para rotular inteligência ou potencial individual.
