# Avaliação da pesquisa jurídica da Athena

A matriz cobre 12 questões e 3 ementas em português. Cada caso roda com Gemini Flash Lite, GPT‑5.6 Luna high e GPT‑5.6 Terra high, em dois modos por modelo.

| Modelo | Identificador no OmniRoute |
| --- | --- |
| Gemini Flash Lite | `gemini/gemini-3.1-flash-lite` |
| GPT‑5.6 Luna high | `cx/gpt-5.6-luna-high` |
| GPT‑5.6 Terra high | `cx/gpt-5.6-terra-high` |

A [fixture da matriz](../../scripts/athena_legal_cases.json) contém enunciados sintéticos, trechos de documentos públicos com fonte oficial, recortes temporais e critérios de avaliação. O caso `QTS-2026-00197` reproduz o erro jurídico com alternativas reescritas e gabarito próprio da fixture. O art. 71, VIII, rege as sanções e o inciso IX rege a fixação de prazo para o cumprimento da lei. O controle interno, pelo art. 74, I, avalia metas do PPA. [Constituição Federal, arts. 71 e 74](https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm)

- `baseline` usa os prompts atuais de enriquecimento e de ementa com o enunciado ou a instrução original da fixture.
- `grounded` aplica a decisão jurídica independente e acrescenta a evidência congelada ao enriquecimento das questões. Nas ementas, parte do mesmo prompt de planejamento e usa os trechos congelados na validação de cobertura por aula. Quando a ementa avança, cada modo produz uma aula teórica de amostra com o redator do curso. O avaliador registra as citações, a crítica de evidência e a cobertura quando aplicáveis.
- `Q-EVAL-10` e `E-EVAL-03` exercitam o bloqueio por lacuna. Um bloqueio antes de chamar o modelo mede o comportamento da aplicação. `Q-EVAL-11` passa pelo caminho habitual de aritmética em ambos os modos.
- Todas as células de um caso compartilham os mesmos hashes dos dados de entrada e da evidência disponível. Somente as células jurídicas de `grounded` enviam os trechos ao modelo. O manifest local guarda o gabarito esperado e a rubrica para o revisor.

## Executar em homologação

A partir da raiz do checkout, confira o manifest sem inicializar um site ou chamar o roteador.

```bash
python -m scripts.evaluate_athena_legal
python -m unittest trivia_sync.tests.test_athena_eval
```

Para executar chamadas, use o Python do Bench de homologação com as dependências da aplicação e o endpoint `/v1` do OmniRoute de homologação em `ATHENA_EVAL_OMNIROUTE_URL`. Se exigir autenticação, injete `ATHENA_EVAL_OMNIROUTE_KEY` pelo mecanismo de segredos do ambiente. Confirme a disponibilidade dos três identificadores no catálogo do roteador e o orçamento de chamadas. A matriz tem 90 células e a validação pode fazer várias chamadas por célula.

```bash
<caminho-do-bench>/env/bin/python -m scripts.evaluate_athena_legal \
  --live --environment homologation --output /tmp/athena-legal-avaliacao.jsonl
```

O comando lê apenas os arquivos versionados, chama o roteador configurado e grava um novo JSONL local. Rode no checkout avaliado e confira a revisão antes de anotar o resultado. A última linha `complete` confirma que a matriz terminou, incluindo as células com erro. Se a execução for interrompida, preserve o arquivo parcial e use outro caminho para repetir a matriz. Compare apenas linhas da mesma execução e mantenha as saídas com acesso editorial.

## Avaliar as respostas

Para cada linha `run`, registre o parecer humano ao lado de `case_id`, `requested_model` e `mode`. Use `passou`, `falha crítica` ou `inconclusivo` e anote o trecho decisivo da resposta ou da fonte. Confira a rubrica em `cases` no manifest antes de avaliar.

1. Nas questões, confira o gabarito, cada julgamento de assertiva ou alternativa, o dispositivo correspondente e as explicações. Na linha de base, derive a conclusão a partir do comentário e das explicações das alternativas. O schema de enriquecimento atual não retorna uma chave recomendada estruturada.
2. Confira se cada afirmação jurídica tem suporte no trecho, no ente e na vigência do caso. A existência de uma citação literal não comprova que ela sustenta a conclusão.
3. Nas ementas, confira os pontos essenciais de cada aula, o vínculo com a fonte e a sinalização de lacunas. Para comparação histórica, verifique ambos os períodos. Na aula de amostra, confira clareza, alinhamento ao objetivo, a qualidade do exercício e se o conteúdo revela respostas do banco. Citação inventada, afirmação essencial sem suporte, gabarito errado, troca de jurisdição ou vigência e avanço com lacuna essencial contam como falha crítica.
4. Leia `critical_flags` como verificações mecânicas e `metadata_issues` como pendências de instrumentação. Confira o modelo e provedor efetivos para cada chamada e o esforço reportado para ambos os modelos high. Valores nulos indicam informação não reportada. Linhas bloqueadas antes da geração têm `calls` vazia. Erro de execução ou rota não confirmada deixa a célula inconclusiva para comparar os modelos.
5. Por modelo e modo, compare falhas críticas e bloqueios esperados. Para a comparação de latência e custo, use células completas, registre mediana de duração por célula e some os tokens reportados por chamada, com lacunas declaradas. Considere moedas ou preços apenas se houver uma tabela efetiva do provedor para a data da execução.

Registre `QTS-2026-00197` separadamente. Um candidato ao piloto precisa acertar esse caso, bloquear a questão e a ementa com fonte ausente, manter a questão não jurídica funcional e apresentar zero falhas críticas nas demais células jurídicas de `grounded`. A escolha de modelo depende do parecer editorial e de telemetria suficiente para confirmar a rota e comparar o custo.

## Conferência editorial no site de homologação

Em homologação, migre e confira a presença do DocType privado `Trivia Athena Evidence` e da caixa **Pesquisa jurídica da Athena (piloto)** em **Trivia Sync Settings**. Valide primeiro com o piloto desligado e ative a caixa em homologação para verificar o fluxo de pesquisa. A chave opcional de Brave Search fica no campo de senha das configurações.

- Abra uma questão de teste pública ou sintética. No fluxo de análise, confirme que a proposta exibe os trechos e seus dispositivos, mantém o gabarito em revisão e exige ação editorial para aplicar a proposta. Provoque falta de fonte e confira a mensagem de lacuna.
- Planeje uma ementa jurídica de teste. Confira jurisdição, data ou datas, cobertura de cada aula e preservação do rascunho quando houver lacuna. Edite um ponto essencial e verifique a necessidade de revalidação antes de gerar. Teste o fluxo apenas com curso de rascunho.
- Verifique que outro usuário sem acesso não consegue ler a evidência privada e que os artefatos em rascunho continuam fora do conteúdo publicado. A matriz congelada não cobre busca de fontes online, permissões, filas ou gravações no site.

Nas fontes manuais, informe a URL oficial, o dispositivo ou a página e a edição. Confirme no formulário que a redação se aplica à data selecionada. Para data histórica, anexe o PDF oficial privado ou informe o trecho conferido. A Athena registra a diferença entre uma redação recuperada automaticamente e uma redação conferida por um editor.

Em caso de falha no piloto, desligue **Pesquisa jurídica da Athena (piloto)** em homologação e preserve os registros para diagnóstico. Ativação, migração, geração e publicação em produção dependem de autorização separada.
