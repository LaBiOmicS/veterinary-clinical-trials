# Veterinary Clinical Trials MCP (AVMA registry)

*[Português](README.pt-BR.md)*

MCP server and plugin for **Claude Code** and **Antigravity** (`agy`) that gives AI agents read-only access
to the [AVMA Veterinary Clinical Trials Registry](https://veterinaryclinicaltrials.org) (formerly the AVMA
Animal Health Studies Database): ~860 veterinary studies in dogs, cats, horses, exotics/wildlife and
agricultural animals. Its tool surface mirrors the ClinicalTrials.gov MCP, adapted to the veterinary
registry's data model.

## Tools

| Tool | What it does |
|---|---|
| `vct_search_studies` | Full-text search (registry relevance) + exact filters on species, primary field, sub-field, intervention type, financial incentive, status, investigator and location (US ZIP or lat/lon + radius). Paginated compact index. |
| `vct_get_study_count` | Counts with optional `groupBy` breakdowns (status, species, primaryField, subfield, interventionType, financialIncentive). |
| `vct_get_field_definitions` | The data model: every field the tools return or filter on. |
| `vct_get_field_values` | Valid category labels with study counts (optionally only recruiting studies). |
| `vct_get_study_record` | Full record by VCT code or URL: diagnosis, intervention, inclusion/exclusion criteria, design, outcomes, benefits/risks, funding, investigators, sites with coordinates (`nearLocation` adds distances), links. |
| `vct_get_study_results` | Posted results text and documents (up to 20 studies per call), with declared outcomes and links. |
| `vct_find_eligible` | Animal patient (species + conditions + optional location) → recruiting candidates with criteria, cost coverage, nearest sites and sign-up page. Criteria are not machine-checked. |

The plugin also ships the `vct-guide` skill (how to use the tools without wrong answers) and agent rules.

## Registry snapshots (for analysis)

```bash
uv run vct-sciento snapshot create   # harvest all ~860 study pages (about 1 min, resumable)
uv run vct-sciento snapshot list
```

A snapshot is a dated, immutable copy of the registry with CSV tables (studies, categories, funding types,
sites, investigators, outcomes, keywords, links) and a manifest (counts, SHA-256, field coverage). It is
stored in `VCT_DATA_DIR` or `~/.local/share/veterinary-clinical-trials`. The same is available to agents as
the `vct_snapshot` MCP tool. **No personal data is kept**: contact names, e-mails and phone numbers are
dropped at harvest (only the institutional e-mail domain remains) and redacted from free text.

## Topic selection and screening

```bash
uv run vct-sciento topic init "canine osteosarcoma"    # draft topic.yaml (terms, species, criteria)
uv run vct-sciento select canine-osteosarcoma.yaml     # automatic rule: included / review / excluded
uv run vct-sciento review packet <dir>                 # evidence for criteria-based screening
uv run vct-sciento review apply <dir>                  # apply revisao.csv, write triagem.md / triagem.csv
```

The agent screens **every** candidate against the inclusion and exclusion criteria
(`vct_topic_adjudicate` → `vct_topic_review`), with a justification per study; you decide the uncertain ones
and check a random audit sample, and your decision prevails. The plugin writes the screening report with the
criteria, the count flow, exclusion reasons and agreement metrics (rule × agent, agent × human).

### Normalization and new data

`uv run vct-sciento normalize` standardizes institutions (lead and sites), funders, outcome classes and terms,
and writes `normalization_report.md` with coverage and what still needs curation. Each new snapshot is
compared with the previous one: site format changes, new labels and coverage drops become warnings; new
institutions and funders are kept, flagged as not curated, instead of being lost.

### Analyses

`uv run vct-sciento analyze <selection dir>` (or `vct_analyze`) computes, for the topic and for the rest of
the registry: production by year and trend, profile (species, field, sub-field, intervention, owner cost
coverage), funding, institutions and geography (ranking, concentration, multicenter), investigators (Lotka),
design, transparency and terms. It also builds the networks the way VOSviewer does (association strength,
VOS layout, Leiden clusters with a sensitivity check, year and industry overlays): institution collaboration,
funder × institution and term co-occurrence, plus the thematic structure (thematic map, themes by period,
trend topics, MCA conceptual structure, three-field flows). Analyses that a small topic cannot support
(networks need at least 20 studies) are omitted with a warning. Network parameters can be changed with
`--set resolution=1.5` (repeatable). Output: `results.json`, CSV tables and the list of included studies.
Networks and the report need the `[sciento]` extra (numpy, scipy, igraph, matplotlib, python-docx, weasyprint), installed by `install.sh`.

### Report

`uv run vct-sciento report <selection dir> --language en` (or `vct_report`) writes `report.html`,
`report.docx` and `report.pdf` in Portuguese, English or Spanish: summary, selection, production, profile,
comparisons with the rest of the registry, funding, institutions, investigators, design, transparency, networks,
thematic structure, warnings, methods with parameters and references, and the annex of included studies. Every
sentence is a template filled with the computed numbers. Comparisons are effect sizes with 95% CIs (Newcombe
difference in percentage points, Hodges–Lehmann shift, Sen slope); p and q values (Benjamini–Hochberg) are in
Supplementary Table S1 (`supplementary_S1.csv`). Figures are saved as PNG (300 dpi) and SVG in `figures/`.
Topics with no studies get a report with the closest studies and suggested terms.

`uv run vct-sciento run topic.yaml` does everything with one command (selection → analysis → report), keeping
the screening already recorded in `revisao.csv`. `vct_report_query` reads any value of the results.

### Monitoring

- `uv run vct-sciento monitor diff` (or `vct_monitor`): what changed between the latest snapshot and the previous
  one — new and removed studies, status transitions, results posted, changed text, sites and funding — with a
  "what changed" report (`diffs/<old>__<new>/`).
- `uv run vct-sciento monitor topic --selection <dir>`: the same topic on the newer snapshot. Screening
  decisions are carried over by VCT code; new candidates and studies whose text changed are listed for
  screening; the report shows the headline numbers before × after.
- `uv run vct-sciento monitor update --selection <dir> ...`: the periodic routine (harvest today, tables,
  normalization, diff, topics, reports). To run it monthly, add a cron line such as
  `0 6 1 * * cd /path/to/veterinary-clinical-trials && uv run --extra sciento vct-sciento monitor update --quiet --selection <dir>`.

## Install

Requires [uv](https://docs.astral.sh/uv/) (the installer fetches it if missing).

```bash
git clone https://github.com/LaBiOmicS/veterinary-clinical-trials
cd veterinary-clinical-trials
./install.sh          # registers the plugin in Antigravity (agy) and Claude Code
```

Claude Code, from the marketplace:

```text
/plugin install veterinary-clinical-trials --marketplace LaBiOmicS/veterinary-clinical-trials
```

As a standalone MCP server in any MCP client:

```json
{
  "mcpServers": {
    "veterinary-clinical-trials": {
      "command": "uv",
      "args": ["run", "--quiet", "--directory", "/path/to/veterinary-clinical-trials", "vct-mcp"]
    }
  }
}
```

## Example prompts

- *Find recruiting trials for a 9-year-old Golden Retriever with osteosarcoma within 300 miles of Fort Collins, CO.*
- *How many feline oncology studies are recruiting, by intervention type?*
- *Show the eligibility criteria, outcomes and funding of VCT26005992.*

## How it works

The registry runs on the StudyPages platform. The server uses the same public GET endpoints the site's own
front end calls (`/avma/studies/search/json/`, `searchcategories`, `suggest`, `suggest-redirect`) and reads
the JSON blocks embedded in each study page. The whole registry fits in one search response, so
categorical filters are applied locally and exactly; responses are cached for one hour and requests are
rate-limited. There is no API key and no write access.

## Limits

- No phases, enrollment counts or start/completion dates exist in the registry.
- Results are posted for very few studies.
- Location search uses US ZIP codes or coordinates, in miles.
- This is an information tool, not veterinary advice; enrolment is decided with the animal's veterinarian
  and the study team. Not affiliated with or endorsed by the AVMA or StudyPages.

## Development

```bash
uv sync --group dev
uv run pytest            # offline tests (fixtures)
uv run pytest -m live    # live checks against the registry
uvx ruff check src tests
```

## License

MIT — Prof. Dr. Fabiano Bezerra Menegidio, LaBiOmicS / UMC.
