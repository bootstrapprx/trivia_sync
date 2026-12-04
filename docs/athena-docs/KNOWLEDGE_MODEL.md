# Athena — conhecimento reutilizável e identidade de competências

**Edição:** 2.0-draft · **Estado:** modelo conceitual; extensões explicitamente propostas

## 1. Conceito não é competência

Um assunto classifica; um conceito representa conhecimento; um objetivo declara uma ação observável sobre esse conhecimento. Por exemplo, “porcentagens sucessivas” é assunto/conceito; “calcular e justificar a variação acumulada considerando a base de cada taxa” é objetivo. Uma aula é uma oferta de aprendizagem; uma questão é uma tarefa avaliativa; uma evidência é o resultado observado.

O mesmo conceito pode sustentar diferentes objetivos. Objetivos relacionados não são necessariamente equivalentes. Não inferir domínio de todos os objetivos associados a um conceito a partir de um único acerto.

## 2. Extração e relações

O relato atual de `knowledge.py` descreve extração de conceitos como páginas em rascunho, com possibilidade de abstenção. Para cada conceito relacionado, exigir conexão e papel instrucional claros:

| Papel relativo ao conceito central | Semântica |
|---|---|
| Componente | Parte constitutiva; única relação que estabelece pai na criação relatada |
| Pré-requisito | Conhecimento necessário para compreender ou aplicar o central |
| Conceito de apoio | Explica, contextualiza, contrasta ou facilita a compreensão |
| Extensão | Amplia o escopo ou explora aplicações/fundamentos adicionais |

As relações não hierárquicas usam a tabela existente segundo o relato; a justificativa acompanha a explicação. Não assumir que o tipo relacional já é persistido como enum independente. Não transformar toda associação em parentesco. Não inferir relação a partir de slug ou proximidade textual.

Páginas publicadas podem fornecer contexto e têm proteção contra alterações automáticas de links. Uma extração vazia é legítima quando a fonte não sustenta conhecimento reutilizável; registrar a limitação. Um item ambíguo pode sustentar conceitos independentes da sua resposta. Notas e saídas anteriores de Athena não são validação independente.

## 3. Proveniência (contrato proposto)

Para cada conhecimento ou material derivado, preservar, conforme o suporte existente, referência à origem, versão ou hash do conteúdo, trecho/localização relevante, escopo temporal, limitações, objetivo associado, relações justificadas e aprovação editorial. Um material derivado deve permitir reconstruir por que determinada informação foi considerada suficiente. Hash prova identidade de conteúdo, não sua verdade.

Distinguir fonte primária, contexto publicado, comentário docente e hipótese do modelo. Se uma fonte é alterada, sinalizar necessidade de reavaliação de derivados pertinentes; não editar materiais publicados silenciosamente. Evitar propagar conteúdo não confirmado por reutilização circular.

## 4. Identidade persistente do objetivo (proposta)

A chave editorial estável deve sobreviver à reformulação textual, troca de formato, aplicação e versão da oferta. Ela é usada para relacionar questões, conceitos, cursos, práticas e evidências, além de possibilitar complementos de XP quando o objetivo é realmente compartilhado.

| Entidade conceitual | Informações mínimas |
|---|---|
| Objective family | Núcleo conceitual comum e escopo geral |
| Learning objective | ID estável, ação observável, conteúdo/condições, critério de equivalência, estado |
| Objective revision | Versão, formulação, critérios de sucesso, pré-requisitos e motivo da alteração |
| Learning offer | Objetivo/revisão, profundidade, abordagem, atividades, rubrica e versão |
| Evidence | Aluno, oferta, tentativa, resultado, critérios, fonte e validador |

A família é uma proposta de organização, não chave automática de XP. No runtime atual, o tema (`Trivia Course Theme`) agrupa cursos nas diferentes profundidades (`mais`, `180`, `360`), mas compartilhar tema não torna objetivos equivalentes. A equivalência entre objetivos exige comparar a capacidade pretendida e os critérios avaliados; quando há capacidades materialmente distintas, registrar objetivos distintos e relações explícitas. Não usar apenas similaridade textual para fundir objetivos. Alterações semânticas relevantes exigem nova revisão ou novo objetivo, com justificativa. Não criar objetivos artificiais para multiplicar recompensas.

O modelo deve ser reconciliado com registros existentes antes de criar DocTypes. A ausência de uma entidade com este nome não implica ausência de identidade equivalente. Não migrar chaves ou fundir histórico sem plano, validação de equivalências e auditoria.

## 5. Dependências e reutilização

Uma sequência curricular deve explicitar dependências instrucionais quando pertinentes. Dependências circulares impossíveis de satisfazer precisam de revisão; relações de apoio e extensão não são automaticamente dependências obrigatórias. O aluno não precisa percorrer todos os níveis para demonstrar competência.

Conhecimento publicado pode ser reutilizado em nova oferta, desde que escopo, versão, fonte e objetivo permaneçam adequados. Reutilização não elimina a necessidade de verificar a evidência da questão atual. O objetivo do grafo é apoiar escolhas pedagógicas, não impor uma taxonomia universal.

## 6. Critérios de aceitação propostos

- Uma associação não se torna hierarquia sem razão constitutiva.
- Uma fonte insuficiente pode gerar zero conceitos.
- Uma página publicada não tem seus links modificados automaticamente pelo extrator.
- É possível distinguir a fonte de um conceito da explicação derivada.
- Uma revisão cosmética mantém identidade; mudança material exige decisão explícita.
- A equivalência entre ofertas é editorialmente verificável; a mesma chave não implica domínio de critérios mais exigentes sem nova evidência.

A persistência integral desses contratos permanece por verificar no repositório atual.
