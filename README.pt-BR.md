# MCP de Ensaios Clínicos Veterinários (registro AVMA)

*[English](README.md)*

Servidor MCP e plugin para **Claude Code** e **Antigravity** (`agy`) que dá a agentes de IA acesso somente
leitura ao [AVMA Veterinary Clinical Trials Registry](https://veterinaryclinicaltrials.org) (antigo AVMA
Animal Health Studies Database): cerca de 860 estudos veterinários em cães, gatos, equinos, animais
exóticos/silvestres e de produção. As ferramentas espelham as do MCP do ClinicalTrials.gov, adaptadas ao
modelo de dados do registro veterinário.

## Ferramentas

| Ferramenta | O que faz |
|---|---|
| `vct_search_studies` | Busca textual (relevância do próprio registro) + filtros exatos por espécie, área, subárea, tipo de intervenção, incentivo financeiro, status, investigador e localização (CEP dos EUA ou lat/lon + raio). Índice compacto paginado. |
| `vct_get_study_count` | Contagens com quebras opcionais (`groupBy`) por status, espécie, área, subárea, intervenção e incentivo financeiro. |
| `vct_get_field_definitions` | O modelo de dados: cada campo retornado ou filtrável. |
| `vct_get_field_values` | Rótulos válidos das categorias com número de estudos (opcionalmente só os que estão recrutando). |
| `vct_get_study_record` | Ficha completa por código VCT ou URL: diagnóstico, intervenção, critérios de inclusão/exclusão, desenho, desfechos, benefícios/riscos, financiamento, investigadores, locais com coordenadas (`nearLocation` calcula distâncias) e links. |
| `vct_get_study_results` | Resultados publicados (texto e documentos), até 20 estudos por chamada, com desfechos declarados e links. |
| `vct_find_eligible` | Paciente animal (espécie + condições + localização opcional) → estudos recrutando, com critérios, cobertura de custos, locais mais próximos e página de inscrição. Os critérios não são verificados automaticamente. |

O plugin inclui também o skill `vct-guide` (como usar as ferramentas sem respostas erradas) e regras para o agente.

## Snapshots do registro (para análise)

```bash
uv run vct-sciento snapshot create   # coleta as ~860 páginas de estudo (cerca de 1 min, retomável)
uv run vct-sciento snapshot list
```

Um snapshot é uma cópia datada e imutável do registro, com tabelas CSV (estudos, categorias, tipos de
financiamento, locais, investigadores, desfechos, palavras-chave, links) e um manifesto (contagens,
SHA-256, cobertura dos campos). Fica em `VCT_DATA_DIR` ou `~/.local/share/veterinary-clinical-trials`. Para
agentes, o mesmo está na ferramenta MCP `vct_snapshot`. **Nenhum dado pessoal é guardado**: nome de contato,
e-mail e telefone são descartados na coleta (fica só o domínio institucional do e-mail) e removidos dos
textos livres.

## Seleção de um tema e triagem

```bash
uv run vct-sciento topic init "osteossarcoma canino"   # rascunho de topic.yaml (termos, espécie, critérios)
uv run vct-sciento select osteossarcoma-canino.yaml    # regra automática: incluído / revisar / excluído
uv run vct-sciento review packet <dir>                 # evidências para a triagem por critérios
uv run vct-sciento review apply <dir>                  # aplica revisao.csv e gera triagem.md / triagem.csv
```

O agente faz a triagem de **todos** os candidatos contra os critérios de inclusão e exclusão
(`vct_topic_adjudicate` → `vct_topic_review`), com justificativa por estudo; você decide os incertos e confere
uma amostra sorteada, e sua decisão prevalece. O plugin gera o relatório da triagem com os critérios, o fluxo
de contagens, os motivos de exclusão e as métricas de concordância (regra × agente, agente × humano).

### Normalização e dados novos

`uv run vct-sciento normalize` padroniza instituições (responsável e centros), financiadores, classes de
desfecho e termos, e gera `normalization_report.md` com a cobertura e o que falta curar. Cada novo snapshot
é comparado com o anterior: mudanças no formato do site, rótulos novos e queda de cobertura viram avisos;
instituições e financiadores novos entram marcados como não curados em vez de se perderem.

### Análises

`uv run vct-sciento analyze <dir da seleção>` (ou `vct_analyze`) calcula, para o tema e para o restante do
registro: produção por ano e tendência, perfil (espécie, área, subárea, intervenção, custo para o tutor),
financiamento, instituições e geografia (ranking, concentração, multicêntricos), investigadores (Lotka),
desenho, transparência e termos. Monta também as redes como o VOSviewer (association strength, layout VOS,
clusters Leiden com teste de sensibilidade, overlay de ano e de indústria): colaboração entre instituições,
financiador × instituição e coocorrência de termos, e a estrutura temática (mapa temático, temas por período,
trend topics, estrutura conceitual por MCA, three-field). Análises que um tema pequeno não sustenta (redes
exigem pelo menos 20 estudos) são omitidas com aviso. Os parâmetros das redes mudam com
`--set resolution=1.5` (repetível). Saída: `results.json`, tabelas CSV e a lista dos estudos incluídos.
As redes e o relatório precisam do extra `[sciento]` (numpy, scipy, igraph, matplotlib, python-docx, weasyprint), instalado pelo `install.sh`.

### Relatório

`uv run vct-sciento report <dir da seleção> --language pt` (ou `vct_report`) gera `report.html`,
`report.docx` e `report.pdf` em português, inglês ou espanhol: resumo, seleção, produção, perfil, comparação
com o restante do registro, financiamento, instituições, investigadores, desenho, transparência, redes,
estrutura temática, avisos, métodos com parâmetros e referências, e o anexo dos estudos incluídos. Cada frase é
um modelo preenchido com os números calculados. As comparações são tamanhos de efeito com IC 95% (diferença
em pontos percentuais por Newcombe, deslocamento de Hodges–Lehmann, inclinação de Sen); os valores p e q
(Benjamini–Hochberg) ficam na Tabela suplementar S1 (`supplementary_S1.csv`). As figuras ficam em `figures/`,
em PNG (300 dpi) e SVG. Temas sem estudos recebem um relatório com os estudos mais próximos e termos sugeridos.

`uv run vct-sciento run topic.yaml` faz tudo com um comando (seleção → análise → relatório), mantendo a
triagem já registrada em `revisao.csv`. `vct_report_query` lê qualquer valor dos resultados.

### Monitoramento

- `uv run vct-sciento monitor diff` (ou `vct_monitor`): o que mudou entre o snapshot mais recente e o anterior —
  estudos novos e removidos, transições de situação, resultados publicados, texto, locais e financiamento —,
  com o relatório "o que mudou" (`diffs/<antigo>__<novo>/`).
- `uv run vct-sciento monitor topic --selection <dir>`: o mesmo tema no snapshot novo. As decisões de triagem
  são mantidas pelo código VCT; os candidatos novos e os estudos com texto alterado ficam listados para
  triagem; o relatório mostra os números principais antes × depois.
- `uv run vct-sciento monitor update --selection <dir> ...`: a rotina periódica (coleta de hoje, tabelas,
  normalização, diff, temas, relatórios). Para rodar todo mês, adicione ao cron uma linha como
  `0 6 1 * * cd /caminho/veterinary-clinical-trials && uv run --extra sciento vct-sciento monitor update --quiet --selection <dir>`.

## Instalação

Requer [uv](https://docs.astral.sh/uv/) (o instalador baixa se não houver).

```bash
git clone https://github.com/LaBiOmicS/veterinary-clinical-trials
cd veterinary-clinical-trials
./install.sh          # registra o plugin no Antigravity (agy) e no Claude Code
```

No Claude Code, pelo marketplace:

```text
/plugin install veterinary-clinical-trials --marketplace LaBiOmicS/veterinary-clinical-trials
```

Como servidor MCP avulso em qualquer cliente MCP:

```json
{
  "mcpServers": {
    "veterinary-clinical-trials": {
      "command": "uv",
      "args": ["run", "--quiet", "--directory", "/caminho/para/veterinary-clinical-trials", "vct-mcp"]
    }
  }
}
```

## Exemplos de pedidos

- *Encontre estudos recrutando para um Golden Retriever de 9 anos com osteossarcoma a até 300 milhas de Fort Collins, CO.*
- *Quantos estudos de oncologia felina estão recrutando, por tipo de intervenção?*
- *Mostre os critérios de elegibilidade, desfechos e financiamento do VCT26005992.*

## Como funciona

O registro roda na plataforma StudyPages. O servidor usa os mesmos endpoints públicos (GET) que o front-end
do site chama (`/avma/studies/search/json/`, `searchcategories`, `suggest`, `suggest-redirect`) e lê os
blocos JSON embutidos em cada página de estudo. O registro inteiro cabe numa única resposta de busca, então
os filtros categóricos são aplicados localmente e de forma exata; as respostas ficam em cache por uma hora e
as requisições têm limite de concorrência. Não há chave de API nem acesso de escrita.

## Limitações

- O registro não tem fases, número de participantes nem datas de início/término.
- Pouquíssimos estudos publicam resultados.
- A busca por localização usa CEP dos EUA ou coordenadas, em milhas.
- É uma ferramenta de informação, não aconselhamento veterinário; a inclusão é decidida com o veterinário do
  animal e a equipe do estudo. Sem vínculo com a AVMA ou a StudyPages.

## Desenvolvimento

```bash
uv sync --group dev
uv run pytest            # testes offline (fixtures)
uv run pytest -m live    # verificações ao vivo no registro
uvx ruff check src tests
```

## Licença

MIT — Prof. Dr. Fabiano Bezerra Menegidio, LaBiOmicS / UMC.
