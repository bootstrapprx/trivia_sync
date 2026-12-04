# Athena — engenharia reversa de questões e construção de cursos

**Edição:** 2.0-draft · **Estado:** especificação consolidada; implementação relatada em IMPLEMENTATION.md

## 1. Finalidade

Uma questão-semente deve originar, quando pedagogicamente útil, um curso capaz de ensinar a competência necessária à sua resolução e avaliar transferência para outro caso. Uma resolução mais longa não constitui por si só um curso. Um único comando de geração não elimina revisão, escolha editorial ou validação.

## 2. Contexto comum entre planejador e escritor

Ambos devem receber a mesma construção de evidência: enunciado, apoio, alternativas, gabarito registrado e estado, contexto da prova, análise revisada disponível, conhecimento publicado selecionado, instruções docentes escolhidas e limitações. Distinguir dados de origem, sugestões, decisões aprovadas e hipóteses. O escritor não deve recuperar a resposta a partir de contexto omitido nem inventar comparação normativa atual.

A chave pode orientar a geração internamente, mas não deve aparecer indevidamente nos campos públicos do plano, no texto pré-avaliação ou em uma atividade cuja resposta se pretende medir. Nos materiais independentes, respeitar a exclusão de chaves prevista no fluxo específico.

## 3. Planejamento e blueprint

O plano deve descrever ponto de partida realista, resultado final observável, objetivos distintos ordenados por dependência, limitações de fonte, profundidade, abordagem e recuperação/prática planejadas. Cada aula deve contribuir para a capacidade final e possuir objetivo próprio, sem duplicação mecânica.

Limites de geração aplicados à ementa gerada: até 4 capítulos, 6 aulas por capítulo e 12 aulas no total, para qualquer profundidade. Quando incluído, o quiz pode acrescentar uma aula prática adicional (`Prática e Fixação`). São proteções operacionais, não metas pedagógicas. Não inventar aulas para preencher limites; se o escopo exceder o limite, propor divisão editorial ou reduzir escopo. Planos com excesso estrutural ou objetivos exatamente repetidos devem ser rejeitados com mensagem que permita corrigi-los preservando o rascunho (o corte silencioso na submissão foi registrado como lacuna a eliminar); equivalência semântica exige julgamento além do teste literal.

Exemplo de contrato conceitual (não schema vigente):

```yaml
blueprint:
  seed_ref: null
  depth: null
  starting_point: null
  final_outcome: null
  source_limitations: []
  chapters:
    - title: null
      lessons:
        - objective: null
          prerequisites: []
          planned_retrieval: null
          success_criterion: null
  selected_bank_ids: []
  fallback_assessment: null
```

O editor deve conseguir revisar resultado, objetivos, limitações e recuperação planejada antes de escrever. Uma seleção de quiz é explícita: aceitar somente IDs candidatos elegíveis e revalidar antes de materializar. Questão rejeitada não retorna por sugestão do modelo. Itens históricos selecionados pelo editor mantêm a política de zero pontos relatada. Se não houver item elegível, prever avaliação distinta com critério de sucesso; não inventar IDs de banco.

## 4. Escrita cumulativa

O escritor usa plano editado, objetivo da aula, syllabus com objetivos, profundidade, metodologia, evidência compartilhada e resumos de continuidade relevantes. Deve avançar a capacidade, não repetir introduções. A aula precisa de conteúdo e resumo de continuidade; não há extensão mínima artificial relatada. O aluno deve ter oportunidade de tentar a prática planejada antes da apresentação de critério ou resposta trabalhada, observando o desenho editorial e a renderização real.

A espinha de raciocínio é flexível. A metodologia escolhida deve aparecer na experiência, não somente no título. Aulas e guias independentes usam as mesmas orientações canônicas de `pedagogy.py`, com textos de apoio e objetivos disponíveis; chaves excluídas nos contextos relatados de `learning_content.py`.

## 5. Durabilidade, edição e publicação

O relato descreve jobs duráveis, checkpoints e materialização LMS atômica. Só reaproveitar checkpoints de aulas cujas entradas relevantes coincidam: evidência, profundidade, metodologia, modelo identificado, objetivo, syllabus e resumos anteriores pertinentes. Alterar objetivo, ordem ou evidência não autoriza reassociar conteúdo antigo por posição. Checkpoints antigos sem contexto suficiente podem ser regenerados do plano salvo.

Contrato proposto: preservar referência compacta à semente e revisão das entradas em cada derivado, inclusive após materialização; usar identidade estável da aula/objetivo quando disponível e invalidar dependências afetadas. A cobertura dessa proveniência precisa ser verificada. Manter rascunho, revisão e publicação versionada; falha parcial não deve ser confundida com curso publicado integralmente.

## 6. Exemplo: porcentagens sucessivas

Semente: um aumento de 25% seguido de redução de 20%. O resultado final não varia, mas o objetivo do curso não é memorizar esse par.

| Aula | Objetivo | Prática |
|---|---|---|
| 1 | Identificar a base de cada variação | Calcular preço após mudanças com valores diferentes |
| 2 | Decidir quando mudanças se anulam | Testar se 25% de aumento e 20% de redução dão 5% de ganho para uma base de 160; justificar a resposta |

Uma avaliação de transferência pode solicitar um par de taxas diferente ou a determinação da redução necessária para voltar ao valor inicial. Para 360, derivar a condição algébrica e declarar as condições de aplicação. Para MAIS, usar base concreta e contraste; 180, exigir cálculo e justificativa. Não é necessário que todos os cursos tenham duas aulas.

## 7. Aceitação

- Planejador e escritor recebem evidência equivalente e limitações explícitas.
- Objetivos são observáveis, distintos e ordenados de maneira instrucionalmente útil.
- O curso não revela indevidamente a resposta-semente nem resolve a avaliação antes da tentativa.
- Alteração relevante no plano invalida reaproveitamento incompatível.
- Itens selecionados existem, são elegíveis e respeitam a política de pontuação.
- A prática e a avaliação correspondem ao objetivo e incluem transferência quando pertinente.
- Atividades prometidas são executáveis no LMS, ou têm limitação comunicada ao editor.
- A publicação mantém revisão, continuidade e proveniência suficiente.

Os últimos pontos incluem verificações editoriais e de runtime ainda não concluídas nesta revisão documental.
