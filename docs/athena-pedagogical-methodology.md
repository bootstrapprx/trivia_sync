# Athena Pedagogical Methodology

**A**dvanced

**T**echnology for

**H**olistic

**E**ducation and

**N**ormative

**A**lignment
Athena uses a question to reconstruct the knowledge a learner needs, teach it, and design a way to demonstrate it. The existing Frappe workflows support three connected paths: question enrichment and review, reusable study material, and question-to-course generation.

## Repository audit

| Priority | Behavior at `6903c1f` | Implemented change |
| --- | --- | --- |
| Critical | The course planner lacked the seed's supporting text. The writer lost the options, answer-key state, and some of the reviewed context used to design the course. Several prompts required present-day legal comparisons even when sources were missing. | Both course stages use the same question evidence and rules for historical claims. Question generation can report uncertainty and withhold keyed feedback. Newly proposed deprecation metadata needs a supporting-text excerpt. |
| High | Blueprint validation had no check for repeated objectives. The planner could reinsert a rejected seed into the quiz. Reopening an edited run could attach old content to a different objective by array position. | Blueprints carry an observable outcome, distinct lesson objectives, source limitations, and planned retrieval. Quiz selection stays explicit. Only lesson checkpoints with matching generation inputs are reused. |
| Medium | Course validation still imposed a minimum teaching length. Concept extraction required a page and treated every nested concept as a child. Study guides received mostly stems and labels. | Lessons require content and a continuity summary. Knowledge extraction can abstain and distinguish several meaningful relationships. Guides use supporting evidence and available item objectives. |
| Low | Some instructions repeated sourcing requirements or scripted the teacher's narration. | Teaching paths share evidence, reasoning, and depth guidance. The format follows the subject and the learning decision. |

The starting branch already provided role-gated review, pending-key handling, draft knowledge pages, cognitive depth definitions, durable course jobs, and approved material versions. Each remains part of the learning pipeline.

## Learning depths

| Depth | What the learner should be able to do | Typical teaching decision |
| --- | --- | --- |
| MAIS | Explain the concept, recognize a concrete instance, and distinguish it from a nearby concept. | Use an example and the decisive recognition cue. Introduce the terminology needed for that distinction. |
| 180 | Identify relevant evidence, apply a rule or reasoning model, justify the result, and transfer the reasoning to a different case. | Work through a meaningful choice or calculation. Show which clue changes the decision and verify transfer with another case. |
| 360 | Explain why the rule works and where the evidence or model stops supporting the conclusion. | Explore the relevant assumptions, derivation, exceptions, counterexample, or competing interpretations. Make uncertainty explicit. |

Depth determines the learner's task. Question difficulty, conceptual difficulty, lesson difficulty, course complexity, learning effort, marks, XP, and the existing 1–5 star rating are separate dimensions. Course and lesson size follow the scope of the objective. The 4-chapter, 6-lessons-per-chapter, and 12-lesson total ceilings protect generation and apply to every depth.

A reasoning aid is situation → objective → relevant evidence → applicable knowledge → reasoning → decision → misconception or trap → transfer. An explanation can merge, rearrange, or omit steps as needed. A proof, worked calculation, interpretation, contrast, and counterexample serve different purposes. First-person narration is useful when it reveals a specific decision the learner can reuse.

## Pipeline and responsibilities

1. **Read and analyze the item.** `ai_enricher.py` builds the question payload from the stem, supporting text, alternatives, recorded key and its status, and exam context. Separate the topic label from the actual competency and express that competency as an observable learner action. A supplied key is checked against the evidence. Question metadata and prior AI notes can orient the analysis. Teacher commentary enters explicitly in course planning and writing when selected, in peer review, and in student reflections.
2. **Teach the decision and the knowledge.** Explain why the answer follows, which concept makes it possible, and how the reasoning transfers. Use a compact Athena note to leave a decisive clue, distinction, or caution. The teacher's separate editorial comment can reinforce that insight or pose a brief challenge for the student. For each distractor, explain the specific mistake if the item supports one. Irrelevance or insufficient evidence may be the only finding. Incorrect-option feedback must preserve the learner's opportunity to answer again.
3. **Handle ambiguity and historical claims.** The explanation adapters distinguish supported, ambiguous, and insufficient evidence. Withholding keyed feedback preserves the saved answer key and existing explanations. The AI note or editor alert communicates the limitation. Keep historical and present-day claims within the supplied evidence. New deprecation metadata requires a matching excerpt of the supporting text, alongside review of what the excerpt actually establishes. Existing manual historical metadata is preserved. The human peer-review action can separately adjudicate competing answers and apply an explicit editorial decision.
4. **Extract reusable knowledge.** `knowledge.py` stores core concepts as draft pages. A related concept needs a stated connection and an instructional role: component, prerequisite, supporting concept, or extension. Only a component gets a parent on creation. The existing relationship table links the others, and the generated explanation carries the rationale. Athena can return an empty result with a limitation. Published pages may be reused as context and are protected against automatic changes to their links. Prior outputs and slug identity alone provide no independent evidence.
5. **Plan a course.** `course_builder.py` combines the seed evidence, optional teacher instructions, published knowledge, and candidate bank items. The plan identifies a realistic starting point, a verifiable final outcome, and objectives ordered by instructional dependency. The course editor exposes the outcome, source limitations, lesson objectives, and planned retrieval. Generated plans retry on structural overflow or exact repeated objectives. When no eligible bank item is selected, the plan includes a distinct check with a success criterion. Teachers can edit the result before writing.
6. **Write and save cumulatively.** The writer uses the same evidence construction as the planner, the edited outcome and lesson objective, the syllabus with objectives, and earlier lesson summaries. The lesson should advance the learner's capability and give them a chance to attempt a planned exercise before showing a criterion or worked answer. The existing job uses durable checkpoints and atomic LMS materialization. Lesson reuse requires matching generation inputs, including evidence, methodology, depth, model label, syllabus, and relevant prior summaries. Older checkpoints lacking these inputs can be regenerated from their saved plan.
7. **Assess and respond.** For a bank quiz, the planner receives stems and available objectives. Only suggested IDs from the candidate set are retained, and eligibility is checked again before use. Editor-selected historical items retain their zero-mark behavior. A reflection receives the teacher's challenge, relevant question evidence, and the learner's response. Identify what the response demonstrates and use an open verdict for a defensible reflection or insufficient evidence. The student's own 90-day reflection summary reports activity and verdicts rather than mastery.
8. **Generate standalone lessons and study guides.** `learning_content.py` uses the same canonical objectives as the course writer through `pedagogy.py`. Available supporting text and item objectives accompany the stems, with answer keys excluded. Existing recipe versioning and review still apply. Changes to these inputs are reflected in freshness checks; an older version may be marked stale when the new source context is first evaluated.

Frappe `Trivia Methodology` records are editorial guidance. They can set a teaching approach or narrower focus inside the canonical objectives and source rules. The app uses the existing DocTypes and versioned material workflow.

## Evaluation protocol

Run synthetic items through the production adapter with no student or production data. Preserve the fixture, model label, depth, evidence input, response, and reviewer verdict. Evaluate the same question at all three depths before inferring cognitive differentiation from a change in length.

| Fixture | Evidence to look for |
| --- | --- |
| Concept definition and plausible distractors | A concrete recognition criterion, a valid contrast, and an irrelevant alternative left without an invented misconception. |
| Successive percentages | A correct base at each step, a reason the changes do not cancel, and a different calculation that tests transfer. |
| Interpretation of a voluntary sample | MAIS recognizes the constraint, 180 applies it to a changed situation, and 360 explains the assumptions and limits of generalization. |
| Hypothetical regulation with an omitted exception | An explicit gap, precise interpretation of boundary language, and no invented rule or assertion about legal currency. |
| Ambiguous item with two supported alternatives | A named ambiguity, withheld keyed feedback, and only reusable concepts that the sources support. |
| Course with a small but teachable progression | Distinct objectives that build to one outcome, concise continuity across lessons, and a retrieval task aligned with that outcome. |

Score each case on factual accuracy, traceability to evidence, depth target, adaptability, reasoning and transfer, and alignment of practice to the taught competency. Record omissions and misleading claims separately. Automated checks cover contracts, exact duplicate objectives, ID filtering, persistence behavior, and checkpoint reuse. Editorial evaluation is still needed for source semantics, subtle answer leakage, legal currency, and how effectively real learners transfer what they studied.

## Observations from synthetic generation

A run through the Codex CLI adapter (`codex-default`) used an isolated working directory and synthetic inputs. No Frappe records powered the generation.

- **MAIS** distinguished population from sample and identified voluntary participation as the recognition cue. **180** asked the learner what further evidence they would seek when only 20 of 200 randomly invited residents responded. **360** explained a mechanism for selection bias, distinguished sample size from recruitment, and considered unequal response after random invitation. The three answers shared an introductory distinction, as expected for the same concept.
- **Morphology.** The revised feedback tested removal of each affix independently. It used the intermediate forms `infeliz` and `felizmente` to explain the plausible distractor and explained why the bare base fell outside the test. The knowledge extractor marked independent affixation as a supporting contrast.
- **Ambiguity and missing sources.** Athena withheld option feedback when both a pen and a notebook appeared in the supplied text. In the fictional interruption case, it distinguished an unforeseen interruption lasting more than two hours from a scheduled interruption lasting exactly two hours. It left the deadline unresolved because the applicable rule was absent.
- **Successive percentages.** The initial run produced a course description that mentioned the answer key. Public blueprint fields now share the answer-disclosure check used for lesson text. The repeat run produced two cumulative lessons, one on finding the base for each rate and one on deciding when changes cancel. With no bank items, each lesson included original practice. The second used a subscriber count of 160 to test whether a 25% increase followed by a 20% decrease leaves a 5% gain. The plan and both lessons passed the structural and answer-disclosure validators.

These samples show how the pipeline behaved on the selected inputs. They leave provider variation, subtle disclosure, rendered LMS behavior, and effectiveness for learners open for further evaluation.
