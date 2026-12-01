# Changelog

Todas as mudanças relevantes deste plugin. O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e as versões seguem o [SemVer](https://semver.org/lang/pt-BR/).

## [0.1.0] — 2026-12-01

Primeira versão.

### Adicionado
- **Servidor MCP do registro AVMA** (`vct-mcp`): `vct_search_studies` (busca textual com filtros exatos por espécie,
  área, subárea, intervenção, custo para o tutor, situação, investigador e localização), `vct_get_study_count`
  (contagens com `groupBy`), `vct_get_field_definitions`, `vct_get_field_values`, `vct_get_study_record` (ficha
  completa com datas planejadas, critérios, desfechos, financiamento, investigadores e locais com distância),
  `vct_get_study_results` e `vct_find_eligible` (paciente animal → estudos recrutando). Somente leitura, sem chave
  de API, com cache e limite de concorrência.
- **Snapshots datados do registro** (`vct-sciento snapshot`, `vct_snapshot`): coleta completa retomável (~1 min),
  tabelas CSV, manifesto com SHA-256 e cobertura dos campos, e alertas de mudança no formato do site. Nenhum dado
  pessoal é guardado: nome, e-mail e telefone de contato são descartados na coleta.
- **Seleção do tema e triagem por critérios** (`topic init`, `select`, `review`; `vct_topic_select`,
  `vct_topic_adjudicate`, `vct_topic_review`): especificação `topic.yaml` com dicionário PT/ES → EN, regra
  automática auditável (incluído, revisar, excluído, com motivo), triagem do agente contra critérios explícitos de
  inclusão e exclusão, decisão humana dos incertos e amostra de auditoria; relatório da triagem com fluxo,
  motivos e concordância (kappa, precisão da regra com IC de Wilson).
- **Normalização** (`normalize`): instituição responsável e centros participantes, financiadores, classes de
  desfecho e tesauro de termos, com dicionários curados e relatório do que falta curar.
- **Identificadores ROR** das instituições (`enrich ror`), confirmados por domínio ou por país e nome, com
  dicionário curado (`ror.csv`); o ROR aparece no ranking de instituições e no relatório.
- **Análises descritivas contra a linha de base** (`analyze`, `vct_analyze`): produção e tendência, perfil,
  financiamento, instituições e geografia (Gini, HHI, Lorenz, multicêntricos), investigadores (Lotka), desenho,
  transparência e termos. Resultado principal como tamanho de efeito com IC 95% (Newcombe, Hodges–Lehmann, Sen);
  p e q (Benjamini–Hochberg) como material suplementar.
- **Redes e estrutura temática** (extra `[sciento]`): colaboração entre instituições, financiador × instituição e
  coocorrência de termos com association strength, layout VOS, clusters Leiden e análise de sensibilidade;
  mapa temático, evolução por período, trend topics, estrutura conceitual (MCA) e three-field. Análises que o tema
  não sustenta são omitidas com aviso.
- **Relatório** (`report`, `run`; `vct_report`, `vct_run`, `vct_report_query`) em HTML, DOCX e PDF, em português,
  inglês e espanhol, com figuras PNG/SVG, avisos, métodos, parâmetros e tabela suplementar. O PDF sai pelo
  WeasyPrint e, sem as bibliotecas do sistema (Windows), pelo ReportLab, com o mesmo conteúdo, sumário com
  links, marcadores e numeração de páginas; `VCT_PDF_ENGINE` força um motor.
- **Monitoramento** (`monitor`, `vct_monitor`): diferenças estudo a estudo entre snapshots, atualização do tema
  mantendo a triagem, relatório "o que mudou" e rotina agendável.
- Skills `vct-guide` e `vct-topic-screening`, regras para o agente, `install.sh` (Claude Code e Antigravity),
  página do projeto (`site/`, GitHub Pages) e READMEs em português, inglês e espanhol.

### Decisões
- O plugin não vincula estudos a publicações: o protótipo (PubMed/OpenAlex) não passou da calibração (precisão
  de até 31% por par), e a pergunta é de meta-pesquisa, não de cienciometria. A transparência é medida pelos
  resultados postados no registro. Detalhes em [`docs/PLANO.md`](docs/PLANO.md), decisão 3b.
