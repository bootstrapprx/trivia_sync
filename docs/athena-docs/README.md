# A.T.H.E.N.A. — documentação pedagógica

**Advanced Technology for Holistic Education and Normative Alignment**  
**Edição documental:** 2026-12-04 · 2.0-draft  
**Idioma:** português do Brasil · identificadores técnicos em inglês

Athena é a camada de engenharia pedagógica do ecossistema educacional: reconstrói o conhecimento necessário a uma questão, ensina esse conhecimento e organiza formas de demonstrar a aprendizagem. A documentação foi reorganizada a partir dos quatro textos fundadores e do relato mais recente de metodologia e implementação.

## Ordem de leitura

| Documento | Responsabilidade | Estado nesta edição |
|---|---|---|
| [ATHENA_CANON.md](ATHENA_CANON.md) | Identidade, princípios e fronteiras de autoridade | Proposta canônica consolidada |
| [DIOSCURI.md](DIOSCURI.md) | Três profundidades e desenho de experiências | Metodologia revisada |
| [QUESTION_REVIEW.md](QUESTION_REVIEW.md) | Análise, correção e governança editorial | Especificação revisada |
| [KNOWLEDGE_MODEL.md](KNOWLEDGE_MODEL.md) | Conceitos, objetivos, relações e proveniência | Contrato conceitual; extensões propostas |
| [COURSE_ENGINEERING.md](COURSE_ENGINEERING.md) | Engenharia reversa e progressão curricular | Especificação consolidada |
| [QUESTION_ENGINEERING.md](QUESTION_ENGINEERING.md) | Engenharia direta, matriz, autoria e revisão de avaliações | Contrato e operação do piloto no Desk, com homologação pendente |
| [ASSESSMENT_AND_XP.md](ASSESSMENT_AND_XP.md) | Avaliação, evidência, domínio e recompensa | Política proposta; não atesta implementação |
| [QUESTION_DIFFICULTY.md](QUESTION_DIFFICULTY.md) | Algoritmo de dificuldade de questões | Revisão candidata 2.0 |
| [LESSON_DIFFICULTY_XP.md](LESSON_DIFFICULTY_XP.md) | Algoritmo de dificuldade de aulas e XP | Revisão candidata 0.2 |
| [IMPLEMENTATION.md](IMPLEMENTATION.md) | Comportamento confirmado no código, lacunas e decisões do piloto | Consolidado nesta revisão |
| [EVALUATION_PROTOCOL.md](EVALUATION_PROTOCOL.md) | Testes, rubricas e evidências de aceitação | Protocolo proposto |
| [audits/PEDAGOGICAL_AUDIT_6903c1f.md](audits/PEDAGOGICAL_AUDIT_6903c1f.md) | Registro histórico do diagnóstico e dos resultados relatados | Histórico |
| [CHANGELOG.md](CHANGELOG.md) | Decisões editoriais, divergências e migração dos textos | Registro desta revisão |
| [reference/README.md](reference/README.md) | Código de referência e autotestes | Executável isoladamente; não integrado |

## Convenções de autoridade

- **Princípio**: orientação institucional consolidada nesta edição; a ratificação final pertence ao responsável pelo produto.
- **Contrato proposto**: comportamento desejado, sujeito à confirmação e à implementação; não é descrição do runtime.
- **Relatado**: comportamento descrito no documento *Athena Pedagogical Methodology*, sem nova inspeção independente do repositório.
- **Verificado localmente**: teste ou inspeção efetivamente realizado com resultado registrado em `IMPLEMENTATION.md`. A homologação Frappe LMS tem evidência própria.
- **Pendente**: evidência insuficiente para declarar a funcionalidade concluída.

Em caso de conflito, o cânone orienta a intenção pedagógica; o documento especializado define o contrato do seu domínio; o registro de implementação descreve o estado observado/relatado. Uma política proposta não substitui automaticamente uma política já publicada para alunos. Divergências devem gerar decisão versionada, não ajustes silenciosos.

## Escopo e uso

Para operar o piloto de engenharia direta, use [Integração incremental no Frappe Desk](QUESTION_ENGINEERING.md#12-integração-incremental-no-frappe-desk). O [registro da implementação](IMPLEMENTATION.md) identifica o código de integração, os DocTypes efetivos, os limites do piloto e a verificação pendente.
