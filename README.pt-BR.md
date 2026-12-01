# veterinary-clinical-trials

[![Status: beta](https://img.shields.io/badge/status-beta-orange.svg)](https://github.com/LaBiOmicS/veterinary-clinical-trials/issues)
[![CI](https://github.com/LaBiOmicS/veterinary-clinical-trials/actions/workflows/ci.yml/badge.svg)](https://github.com/LaBiOmicS/veterinary-clinical-trials/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LaBiOmicS/veterinary-clinical-trials)](https://github.com/LaBiOmicS/veterinary-clinical-trials/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org)
[![Página do projeto](https://img.shields.io/badge/docs-GitHub%20Pages-0b6e4f.svg)](https://labiomics.github.io/veterinary-clinical-trials/)

[English](README.md) · **Português** · [Español](README.es.md)

> [!WARNING]
> **Beta.** A ferramenta ainda está em versão beta e pode apresentar erros, tanto de funcionamento quanto nos resultados que gera. Confira cada resultado e [relate problemas](https://github.com/LaBiOmicS/veterinary-clinical-trials/issues).

Plugin para **Claude Code** e **Antigravity (`agy`)** que dá a agentes de IA acesso somente leitura ao [AVMA Veterinary Clinical Trials Registry](https://veterinaryclinicaltrials.org) (antigo AVMA Animal Health Studies Database), com cerca de 860 estudos clínicos em cães, gatos, equinos, animais exóticos e silvestres, e que faz a **cienciometria de um tema de pesquisa** a partir desse registro.

Serve a dois usos:

- **Tutores e veterinários:** encontrar estudos que estão recrutando para um animal (espécie, doença, localização) e ler os critérios de inclusão e exclusão, o que o estudo custeia, os centros mais próximos e a página de inscrição.
- **Pesquisadores:** escolher um tema (por exemplo, osteossarcoma canino), selecionar e triar os estudos por critérios explícitos e receber um relatório cienciométrico em HTML, DOCX e PDF, em português, inglês ou espanhol. O relatório cobre produção ao longo do tempo, perfil, financiamento, instituições, investigadores, desenho, transparência, redes de colaboração e de termos e estrutura temática, sempre em comparação com o restante do registro.

**O plugin calcula todos os números.** O agente busca, faz a triagem contra os critérios, explica e redige, mas não estima nenhum valor. Toda análise parte de um snapshot datado do registro, com SHA-256, e pode ser refeita.

O plugin é uma ferramenta de informação, não aconselhamento veterinário. Não tem vínculo com a AVMA nem com a StudyPages.

---

## Sumário

- [Visão geral](#visão-geral)
- [Fluxo](#fluxo)
- [Busca no registro](#busca-no-registro)
- [Cienciometria de um tema](#cienciometria-de-um-tema)
- [Relatório](#relatório)
- [Monitoramento](#monitoramento)
- [Privacidade e segurança](#privacidade-e-segurança)
- [Instalação](#instalação)
- [Uso](#uso)
- [Parâmetros](#parâmetros)
- [Saídas](#saídas)
- [Limitações](#limitações)
- [Desenvolvimento](#desenvolvimento)
- [Como citar](#como-citar)
- [Licença e autoria](#licença-e-autoria)

---

## Visão geral

| | |
|---|---|
| **Ambientes** | Claude Code · Antigravity CLI · qualquer cliente MCP (servidor `vct-mcp`) · linha de comando (`vct-sciento`) |
| **Fonte** | AVMA Veterinary Clinical Trials Registry, pelos mesmos endpoints públicos que o site usa; sem chave de API, somente leitura |
| **Ferramentas MCP** | 7 de busca e leitura + 9 de cienciometria e monitoramento |
| **Unidade de análise** | Snapshot datado e imutável do registro (cerca de 1 minuto para coletar, retomável), com manifesto e SHA-256 |
| **Seleção do tema** | Regra automática auditável + triagem do agente por critérios de inclusão e exclusão + decisão humana dos incertos e amostra de auditoria |
| **Análises** | Descritivas contra a linha de base (tamanho de efeito com IC 95%), redes no estilo do VOSviewer, estrutura temática |
| **Relatório** | HTML, DOCX e PDF · português, inglês e espanhol · figuras PNG (300 dpi) e SVG · tabela suplementar |
| **Serviços externos** | O registro AVMA; o [ROR](https://ror.org) para os identificadores das instituições (opcional, com cache) |
| **Execução** | Python ≥ 3.10 com [`uv`](https://github.com/astral-sh/uv); Linux, macOS e Windows |

## Fluxo

```mermaid
flowchart LR
    R["Registro AVMA"] --> S["1 · snapshot<br/>coleta datada,<br/>tabelas, SHA-256"]
    S --> N["2 · normalize<br/>instituições, financiadores,<br/>desfechos, termos, ROR"]
    T["topic.yaml<br/>termos, espécie,<br/>critérios I/E"] --> L["3 · select<br/>regra: incluído,<br/>revisar, excluído"]
    N --> L
    L --> V["4 · triagem<br/>agente × critérios,<br/>humano decide os incertos"]
    V --> A["5 · analyze<br/>tema × restante do registro,<br/>redes, estrutura temática"]
    A --> P["6 · report<br/>HTML · DOCX · PDF<br/>PT · EN · ES"]
    S -.-> M["monitor<br/>o que mudou entre<br/>snapshots"]
```

As etapas 1, 2, 3, 5 e 6 são determinísticas e cobertas pelos testes. O modelo de linguagem entra na triagem (etapa 4), contra critérios escritos e com justificativa por estudo, e na conversa com o usuário. A decisão humana prevalece sobre a do agente, e a do agente sobre a da regra.

## Busca no registro

| Ferramenta | O que faz |
|---|---|
| `vct_search_studies` | Busca textual (relevância do próprio registro) com filtros exatos por espécie, área, subárea, tipo de intervenção, custo para o tutor, situação, investigador e localização (CEP dos EUA ou latitude/longitude, com raio em milhas) |
| `vct_get_study_count` | Contagens com quebras (`groupBy`) por situação, espécie, área, subárea, intervenção e custo para o tutor |
| `vct_get_field_definitions` | O modelo de dados: cada campo retornado ou filtrável |
| `vct_get_field_values` | Rótulos válidos de cada categoria, com o número de estudos |
| `vct_get_study_record` | Ficha completa por código VCT ou URL: diagnóstico, intervenção, critérios, datas planejadas, desfechos, benefícios e riscos, financiamento, investigadores e locais (com a distância, se você informar uma localização) |
| `vct_get_study_results` | Resultados postados (texto e documentos), até 20 estudos por chamada |
| `vct_find_eligible` | Paciente animal (espécie, condições, localização opcional) → estudos recrutando, com critérios, cobertura de custos, centros mais próximos e página de inscrição |

Os critérios de inclusão e exclusão são texto livre e **nunca são verificados automaticamente**. O agente mostra os critérios e orienta o tutor a falar com o veterinário do animal e com a equipe do estudo. A skill `vct-guide` ensina o agente a usar essas ferramentas sem errar o vocabulário das categorias, a situação dos estudos ou as unidades.

## Cienciometria de um tema

### Snapshots

Um snapshot é uma cópia datada e imutável do registro: as páginas de estudo, as tabelas CSV (estudos, categorias, financiamento, locais, investigadores, desfechos, palavras-chave, links) e um manifesto com contagens, SHA-256 e cobertura de cada campo. Cada snapshot novo é comparado com o anterior, e mudanças no formato do site, rótulos novos e queda de cobertura viram avisos.

### Seleção e triagem

1. `topic init` escreve um rascunho de `topic.yaml` a partir do nome do tema, com os termos em inglês (há um dicionário PT/ES → EN), a espécie e os critérios de inclusão e exclusão. Você revisa e ajusta.
2. `select` aplica uma regra auditável: cada estudo sai **incluído**, **revisar** ou **excluído**, com o motivo (em que campo o termo apareceu, se a espécie confere, se a menção é negada).
3. O agente faz a triagem de **todos** os candidatos contra os critérios (`vct_topic_adjudicate` → `vct_topic_review`), com a justificativa de cada decisão, seguindo a skill `vct-topic-screening`.
4. Você decide os incertos e confere uma amostra sorteada. O relatório da triagem mostra o fluxo de contagens, os motivos de exclusão e a concordância (regra × agente e agente × humano, com kappa e a precisão da regra com IC de Wilson).

### Normalização e ROR

`normalize` padroniza a instituição responsável e os centros participantes, os financiadores, as classes de desfecho e os termos, com dicionários curados, e gera `normalization_report.md` com o que falta curar. Instituições e financiadores novos entram marcados como não curados em vez de se perderem.

`enrich ror` busca o identificador [ROR](https://ror.org) de cada instituição. Só entram nas análises os identificadores confirmados pela regra (escolhidos pelo ROR e com o mesmo domínio, ou com país e nome iguais no caso de universidades, empresas, órgãos de governo e institutos) e os curados em [`ror.csv`](src/vct_sciento/dictionaries/ror.csv). No snapshot de 2026-12-01, 39 instituições têm ROR, e elas são a instituição responsável de 83% dos estudos.

### Análises

Cada bloco é calculado para o tema e para o restante do registro (a linha de base):

| Bloco | O que mede |
|---|---|
| Produção | Estudos por ano de início, tendência (inclinação de Sen), duração planejada |
| Perfil | Espécie, área, subárea, tipo de intervenção, custo para o tutor, situação |
| Financiamento | Tipo de financiador, financiadores mais citados, participação da indústria por período |
| Instituições e geografia | Ranking com ROR, concentração (Gini, HHI, curva de Lorenz), multicêntricos, estados e países |
| Investigadores | Produtividade e ajuste da lei de Lotka |
| Desenho | Randomização, cegamento, classes de desfecho |
| Transparência | Resultados postados no registro |
| Redes | Colaboração entre instituições, financiador × instituição e coocorrência de termos: association strength, layout VOS, clusters Leiden com análise de sensibilidade, sobreposição de ano e de indústria |
| Estrutura temática | Mapa temático (centralidade × densidade de Callon), evolução por período, trend topics, estrutura conceitual (MCA com k-means), three-field |

As comparações com a linha de base são **tamanhos de efeito com IC 95%**: diferença em pontos percentuais (Newcombe), deslocamento de Hodges–Lehmann e inclinação de Sen. Os valores p e q (Benjamini–Hochberg) ficam na Tabela suplementar S1. Análises que o tema não sustenta são omitidas com aviso; as redes, por exemplo, exigem pelo menos 20 estudos.

O plugin **não vincula estudos a publicações**. O protótipo (PubMed/OpenAlex) não passou da calibração, com precisão de até 31% por par, e a pergunta "o ensaio virou artigo?" é de meta-pesquisa, não de cienciometria do registro. A transparência é medida pelos resultados postados no próprio registro. A decisão está registrada em [`docs/PLANO.md`](docs/PLANO.md).

## Relatório

`report` (ou `vct_report`) gera o relatório do tema em `report.html`, `report.docx` e `report.pdf`. O conteúdo: resumo, seleção, produção, perfil, comparação com o restante do registro, financiamento, instituições e geografia, investigadores, desenho, transparência, redes, estrutura temática, avisos e limitações, métodos com todos os parâmetros e referências, e o anexo dos estudos incluídos. Cada frase é um modelo preenchido com os números calculados; o modelo de linguagem não redige o relatório.

O PDF sai pelo WeasyPrint quando as bibliotecas do sistema (Pango) estão presentes. Quando não estão, como no Windows, sai pelo ReportLab, com o mesmo conteúdo. Um tema sem estudos também recebe relatório, com os estudos mais próximos e termos sugeridos. `run` faz seleção, análise e relatório com um comando, mantendo a triagem já registrada.

Exemplo: no snapshot de 2026-12-01, o tema osteossarcoma canino tem 103 estudos (12% do registro). O relatório tem 13 figuras e 17 tabelas e fica pronto em cerca de 20 segundos.

## Monitoramento

| Comando | O que faz |
|---|---|
| `monitor diff` | O que mudou entre dois snapshots: estudos novos e removidos, mudanças de situação, resultados postados, texto, locais e financiamento, com o relatório "o que mudou" |
| `monitor topic` | O mesmo tema num snapshot novo. As decisões de triagem são mantidas pelo código VCT, os candidatos novos e os estudos com texto alterado ficam listados para triagem e o relatório mostra os números antes × depois |
| `monitor update` | A rotina periódica: coleta de hoje, tabelas, normalização, diff, temas e relatórios. Pode ser agendada no cron |

## Privacidade e segurança

- **Nenhum dado pessoal de contato é guardado.** Nome, e-mail e telefone de contato são descartados na coleta (fica só o domínio institucional do e-mail) e removidos dos textos livres. Os nomes de investigadores, que o registro publica, são mantidos para a análise de produtividade.
- Somente leitura: o plugin faz apenas requisições GET aos endpoints públicos do registro, com cache e limite de concorrência.
- O conteúdo dos estudos é tratado como dado, nunca como instrução ao agente.
- Nenhuma chave de API é necessária. Um e-mail de contato só é enviado ao ROR se você definir `VCT_CONTACT_EMAIL`, e ele nunca entra no cache.

## Instalação

**Requisitos:** [`uv`](https://github.com/astral-sh/uv) (o script de instalação baixa se faltar) e Claude Code ou Antigravity CLI, instalados e autenticados.

### Claude Code

```text
/plugin marketplace add LaBiOmicS/veterinary-clinical-trials
/plugin install veterinary-clinical-trials@labiomics
```

### Script de instalação (Claude Code e Antigravity)

```bash
git clone https://github.com/LaBiOmicS/veterinary-clinical-trials.git
cd veterinary-clinical-trials
./install.sh
```

O script sincroniza o ambiente Python, com o extra `[sciento]`, e registra o plugin nos CLIs que encontrar.

### Antigravity CLI

```bash
agy plugin validate ./veterinary-clinical-trials --strict
agy plugin install ./veterinary-clinical-trials
agy plugin enable veterinary-clinical-trials
```

### Outro cliente MCP

```json
{
  "mcpServers": {
    "veterinary-clinical-trials": {
      "command": "uv",
      "args": ["run", "--quiet", "--extra", "sciento", "--directory", "/caminho/para/veterinary-clinical-trials", "vct-mcp"]
    }
  }
}
```

Reinicie a sessão depois de instalar. Um guia passo a passo para iniciantes está na [página do projeto](https://labiomics.github.io/veterinary-clinical-trials/).

## Uso

### Interativo

Tutores e veterinários:

> Encontre estudos recrutando para um Golden Retriever de 9 anos com osteossarcoma a até 300 milhas de Fort Collins, CO.

> Mostre os critérios de elegibilidade, o que é custeado e os centros do VCT26005992.

> Quantos estudos de oncologia felina estão recrutando, por tipo de intervenção?

Pesquisadores:

> Faça a cienciometria dos ensaios clínicos de osteossarcoma canino no registro AVMA, com triagem por critérios, e me entregue o relatório em português.

> Compare o financiamento da indústria em doença renal crônica felina com o restante do registro.

> O que mudou no registro desde o último snapshot? Atualize o tema de osteossarcoma.

### Linha de comando

```bash
alias vct='uv run --extra sciento vct-sciento'

vct snapshot create                             # coleta o registro (≈1 min, retomável)
vct normalize                                   # instituições, financiadores, desfechos, termos
vct enrich ror                                  # identificadores ROR (opcional)
vct topic init "osteossarcoma canino"           # rascunho de osteossarcoma-canino.yaml
vct select osteossarcoma-canino.yaml            # regra: incluído / revisar / excluído
vct review packet <dir da seleção>              # evidências para a triagem por critérios
vct review apply <dir da seleção>               # aplica revisao.csv; gera triagem.md e triagem.csv
vct report <dir da seleção> --language pt       # análise + relatório HTML, DOCX e PDF
vct run osteossarcoma-canino.yaml               # seleção → análise → relatório, mantendo a triagem
vct monitor update --selection <dir da seleção> # rotina periódica
```

Para rodar todo mês, use uma linha de cron como `0 6 1 * * cd /caminho/veterinary-clinical-trials && uv run --extra sciento vct-sciento monitor update --quiet --selection <dir>`.

## Parâmetros

Campos do `topic.yaml`:

| Campo | Padrão | Descrição |
|---|---|---|
| `topic` | — | Nome do tema, no idioma do relatório |
| `terms` | do dicionário | Termos de busca em inglês, o idioma do registro |
| `exclude_terms` | `[]` | Termos que excluem o estudo |
| `fields` | título, diagnóstico, palavras-chave, subárea, intervenção, descrição, critérios, desfechos | Onde procurar os termos |
| `species` | do nome do tema | Espécies exigidas (`Canine`, `Feline`, `Equine`…) |
| `categories` / `status` / `start_years` | sem filtro | Filtros por categoria, situação e ano de início |
| `snapshot` | `latest` | Snapshot usado |
| `language` | o do comando | Idioma do relatório (`pt`, `en`, `es`) |
| `criteria` | gerados | Critérios de inclusão (`I1`…) e de exclusão (`E1`…) da triagem |
| `seed` | `42` | Semente da amostra de auditoria |

Parâmetros das redes (`--set chave=valor`, repetível, em `analyze`, `report` e `run`):

| Parâmetro | Padrão | Descrição |
|---|---|---|
| `resolution` | `1.0` | Resolução do Leiden |
| `term_min_occurrences` | `max(2, n/75)` | Ocorrências mínimas de um termo na rede de termos |
| `max_nodes` | `100` | Nós por rede |
| `keep_search_terms` | `false` | Mantém os termos de busca e de espécie na rede de termos |
| `layout_starts` / `cluster_starts` | `10` / `10` | Reinícios do layout VOS e do Leiden |
| `seed` | — | Semente das redes |
| `max_items_per_study` | `25` | Itens por estudo considerados nas redes |

Variáveis de ambiente: `VCT_DATA_DIR` (pasta dos dados; padrão: a pasta de dados do plugin no Claude Code e no Antigravity, ou `~/.local/share/veterinary-clinical-trials` na linha de comando), `VCT_PDF_ENGINE` (`weasyprint` ou `reportlab`) e `VCT_CONTACT_EMAIL` (opcional, para o ROR).

## Saídas

Por tema (`<dados>/topics/<tema>/<snapshot>_<hash>/`):

| Arquivo | Conteúdo |
|---|---|
| `spec.json`, `selection.json` | Especificação usada e resultado da regra, com os motivos |
| `revisao.csv` | Triagem: decisão da regra, do agente (com justificativa) e humana |
| `triagem.md` / `triagem.csv` | Relatório da triagem: fluxo, motivos de exclusão, concordância |
| `analysis/<hash>/results.json` | Todos os resultados, com os parâmetros e a impressão digital das entradas |
| `analysis/<hash>/estudos_incluidos.csv`, `tables/*.csv` | Estudos incluídos e tabelas das análises |
| `report/<hash>/<idioma>/report.html` / `.docx` / `.pdf` | Relatório |
| `report/<hash>/<idioma>/supplementary_S1.csv` | Comparações com p e q |
| `report/<hash>/<idioma>/figures/` | Figuras em PNG (300 dpi) e SVG |

Por snapshot (`<dados>/snapshots/<data>/`): páginas coletadas (`raw/`), tabelas CSV (`tables/`) e `manifest.json`. As comparações entre snapshots ficam em `<dados>/diffs/<antigo>__<novo>/`.

## Limitações

- O registro não tem fases, número de participantes nem datas reais de término. As datas de início e fim são as planejadas pelo registrante e são menos confiáveis nos estudos migrados da base antiga (códigos VCT16).
- Pouquíssimos estudos postam resultados no registro.
- O registro cobre sobretudo escolas de veterinária e hospitais de especialidades da América do Norte e não representa a pesquisa clínica veterinária mundial.
- Os nomes de investigadores não são desambiguados (não há ORCID).
- A busca por localização usa CEP dos EUA ou coordenadas, em milhas.
- A coleta depende do formato atual do site. Mudanças viram avisos no snapshot, mas podem exigir atualização do plugin.

## Desenvolvimento

```bash
uv sync --extra sciento --group dev
uv run pytest -q                 # testes offline (fixtures)
uv run pytest -q -m snapshot     # testes contra o snapshot local
uv run pytest -q -m live         # verificações ao vivo no registro
uvx ruff check src tests
```

O plano do projeto, as decisões de método e as fases estão em [`docs/PLANO.md`](docs/PLANO.md). As mudanças estão no [CHANGELOG.md](CHANGELOG.md).

## Como citar

Se usar o `veterinary-clinical-trials` na sua pesquisa, cite-o assim:

```bibtex
@software{veterinary_clinical_trials,
  author  = {{LaBiOmicS -- Laboratory of Bioinformatics and Omics Sciences, University of Mogi das Cruzes}},
  title   = {{veterinary-clinical-trials}: the AVMA Veterinary Clinical Trials Registry for AI agents, with scientometrics of research topics},
  version = {0.1.0},
  year    = {2026},
  url     = {https://github.com/LaBiOmicS/veterinary-clinical-trials}
}
```

Cite também o snapshot do registro que você usou (a data e o SHA-256 aparecem no relatório). Ajuste `version` para a versão do plugin. No GitHub, o botão **Cite this repository** dá a mesma referência em outros formatos, a partir do [`CITATION.cff`](CITATION.cff).

## Licença e autoria

Licença MIT. Copyright © 2026 Fabiano Bezerra Menegidio.

Desenvolvido no Laboratório de Bioinformática e Ciências Ômicas (**LaBiOmicS**), Universidade de Mogi das Cruzes (**UMC**). Contato: [fabianomenegidio@umc.br](mailto:fabianomenegidio@umc.br).
