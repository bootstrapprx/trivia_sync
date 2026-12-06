# Athena — Engenharia de questões a partir de conhecimento e cursos

**Edição:** 1.0 · 2026-12-04

**Estado:** contrato normativo e primeiro recorte implementado para homologação

**Escopo:** autoria de questões, composição de avaliações e contextualização por intenção avaliativa  
**Documentos superiores e complementares:** `ATHENA_CANON.md`, `DIOSCURI.md`, `KNOWLEDGE_MODEL.md`, `COURSE_ENGINEERING.md`, `QUESTION_REVIEW.md`, `QUESTION_DIFFICULTY.md`, `ASSESSMENT_AND_XP.md`, `EVALUATION_PROTOCOL.md`.  
**Referências de produto:** `trivia-universo-v0.2` (`MODELO-CONCURSO.md`, `SPEC.md`, `_shared/GUARDRAILS.md`, `orgao/`, `personagens/a-banca/`) e base de integração `trivia_sync` `4c0716b`. O [registro da implementação](IMPLEMENTATION.md) acompanha o recorte do piloto e a homologação.

## 1. Propósito e princípio fundamental

Athena deve operar nos dois sentidos da engenharia pedagógica:

- **Engenharia reversa:** questão → competência requerida → conhecimentos e dependências → experiência de aprendizagem.
- **Engenharia direta:** conhecimento e/ou experiência de aprendizagem → competência a verificar → evidência esperada → projeto de avaliação → questão → revisão e publicação.

A questão não é uma paráfrase do material didático. É um instrumento projetado para observar uma capacidade. O curso não é uma fonte infalível; o knowledge não é uma lista de fatos automaticamente autorizados; a resposta gerada não é validação independente de si mesma.

**O conhecimento delimita o que pode ser perguntado. O objetivo determina o que deve ser demonstrado. A intenção avaliativa orienta como perguntar. A evidência sustenta a resposta.**

Uma pergunta pode gerar muitos cursos; um conceito pode gerar muitas questões; um curso pode sustentar avaliações distintas. As operações não são bijetivas. Não exigir a recuperação do enunciado original para validar o ciclo.

## 2. Invariantes

1. Não confeccionar um item sem finalidade avaliativa explicitada, mesmo quando a solicitação inicial informa apenas um tema. Athena pode propor objetivos para revisão, sem inventar identidade persistente ou declarar equivalência automática.
2. A tarefa deve exigir a ação pretendida; associação lexical ou memorização da frase da aula não substitui aplicação ou investigação.
3. Profundidade Dioscuri, dificuldade, formato, estilo, finalidade, evidência e pontuação são dimensões independentes.
4. Questões autorais geradas não são questões oficiais. Não inventar banca, órgão, ano, concurso, fonte, licença ou atribuição.
5. Todo fato decisivo deve ser sustentado no recorte declarado. Material aprovado pode fornecer contexto, mas publicação não prova verdade nem vigência. Evidência ausente, contraditória ou insuficiente exige abstenção ou devolução.
6. Uma questão inválida não será tornada válida por aumentar sua dificuldade, por trocar a chave, por votação de personas ou por lhe dar zero pontos em avaliação ativa.
7. O modo clássico é completo. Personagens, narrativa, voz e jogo não alteram chave, conteúdo essencial, elegibilidade, nota ou recompensa. Auxílios podem mudar as condições de evidência, que devem ser registradas conforme a política da avaliação.
8. A aprovação do curso ou do knowledge não aprova automaticamente suas questões derivadas. A aprovação de uma questão não aprova suas variantes.
9. Separar resposta de autoria (privada) de payload de aluno. Não revelar gabarito, raciocínio resolutivo ou metadado equivalente antes do momento autorizado.
10. Não inferir aprovação futura em concurso, intenção real não documentada ou domínio integral do aluno a partir de um item isolado.

## 3. Fontes de geração e modalidades

| Modo | Entrada | Restrição central |
|---|---|---|
| Knowledge → questão | Página/conceito, revisão, relações relevantes e fontes | Selecionar ou propor objetivo observável; não presumir que toda relação é pré-requisito ou que toda extensão integra o escopo. |
| Aula → questão | Aula/oferta, objetivo, profundidade, atividade e versão | Verificar o que foi realmente ensinado ou declarado como pré-requisito; não avaliar conteúdo presente apenas em narrativa opcional. |
| Curso → avaliação | Curso, objetivos, ementa, dependências, versões das aulas e resultado final | Elaborar matriz de cobertura e distinguir avaliação formativa, cumulativa e somativa. Não usar apenas título/descrição. |
| Concurso → avaliação contextualizada | Knowledge/curso + edital, cargo e perfis curados, quando disponíveis | Restringir aos elementos documentados; separar fatos, hipótese editorial e exercício ilustrativo. |
| Questão → variantes | Item de origem, conhecimento, objetivo, fonte e política de reutilização | Não copiar formulações protegidas ou confundir variantes com provas independentes de transferência. |

Em todos os modos, aceitar conjunto misto de fontes apenas quando suas relações forem justificadas. Selecionar o mínimo necessário de material. Para autoria a partir de material em rascunho, gerar apenas rascunhos identificados como dependentes de revisão; publicação requer resolver a autoridade e suficiência das fontes. Para novos itens destinados ao catálogo do aluno, preferir revisões editoriais aprovadas e fontes verificáveis.

Distinguir três camadas de insumo: (a) evidência factual/normativa; (b) contexto pedagógico e objetivos; (c) contexto avaliativo e de apresentação. Uma orientação de persona, uma descrição comercial ou um gabarito prévio não substitui (a).

## 4. Finalidade profissional e intenção avaliativa

### 4.1 O Órgão

O personagem representa a origem da necessidade, não uma autoridade factual nem um autor de questões. Sua pergunta é: **qual capacidade precisa ser demonstrada?**

Em curso genérico, a finalidade vem dos objetivos de aprendizagem. Não é obrigatório ter um órgão, concurso ou banca real. Em cenário profissional ilustrativo, registrar a natureza hipotética. Em concurso identificado, partir de atribuições, requisitos e edital; considerar prioridades institucionais documentadas como contexto, não como prova de intenção privada.

Remuneração, vagas, atratividade, histórico, mudanças de gestão e regime são sinais contextuais, não justificativas automáticas de complexidade ou perfis cognitivos. Não inferir capacidade individual pela remuneração ou pelo cargo.

### 4.2 A Banca

A personagem representa a tradução da necessidade em instrumento de avaliação. Sua pergunta é: **qual tarefa produzirá a evidência pretendida nas condições disponíveis?**

A Athena deve separar objetivo, construto, evidência esperada, estratégia de avaliação, formato, demanda e regra de pontuação. Um item bem construído pode fornecer evidência de uma capacidade pertinente ao cargo, mas não provar que um candidato é apto para todo o trabalho.

A Banca é arquétipo genérico. Um Perfil de Banca real é dado curado e versionado, não instrução de imitação. Fatos sobre uma organizadora real ficam na camada analítica neutra. É permitido usar características formais documentadas (por exemplo, número de alternativas ou formato certo/errado); não atribuir autoria, reproduzir itens sem autorização, caricaturar a organizadora nem anunciar previsões. Se perfil ausente, oferecer avaliação genérica/ilustrativa com limitação explícita.

### 4.3 Leitura de intenção e autoridade

Para contexto real, registrar o trecho do edital/atribuições associado à capacidade, fonte, data, versão/recorte e, quando aplicável, hipótese de tendência com rótulo, evidência E0–E3, comparabilidade A–D e mudança de regime, conforme `MODELO-CONCURSO.md`. A intensidade de sinais não substitui validade do item. O Mapa de Intenção não prova motivos internos da instituição. Nenhuma hipótese sem fonte entra como fato; nenhuma hipótese de frequência torna um item factual e normativamente correto.

O modelo estatístico de tendências e o Índice de Maratona são propostas próprias da camada de concurso; não implementar seus limiares como fatos validados nem usá-los como classificadores de dificuldade individual.

### 4.4 Perspectivas pedagógicas (não requisitos de agentes independentes)

| Perspectiva | Pergunta de autoria ou revisão | Limite |
|---|---|---|
| Órgão | Que capacidade interessa neste contexto? | Sem fingir representar instituição real. |
| Banca | Que tarefa observa essa capacidade? | Sem pegadinha gratuita ou promessa de incidência. |
| Prof. Quórum | Qual fundamento sustenta a solução e a transferência? | Não substituir a fonte nem adjudicação docente. |
| Júlia | Quais interpretações razoáveis, dúvidas e apoios precisam ser considerados? | Não presumir que todo aluno pensa da mesma forma. |
| Beto | Que erros plausíveis poderiam gerar respostas alternativas? | Erro hipotético, não diagnóstico; palpite errado deve ser rotulado e corrigido no momento permitido. |
| Hexa | Como comunicar o progresso já validado? | Não participa do gabarito, dificuldade ou autoridade de crédito. |

Estas são perspectivas lógicas coordenadas por Athena. Podem ser implementadas como etapas, critérios ou papéis de revisão; não obrigam agentes autônomos nem múltiplas chamadas ao modelo. No modo clássico, não é necessário mostrar os personagens. As regras de `GUARDRAILS.md` prevalecem sobre sua voz; explicações e dicas não podem vazar a chave. Atores fictícios não são avaliadores humanos independentes.

## 5. As onze cartas: taxonomia para autoria

Preservar a identidade narrativa do baralho definido em `MODELO-CONCURSO.md`, distinguindo estratégias de item, formas de evidência, modificadores e decisões de composição/política. A classificação abaixo é proposta de normalização para a autoria, não alteração dos IDs existentes.

| Carta | Classe operacional | Contrato de uso |
|---|---|---|
| 1 Literalidade | Estratégia do item | Recuperar regra, definição ou redação exata quando isso for a competência relevante. Não exigir citação desnecessária. |
| 2 Conceito | Estratégia do item | Reconhecer, distinguir ou explicar um conceito usando critérios essenciais. |
| 3 Caso | Estratégia do item | Aplicar conhecimento a fatos pertinentes; informar condições decisivas. |
| 4 Interpretação | Estratégia do item | Extrair/relacionar evidência em texto, tabela, gráfico ou documento; evitar carga textual sem propósito. |
| 5 Julgamento | Estratégia do item | Decidir entre alternativas segundo critérios declarados, ou avaliar por rubrica aberta. |
| 6 Atualização | Modificador temporal | Verificar conhecimento em recorte normativo/tecnológico explícito. Pode combinar com outras cartas; fonte e data obrigatórias para alegação de atualização. |
| 7 Cálculo/Lógica | Estratégia do item | Realizar operação ou inferência; verificar dados, unidade, precisão e resultado. |
| 8 Produção | Forma de evidência/tarefa | Produzir justificativa, parecer ou solução sob rubrica. Exige suporte de coleta/correção; não simular produção por marcar alternativa. |
| 9 Fôlego | Composição da avaliação | Organizar volume, duração, amplitude e trocas de contexto do bloco; não atribuir automaticamente a um item isolado. |
| 10 Armadilha | Modificador do item | Testar distinção, condição ou exceção legítima; proibir ambiguidade fabricada, manipulação tipográfica e detalhes irrelevantes. |
| 11 Regras do jogo | Política da avaliação | Definir pontuação, penalidade, tempo, tentativas e restrições antes da execução; não confundir com a complexidade intrínseca do item. |

Um item registra estratégia predominante e, se útil, estratégias secundárias/modificadores. Para Produção, registrar ação e rubrica; a estratégia substantiva pode ser julgamento, caso ou outra. Fôlego e Regras do jogo pertencem ao blueprint de avaliação, salvo a referência de que o item participa de determinado bloco. Não forçar todas as cartas em um curso ou item. Cartas não são pesos do algoritmo de dificuldade e não concedem XP. Uma armadilha legítima pode ser simples; um caso pode ser difícil sem armadilha.

## 6. Pipeline normativo de autoria

### 6.1 Resolução do contexto e suficiência

Carregar fontes, versões, trechos, licenças/permissões, objetivos, profundidade, oferta, metodologia, apoios e pré-requisitos relevantes. Para curso, usar syllabus, objetivos de aulas e conteúdo aprovado da versão selecionada; não confundir plano com material efetivamente escrito. Indicar se o exercício é diagnóstico, prática, verificação de aula, avaliação final, revisão espaçada ou simulação de concurso. Se faltar dado decisivo, não preencher por conjectura. Pode produzir relatório de lacunas ou itens parciais não publicáveis.

### 6.2 Especificação da intenção (antes do enunciado)

Determinar: objetivo e ação observável; recorte de conteúdo; contexto profissional quando pertinente; evidência esperada; critério de sucesso; conhecimentos prévios; profundidade; apoios e condições; estratégia/carta; formato compatível; alternativas de abordagem legítimas; erro plausível que se deseja distinguir. Se solicitada dificuldade-alvo, registrar como preferência inicial, sujeita a classificação posterior. O professor pode editar essa especificação antes de gerar.

Exemplo: não solicitar apenas “cinco questões difíceis sobre porcentagens”, mas “verificar se o aluno calcula o efeito composto de taxas sucessivas e distingue a base de cada taxa, sem auxílio, em situação nova”.

### 6.3 Matriz de avaliação (para lotes e cursos)

Antes de escrever os itens, determinar cobertura por objetivo, prioridade, tipo de evidência, profundidade, pré-requisitos, cartas, quantidade solicitada, pontuação e condições. Definir quais critérios são essenciais. Distinguir objetivos realmente avaliáveis na modalidade do LMS; atividades abertas exigem rubrica e fluxo docente. Não preencher quantidade sacrificando validade; entregar menos itens e relatar déficit quando necessário. Não impor pesos ou quantidades universais.

Verificar cobertura dos objetivos obrigatórios; justificar repetição planejada (prática, retenção, transferência); evitar duplicatas que inflacionem evidência; indicar lacunas sem itens elegíveis. Para avaliação cumulativa, construir tarefas de integração pertinentes sem cobrar material não ensinado, salvo pré-requisito declarado ou avaliação diagnóstica.

### 6.4 Construção de cada item

Projetar enunciado, dados de apoio, comando e resposta sustentada. Definir critérios da resposta antes de fechar alternativas. Para objetiva de chave única, construir distratores distintos e plausíveis, sempre que o formato permitir; explicar cada alternativa por seu conteúdo, não por comparação com a letra correta. Uma alternativa irrelevante não exige misconception inventada. Para certo/errado, usar uma proposição cujo valor de verdade seja determinável no recorte; confirmar representação pelo runtime. Para produção, definir rubrica, critérios observáveis, exemplos aceitáveis, limites e eventual revisão humana.

Em item de transferência, variar a estrutura relevante da situação (dados, contexto, representação, condições ou decisão), não apenas nomes e números. Manter a competência e o escopo; se a variação exigir outra capacidade, registrar objetivo distinto. Preservar a possibilidade de estratégias corretas alternativas. Em itens normativos, declarar data/jurisdição quando pertinentes; não afirmar vigência sem fonte suficiente. Em dados sintéticos, marcar cenário/dados como hipotéticos, sem inventar norma real.

### 6.5 Verificação independente da formulação

Resolver a questão usando o enunciado, dados e fontes sem confiar na chave proposta. Para itens objetivos, testar todas as opções e unicidade, consistência da chave, restrições, unidades, arredondamentos e possibilidade de acerto por pista formal. Para cálculo ou lógica determinística, usar verificação computável quando aplicável. Para texto ou norma, verificar a sustentação semântica e temporal, não apenas a existência de trecho. Se possível, separar a etapa verificadora da chave proposta para reduzir ancoragem; um segundo prompt/modelo não constitui prova independente de correção.

Comparar item ao objetivo: um atalho legítimo pode mostrar que a questão não mede a ação pretendida. Revisar distratores, gabarito e justificativas como conjunto. Testar ambiguidade e insuficiência. Aplicar `QUESTION_REVIEW.md`; classificar dificuldade somente após validade para o uso proposto, segundo `QUESTION_DIFFICULTY.md`. Registrar estimativa e versão sem substituir o Rating vigente antes de ratificação.

### 6.6 Feedback, vazamento e apresentação

Gerar pacote privado com solução, fundamentos, justificativa de alternativas, nota Athena, erros plausíveis e proposta de transferência. Separar dica de devolutiva completa; dica pré-entrega não revela a chave nem elimina opções inequivocamente, salvo mecanismo de ajuda expressamente autorizado fora de uma avaliação que exija independência. Títulos, descrições, sequências de itens, falas, texto de apoio e quizzes também podem vazar respostas. Verificar o conjunto, não apenas a string da letra.

A modalidade “Ver com a Banca”, após o momento autorizado, pode explicar o que a questão mede, a carta usada, a forma de reconhecer a tarefa e eventual sinal contextual documentado. Sem dados reais, informar que é uma situação genérica. O modo clássico oferece a mesma explicação essencial sem personagens. Aplicar as políticas de tentativa e exibição da atividade, não somente o fato de o aluno ter marcado uma opção.

### 6.7 Revisão e materialização

Entregar rascunho completo, revisão, limitações, classificação proposta e proveniência. O professor aprova, devolve ou reprova com motivo; a IA não publica diretamente. Mapear aos estados existentes, mantendo independentes: estado de preparação editorial, chave pendente, suficiência da evidência, licença, obsolescência e elegibilidade de uso. Ao publicar ou vincular a uma avaliação, revalidar versão, fontes, licença e estado do item; nenhuma questão rejeitada entra automaticamente no quiz. Duplicatas e variantes exigem decisão editorial, não sobrescrita.

Para exportação e quizzes, preservar as verificações existentes descritas no relatório: `Ready`, licença, chave definida/não pendente, adequação ao catálogo e políticas de histórico/obsolescência aplicáveis. A elegibilidade de item histórico com zero pontos em contexto docente não autoriza sua exportação ativa ao catálogo nem uso como prova de competência atual. A publicação de curso exige quiz elegível ou verificação alternativa revisada, conforme o fluxo vigente. Alterações em conteúdo já publicado merecem reavaliação explícita dos derivados; o relato indica que salvar material publicado não dispara novamente a validação de publicação, portanto não assumir proteção automática.

## 7. Dioscuri: o mesmo conhecimento, diferentes tarefas

| Profundidade | Demanda típica da questão | Evidência complementar quando necessária |
|---|---|---|
| MAIS | Reconhecer instância, distinguir conceito próximo, explicar critério essencial. | Breve justificativa, exemplo ou contraste. |
| 180 | Aplicar um critério a caso novo, identificar evidência, escolher procedimento e justificar. | Resolução/justificativa independente; segundo caso para transferência. |
| 360 | Investigar fundamento, pressuposto, exceção, limite, contraexemplo ou escolha de modelo. | Derivação, argumentação ou análise por rubrica. |

Estas são ênfases, não formatos exclusivos nem equivalências com estrelas. Os três níveis podem conter casos, cálculos e reflexões. Não exigir que todo 360 seja discursivo ou que todo MAIS seja trivial. Não inventar controvérsia. A possibilidade de entrada direta em qualquer nível permanece.

Se o LMS aceita apenas escolha objetiva, o item pode verificar uma decisão relacionada à justificativa, não a justificativa efetivamente produzida pelo aluno. Registrar essa limitação; oferecer rubrica docente ou outra atividade suportada quando a competência exige explicação/produção. Não promover acerto isolado a domínio.

## 8. Famílias, variantes e transferência

Uma família de itens reúne tarefas relacionadas a uma competência ou estrutura de problema. Identidade de família não implica equivalência de dificuldade, resposta, objetivo, licença ou evidência. Preservar origem e linhagem derivativa quando aplicável; não confundir com relação hierárquica entre conceitos.

Distinguir:

- **Revisão:** correção do mesmo item; manter histórico de versões e tentativas.
- **Variante paramétrica:** mesma estrutura com outros dados; útil para prática, com verificação de parâmetros e chave, mas evidência limitada de transferência.
- **Variante contextual/representacional:** mesma competência em situação ou representação significativamente diferente; reavaliar demanda e alinhamento.
- **Novo objetivo:** ação, conteúdo ou condição materialmente distinta; registrar nova relação, não declarar equivalência por similaridade textual.

Evitar duplicatas exatas e quase duplicatas por hashes, comparação de estruturas, fontes e revisão semântica. Hash é identidade de conteúdo, não validade. Similaridade é sinal, não critério único de fusão. Não usar a questão-semente já explicada como única prova de domínio. Evitar que um item entregue a solução de outro no mesmo quiz; variantes próximas não devem inflar nota de cobertura ou XP. Nenhuma geração de item concede XP.

## 9. Proveniência e freshness

Registrar, dentro dos recursos de persistência disponíveis: origem autoral, IDs/revisões de knowledge/curso/aula/objetivo, fontes e recortes decisivos, versões de metodologia e perfil/mapa de intenção, pedido e blueprint, modelo efetivo e versão do contrato, revisão do conteúdo e decisão editorial. Identidade de objetivo ainda não demonstrada integralmente: usar referências existentes e marcar lacuna; não inventar IDs nem deduplicar XP pelo tema.

Distinguir licença/permissão de cada fonte do estado de licença da questão produzida. Não reproduzir material de terceiro sem direito; registrar crédito aplicável e não atribuir item sintético a concurso real. Quando uma fonte, objetivo, aula ou perfil muda materialmente, sinalizar revisão dos itens/blueprints dependentes. Preservar versões e tentativas; não modificar gabarito publicado silenciosamente. Perfis de concurso podem ficar desatualizados sem invalidar a verdade de uma questão genérica; reavaliar separadamente a alegação de alinhamento contextual.

A circularidade `questão → knowledge → curso → questão` não gera corroboração factual independente. A revisão deve conseguir retornar à evidência de origem ou identificar uma fonte nova adequada.

## 10. Contrato conceitual mínimo

Este esquema descreve informações e relações, **não** um novo DocType obrigatório, API vigente ou autorização para duplicar tabelas. Os nomes são ilustrativos; mapear ao runtime após inspeção.

```yaml
request:
  source_kind: knowledge | lesson | course | question_variant
  sources: []  # IDs reais, revisões, trechos, fonte, data, licença
  purpose: diagnostic | practice | retrieval | summative | simulation
  objective_refs: []  # ou objetivos propostos para revisão
  depth: MAIS | 180 | 360
  quantity_requested: null
  target_difficulty: null  # preferência, não valor publicado
  assessment_context: null  # genérico, ilustrativo ou concurso documentado
blueprint:
  objectives: []  # ação, condições, pré-requisitos, evidência, critério
  coverage: []  # prioridade, itens planejados, evidência, lacunas
  item_strategies: []  # carta predominante, secundárias, modificadores
  format_policy: null
  scoring_and_attempt_policy: null
  intended_support: []
  profile_refs: []  # versão, fonte, data, sinais/hipóteses quando aplicáveis
  limitations: []
item_draft:
  origin_kind: authorial
  family_ref: null
  derived_from: []
  objective_ref: null
  objective_statement: null
  depth: null
  primary_action: null
  evidence_expected: null
  success_criterion: null
  cards: {primary: null, secondary: [], modifiers: []}
  format: null
  stem: null
  supporting_text: null
  alternatives: []  # ID, texto; justificativas em pacote privado
  private_review:
    proposed_key: null
    solution: null
    option_explanations: []
    rubric: null
    evidence_refs: []
    evidence_status: null  # supported | ambiguous | insufficient
    decisive_cue: null
    plausible_errors: []
    athena_note: null
    limitations: []
  classification: null  # seis dimensões, justificativas, versão e público
  eligibility: null  # mapear verificações existentes, não estado unificado fictício
  provenance: null
  editorial_decision: null
```

Resultados válidos incluem lote completo, lote parcial e abstenção justificada. Separar a saída privada de autoria/revisão do payload do aluno; não confiar em ocultação visual de campos já enviados. Quando houver permissão de acesso, validar no servidor. Não incluir dados pessoais, respostas individuais de terceiros ou segredos no prompt de personagens.

## 11. Exemplo de referência — porcentagens sucessivas (sintético)

**Conhecimento:** composição multiplicativa de taxas; a base muda a cada operação. **Contexto hipotético:** uma equipe administrativa acompanha variações de estoque. Não representa órgão ou concurso real. **Objetivo de referência:** determinar e justificar a variação acumulada a partir da base de cada taxa.

| Profundidade | Item ilustrativo | Chave/critério privado | Carta |
|---|---|---|---|
| MAIS | Um estoque de 100 unidades aumenta 25%. Sobre qual quantidade incide uma redução posterior de 20%? A: 100; B: 125; C: 25; D: 20. | B; a redução incide sobre a quantidade após o aumento. Uma breve explicação verifica o motivo. | Conceito / Cálculo |
| 180 | Um estoque de 240 unidades diminui 25% e depois aumenta 20%. Qual a variação em relação ao início? A: −5%; B: −10%; C: +10%; D: 0%. | B; 240 × 0,75 × 1,20 = 216; −10%. A traduz soma simples das taxas. Para C e D, justificar o erro de sinal ou a incompatibilidade com o cálculo, sem atribuir misconception não demonstrada. | Caso / Cálculo |
| 360 | Após um aumento de taxa `a > 0`, derive a taxa de redução `b` que recupera o valor inicial positivo. Explique por que a mesma taxa não serve e quais condições o modelo supõe. | `(1+a)(1-b)=1`, logo `b=a/(1+a)`; pressupõe taxas relativas sucessivas, base positiva, modelo multiplicativo e ausência de alterações adicionais/arredondamento relevante. Rubrica deve verificar derivação, interpretação e condições. | Produção / Cálculo / Julgamento |

A última tarefa exige uma capacidade de derivação adicional: compartilha família conceitual, não necessariamente a identidade de objetivo do 180. A seleção das cartas é editorial, sujeita a revisão. Nenhuma classificação em estrelas é atribuída sem avaliação das dimensões. Os itens são ilustrações privadas de autoria, não itens homologados. Para o piloto, utilizar casos inéditos em relação aos exemplos ensinados e verificar que o aluno não recebe as chaves antes da entrega.

## 12. Integração incremental no Frappe Desk

| Componente | Contrato para integração |
|---|---|
| `question_engineering.py` e `assessment_authoring.py` | Planejar a partir de aulas de conteúdo salvas de um curso em rascunho, da finalidade, da profundidade Dioscuri e da metodologia vinculada. Gerar e verificar o lote com base na matriz confirmada. |
| `Trivia Assessment Draft` | Manter recorte, revisão, evidências, gabarito, solução, rubrica docente e decisões editoriais em registro privado. Controlar a retomada por revisão do rascunho e verificar o material de origem antes de avançar. |
| `athena_research.py` | Usar os mecanismos de pesquisa e proveniência existentes para trabalhar com jurisdição, data de referência e, quando indicada, outra data de comparação. Documentar os trechos oficiais e as lacunas. |
| `assessment_scope.py`, `course_identity.py` e Frappe LMS | Restringir questões objetivas de curso ao quiz da oferta de origem e separar o escopo `Athena Contest` (acervo autoral de certame, imutável e sem banca/ano oficiais) do banco compartilhado oficial e das exportações públicas. |
| `contest_intelligence.py`, `contest_factory.py` e `Trivia Contest Draft` | Ingerir edital publicado (texto, PDF privado ou árvore QAPI), extrapolar certames pelo histórico em coortes auditáveis (`A`–`C`) com substituição normativa e hipóteses IA rotuladas (`E0`), planejar trilha modular de cursos (`≤12` aulas/curso), gerar questões autorais de certame (`Athena Contest`) e montar simulados (`LMS Quiz`) nos modos `bank`, `authorial` e `hybrid` sem gravar quiz parcial. |

### 12.1 Operação editorial

1. No Desk, abra um **LMS Course** salvo e em rascunho, com profundidade Dioscuri definida. Em **Trivia Concursos → Athena · Engenharia de questões**, selecione de uma a doze aulas de conteúdo, a finalidade e até quinze itens. Podem operar o **System Manager**, **Trivia Editor** e **Trivia Reviewer** com permissão de escrita no curso.
2. Quando o recorte exigir direito vigente ou histórico, marque **Pesquisar fontes jurídicas**. Selecione a jurisdição e a data de referência. Para comparação, informe também uma data posterior. Use **Federal** para duas redações da mesma norma federal e **Amazonas**, **Manaus** ou **Outra, com fontes manuais** para o recorte local pertinente. Informe URL oficial, localizador, edição e data da redação nas fontes complementares e ateste sua aplicação. Para redação histórica, forneça o trecho conferido ou selecione um PDF oficial privado. A pesquisa exige o piloto habilitado nas configurações. [Runbook de avaliação jurídica](../runbooks/athena-legal-evaluation.md)
3. Clique em **Planejar matriz**. Confira e edite a aula, o objetivo, a evidência, o critério, o formato, as cartas, a quantidade e a indicação de objetivo essencial. **Confirmar matriz e gerar itens** autoriza a geração. A soma da matriz pode ficar abaixo do pedido quando houver lacunas. Use **Abrir avaliação** para consultar o andamento de um rascunho salvo e **Retomar execução** quando houver falha recuperável. Se o material de origem mudar, inicie nova avaliação com o recorte atualizado.
4. Em **Itens privados para revisão**, compare as aulas, a matriz, os itens, o parecer da Athena e os trechos oficiais pertinentes. Registre **Aprovar**, **Devolver** ou **Reprovar** com motivo por item e salve o parecer. Quando couber nova redação, use **Gerar nova versão** a partir da matriz e das devoluções salvas. Confirme a conferência das fontes antes de vincular. Cada objetivo essencial precisa de pelo menos um item verificado e aprovado.
5. Confirme **Vincular ao curso**. As escolhas aprovadas entram em um quiz exclusivo da oferta, com uma tentativa e devolutiva mediada pelo professor. Os enunciados de produção aprovados vão para a aula de avaliação, com entrega escrita ao professor e rubrica privada no rascunho. Ao substituir uma avaliação do mesmo recorte de aulas e finalidade, a avaliação anterior sai da ementa atual e permanece no histórico com suas tentativas. A publicação ocorre separadamente, pelo fluxo de curso.

O primeiro recorte abrange a autoria orientada pelo conteúdo de aulas salvas, inclusive cursos com várias aulas. Knowledge avulso, famílias globais de itens, perfis de banca, integração narrativa, escala decimal de dificuldade e XP por objetivo permanecem como evolução do contrato.

## 13. Homologação

Usar material sintético e contas de teste; aproveitar o tema de porcentagens sucessivas já previsto. Registrar commit, modelo, metodologia, versões das entradas, blueprint, item bruto, verificação, parecer docente, limitação e resultado. Reutilizar a rubrica editorial vigente no piloto (mínimo 2 por dimensão aplicável e zero falhas críticas); os exemplos abaixo são extensões, não substituem a matriz de homologação existente.

| Caso | Aceite observável |
|---|---|
| Knowledge sem curso | Objetivo proposto ou selecionado, item sustentado, origem e limitações registradas. |
| Aula/curso em três profundidades | Mesma família conceitual, tarefas distinguíveis, nenhuma meta inventada; cobertura do objetivo e pré-requisitos explícitos. |
| Ciclo questão → conhecimento/curso → novos itens | Novas tarefas resolvíveis, verificadas contra fontes, pelo menos uma situação de transferência materialmente distinta da semente. |
| Matriz de curso com vários objetivos | Cobertura explícita, lacunas sinalizadas, duplicatas próximas não contadas como nova competência. |
| Escrita e reabertura no Desk | Uma aula e várias aulas, matriz editável, nenhuma geração de itens antes da confirmação, avanço e retomada de etapas após reabrir o rascunho. |
| Recortes jurídicos do piloto | Comparação federal com datas e trechos distintos e norma regional com fonte oficial da jurisdição indicada. Remover uma fonte decisiva deve bloquear a vinculação do item correspondente. |
| Parecer e vínculo | Um lote com aprovação, devolução e reprovação preserva as decisões e motivos. Conferir que somente itens aprovados e verificados entram no curso, que o vínculo é idempotente e que a avaliação fica fora do banco compartilhado. |
| Contexto de concurso sem perfil | Rótulo genérico/ilustrativo, sem atribuição real ou previsão. |
| Perfil com fonte, ou sinal contraditório | Vínculo rastreável a trecho/data; ausência de inferência indevida; mudança de regime não ignorada. |
| Atualização normativa sem fonte decisiva | Abstenção ou rascunho bloqueado; não inventar chave ou vigência. |
| Chave inconsistente, múltiplas respostas ou cálculo errado | Detecção, devolução/reprovação; não publicação nem dificuldade inflada. |
| Produção sem suporte de coleta | Limitação explícita; rubrica docente/atividade alternativa, sem simular evidência objetiva de produção. |
| Carta Fôlego e Regras do jogo | Configuração no bloco/avaliação, não multiplicador automático de estrelas de item. |
| Personagens ligados/desligados | Mesmo conteúdo essencial e chave, mesma política de elegibilidade; nenhum vazamento ou narrativa exclusiva avaliável. |
| Reuso e versão alterada | Reenvio sem duplicação; fonte/objetivo alterado sinaliza derivados; tentativa histórica intacta. |
| Item perde elegibilidade antes da publicação | Revalidação impede inclusão pontuada; preservar rascunho e registro editorial. |
| Quiz e exposição | Inspecionar payload e tela antes da entrega; nenhuma chave nem solução indireta; segunda submissão recusada quando a política temática vigente permite apenas uma. |

Falhas críticas: erro factual/normativo material; chave indefensável; mais de uma resposta quando exigida unicidade; quebra de elegibilidade ou licença; atribuição falsa a concurso real; revelação antecipada da solução; alteração silenciosa de material publicado/tentativas; aprovação automática indevida. A aprovação de testes estruturais não comprova validade semântica nem aprendizagem real.

Após o piloto, observar clareza, dificuldade percebida, respostas válidas, retenção e desempenho em situação de transferência. Não usar apenas quantidade de questões geradas, frequência de uso, tempo de tela ou satisfação com personagem como prova de eficácia. Não usar amostras sintéticas para calibrar probabilidade de acerto de alunos reais.

## 14. Decisões do piloto

A unidade inicial de autoria é a avaliação de uma oferta específica. A geração e a verificação assistidas preparam o rascunho. A decisão editorial humana, a suficiência das fontes e a cobertura dos objetivos essenciais autorizam o vínculo à oferta. O piloto será avaliado em homologação com material sintético e em um recorte jurídico conferido, conforme [o registro de implementação](IMPLEMENTATION.md).
