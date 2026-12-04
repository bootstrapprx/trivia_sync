# Athena — avaliação, evidência de aprendizagem e XP

**Edição:** 2.0-draft · **Estado:** política proposta; implementação não demonstrada integralmente.

## 1. O que se avalia

Uma experiência educacional deve produzir evidência da capacidade declarada em seu objetivo. Questões, práticas guiadas, projetos e reflexões são instrumentos, não substitutos da competência. O desenho da avaliação deve considerar pré-requisitos, apoios, condições de execução e rubrica. Uma resposta correta isolada não demonstra necessariamente justificativa, retenção ou transferência.

| Tipo de evidência | Uso |
|---|---|
| Reconhecimento e explicação | Identificar compreensão inicial e distinguir conceitos |
| Resolução guiada | Evidenciar prática de critérios ou procedimento com apoio declarado |
| Aplicação independente | Avaliar escolha e aplicação de estratégia em outro caso |
| Justificativa/derivação | Avaliar fundamento, hipóteses e encadeamento |
| Reflexão | Observar o que a resposta demonstra, reconhecer limites e orientar próxima ação |
| Projeto ou tarefa aberta | Avaliar critérios observáveis em rubrica aprovada |

As tarefas devem corresponder à profundidade e à capacidade pretendida, sem exigir que toda evidência seja produzida por múltipla escolha. Respostas abertas não precisam de distratores fictícios.

## 2. Princípios de feedback e domínio

A correção deve permitir aprender com o erro sem revelar indevidamente a chave antes de nova tentativa. A avaliação de reflexão deve receber o desafio docente, evidência relevante e a resposta do aluno; a avaliação pode ser aberta se a reflexão for defensável ou a evidência insuficiente. O resumo pessoal de reflexões dos últimos 90 dias, descrito no relato atual, registra atividade e vereditos, não domínio.

O domínio é uma conclusão limitada ao objetivo, à rubrica, às condições e às evidências observadas. Não é atributo permanente e universal. Evidência insuficiente resulta em estado pendente ou inconclusivo, não necessariamente fracasso. A IA pode auxiliar avaliação aberta; sem validação confiável, aguardar revisão docente.

## 3. Relação entre avaliação e dificuldade

A dificuldade da questão possui seis dimensões; a dificuldade da oferta de aula possui cinco. As questões obrigatórias e suas notas servem como evidência da demanda avaliativa. Não somar estrelas de aulas e questões nem usar a quantidade de itens como multiplicador. Um item muito acima da demanda ensinada exige revisão de alinhamento.

Estrelas descrevem desafio. O Rating vigente no runtime opera na escala inteira de 1 a 5; o cálculo decimal de 0,00 a 5,00 permanece como candidato em comparação editorial. Nota descreve desempenho sob uma regra de pontuação: o corte atual de 70% no quiz (`passing_percentage = 70`) valida aprovação no quiz nativo, enquanto o limiar candidato de 80% para domínio tem finalidade distinta (evidência de domínio para XP). XP reconhece avanço validado. Não confundir profundidade ou esforço com domínio.

## 4. Política proposta de recompensa

A política detalhada está em [LESSON_DIFFICULTY_XP.md](LESSON_DIFFICULTY_XP.md). Seus princípios são:

- orçamento publicado e versionado por oferta, inicialmente entre 20 e 100 XP;
- prática validada até 30% do orçamento, domínio até 100% (inclui prática);
- mesma competência, quando editorialmente equivalente entre ofertas, compartilha o maior alvo validado; não há triplo prêmio automático por MAIS, 180 e 360;
- novas tentativas não reduzem a recompensa disponível; repetição do mesmo marco não gera crédito adicional;
- abertura, tempo de tela, velocidade, assinatura ou plataforma não geram multiplicadores; nenhum contador falso ou perda por ausência;
- quem demonstra domínio diretamente em oferta mais exigente pode receber o orçamento correspondente sem passar pelas anteriores;
- mudanças de política não reescrevem histórico nem produzem créditos retroativos sem evidência nova.

A identidade estável e a equivalência editorial dos objetivos são pré-condições do complemento entre ofertas. Não usar somente o assunto ou a família conceitual como chave de deduplicação. Se uma prática ou questão já recompensa XP, reconciliar com orçamento antes de ativar a política de aula.

## 5. Evidência mínima e autoridade

Contrato conceitual a mapear aos registros existentes: aluno autenticado, objetivo e revisão, oferta/versão, tentativa e evidência identificável, rubrica e versão, critérios atingidos, apoios, estado e validador, data, política publicada. Registrar eventos de crédito com referência à evidência, idempotência e razão.

O frontend envia respostas e apresenta estado canônico. O servidor decide validade e crédito com base em evidência verificável. Não aceitar valor de XP ou estado de domínio escolhido pelo cliente. Quando houver correção editorial de uma evidência, preservar evento e razão, aplicar política explícita de ajuste; não subtrair automaticamente XP por erro de infraestrutura ou revisão silenciosa.

## 6. Avaliar a política com alunos

Acompanhar domínio, transferência para casos novos, retorno voluntário, clareza relatada e apoios usados. Separar abandono, esforço e falta de avaliação. Observar efeitos indesejados: escolha exclusivamente por XP, divisão artificial de objetivos, prática mecânica ou avaliação injusta. Tempo de tela, volume de XP e número de conclusões não comprovam aprendizagem.

Os pesos, tetos, limiares e recompensas são decisões de produto a validar, não constantes científicas. A ativação deve preservar políticas já anunciadas e depende de confirmação dos fluxos atuais de pontuação e armazenamento.
