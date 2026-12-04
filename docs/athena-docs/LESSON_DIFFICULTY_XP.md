# Athena — dificuldade de aulas em estrelas e XP por aprendizagem

**Versão candidata:** lesson-stars-xp-0.2-draft · **Anterior:** lesson-stars-xp-0.1  
**Estado:** proposta de política, ainda sem comprovação de integração nem validação empírica.

## 1. Unidade de classificação

Classificar cada oferta de aula: conteúdo, objetivo, profundidade, metodologia, atividades obrigatórias, apoios, avaliação, público e pré-requisitos. MAIS, 180 e 360 recebem avaliações próprias, sem equivalência fixa entre nível e estrelas. Uma aula curta pode ser exigente. Estrelas não medem inteligência, qualidade, duração, páginas ou preço. Classificação ausente não significa 0,00.

## 2. Dimensões e pesos

| Dimensão | Peso | O que observar |
|---|---:|---|
| Exigência cognitiva | 30% | Raciocínio a demonstrar |
| Integração conceitual | 20% | Conceitos e relações indispensáveis |
| Autonomia | 20% | Decisões sem apoio |
| Complexidade operacional | 15% | Etapas dependentes e verificações |
| Transferência e julgamento | 15% | Aplicação em casos novos, escolha de modelos e limites |

### Âncoras (0–100)

| Dimensão | 0 | 25 | 50 | 75 | 100 |
|---|---|---|---|---|---|
| Cognitiva | Informação explícita | Explicar ideia simples | Aplicar critério | Analisar relações | Avaliar/construir solução complexa |
| Integração | Elemento isolado | Relação simples | Vários conceitos | Relações abstratas e pré-requisitos | Integração extensa de modelos |
| Autonomia | Apoio passo a passo | Exemplo e roteiro | Apoio parcial | Escolha de estratégia | Planejar e verificar autonomamente |
| Operacional | Ação direta | Poucas etapas independentes | Algumas etapas dependentes | Resultados intermediários encadeados | Processo complexo com controle e revisão |
| Transferência | Repetir caso | Pequena variação | Novo caso do mesmo padrão | Escolher modelo em outro contexto | Julgar pressupostos e limites em caso aberto |

Notas intermediárias precisam de justificativa. Avaliar a demanda restante após apoios previstos, para o público definido. Não contar a mesma exigência várias vezes sem distinguir seus aspectos. Texto confuso, instrução ambígua, recurso inacessível e ferramenta quebrada são defeitos, não dificuldade legítima.

## 3. Fórmula

$$I = 0{,}30C+0{,}20K+0{,}20A+0{,}15O+0{,}15T$$

$$S=\operatorname{roundHalfUp}(I/20,2)$$

Rejeitar dimensões ausentes, extras, não numéricas, booleanas, não finitas ou fora de 0–100. Faixas: [0,1) muito fácil; [1,2) fácil; [2,3) média; [3,4) difícil; [4,5] muito difícil. Mostrar valor decimal acessível. Exemplo: 75,60,50,40,80 produzem I=62,50, S=3,13.

Registrar questões obrigatórias e notas como evidência da demanda, sem somar suas estrelas às da aula. Projetos e reflexões usam rubricas observáveis; não criar distratores artificiais. Questão desproporcional exige revisão de alinhamento.

## 4. Orçamento de XP (política candidata preservada)

$$B=\operatorname{roundHalfUp}(20+16S,0)$$

| Estrelas | Orçamento XP |
|---:|---:|
| 0,00 | 20 |
| 1,00 | 36 |
| 2,00 | 52 |
| 2,25 | 56 |
| 3,00 | 68 |
| 3,13 | 70 |
| 4,00 | 84 |
| 5,00 | 100 |

Os parâmetros 20 e 16 são escolhas iniciais, não evidências científicas. Mesma oferta validada, mesma recompensa. Não multiplicar por assinatura, plataforma, rapidez ou tempo de tela. Política de XP deve ser versionada separadamente da classificação quando houver mudanças.

## 5. Marcos

| Marco | Critério | Alvo acumulado |
|---|---|---:|
| Sem evidência | Abertura, consumo ou tentativa vazia | 0 |
| Prática validada | Atividades obrigatórias satisfeitas conforme critérios publicados | piso(0,30 B) |
| Domínio demonstrado | Prática satisfeita e critério aprovado de avaliação | B |

Padrão candidato para avaliação objetiva: pelo menos 80% dos pontos ponderados e todos os critérios essenciais satisfeitos. Para atividade aberta, rubrica observável. Esses limiares precisam ser publicados e podem ser ajustados editorialmente por objetivo. Prática e domínio podem ser validados juntos, sem crédito duplo. Se a avaliação automática não for confiável, aguardar revisão e exibir “em avaliação”. Erros e novas tentativas não reduzem a recompensa final.

## 6. Complemento por objetivo

A chave editorial estável identifica a competência compartilhada (ver [KNOWLEDGE_MODEL.md](KNOWLEDGE_MODEL.md)), não somente um tópico ou texto. Ofertas equivalentes compartilham orçamento acumulado por objetivo; objetivos genuinamente distintos podem acumular separadamente. A equivalência precisa ser verificada antes de ativar a política.

$$M_{novo}=\max(M_{anterior}, alvo_{validado})$$

$$XP_{novo}=\max(0,M_{novo}-XP_{creditado})$$

Exemplo para ofertas editorialmente equivalentes:

| Evento | Crédito novo | Total |
|---|---:|---:|
| Prática na oferta 1 estrela | 10 | 10 |
| Domínio na mesma oferta | 26 | 36 |
| Domínio na oferta 2,25 estrelas | 20 | 56 |
| Domínio na oferta 4 estrelas | 28 | 84 |
| Repetição de marco | 0 | 84 |

Domínio direto na oferta de 4 estrelas concede 84 XP, sem exigir passagem pelas demais. Não inferir domínio de uma rubrica diferente somente pela existência de crédito anterior. Revisão permanece disponível sem novo XP; bônus de revisão espaçada ficam fora da primeira versão. Não criar objetivos artificiais para multiplicar recompensas.

## 7. Revisão, publicação e alterações

Autor define oferta, público, pré-requisitos, metodologia, atividades, apoios e rubrica. Avaliadores atribuem cinco pontuações com razões; IA sugere, docente aprova. Divergência superior a 20 pontos entre dois avaliadores exige revisão. Nesta edição propõe-se usar amplitude máximo–mínimo superior a 20 também com mais avaliadores (mesma regra candidata das questões). Depois de adjudicar, usar a média das notas validadas.

Publicar estrelas, marcos e orçamento antes do início. Fixar classificação e política à versão da oferta iniciada. Alteração material de metodologia ou avaliação exige reclassificação. Recalibrar não apaga XP, reinicia objetivo ou gera prêmio retroativo. Nova oferta só concede complemento com nova evidência. Defeitos que prejudiquem avaliação justa exigem decisão docente explícita; não perder progresso silenciosamente.

## 8. Calibração empírica (candidata)

Coletar uma primeira avaliação válida por aluno após percurso obrigatório, por oferta/versão, metodologia, apoios e pré-requisitos comparáveis. Registrar domínio, problemas de conteúdo/avaliação e acesso, abandono e esforço separadamente. Não contar tentativas repetidas como novos participantes nem ausência como erro.

$$I_e=100(1-p),\quad c=0{,}50\frac{n}{n+100},\quad I_{sugerido}=(1-c)I_{editorial}+cI_e$$

p = proporção com domínio na primeira avaliação válida; n = alunos elegíveis distintos. n=0 mantém índice editorial. O teto de 0,50 preserva peso editorial; diferente do algoritmo de questões, que mantém teto assintótico de 1. É escolha conservadora, não intervalo de confiança. A sugestão não altera recompensas automaticamente. Considerar seleção de concluintes, apoio recebido e inadequação do ensino antes de interpretar baixo desempenho como dificuldade legítima.

## 9. Persistência e crédito transacional

Guardar na classificação: aula, objetivo estável, oferta e versão, profundidade, metodologia, atividades/rubrica, público, pré-requisitos, cinco pontuações, razões, avaliadores, índice, estrelas, versões, orçamento e aprovação. Guardar progresso: usuário, objetivo, oferta iniciada, evidências, marcos, política anunciada, maior alvo e total creditado. Manter livro de créditos com razão, data e identificador idempotente.

Fluxo conceitual no banco responsável por XP:

1. Validar evidência no servidor e confirmar política da oferta iniciada.
2. Iniciar transação; criar se necessário e bloquear a linha única de progresso (usuário, objetivo).
3. Verificar identidade da evidência e se já foi processada; reenvio retorna estado canônico sem novo crédito.
4. Atualizar maior alvo e calcular complemento positivo; inserir evento de evidência e, quando devido, evento de crédito com chave única.
5. Atualizar progresso/saldo na mesma transação e confirmar. Falha antes de commit não deixa crédito parcial.

Restrições únicas protegem reenvios e bloqueio por objetivo protege eventos concorrentes distintos. A criação concorrente precisa usar mecanismo atômico de inserção/seleção compatível com o banco. Não ler saldo e escrever crédito fora da transação. Se o sistema usa outra autoridade de saldo, verificar atomicidade/idempotência antes de adotar esse desenho. Não presumir que o código de referência implementa a transação.

Antes de ativar, reconciliar XP de questões e práticas com orçamento da aula; não somar recompensas que reconhecem a mesma contribuição.

## 10. Interfaces e aceitação

Autoria: expor metodologia, atividades por profundidade, dimensões/razões, rubrica, classificação e orçamento; sinalizar ausência de avaliação executável. Aluno: mostrar estrelas, demanda, atividades, marcos, XP máximo e complemento ainda disponível, feedback após erros e estado em avaliação. Não confundir XP com nota ou prova isolada de domínio.

- [ ] Ausência de classificação não vira zero; renomear nível não altera estrelas.
- [ ] Alterar autonomia/demanda real pode mudar nota; duração sozinha não.
- [ ] Abrir aula não dá XP; prática e domínio são parcelas do mesmo orçamento.
- [ ] Repetição, reenvio, concorrência e falha pré-commit não duplicam crédito.
- [ ] Objetivo equivalente compartilha progresso entre plataformas; objetivos distintos permanecem separados.
- [ ] Avanço concede só complemento; erros não reduzem recompensa final.
- [ ] Reclassificação não muda retroativamente histórico nem prêmio anunciado.
- [ ] Prêmios existentes por questões e práticas não duplicam prêmio da aula.

Executar testes de integração em banco real isolado antes de ativar. O código de referência cobre aritmética e alvos, não autenticação, evidência, concorrência ou persistência. Observar transferência, conclusão com domínio, retorno voluntário, clareza e interesse; ajustar política caso apareçam incentivos à prática mecânica ou desafios inadequados.
