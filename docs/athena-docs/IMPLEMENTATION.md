# Athena — implementação, lacunas e decisões do piloto

**Edição:** 2.0-draft · **Base:** inspeção local em `trivia_sync` (HEAD `e2d0afa` + revisão normativa) e `Trivia`  
**Estado:** comportamento confirmado no código, lacunas registradas e decisões para o piloto de homologação; verificação em homologação pendente.

## 1. Comportamento confirmado no código

| Módulo / Arquivo | Comportamento confirmado | Observações / Lacunas |
|---|---|---|
| `ai_enricher.py` (`apply_question_ai_review`) | Distingue revisão comum (`review_with_feedback`) de pesquisa jurídica (`athena_research`, com proposta em cache, `proposal_id`, verificação de revisão da questão e snapshot de fontes). | Preparo editorial (`trivia_status`), `trivia_answer_key_pending`, suficiência da evidência e licença são verificações independentes. Análise inconclusiva preserva o registro anterior, exigindo decisão docente em caso de conflito material. |
| `course_builder.py` (`COURSE_LIMITS`, `_validate_blueprint_structure`, `_validate_quiz_selection`, `LMS Quiz`) | Limites de 4 capítulos, 6 aulas por capítulo e 12 aulas no total aplicam-se à ementa gerada; o quiz acrescenta 1 aula prática (`Prática e Fixação`) com `passing_percentage = 70`. Itens históricos (`trivia_deprecated = 1`) mantêm `marks = 0`. | **Lacuna corrigida:** `_clamp_blueprint` truncava silenciosamente na submissão; substituído por recusa explícita preservando o rascunho. **Revalidação de quiz:** itens são revalidados antes de gravar o quiz; item inelegível devolve a seleção ao editor sem gravar quiz parcial. |
| `course_identity.py` (`course_slot`, `validate_course_identity`) | `Trivia Course Theme` agrupa cursos por `(theme, level)` nas profundidades `mais`, `180` e `360`. | Publicação (`published = 1`) de curso gerido pela Athena sem quiz elegível exige verificação revisada com critério de sucesso (`_require_quiz_or_revised_verification`). Compartilhar tema não implica equivalência de objetivos. |
| `frappe_lms.py` (`_export_ready_questions`, `build_lms_payload`) | Exporta apenas questões `Ready`, licenciadas, não pendentes e não obsoletas para o catálogo; oculta `360` quando configurado. | **Lacuna de teste corrigida:** `test_frappe_lms_export.py` falhava em execução combinada após `test_course_builder.py` por estado compartilhado em `frappe.db`; isolado via `setUp`/`tearDown`. |
| `Trivia/web/server/modules/calendar/queries.ts` | Transação com lock (`for("update")`) em `studyGoals` e `gamificationProfiles` e chave única em `achievements` para crédito de XP no backend do Trivia. | Caminho real de crédito de XP permanece exclusivamente no backend do Trivia; exige evidência validada no servidor, conciliação dos prêmios existentes e testes de reenvio, concorrência e falha antes do commit. |
| `docs/athena-docs/reference/athena_scoring.py` | Implementa aritmética decimal candidata (`0,00`–`5,00`) e alvos de XP (`20 + 16S`). | Corrigido `validated()` para rejeitar entradas que não sejam `Mapping` de dimensões; coberto em `test_athena_scoring.py`. Não integrado ao runtime Frappe. |

## 2. Cobertura e verificação

| Contrato | Evidência no relato | Verificação ainda necessária |
|---|---|---|
| Profundidade cognitiva | Orientações compartilhadas e amostragem sintética MAIS/180/360 | Variação por disciplina, modelo e efetividade |
| Correção fundamentada | Estados de evidência, nota e retenção de feedback | Exposição de feedback antigo/novo no LMS; vazamento semântico |
| Atualidade normativa | Comparações limitadas à evidência; trecho para nova desatualização | Validade semântica, fonte e recorte; preservação manual |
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

- **Autoria sintética:** criar tema sintético de porcentagens sucessivas e três cursos em rascunho (`mais`, `180`, `360`) com as metodologias existentes; usar quiz nativo para escolhas e rubrica docente (ou ficha restrita do piloto, se o LMS não oferecer coleta adequada) para justificativas.
- **Tentativa como aluno:** conferir telas e respostas do servidor antes e entre tentativas; se o quiz nativo não retiver a correção completa até o momento previsto, usar devolutiva docente após a tentativa e registrar a limitação. Usar somente questões sintéticas e contas de teste.
- **Matriz jurídica:** executar [o runbook de avaliação jurídica](../runbooks/athena-legal-evaluation.md) para validar questão de referência, bloqueio por fonte ausente, distinção entre datas, aplicação explícita pelo editor, permissões, fila e preservação do rascunho.
- **Aceite do piloto:** exigir zero falhas críticas e nota mínima 2 em cada dimensão aplicável da rubrica editorial, registrando revisão do código, modelo efetivo, versão da metodologia, resultado e parecer docente. Cobrir ementa no limite e acima dele, alteração que invalida checkpoint, questão que perde elegibilidade, gabarito em conflito e tentativa anterior à devolutiva.
- **Acervo existente:** aplicar as regras a novos itens e à próxima revisão material dos existentes, preservando versões e tentativas registradas; encaminhar defeitos confirmados para decisão editorial pontual.
- **Estrelas e XP pós-piloto:** comparar escala decimal (`0,00`–`5,00`) em ficha editorial com o Rating vigente (`1`–`5`); após ratificação da escala e das rubricas, simular XP com objetivos cuja equivalência tenha sido revisada antes de qualquer integração com o backend do Trivia.

## 4. Critério de encerramento e verificação local

Para cada mudança, registrar referência de commit, contrato/estado anterior, teste executado, evidência, resultado, limitação e decisão.

- **Verificado localmente nesta revisão:**
  - `docs/athena-docs/reference/test_athena_scoring.py`: 7 testes executados e aprovados (incluindo rejeição de entradas não-`Mapping`).
  - Suíte combinada sem dependências externas do Bench (`test_course_identity`, `test_course_builder`, `test_frappe_lms_export`, `test_athena_eval`, `test_athena_questions`, `test_course_research`): 57 testes executados e aprovados, após corrigir o isolamento de `frappe.db` em `test_frappe_lms_export.py`.
  - `test_athena_research.py` requer `bs4`, `jsonschema` e `pypdf` do virtualenv do Bench.
- **Pendente:** execução e verificação no ambiente de homologação Frappe LMS.
