# Plano: plugin de cienciometria dos ensaios clínicos do registro AVMA

Estado: proposta, 25/11/2026. Base: MCP `veterinary-clinical-trials` v0.1.0 deste repositório.

## 1. O que o plugin faz

O usuário escolhe um **tema**, por exemplo *osteossarcoma canino*. O plugin:

1. **Seleciona os ensaios do tema no registro AVMA** (veterinaryclinicaltrials.org), usando o MCP deste
   repositório. É a **única fonte de ensaios**.
2. **Faz a cienciometria** desses ensaios: produção no tempo, espécies, áreas, intervenções, financiamento,
   instituições, geografia, redes, temas e desenho.
3. **Gera o relatório** com texto, figuras e tabelas.

**Quem calcula é o código do plugin**: determinístico, testado e reproduzível, inclusive o texto do
relatório, montado por modelos a partir dos resultados. O agente (Claude Code ou Antigravity) pode trabalhar
**junto**: ajudar a definir e refinar o tema, revisar a seleção dos estudos, propor análises e parâmetros,
explicar os métodos e discutir o relatório. Ele não produz números por conta própria: quando precisa de um
resultado, chama o plugin. Tudo roda também sem agente, pela linha de comando `vct-sciento`.

O plugin não redige artigos nem exporta para outras ferramentas. O tipo de análise toma como referência o que
VOSviewer e Bibliometrix fazem com bases bibliográficas.

## 2. O que o registro oferece (verificado em 25/11/2026)

**Tamanho:** 859 estudos. Por espécie: cães 736, gatos 116, equinos 25, exóticos/silvestres 6, animais de
produção 3. Cerca de metade é oncologia.

**Tamanho típico de um tema** (busca textual):

| Tema | Estudos | Tema | Estudos |
|---|---|---|---|
| linfoma | 109 | dermatite atópica | 21 |
| osteossarcoma | 107 | diabetes | 20 |
| osteoartrite | 36 | epilepsia | 19 |
| hemangiossarcoma | 28 | doença mitral | 10 |
| laminite | 1 | **mastite** | **0** |

Consequências:
- A maioria dos temas tem **10 a 110 estudos**. O plugin precisa adaptar as análises ao tamanho do tema e
  comparar o tema com o restante do registro (a "linha de base").
- Temas de animais de produção quase não existem no registro. Para esses, o relatório diz isso logo no
  início e mostra o que existe de mais próximo (mesma espécie, área ou intervenção), sem inventar análise.
- A busca do próprio registro trata termos compostos como "OU" ("chronic kidney disease" → 417 estudos,
  porque basta "disease"). Por isso a seleção do tema é feita **localmente**, sobre o snapshot completo,
  com frase exata, sinônimos e categorias (seção 4.2).

**Cobertura dos campos** (amostra aleatória de 60 estudos):

| Campo | Cobertura | Uso |
|---|---|---|
| Datas de início e fim (`d_sv_values`, a acrescentar ao MCP) | 100% | produção no tempo, duração, overlay temporal |
| E-mail de contato → domínio | 100% | instituição responsável |
| Locais (facility + coordenadas) | 98%; 25% multicêntricos | geografia, colaboração entre instituições |
| Diagnóstico, intervenção | ~100% | temas, coocorrência |
| Critérios de inclusão/exclusão, desfecho primário | 97% | desenho, tipos de desfecho, complexidade da elegibilidade |
| Tipo de financiamento / nomes dos financiadores | 97% / 63% | perfil e rede de financiamento |
| Palavras-chave | 78% (mediana 3) | coocorrência |
| Investigadores ≥ 2 | 10% | coautoria fraca (rede de investigadores só como complemento) |
| Randomização marcada | 28% | desenho declarado (o "não" pode ser "não informado") |
| Texto de resultados | 5% | transparência |
| Categorias (espécie, área, subárea, intervenção, incentivo ao tutor, status) | ~100% | estratificação de tudo |

Não existem no registro: fase, tamanho amostral, publicações. O código `VCT16…` marca estudos migrados da
base antiga AHSD (datas e status menos confiáveis).

## 3. Dados: snapshot do registro

O MCP ganha a coleta completa: cards + páginas dos ~860 estudos, com concorrência 4, cache em disco e
retomada, em 5 a 10 minutos. O resultado é um **snapshot datado** em `data/snapshots/AAAA-MM-DD/`:

- tabelas CSV (UTF-8): `studies`, `categories`, `funding_types`, `sites` (com estado e país),
  `investigators`, `outcomes`, `keywords`, `links`;
- `raw/` com os blocos JSON de cada página, para reprocessar sem coletar de novo;
- `manifest.json` com data UTC, versão, contagens, SHA-256 de cada tabela, cobertura dos campos e erros.

**Sem dados pessoais**: nome de contato, e-mail e telefone são descartados já na coleta, inclusive no `raw/`.
Fica só o **domínio institucional** do e-mail (ex.: `colostate.edu`). E-mails e telefones citados nos textos
livres viram `[email]` e `[telefone]`. A ficha do estudo no MCP também não mostra contato pessoal. Snapshots periódicos
permitem comparar coletas (novos estudos, mudanças de status). Toda análise registra qual snapshot usou.

## 4. Fluxo

### 4.1 Especificação (`topic.yaml`)
`vct-sciento topic init "osteossarcoma canino"` gera o rascunho a partir dos dicionários PT/ES→EN
(`src/vct_sciento/dictionaries/`):
```yaml
topic: osteossarcoma canino
terms: [osteosarcoma, bone tumor, bone cancer, bone tumour]   # frases inteiras; plural simples; hífen = espaço
exclude_terms: []                                             # excluem quando aparecem em campo forte
fields: [title, diagnosis, keywords, subfield, intervention, description, inclusion_criteria, outcomes,
         exclusion_criteria]
categories: {}            # opcional: rótulos exatos do registro, ex. {subfield: [Epilepsy]}
species: [Canine]
status: []
start_years: null
snapshot: latest
language: pt
seed: 42
criteria:                 # elegibilidade da triagem (padrão gerado; o usuário edita)
  inclusion:
    - {id: I1, text: "O objeto principal do estudo é osteossarcoma canino: ..."}
    - {id: I2, text: "A espécie estudada inclui: Canine."}
  exclusion:
    - {id: E1, text: "O tema aparece só como critério de elegibilidade, comorbidade, sinal clínico, ..."}
    - {id: E2, text: "O tema é citado só como contexto, exemplo, histórico ou aplicação futura ..."}
    - {id: E3, text: "A menção ao tema é negada ou excluída ..."}
```
O agente pode ajudar a montar e refinar, mas o arquivo é a referência: rodar de novo reproduz tudo.

### 4.2 Seleção e triagem (✅ fase 2)
1. **Regra automática** (`vct-sciento select`, `vct_topic_select`): termo no título ou diagnóstico, ou dois
   sinais fortes (palavra-chave, rótulo de subárea, categoria pedida) → `incluído`; um único sinal forte ou só
   campos fracos → `revisar`; termo só nos critérios de exclusão, termo de exclusão, menção negada
   ("non-", "except", "without"…) ou fora de espécie/status/anos → `excluído`. Cada estudo leva o motivo.
2. **Triagem do agente por critérios** (`vct_topic_adjudicate` → `vct_topic_review(reviewer="agente")`): o
   agente avalia **todos** os candidatos, inclusive os excluídos pela regra, só com o texto do pacote, e
   registra `incluir/excluir/incerto`, os critérios atendidos/aplicados e a justificativa. O plugin rejeita
   decisões incoerentes com os critérios (incluir exige todos os I e nenhum E).
3. **Revisão humana** (`revisao.csv`, coluna `decisao_manual`, ou `reviewer="humano"`): decide os `incerto` e
   confere a amostra de auditoria sorteada com a semente (20 candidatos). Precedência: humano > agente > regra.
4. **Relatório da triagem** (`triagem.md` + `triagem.csv`, gerados pelo plugin): critérios, fluxo de contagens,
   motivos de exclusão por critério, regra × agente, agente × humano (concordância e kappa), precisão da regra
   na amostra (IC 95% de Wilson) e a tabela estudo a estudo com critério e justificativa.
- Saídas em `<dados>/topics/<tema>/<snapshot>_<hash>/`: `spec.json`, `selection.json`, `revisao.csv`,
  `triagem.md`, `triagem.csv`. A planilha nunca é sobrescrita por uma nova seleção.
- Limite: só entram como candidatos estudos que citam algum termo ou categoria; o relatório avisa.

### 4.3 Normalização (✅ fase 3)
`vct-sciento normalize` (também roda ao criar/reconstruir um snapshot; MCP `vct_snapshot(action="normalize")`).
Saída fora do snapshot imutável: `<dados>/normalized/<snapshot>/<hash dicionários+código>/`.
- **Instituição responsável** (`study_institutions.csv`): domínio institucional do e-mail → dicionário curado
  (`institutions.csv`, 97 entradas com tipo, país, estado); e-mail genérico → primeiro local; domínio novo →
  entidade `domain:…` marcada como não curada.
- **Centros participantes** (`site_institutions.csv`): padrões curados (escolas, redes cujo nome aparece);
  demais hospitais por chave automática (sem endereço, sem filial "– cidade", erros de digitação por
  similaridade no mesmo estado, siglas como CASE/WVRC pelas iniciais); placeholders, cidades e nomes de
  pessoa não viram instituição. Nenhum hospital é atribuído a rede por conhecimento externo.
- **Financiadores** (`study_funders.csv`): aliases curados sobre o texto livre (+ instituições acadêmicas);
  o que sobra vira financiador `unmapped:…`, mantido e listado para curadoria.
- **Desfechos** (`study_outcomes.csv`): classes por regras, multirrótulo.
- **Termos** (`study_terms.csv`): palavras-chave e diagnóstico, por tesauro (dog/dogs/canine → canine; OSA →
  osteosarcoma) e singular simples.
- Datas: já normalizadas no snapshot (fase 1).
- Resultado em 25/11/2026: instituição responsável resolvida em 99,7% (curada 99,3%); locais 98,8%; texto de
  financiamento com financiador 97,5% (curado 82,4%); desfechos classificados 85,1%.

## 5. Análises (código do plugin)

Cada análise sai para o tema e, quando faz sentido, **comparada à linha de base** (restante do registro).

| Bloco | Análises | Referência |
|---|---|---|
| Produção | estudos por ano de início, tendência, duração, status no tempo, recrutando agora | Bibliometrix *Annual Production* |
| Perfil | espécie, área/subárea, tipo de intervenção, quem paga pelo tutor (incentivo financeiro) | — |
| Financiamento | tipos e principais financiadores, indústria × fundação × governo × instituição, por período | — |
| Instituições e geografia | ranking, concentração (Lorenz/Gini/HHI), mapa dos centros, estados/províncias, multicêntricos | *Most Relevant Affiliations* |
| Investigadores | produtividade (distribuição tipo Lotka, com aviso de n pequeno) | *Lotka* |
| Redes | colaboração entre instituições (estudos multicêntricos), financiador–instituição (bipartida), coocorrência de termos | VOSviewer |
| Método das redes | contagem completa ou fracionária, association strength, Leiden, **layout VOS**, visualizações de rede, overlay (ano médio, tipo de financiamento) e densidade | van Eck & Waltman; Traag et al. |
| Estrutura temática | mapa temático (centralidade × densidade), evolução por períodos, trend topics, estrutura conceitual (MCA + k-means), three-field (financiador → instituição → subárea; intervenção → desfecho → espécie) | Callon; Cobo et al.; Aria & Cuccurullo |
| Desenho | randomização, cegamento, grupo controle, número e tipo de desfechos, extensão dos critérios, por período | meta-research |
| Transparência | proporção com resultados no registro, por período e tipo de financiamento | — |

**Implementação da fase 4** (`src/vct_sciento/analysis/`, só biblioteca padrão): o resultado principal de cada
comparação é um **tamanho de efeito com IC 95%**: diferença em pontos percentuais (IC de Newcombe, conferido
contra o statsmodels), deslocamento de Hodges–Lehmann nas variáveis numéricas e inclinação de Sen nas
tendências (IC de Gilbert; cobertura de ~95% conferida por simulação). Os testes (Fisher, Mann-Whitney,
Mann-Kendall) com BH dentro de cada tabela ficam como informação secundária (tabelas e material suplementar).
O registro é um censo; os intervalos são lidos sob a visão de superpopulação. Os ICs não são ajustados para
multiplicidade (o q de BH é), e o texto do relatório deve dizer isso. Períodos: até 3 faixas contíguas de anos com ≥ 10 estudos cada; o ano
do snapshot (incompleto) fica fora das tendências e dos períodos. Saída em
`<seleção>/analysis/<hash>/`: `results.json` (com `results_sha256` e as impressões digitais das entradas),
`tables/*.csv` e `estudos_incluidos.csv`. Grupo controle e tipo de estudo estão vazios no registro e não são
analisados.

**Implementação da fase 5** (`analysis/networks.py` e `analysis/thematic.py`, extra `[sciento]`: numpy, scipy,
igraph, threadpoolctl; sem o extra, os blocos saem omitidos com aviso):
- **Redes**: colaboração entre instituições (responsável + centros, contagem fracionária; estudos com mais de
  25 instituições ficam de fora, como o padrão do VOSviewer para autores), financiador × instituição
  responsável (bipartida, contagem completa) e coocorrência de termos (contagem completa; os termos de busca
  do tema e os termos de espécie saem, porque aparecem em quase todos os estudos). Nós: ocorrência mínima
  (termos: `max(2, n // 75)`), até 100 nós, maior componente conectado.
- **Método**: association strength → layout VOS (atração 2, repulsão 1, melhor de 10 partidas L-BFGS;
  centralizado, eixo principal na horizontal, distância média 1) → Leiden CPM sobre a association strength
  (resolução 1,0, melhor de 10 partidas pela qualidade do VOSviewer). Sensibilidade: grade de resoluções
  (0,5–2,0) e 20 execuções com outras sementes (ARI médio < 0,8 → aviso de clusters instáveis). Overlay: ano
  médio de início e proporção com financiamento da indústria, por nó e por cluster.
- **Validação do layout** (casos com solução analítica): 2 nós → d = 1/(2s); triângulo → lados 0,5; anel de 6
  → hexágono regular de lado 1 + √3/2; o ótimo supera perturbações; Leiden recupera dois cliques e a
  qualidade confere com a fórmula; ARI em valores de referência.
- **Estrutura temática**: mapa temático (temas = clusters da rede de termos; centralidade e densidade de
  Callon sobre o índice de equivalência; quadrantes pelas medianas; ≥ 3 temas); evolução (mapas por período
  ligados por inclusão e Jaccard quando viáveis, e sempre a proporção de estudos de cada tema global por
  período, com IC de Wilson); trend topics (quartis do ano de início por termo); estrutura conceitual (MCA da
  tabela estudo × termo + k-means, k pela silhueta; ≥ 8 termos e 20 estudos); three-field (financiador →
  instituição → subárea; intervenção → classe de desfecho → espécie; ≥ 5 estudos).
- Parâmetros: `vct-sciento analyze --set chave=valor` ou `vct_analyze(params=…)`; os valores usados vão para
  `results.json` e mudam o diretório de saída. Tempo: ~6 s para osteossarcoma (103 estudos).
- Resultado nos temas de referência (snapshot 25/11/2026, seleção automática): osteossarcoma e linfoma têm as
  três redes, 5–7 temas e estrutura conceitual; osteoartrite (31) só tem rede de colaboração e de termos
  (financiador × instituição e mapa temático omitidos); epilepsia (18) omite redes e análises temáticas.
  Com ~3 palavras-chave por estudo, os mapas por período não são viáveis em nenhum tema; fica a distribuição
  dos temas globais por período.

**Adaptação ao tamanho do tema**: os limiares de rede, o número de clusters e os períodos da evolução são
escolhidos por regra a partir do n. Análises inviáveis são **omitidas com aviso**, nunca forçadas:
mapa temático com poucos termos, evolução com poucos anos, redes com menos de ~20 estudos. Para temas
muito pequenos o relatório vira um perfil descritivo + tabela dos estudos. A sensibilidade dos clusters é
calculada automaticamente.

## 6. O relatório

Gerado inteiramente pelo plugin, em HTML (navegável, figuras interativas) e DOCX/PDF, em PT/EN/ES:

1. **Resumo**: números principais do tema e como se comparam ao registro.
2. **Seleção**: especificação, termos, snapshot (data e hash), incluídos/excluídos e motivos.
3. **Resultados por bloco** (seção 5): figura, tabela e **texto gerado por modelos a partir dos
   resultados**, por exemplo: "Foram identificados 107 estudos de osteossarcoma (2012–2026), 99% em cães.
   Oncologia comparativa … 41% foram total ou parcialmente financiados pela indústria, contra 28% no
   registro …". As frases são montadas pelo código com os valores calculados, sem redação livre.
4. **Avisos**, calculados pelo código: tema com 0 ou poucos estudos, cobertura de cada campo no recorte,
   estudos legados `VCT16`, "não randomizado" que pode ser "não informado", n pequeno por cluster ou
   período, clusters instáveis, ano corrente incompleto.
5. **Métodos e parâmetros**: especificação completa, versão do plugin, referências metodológicas.
6. **Anexos**: planilha dos estudos incluídos (com link para cada página), tabelas de rede e clusters,
   `results.json`.

**Implementação da fase 6** (`src/vct_sciento/report/`): `i18n.py` (rótulos do registro, números por
idioma, frases-modelo PT/EN/ES, motivos de omissão e avisos por código), `figures.py` (matplotlib; PNG 300 dpi e
SVG; paleta categórica validada em ordem fixa, rampa sequencial para o ano médio, rótulos diretos sem
sobreposição), `model.py` (blocos do documento), `render.py` (HTML autocontido com SVG embutido e dados de cada
figura; PDF pelo WeasyPrint a partir do mesmo HTML, A4 com paginação, ou pelo ReportLab a partir do mesmo modelo quando falta o Pango, como no Windows (`VCT_PDF_ENGINE` força um dos dois); DOCX pelo python-docx). Avisos e omissões
saem das análises como código + parâmetros, e o relatório os traduz. Critérios I/E aparecem como escritos na
especificação (idioma do `topic.yaml`). Saída: `<seleção>/report/<hash da análise>/<idioma>/`. Tempo: ~20 s
para osteossarcoma com os três formatos.

## 7. Arquitetura

```
veterinary-clinical-trials/
├── src/vct_mcp/                 # MCP de busca (existente)
│   ├── parse.py                 # + d_sv_values (datas, contato, IACUC, avmaId)
│   ├── harvest.py               # NOVO: coleta completa, cache, retomada
│   └── snapshot.py              # NOVO: tabelas, manifest, diff entre snapshots
├── src/vct_sciento/             # o motor de cienciometria
│   ├── spec.py                  # topic.yaml: validação, defaults, hash
│   ├── select.py                # seleção do tema (frases, sinônimos, categorias) + conferência
│   ├── normalize.py             # instituições, financiadores, datas, desfechos, tesauro
│   ├── analysis/                # production, profile, funding, institutions, geography,
│   │                            #   networks, vos, thematic, design, transparency
│   ├── report/                  # modelos de texto PT/EN/ES, figuras, tabelas, HTML/DOCX/PDF
│   ├── mcp_tools.py             # ferramentas MCP do motor
│   └── cli.py                   # vct-sciento snapshot|select|analyze|report|run
├── skills/
│   ├── vct-guide/               # existente: busca no registro
│   └── vct-scientometrics/      # como o agente trabalha junto com o motor
├── data/dictionaries/           # sinônimos, tesauro, instituições, financiadores, classes de desfecho
└── tests/                       # temas de referência com resultados esperados
```

**Ferramentas MCP novas:**
- `vct_snapshot`: coleta ou atualiza o snapshot.
- `vct_topic_select`: tema → estudos incluídos, revisar e excluídos.
- `vct_topic_review`: aplica a conferência manual.
- `vct_analyze`: roda um bloco ou todos.
- `vct_report`: gera o relatório.
- `vct_run`: fluxo completo.
- `vct_report_query`: consulta números e tabelas de um relatório já gerado.

Todas são interface fina para o mesmo código da CLI e devolvem resumos e caminhos de arquivos, nunca o
corpus inteiro.

**Dependências** (extra `[sciento]`, para o MCP de busca continuar leve): pandas, pyarrow, numpy, scipy,
scikit-learn, networkx, python-igraph + leidenalg, matplotlib, plotly, jinja2, python-docx, openpyxl,
weasyprint (PDF) e reportlab (PDF sem Pango, Windows).

## 8. Fases e critérios de aceite

| Fase | Entrega | Pronto quando |
|---|---|---|
| 1. Snapshot ✅ (25/11/2026) | `d_sv_values` no MCP, coleta completa, tabelas, manifest, `vct-sciento snapshot`, `vct_snapshot` | 859/859 estudos, 0 erros, 55 s; cobertura igual à da amostra; 13 testes offline + 5 ao vivo |
| 2. Seleção do tema ✅ (25/11/2026) | `topic.yaml` com critérios, regra auditável, triagem do agente por critérios, revisão humana, `triagem.md/csv`, `vct_topic_select/adjudicate/review` | 6 temas de referência com teste de regressão; precisão da regra 100% na conferência manual dos incluídos; epilepsia triada inteira pelo agente (38/38; regra × agente: precisão 1,0, sensibilidade 1,0, 1 incerto) |
| 3. Normalização ✅ (25/11/2026) | instituições, centros, financiadores, desfechos, tesauro, relatório de curadoria, alertas | instituição resolvida em 99,7% dos estudos (curada 99,3%) |
| 4. Análises descritivas ✅ (25/11/2026) | produção (tendência Mann-Kendall + Sen), perfil, financiamento, instituições e geografia (Gini/HHI/Lorenz, multicêntricos), investigadores (Lotka), desenho, transparência, termos; tudo contra a linha de base (Fisher, Mann-Whitney, BH, Wilson); `vct-sciento analyze`, `vct_analyze` | `results_sha256` idêntico em execuções repetidas; funções estatísticas conferidas contra scipy/statsmodels (diferença ≤ 5×10⁻⁵, arredondamento) |
| 5. Redes e temática ✅ (01/12/2026) | colaboração, bipartida, coocorrência, layout VOS, Leiden, sensibilidade, overlay, mapa e evolução temática, trend topics, MCA, three-field | layout validado contra casos analíticos (2 nós, triângulo, hexágono); omissão correta em temas pequenos (teste no snapshot: osteoartrite parcial, epilepsia sem redes); `results_sha256` idêntico em execuções repetidas |
| 6. Relatório ✅ (01/12/2026) | modelos de texto PT/EN/ES, HTML/DOCX/PDF, figuras PNG/SVG, avisos, tabela suplementar S1, `vct-sciento report/run`, `vct_report`, `vct_run`, `vct_report_query` | relatório dos 6 temas de referência com um comando (`vct-sciento run`), inclusive os vazios (teste no snapshot) |
| 7. Monitoramento ✅ (01/12/2026) | diff estudo a estudo entre snapshots, atualização do tema com triagem herdada, relatórios "o que mudou" (registro e tema) PT/EN/ES, rotina `vct-sciento monitor update` (agendável), `vct_monitor` | relatório "o que mudou" entre as coletas reais de 25/11 e 01/12/2026 (859 → 859; 7 estudos recrutando → concluído), teste no snapshot; os 6 temas de referência atualizados |
| 8. ROR ✅ (01/12/2026) | identificador ROR das instituições normalizadas (`vct-sciento enrich ror`), dicionário curado `ror.csv`, ROR no ranking de instituições e no relatório | 39 instituições com ROR (35 confirmadas pela regra, 5 curadas), cobrindo a instituição responsável de 83,2% dos estudos; os 35 confirmados conferidos um a um; nenhuma divergência de país |

**Temas de referência para teste:**
- linfoma, com cães e gatos (n ≈ 109);
- osteossarcoma (n ≈ 107);
- osteoartrite (n ≈ 36);
- epilepsia (n ≈ 19);
- laminite (n = 1);
- mastite (n = 0), para testar o caso vazio.

## 8b. Dados novos no registro
- **Coleta**: cada snapshot é uma nova coleta completa; o snapshot compara-se com o anterior (`drift` no
  manifest): queda de estudos > 5%, queda de cobertura de um campo > 10 p.p. (sinal de mudança no formato do
  site) e rótulos novos/sumidos de espécie, área, subárea e status. Os avisos aparecem no CLI, no MCP e na
  seleção de temas.
- **Rótulos novos** (ex.: nova espécie): a especificação aceita qualquer rótulo e a seleção avisa se ele não
  existe no snapshot, em vez de falhar.
- **Instituições e financiadores novos** nunca se perdem: entram como entidades não curadas e o relatório de
  normalização os lista. Novidade medida no histórico: ~10% dos estudos de cada ano vêm de instituição nunca
  vista e 30–50% dos estudos com financiamento citam financiador novo; abaixo dos limiares (instituição curada
  95%, locais 95%, financiador curado 75%, desfechos 80%) o plugin avisa que os dicionários precisam de curadoria.
- **Versões**: a saída normalizada é identificada pelo hash dos dicionários e do código; resultados antigos
  continuam reprodutíveis com o snapshot e a versão em que foram feitos.
- Fase 7 feita: diff estudo a estudo entre snapshots e rotina de atualização (`src/vct_sciento/monitor.py`,
  `report/diffreport.py`). Tipos de mudança: estudo novo/removido, situação, resultados, datas, locais,
  categorias, financiamento, texto, desenho, recrutamento. A triagem passa de uma seleção para a outra pelo
  código VCT, sem sobrescrever decisões já registradas; estudos com texto alterado mantêm a decisão e vão para a
  lista de revisão. Saídas: `diffs/<antigo>__<novo>/` (diff.json, changes/added/removed.csv, relatório) e
  `<seleção nova>/update_from_<antigo>/` (topic_diff.json, changes.csv, relatório).

## 9. Limitações (viram avisos automáticos)

- O registro é voluntário, norte-americano e voltado a pequenos animais: o relatório descreve os ensaios
  **registrados no AVMA**, não toda a pesquisa clínica veterinária do tema.
- Temas pequenos limitam redes e análises temáticas.
- Campos declarados pelo registrante (randomização, financiamento) podem estar incompletos.
- O plugin não verifica se os ensaios foram publicados (decisão 3b).
- Estudos migrados (`VCT16`) têm datas e status menos confiáveis; o relatório oferece análise excluindo-os.
- Parâmetros de rede mudam os clusters: o relatório traz os parâmetros e a sensibilidade.

## 10. Decisões tomadas (25/11/2026)

1. **Plugin único** `veterinary-clinical-trials`, com o MCP de busca e o motor de cienciometria; as
   dependências de análise ficam no extra `[sciento]`.
2. **Relatório em HTML, DOCX e PDF.**
3. **Fonte externa só para enriquecer** os estudos do AVMA, sem acrescentar ensaios: o ROR, para padronizar
   instituições. O vínculo estudo → publicação (OpenAlex/PubMed) foi **retirado** em 01/12/2026 (ver 3b).
3b. **Sem vínculo estudo → publicação** (01/12/2026). O protótipo foi testado numa amostra de calibração de 20
   estudos concluídos, com 201 pares julgados pelo agente. A regra automática chegou no máximo a 31% de
   precisão por par: as outras publicações do mesmo grupo sobre o mesmo tema não se separam do relato do
   ensaio. Na prática, a decisão ficaria com a revisão (agente + humano, ~1000 pares por tema), e não com o
   código. Isso contraria o princípio do plugin, e a pergunta "o ensaio virou artigo?" é de meta-pesquisa, não
   de cienciometria clássica. O plugin fica com a cienciometria dos ensaios registrados; a transparência é
   medida só pelos resultados postados no registro.
4. **Temas de referência**: linfoma, osteossarcoma, osteoartrite, epilepsia, laminite (n = 1) e mastite
   (n = 0).
5. **Triagem pelo agente**: o agente avalia todos os candidatos contra critérios explícitos de inclusão e
   exclusão e o plugin salva o relatório da decisão e dos critérios; o humano decide os incertos e audita uma
   amostra, e prevalece sobre o agente.
6. **Estatística para publicação** (01/12/2026): no texto, tamanhos de efeito com IC 95% (diferença em p.p. por
   Newcombe, Hodges–Lehmann, inclinação de Sen); p e q (BH) só em tabelas e material suplementar, como
   descritivos de um censo.
