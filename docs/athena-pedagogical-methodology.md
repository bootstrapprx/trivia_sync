# Athena Pedagogical Methodology

## Purpose and current-state audit

Athena turns assessment questions into instruction, reusable knowledge pages, and courses. The repository already has a real multi-stage pipeline: question enrichment creates objectives and explanations; knowledge extraction creates draft concept pages; course planning uses a question, optional teacher material, related questions, and published knowledge; lesson writing receives the planned syllabus and summaries of earlier lessons; quizzes and written reflections provide retrieval and feedback. These stages persist through existing Frappe DocTypes, APIs, and background jobs/checkpoints. The pipeline is not merely a prompt, and the current architecture remains suitable for a focused methodological improvement.

The audit found four high-impact methodological gaps. First, MAIS/180/360 were implemented partly as course-size tiers (fixed lesson-count bands) rather than distinct cognitive objectives. Second, the course lesson validator required roughly 400 characters, rewarding length rather than teaching quality. Third, some prompts required specific distractor explanations without allowing Athena to say that a misconception could not be inferred. Fourth, knowledge extraction and storage automatically related every top-level concept from one question, even when the relationship was unsupported. In addition, when the course model selected no question-bank items, the application silently substituted recent candidates, which could make the final quiz unrelated to the planned course. Linked draft knowledge pages could also be included in course context before review.

The most relevant implementation paths are `integrations/ai_enricher.py` (question analysis, explanation and reflection prompts, knowledge extraction), `integrations/pedagogy.py` (shared cognitive objectives and source-grounding rules), `integrations/knowledge.py` (knowledge-page relationships), `integrations/course_builder.py` (blueprint, lesson writing and quiz selection), `integrations/learning_content.py` (study-guide/lesson material entry point), `public/js/course_builder.js` (depth selector), and the existing tests under `tests/`.

## Canonical learning depths

The labels describe what the learner should be able to do. They are not word-count, lesson-count, complexity, or verbosity settings.

### MAIS — recognition and understanding

The learner should explain the central concept in clear language, recognize it in a concrete situation, identify defining characteristics, and distinguish it from a nearby concept. Use only the terminology and examples that establish a reliable foundation.

### 180 — application and reasoning

The learner should identify relevant evidence in a new problem, choose and apply the appropriate rule or concept, justify a decision, reject alternatives for supported reasons, and transfer the reasoning to a similar but non-identical situation.

### 360 — foundations, boundaries, and critical understanding

Where relevant, the learner should understand why a rule or concept works, its premises and evidence, limitations, exceptions, boundary cases, competing interpretations, and meaningful relationships to other concepts. Depth is intellectual, not textual; irrelevant dimensions should be omitted.

All three objectives use adaptive structures. No universal set of lesson sections is required. The same concept may call for a worked calculation, a comparison, a proof, an interpretation, a counterexample, or a concise explanation, depending on the subject and learning objective.

## Question-to-learning workflow

1. **Analyze the question and evidence.** Separate the tested competency from metadata, identify what the stem, alternatives, supporting text, answer key, and teacher commentary actually establish, and flag a pending key or a question that appears ambiguous, defective, or outdated. A registered key is evidence to consider, not an unquestionable authority.
2. **Teach the concept.** Explain the knowledge that makes the answer possible, rather than merely repeating the answer. Distinguish answer justification, concept instruction, and reasoning instruction when that separation helps the learner.
3. **Explain alternatives responsibly.** Explain a correct choice from the evidence available. Explain an incorrect alternative only when the item and its sources support a specific error or misconception. Do not infer a learner's mental model solely from an incorrect option; say when the reason cannot be inferred reliably. Preserve the existing contract that incorrect-option feedback must not reveal the correct answer prematurely.
4. **Reconstruct reusable knowledge.** Create only the central concepts and prerequisites that are needed. Use the existing parent/related links only for real, defensible relationships; co-occurrence in one question is not itself a relationship. Newly AI-generated knowledge remains a draft until human review/publication.
5. **Plan a course.** Sequence concepts by genuine prerequisite and instructional dependency. Determine course size from scope and learning needs, not from MAIS/180/360. The existing schema ceilings are technical safeguards only. Select quiz items only when the course plan identifies them as relevant; do not silently fill an empty selection with unrelated candidates.
6. **Write cumulative lessons.** Use the current lesson objective, complete syllabus, prior lesson summaries, and reviewed supporting knowledge to advance rather than repeat. Examples, calculations, warnings, and theoretical detail are included when they serve the objective. The lesson contract must not reward unnecessary length.
7. **Assess and respond.** Connect retrieval practice to the taught competency. Use question evidence and teacher instructions to give actionable, respectful feedback. Distinguish open-ended reflections from keyed answers, identify what is actually demonstrated by a learner's response, and avoid attributing one universal misconception to every error.

## Accuracy and source grounding

Use question text, supplied supporting text, teacher material, and reviewed/published knowledge pages as the primary evidence. General domain knowledge may clarify, but must not override evidence or be presented as verification. Do not invent legal provisions, citations, facts, exceptions, or conceptual relationships. State uncertainty or missing evidence plainly. A source-grounding instruction is not an external fact-check: generated claims still require editorial review where accuracy matters, especially for current law, regulation, and contested interpretations.

## Difficulty and depth are separate

Question difficulty, conceptual difficulty, lesson difficulty, course complexity, learning effort, marks, and XP are distinct dimensions. The existing 1–5 question-difficulty rating is not changed by this overhaul. Course depth labels select cognitive objectives and do not predict question difficulty, course size, or reward value.

## Architecture and responsibilities

- **Question enrichment (`ai_enricher.py`):** return structured difficulty/objective/topic metadata and teachable explanations while respecting pending answer keys, existing option contracts, and source uncertainty.
- **Shared pedagogy (`pedagogy.py`):** provide one canonical depth rubric and common accuracy rules to the reusable material adapter and course builder, preventing prompt drift.
- **Knowledge (`knowledge.py` plus extraction prompt):** persist draft pages in the existing schema; preserve direct parent/subconcept structure but do not invent cross-links between unrelated top-level concepts.
- **Course planner (`course_builder.py`):** build an editable progression from a seed or teacher prompt, use only published linked pages as reviewed supporting context, and select only validated/relevant quiz question IDs. Available quiz items now include Athena's stored learning objective, allowing the planner to align practice to lesson objectives and avoid redundant items instead of relying on topical resemblance alone. The existing uniform caps prevent runaway output but do not set depth or required course size.
- **Lesson writer (`course_builder.py`):** respect the chosen cognitive objective and sequence; avoid repetitive narration and unsupported details; use summaries for continuity.
- **Study-guide/lesson generator (`learning_content.py`):** passes depth and methodology through the shared material adapter, so the same cognitive definitions apply without adding a second competing rubric.
- **Assessment/reflection:** retain current LMS quiz and reflection persistence. Reflection generation now receives available question options, registered key state, explanations, and supporting text as evaluation evidence; this improves grounding but is not a formal grading rubric.
- **Human peer review (`review_question_with_feedback`):** distinguish accepted, partially accepted, not accepted, and needs-evidence outcomes; require an evidence summary and explicit limitations; never invent a suggested key when the supplied material cannot resolve the dispute. An inconclusive review has no apply action, and every supported recommendation remains consultative until an authorized human explicitly applies it.
- **Student analytics (`student_analytics.py` and `/meu_aprendizado`):** summarize only the logged-in student's own saved reflection verdicts from the last 90 days, associated with question objectives where available. The view reports observed activity, not quiz scores, competence, or mastery, and does not expose written answers.
- **UI (`public/js/course_builder.js` and `templates/pages/meu_aprendizado.html`):** name course depth choices by learning outcome; label reflection summaries as limited activity signals rather than mastery indicators.

No new DocTypes or migrations are introduced.

## Priorities

- **Critical:** prevent unsupported explanations or false certainty from being required; make the learning depths cognitive objectives; prevent an empty course quiz selection from being replaced with unrelated items. These are corrected in the shared prompts and planner behavior.
- **High:** use consistent depth guidance in course/material generators; remove lesson-length pressure; avoid automatic unsupported concept relationships; ensure linked knowledge used as reviewed source context has been published. These are corrected in the implementation.
- **Medium:** strengthen tests for cognitive differentiation, concise lesson acceptance, evidence-gated distractors, and non-arbitrary knowledge relationships; maintain existing API/persistence contracts.
- **Medium:** align quiz items to course lesson objectives, and provide privacy-scoped summaries of a student's own reflection activity. These are implemented using available question metadata and existing reflection records. Quiz selection remains model-mediated, and reflection verdicts are signals rather than validated mastery measures.
- **Medium:** make reviewer disagreement non-binary and evidence-aware while preserving the explicit human apply step. The response contract, adapter normalization, and dialogue UI now surface partial/inconclusive decisions and withhold answer-key application when more evidence is needed.
- **Low / future:** objective-level mastery reporting based on LMS quiz attempts, misconception-specific learner remediation, spaced retrieval, a typed knowledge-dependency graph, model-based semantic deduplication, and separate question depth metadata. These require stronger assessment evidence or broader UI/data behavior and are not represented by the reflection-only dashboard.

## Validation and limitations

Automated tests can validate prompt construction, structured contracts, selection filtering, deterministic link behavior, and preservation of existing LMS workflows. They cannot establish pedagogical success or factual accuracy of live model outputs. No live model generation, production data access, migration, or deployment is part of this change. Before release, run fixture-based generation through all three depth levels using (1) a definition, (2) a calculation/procedure, (3) an interpretive question, (4) an exception/boundary question, (5) plausible distractors, and (6) an ambiguous or defective question. Review whether each output meets its cognitive objective, avoids unsupported claims, uses adaptive structure, and does not merely change length. Human review remains necessary for legal currency, substantive correctness, and real learner outcomes.
