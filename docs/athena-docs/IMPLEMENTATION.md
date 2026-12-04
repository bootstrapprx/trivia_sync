# Athena — implementação e fronteiras de verificação

**Edição:** 2.0-draft · **Base:** relato *Athena Pedagogical Methodology*, diagnóstico inicial em `6903c1f`  
**Estado:** mapeamento documental; não é auditoria independente do código ou produção.

## 1. Componentes relatados no `trivia_sync`

| Componente | Responsabilidade descrita |
|---|---|
| `ai_enricher.py` | Montar evidência da questão; distinguir assunto e competência; confrontar chave; enriquecer explicações |
| Adaptadores de explicação/geração | Estados supported, ambiguous, insufficient; retenção de feedback vinculado à chave e alerta; restrições normativas |
| `knowledge.py` | Extrair conceitos em rascunho, relações instrucionais e possibilidade de abstenção; proteção de links publicados |
| `course_builder.py` | Planejar e escrever a partir de evidência compartilhada; objetivos, seleção de quiz, continuidade, checkpoints e materialização |
| `pedagogy.py` | Orientação canônica de objetivos, profundidade, raciocínio e evidência |
| `learning_content.py` | Guias e aulas independentes; apoio e objetivos disponíveis; exclusão de chaves e detecção de desatualização |
| `Trivia Methodology` | Orientação editorial de abordagem/foco dentro dos objetivos e regras canônicas |
| Revisão e reflexão | Revisão humana por papéis; adjudicação editorial; reflexão do aluno e resumo de atividade/vereditos |

O documento relata preservação de tratamento de chave pendente, aprovação por papéis, páginas de conhecimento em rascunho, jobs duráveis, definições de profundidade e versões aprovadas. Não atribuir a esses módulos APIs, campos ou relações não documentados.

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

## 3. Sequência recomendada de trabalho incremental

**P0 — Coerência documental e inventário de contratos.** Localizar as políticas de estrelas, estados de aprovação, chaves de objetivo, permissões, relações, APIs e XP realmente existentes. Distinguir contratos vigentes e propostas desta edição. Resolver divergências por ADR/decisão editorial antes de migrar. Não criar DocTypes somente por coincidência de nomes.

**P1 — Evidência e proveniência.** Conferir identidade persistente de objetivo, versões, fontes e sua preservação em materiais. Mapear dados existentes; acrescentar estrutura apenas onde for demonstrada lacuna. Proteger informação publicada e preservar o histórico.

**P1 — Experiência e regressão.** Executar protocolo de avaliação em ambiente isolado com fixtures sintéticas, adaptadores reais e interface LMS; conferir atividade antes do feedback, chave pendente, retenção de explicações, quiz, renderização e continuidade. Adicionar verificadores determinísticos quando a regra puder ser verificada com segurança (cálculo, ID, contrato); não confundir checagem de trecho com prova semântica.

**P1 — Política de recompensa.** Verificar se a classificação decimal existe e se a política de XP pode ser ativada sem dupla contagem. Só integrar após identidade de objetivo, rubricas e critérios claros, e testes de transação e concorrência. Não alterar recompensas existentes por recalibração silenciosa.

## 4. Critério de encerramento

Para cada mudança, registrar referência de commit, contrato/estado anterior, teste executado, evidência, resultado, limitação e decisão. Testes sintéticos de geração não demonstram integração de banco ou eficácia pedagógica. Um campo previsto em documentação não comprova presença no schema. Uma validação estrutural não garante ausência de erro factual.

Nenhuma inspeção do repositório, execução Frappe, conexão com produção ou alteração de dados foi realizada nesta edição documental. Somente o código de referência isolado pode ser verificado localmente conforme o relatório em `reference/`.
