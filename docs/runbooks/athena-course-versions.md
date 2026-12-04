# Versões de curso da Athena

Os templates iniciais seguem as [profundidades pedagógicas da Athena](../athena-pedagogical-methodology.md#learning-depths).

1. Em homologação, migre o Frappe e confira os três padrões ativos em **Trivia Methodology**. O patch cria os registros iniciais. Edições posteriores ficam no Desk.
2. No construtor da Athena, crie ou selecione um **Trivia Course Theme**, escolha a profundidade e planeje a ementa. O tema identifica o conteúdo comum ao aluno. O catálogo exibe as versões temáticas na camada Trivia, e usa a profundidade para distinguir os cursos dentro do tema. A metodologia guarda as instruções editoriais. Abra a versão existente para acrescentar aulas à mesma combinação.
3. Antes de sincronizar o acervo, use **Revisar vínculo do curso** nos cursos existentes. A prévia lista execuções concluídas vinculadas pelo identificador do curso. Sugestões de tema exigem uma questão-semente em comum com outro curso que já tenha tema. O editor pode corrigir ou deixar a classificação em branco.
4. Aplique a migração `0026_course_versions` no banco do portal antes de iniciar o código atualizado e a importação. Publique as versões de teste e sincronize. Confirme um cartão por tema, escolha inicial de 180, rotas próprias e histórico de estudo independente para cada versão. Verifique também um curso sem classificação. Se uma versão já importada voltar para rascunho, confira que ela some do catálogo no próximo sync e volta ao ser republicada.

## DocTypes para a próxima rodada

| Superfície | Uso a revisar |
| --- | --- |
| Trivia Study Guide Recipe e Trivia Material Version | Geração editorial, versionamento e exportação de apostilas. |
| Trivia Discipline e Trivia Syllabus Topic | Importação QAPI e classificação por edital. |
| Trivia Exam Board, Trivia Organization, Trivia Position e Trivia Contest Position | Catálogos de origem e vínculos usados pelo banco e pelos filtros. |
| Flashcard | Importação, exportação e sincronização de cartões. |

Os atalhos duplicados de perguntas, quizzes, cursos, páginas de conhecimento, configuração inicial e painel foram agrupados no workspace. A remoção de DocTypes fica para uma revisão de dependências por fluxo.
