# Athena — implementação, lacunas e decisões do piloto

**Edição:** 2.0-draft · **Base de integração:** `trivia_sync` `4c0716b`, com a implementação do piloto de engenharia de questões nesta revisão, e inspeção anterior de `Trivia`

**Estado:** fluxo verificado em instalação isolada do Frappe LMS com dados sintéticos. Piloto editorial com provedor e pesquisa oficial ao vivo pendente.

## 1. Comportamento confirmado no código

| Módulo / Arquivo | Comportamento confirmado | Observações / Lacunas |
|---|---|---|
| `ai_enricher.py` (`apply_question_ai_review`) | Distingue revisão comum (`review_with_feedback`) de pesquisa jurídica (`athena_research`, com proposta em cache, `proposal_id`, verificação de revisão da questão e snapshot de fontes). | Preparo editorial (`trivia_status`), `trivia_answer_key_pending`, suficiência da evidência e licença são verificações independentes. Análise inconclusiva preserva o registro anterior, exigindo decisão docente em caso de conflito material. |
| `course_builder.py` | Planejamento e submissão aplicam os mesmos limites de 4 capítulos, 6 aulas por capítulo e 12 aulas no total. O quiz pode acrescentar uma aula de prática, com nota de corte de 70%. Itens históricos mantêm zero pontos. | A seleção exige questões objetivas prontas, com alternativas e chave definida. A geração revalida a seleção sob bloqueio de gravação. Novos quizzes temáticos usam uma tentativa e instruem o aluno a consultar o docente após a entrega. |
| `course_identity.py` | `Trivia Course Theme` agrupa cursos por tema e profundidade. A passagem de rascunho a publicado verifica se há quiz de aluno com pelo menos uma questão pontuada e todos os itens pontuados elegíveis, ou se o docente registrou uma alternativa. | No Desk, preencher **Verificação revisada da aprendizagem** com atividade e critério de sucesso para ofertas sem quiz elegível. O campo não recebe respostas, gabaritos ou dados de alunos. Salvar conteúdo já publicado não dispara nova validação de publicação. |
| `question_engineering.py`, `assessment_authoring.py`, `Trivia Assessment Draft` | Registra o recorte das aulas e o estado do trabalho privado, planeja a matriz e exige a confirmação antes de enfileirar geração e verificação. A revisão docente registra decisão e motivo por item. O vínculo exige fontes conferidas e itens aprovados e verificados nos objetivos essenciais. | A retomada preserva a matriz confirmada. Mudanças nas aulas de origem, na profundidade ou na metodologia exigem nova avaliação. Homologar a fila e a conferência das evidências jurídicas. |
| `assessment_scope.py`, `lms_questions.py` e `frappe_lms.py` | O quiz e suas questões autorais de curso (`Athena`) têm escopo exclusivo da oferta. Questões inéditas de certame (`Athena Contest`) exigem cargo válido, proíbem banca/ano de prova oficial, são imutáveis após materialização e ficam excluídas do banco oficial (`OFFICIAL_QUESTION_FILTER`) e da exportação do catálogo. | A produção usa enunciado na aula de avaliação e rubrica no rascunho privado. |
| `contest_intelligence.py`, `contest_factory.py`, `Trivia Contest Draft` | Central Athena no `Trivia Contest Position`: (1) ingestão de edital publicado (texto, PDF privado verificado ou árvore QAPI), extrapolação histórica por coorte (`Órgão+Cargo`, `Banca+Cargo`, `Carreira`) com decaimento temporal, substituição normativa (`trivia_replacement_law`) e sugestões IA rotuladas (`E0`/`D`), além de modo híbrido; (2) trilha modular de cursos respeitando `COURSE_LIMITS` (`≤4` capítulos, `≤12` aulas por `LMS Course`) e `Trivia Course Theme`; (3) geração verificada e revisão humana de questões `Athena Contest` (`Certo/Errado`, `A–D`, `A–E`) e montagem atômica de simulados (`LMS Quiz`) nos modos `bank`, `authorial` e `hybrid` com pesos por bloco e penalidade. | Painel no Desk (`trivia_contest_position.js` e `trivia_contest.js`) construído sem `innerHTML`. Coberto em `test_contest_intelligence.py` e `test_contest_factory.py`. |
| `frappe_lms.py` (`_export_ready_questions`, `build_lms_payload`) | Exporta apenas questões `Ready`, licenciadas, não pendentes e não obsoletas para o catálogo; oculta `360` quando configurado. | **Lacuna de teste corrigida:** `test_frappe_lms_export.py` falhava em execução combinada após `test_course_builder.py` por estado compartilhado em `frappe.db`; isolado via `setUp`/`tearDown`. |
| `Trivia/web/server/modules/calendar/queries.ts` | Transação com lock (`for("update")`) em `studyGoals` e `gamificationProfiles` e chave única em `achievements` para crédito de XP no backend do Trivia. | Caminho real de crédito de XP permanece exclusivamente no backend do Trivia; exige evidência validada no servidor, conciliação dos prêmios existentes e testes de reenvio, concorrência e falha antes do commit. |
| `docs/athena-docs/reference/athena_scoring.py` | Implementa aritmética decimal candidata (`0,00`–`5,00`) e alvos de XP (`20 + 16S`). | Corrigido `validated()` para rejeitar entradas que não sejam `Mapping` de dimensões; coberto em `test_athena_scoring.py`. Não integrado ao runtime Frappe. |

## 2. Cobertura e verificação

| Contrato | Evidência no relato | Verificação ainda necessária |
|---|---|---|
| Profundidade cognitiva | Orientações compartilhadas e amostragem sintética MAIS/180/360 | Variação por disciplina, modelo e efetividade |
| Correção fundamentada | Estados de evidência, nota e retenção de feedback | Exposição de feedback antigo/novo no LMS; vazamento semântico |
| Atualidade normativa | Comparações limitadas à evidência; trecho para nova desatualização | Validade semântica, fonte e recorte; preservação manual |
| Matriz jurídica de autoria | Recorte explícito, pesquisa por objetivo da matriz e revisão de trechos oficiais | Comparação federal em duas datas, norma local com fonte oficial, bloqueio quando faltar trecho aplicável e confirmação das fontes pelo professor |
| Conhecimento reutilizável | Rascunhos, relações e proteção de publicados | Proveniência após materialização; semântica persistida das relações |
| Curso | Contexto comum, objetivos, prática, quiz elegível e limites | Validação de dependências semânticas; renderização e execução das atividades |
| Checkpoint | Entradas relevantes comparadas; regeneração de legados | Edição, reordenação, falhas e retomada em ambiente integrado |
| Aulas e guias | Contexto melhorado, versão e freshness | Compatibilidade de receitas e atualização de derivados publicados |
| Identidade de objetivo | Objetivos observáveis descritos | Identidade estável, equivalência de ofertas, revisões |
| Estrelas | Rating existente 1–5 mencionado | Semântica, armazenamento decimal, ausência, compatibilidade 0–5 |
| XP por evidência | Política anterior proposta | Reconciliar pontuação existente, autoridade de saldo, transação, idempotência |
| Experiência Dioscuri | Metodologia editorial, atividades e reflexões relatadas | Composição executável por profundidade, suporte de destino e rubricas |
| Domínio real | Nenhuma comprovação ampla no documento | Evidência válida, retenção e transferência com alunos |

## 3. Decisões e critérios do piloto de homologação

- **Autoria sintética:** criar tema sintético de porcentagens sucessivas e três cursos em rascunho (`mais`, `180`, `360`) com as metodologias existentes. Usar [o fluxo do Desk](QUESTION_ENGINEERING.md#121-operação-editorial) com uma e várias aulas. Conferir edição da matriz, retomada, revisão com motivos, mudança de fonte, tratamento de lote parcial e vínculo idempotente. Usar o quiz nativo para escolhas e a tarefa escrita com rubrica privada para produção.
- **Tentativa como aluno:** conferir telas e respostas do servidor antes da entrega e verificar que uma segunda submissão ao quiz temático é recusada. A revisão docente ocorre após a entrega. Usar somente questões sintéticas e contas de teste.
- **Matriz jurídica:** executar [o runbook de avaliação jurídica](../runbooks/athena-legal-evaluation.md) e rodar duas avaliações no Desk, uma federal com duas datas conhecidas e outra de Amazonas ou Manaus. Conferir a redação aplicável e a jurisdição em cada trecho, o bloqueio por lacuna, o parecer explícito do professor e a retomada do rascunho.
- **Privacidade e destino:** com um aluno e um docente sem permissão no curso, conferir recusa ao rascunho privado e às evidências. Inspecionar o quiz e a aula de avaliação no contexto autorizado do aluno e conferir ausência de solução e rubrica antes da devolutiva. Buscar as questões autorais no banco compartilhado, no seletor de outro quiz e na exportação para verificar a exclusão. Tentar substituir a atividade de outra oferta por esse quiz e conferir a recusa.
- **Aceite do piloto:** exigir zero falhas críticas e nota mínima 2 em cada dimensão aplicável da rubrica editorial, registrando revisão do código, modelo efetivo, versão da metodologia, resultado e parecer docente. Cobrir ementa no limite e acima dele, alteração que invalida checkpoint, questão que perde elegibilidade, gabarito em conflito e tentativa anterior à devolutiva.
- **Acervo existente:** aplicar as regras a novos itens e à próxima revisão material dos existentes, preservando versões e tentativas registradas; encaminhar defeitos confirmados para decisão editorial pontual.
- **Estrelas e XP pós-piloto:** comparar escala decimal (`0,00`–`5,00`) em ficha editorial com o Rating vigente (`1`–`5`); após ratificação da escala e das rubricas, simular XP com objetivos cuja equivalência tenha sido revisada antes de qualquer integração com o backend do Trivia.

## 4. Critério de encerramento e verificação local

Para cada mudança, registrar referência de commit, contrato/estado anterior, teste executado, evidência, resultado, limitação e decisão.

- **Resultados registrados na revisão de base:**
  - `docs/athena-docs/reference/test_athena_scoring.py`: 7 testes executados e aprovados (incluindo rejeição de entradas não-`Mapping`).
  - Suíte focada de autoria, exportação, enriquecimento e pesquisa jurídica executada com o Python do Bench em 103 testes aprovados.
  - A descoberta completa via `unittest` apresentou a mesma falha e os mesmos 16 erros de testes no commit `e8bac80` e na árvore revisada. Essa execução compartilha simuladores do Frappe entre módulos.
- **Verificação após o merge `8fa6240`:** 121 testes focados e 7 de referência passaram. No Frappe LMS descartável com MariaDB, as três profundidades foram publicadas, a segunda tentativa foi recusada, a alteração da fonte bloqueou o vínculo e a versão substituída manteve a tentativa anterior. Um erro durante a gravação reverteu a substituição. Vínculos concorrentes sob `REPEATABLE READ` mantiveram uma versão ativa por recorte e finalidade. O teste jurídico usou fontes congeladas e respostas sintéticas do modelo para cobrir duas datas federais, caso regional e bloqueio por lacuna.
- **Pendente para o piloto:** executar o fluxo editorial no ambiente de homologação com o provedor, a fila operacional e a consulta oficial ao vivo.
