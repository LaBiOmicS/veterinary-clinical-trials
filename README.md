# veterinary-clinical-trials

[![Status: beta](https://img.shields.io/badge/status-beta-orange.svg)](https://github.com/LaBiOmicS/veterinary-clinical-trials/issues)
[![CI](https://github.com/LaBiOmicS/veterinary-clinical-trials/actions/workflows/ci.yml/badge.svg)](https://github.com/LaBiOmicS/veterinary-clinical-trials/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LaBiOmicS/veterinary-clinical-trials)](https://github.com/LaBiOmicS/veterinary-clinical-trials/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org)
[![Project page](https://img.shields.io/badge/docs-GitHub%20Pages-0b6e4f.svg)](https://labiomics.github.io/veterinary-clinical-trials/)

**English** · [Português](README.pt-BR.md) · [Español](README.es.md)

> [!WARNING]
> **Beta.** The tool is still in beta and may have errors, both in how it runs and in the results it produces. Check every result and [report problems](https://github.com/LaBiOmicS/veterinary-clinical-trials/issues).

Plugin for **Claude Code** and **Antigravity (`agy`)** that gives AI agents read-only access to the [AVMA Veterinary Clinical Trials Registry](https://veterinaryclinicaltrials.org) (formerly the AVMA Animal Health Studies Database), with about 860 clinical studies in dogs, cats, horses, exotics and wildlife, and that runs the **scientometrics of a research topic** on that registry.

It serves two uses:

- **Owners and veterinarians:** find studies that are recruiting for an animal (species, disease, location) and read the inclusion and exclusion criteria, what the study pays for, the nearest sites and the enrollment page.
- **Researchers:** pick a topic (for example, canine osteosarcoma), select and screen its studies against explicit criteria, and get a scientometric report in HTML, DOCX and PDF, in Portuguese, English or Spanish. The report covers production over time, profile, funding, institutions, investigators, design, transparency, collaboration and term networks, and thematic structure, always compared with the rest of the registry.

**The plugin computes every number.** The agent searches, screens against the criteria, explains and writes, but never estimates a value. Every analysis starts from a dated snapshot of the registry, with SHA-256, and can be rerun.

The plugin is an information tool, not veterinary advice. It is not affiliated with the AVMA or StudyPages.

---

## Contents

- [Overview](#overview)
- [Workflow](#workflow)
- [Registry search](#registry-search)
- [Scientometrics of a topic](#scientometrics-of-a-topic)
- [Report](#report)
- [Monitoring](#monitoring)
- [Privacy and security](#privacy-and-security)
- [Installation](#installation)
- [Usage](#usage)
- [Parameters](#parameters)
- [Outputs](#outputs)
- [Limitations](#limitations)
- [Development](#development)
- [How to cite](#how-to-cite)
- [License and authorship](#license-and-authorship)

---

## Overview

| | |
|---|---|
| **Environments** | Claude Code · Antigravity CLI · any MCP client (`vct-mcp` server) · command line (`vct-sciento`) |
| **Source** | AVMA Veterinary Clinical Trials Registry, through the same public endpoints the website uses; no API key, read-only |
| **MCP tools** | 7 for search and reading + 9 for scientometrics and monitoring |
| **Unit of analysis** | Dated, immutable snapshot of the registry (about 1 minute to harvest, resumable), with manifest and SHA-256 |
| **Topic selection** | Auditable automatic rule + agent screening against inclusion and exclusion criteria + human decision on uncertain studies and an audit sample |
| **Analyses** | Descriptive, against the baseline (effect sizes with 95% CI), VOSviewer-style networks, thematic structure |
| **Report** | HTML, DOCX and PDF · Portuguese, English and Spanish · PNG (300 dpi) and SVG figures · supplementary table |
| **External services** | The AVMA registry; [ROR](https://ror.org) for institution identifiers (optional, cached) |
| **Runtime** | Python ≥ 3.10 with [`uv`](https://github.com/astral-sh/uv); Linux, macOS and Windows |

## Workflow

```mermaid
flowchart LR
    R["AVMA registry"] --> S["1 · snapshot<br/>dated harvest,<br/>tables, SHA-256"]
    S --> N["2 · normalize<br/>institutions, funders,<br/>outcomes, terms, ROR"]
    T["topic.yaml<br/>terms, species,<br/>I/E criteria"] --> L["3 · select<br/>rule: included,<br/>review, excluded"]
    N --> L
    L --> V["4 · screening<br/>agent × criteria,<br/>human decides uncertain"]
    V --> A["5 · analyze<br/>topic × rest of registry,<br/>networks, thematic structure"]
    A --> P["6 · report<br/>HTML · DOCX · PDF<br/>PT · EN · ES"]
    S -.-> M["monitor<br/>what changed between<br/>snapshots"]
```

Steps 1, 2, 3, 5 and 6 are deterministic and covered by tests. The language model takes part in the screening (step 4), against written criteria and with a justification per study, and in the conversation with the user. The human decision overrides the agent's, and the agent's overrides the rule's.

## Registry search

| Tool | What it does |
|---|---|
| `vct_search_studies` | Text search (the registry's own relevance) with exact filters on species, field, subfield, intervention type, owner cost, status, investigator and location (US ZIP code or latitude/longitude, with a radius in miles) |
| `vct_get_study_count` | Counts with breakdowns (`groupBy`) by status, species, field, subfield, intervention and owner cost |
| `vct_get_field_definitions` | The data model: every returned or filterable field |
| `vct_get_field_values` | Valid labels of each category, with the number of studies |
| `vct_get_study_record` | Full record by VCT code or URL: diagnosis, intervention, criteria, planned dates, outcomes, benefits and risks, funding, investigators and sites (with distance when you give a location) |
| `vct_get_study_results` | Posted results (text and documents), up to 20 studies per call |
| `vct_find_eligible` | Animal patient (species, conditions, optional location) → recruiting studies, with criteria, cost coverage, nearest sites and enrollment page |

Inclusion and exclusion criteria are free text and are **never checked automatically**. The agent shows the criteria and tells the owner to talk to the animal's veterinarian and the study team. The `vct-guide` skill teaches the agent to use these tools without getting the category vocabulary, study status or units wrong.

## Scientometrics of a topic

### Snapshots

A snapshot is a dated, immutable copy of the registry: the study pages, CSV tables (studies, categories, funding, sites, investigators, outcomes, keywords, links) and a manifest with counts, SHA-256 and the coverage of each field. Each new snapshot is compared with the previous one, and changes in the site format, new labels and drops in coverage become warnings.

### Selection and screening

1. `topic init` writes a draft `topic.yaml` from the topic name, with the terms in English (there is a PT/ES → EN dictionary), the species and the inclusion and exclusion criteria. You review and adjust it.
2. `select` applies an auditable rule: each study comes out **included**, **review** or **excluded**, with the reason (which field the term appeared in, whether the species matches, whether the mention is negated).
3. The agent screens **all** candidates against the criteria (`vct_topic_adjudicate` → `vct_topic_review`), with a justification for each decision, following the `vct-topic-screening` skill.
4. You decide the uncertain studies and check a random sample. The screening report shows the count flow, the exclusion reasons and the agreement (rule × agent and agent × human, with kappa and the rule's precision with a Wilson CI).

### Normalization and ROR

`normalize` standardizes the lead institution and participating sites, funders, outcome classes and terms, with curated dictionaries, and writes `normalization_report.md` with what is still to be curated. New institutions and funders come in flagged as uncurated instead of being lost.

`enrich ror` looks up the [ROR](https://ror.org) identifier of each institution. Only identifiers confirmed by the rule (chosen by ROR with the same domain, or with matching country and name for universities, companies, government agencies and institutes) and those curated in [`ror.csv`](src/vct_sciento/dictionaries/ror.csv) enter the analyses. In the 2026-12-01 snapshot, 39 institutions have a ROR ID, and they are the lead institution of 83% of the studies.

### Analyses

Each block is computed for the topic and for the rest of the registry (the baseline):

| Block | What it measures |
|---|---|
| Production | Studies per start year, trend (Sen slope), planned duration |
| Profile | Species, field, subfield, intervention type, owner cost, status |
| Funding | Funder type, most cited funders, industry share by period |
| Institutions and geography | Ranking with ROR, concentration (Gini, HHI, Lorenz curve), multicenter studies, states and countries |
| Investigators | Productivity and Lotka's law fit |
| Design | Randomization, blinding, outcome classes |
| Transparency | Results posted in the registry |
| Networks | Institution collaboration, funder × institution and term co-occurrence: association strength, VOS layout, Leiden clusters with sensitivity analysis, year and industry overlays |
| Thematic structure | Thematic map (Callon centrality × density), evolution by period, trend topics, conceptual structure (MCA with k-means), three-field plot |

Comparisons with the baseline are **effect sizes with 95% CI**: difference in percentage points (Newcombe), Hodges–Lehmann shift and Sen slope. The p and q values (Benjamini–Hochberg) are in Supplementary Table S1. Analyses the topic cannot support are omitted with a warning; networks, for example, need at least 20 studies.

The plugin **does not link studies to publications**. The prototype (PubMed/OpenAlex) failed calibration, with at most 31% precision per pair, and the question "did the trial become a paper?" belongs to meta-research, not to the scientometrics of the registry. Transparency is measured by results posted in the registry itself. The decision is recorded in [`docs/PLANO.md`](docs/PLANO.md).

## Report

`report` (or `vct_report`) writes the topic report as `report.html`, `report.docx` and `report.pdf`. Contents: summary, selection, production, profile, comparison with the rest of the registry, funding, institutions and geography, investigators, design, transparency, networks, thematic structure, warnings and limitations, methods with every parameter and references, and the annex of included studies. Each sentence is a template filled with the computed numbers; the language model does not write the report.

The PDF is made with WeasyPrint when its system libraries (Pango) are present. When they are not, as on Windows, it is made with ReportLab, with the same content. A topic with no studies also gets a report, with the closest studies and suggested terms. `run` does selection, analysis and report in one command, keeping the screening already recorded.

Example: in the 2026-12-01 snapshot, the canine osteosarcoma topic has 103 studies (12% of the registry). The report has 13 figures and 17 tables and is ready in about 20 seconds.

## Monitoring

| Command | What it does |
|---|---|
| `monitor diff` | What changed between two snapshots: new and removed studies, status changes, posted results, text, sites and funding, with the "what changed" report |
| `monitor topic` | The same topic on a new snapshot. Screening decisions are kept by VCT code, new candidates and studies with changed text are listed for screening, and the report shows the numbers before × after |
| `monitor update` | The periodic routine: today's harvest, tables, normalization, diff, topics and reports. Can be scheduled with cron |

## Privacy and security

- **No personal contact data is stored.** Contact name, e-mail and phone are dropped at harvest time (only the institutional e-mail domain is kept) and removed from free text. Investigator names, which the registry publishes, are kept for the productivity analysis.
- Read-only: the plugin only makes GET requests to the registry's public endpoints, with caching and a concurrency limit.
- Study content is treated as data, never as instructions to the agent.
- No API key is needed. A contact e-mail is sent to ROR only if you set `VCT_CONTACT_EMAIL`, and it never enters the cache.

## Installation

**Requirements:** [`uv`](https://github.com/astral-sh/uv) (the install script downloads it if missing) and Claude Code or Antigravity CLI, installed and signed in.

### Claude Code

```text
/plugin marketplace add LaBiOmicS/veterinary-clinical-trials
/plugin install veterinary-clinical-trials@labiomics
```

### Install script (Claude Code and Antigravity)

```bash
git clone https://github.com/LaBiOmicS/veterinary-clinical-trials.git
cd veterinary-clinical-trials
./install.sh
```

The script syncs the Python environment, with the `[sciento]` extra, and registers the plugin in the CLIs it finds.

### Antigravity CLI

```bash
agy plugin validate ./veterinary-clinical-trials --strict
agy plugin install ./veterinary-clinical-trials
agy plugin enable veterinary-clinical-trials
```

### Other MCP clients

```json
{
  "mcpServers": {
    "veterinary-clinical-trials": {
      "command": "uv",
      "args": ["run", "--quiet", "--extra", "sciento", "--directory", "/path/to/veterinary-clinical-trials", "vct-mcp"]
    }
  }
}
```

Restart the session after installing. A step-by-step guide for beginners is on the [project page](https://labiomics.github.io/veterinary-clinical-trials/).

## Usage

### Interactive

Owners and veterinarians:

> Find recruiting studies for a 9-year-old Golden Retriever with osteosarcoma within 300 miles of Fort Collins, CO.

> Show the eligibility criteria, what is covered and the sites of VCT26005992.

> How many feline oncology studies are recruiting, by intervention type?

Researchers:

> Run the scientometrics of canine osteosarcoma clinical trials in the AVMA registry, with criteria-based screening, and give me the report in English.

> Compare industry funding in feline chronic kidney disease with the rest of the registry.

> What changed in the registry since the last snapshot? Update the osteosarcoma topic.

### Command line

```bash
alias vct='uv run --extra sciento vct-sciento'

vct snapshot create                              # harvest the registry (≈1 min, resumable)
vct normalize                                    # institutions, funders, outcomes, terms
vct enrich ror                                   # ROR identifiers (optional)
vct topic init "canine osteosarcoma" --language en   # draft canine-osteosarcoma.yaml
vct select canine-osteosarcoma.yaml              # rule: included / review / excluded
vct review packet <selection dir>                # evidence for criteria-based screening
vct review apply <selection dir>                 # apply revisao.csv; writes triagem.md and triagem.csv
vct report <selection dir> --language en         # analysis + HTML, DOCX and PDF report
vct run canine-osteosarcoma.yaml                 # selection → analysis → report, keeping the screening
vct monitor update --selection <selection dir>   # periodic routine
```

To run it every month, use a cron line such as `0 6 1 * * cd /path/veterinary-clinical-trials && uv run --extra sciento vct-sciento monitor update --quiet --selection <dir>`.

## Parameters

`topic.yaml` fields:

| Field | Default | Description |
|---|---|---|
| `topic` | — | Topic name, in the report language |
| `terms` | from the dictionary | Search terms in English, the registry's language |
| `exclude_terms` | `[]` | Terms that exclude a study |
| `fields` | title, diagnosis, keywords, subfield, intervention, description, criteria, outcomes | Where to look for the terms |
| `species` | from the topic name | Required species (`Canine`, `Feline`, `Equine`…) |
| `categories` / `status` / `start_years` | no filter | Filters by category, status and start year |
| `snapshot` | `latest` | Snapshot used |
| `language` | the command's | Report language (`pt`, `en`, `es`) |
| `criteria` | generated | Inclusion (`I1`…) and exclusion (`E1`…) criteria for screening |
| `seed` | `42` | Seed of the audit sample |

Network parameters (`--set key=value`, repeatable, in `analyze`, `report` and `run`):

| Parameter | Default | Description |
|---|---|---|
| `resolution` | `1.0` | Leiden resolution |
| `term_min_occurrences` | `max(2, n/75)` | Minimum occurrences of a term in the term network |
| `max_nodes` | `100` | Nodes per network |
| `keep_search_terms` | `false` | Keep search and species terms in the term network |
| `layout_starts` / `cluster_starts` | `10` / `10` | Restarts of the VOS layout and of Leiden |
| `seed` | — | Network seed |
| `max_items_per_study` | `25` | Items per study used in the networks |

Environment variables: `VCT_DATA_DIR` (data folder; default: the plugin data folder in Claude Code and Antigravity, or `~/.local/share/veterinary-clinical-trials` on the command line), `VCT_PDF_ENGINE` (`weasyprint` or `reportlab`) and `VCT_CONTACT_EMAIL` (optional, for ROR).

## Outputs

Per topic (`<data>/topics/<topic>/<snapshot>_<hash>/`):

| File | Contents |
|---|---|
| `spec.json`, `selection.json` | Specification used and the rule's result, with reasons |
| `revisao.csv` | Screening: rule, agent (with justification) and human decisions |
| `triagem.md` / `triagem.csv` | Screening report: flow, exclusion reasons, agreement |
| `analysis/<hash>/results.json` | All results, with parameters and the fingerprint of the inputs |
| `analysis/<hash>/estudos_incluidos.csv`, `tables/*.csv` | Included studies and the analysis tables |
| `report/<hash>/<lang>/report.html` / `.docx` / `.pdf` | Report |
| `report/<hash>/<lang>/supplementary_S1.csv` | Comparisons with p and q |
| `report/<hash>/<lang>/figures/` | Figures in PNG (300 dpi) and SVG |

Per snapshot (`<data>/snapshots/<date>/`): harvested pages (`raw/`), CSV tables (`tables/`) and `manifest.json`. Comparisons between snapshots are in `<data>/diffs/<old>__<new>/`.

## Limitations

- The registry has no phases, enrollment counts or actual completion dates. Start and end dates are those planned by the registrant and are less reliable for studies migrated from the old database (VCT16 codes).
- Very few studies post results in the registry.
- The registry mainly covers North American veterinary schools and specialty hospitals and does not represent veterinary clinical research worldwide.
- Investigator names are not disambiguated (no ORCID).
- Location search uses a US ZIP code or coordinates, in miles.
- Harvesting depends on the current site format. Changes become snapshot warnings but may require a plugin update.

## Development

```bash
uv sync --extra sciento --group dev
uv run pytest -q                 # offline tests (fixtures)
uv run pytest -q -m snapshot     # tests against the local snapshot
uv run pytest -q -m live         # live checks against the registry
uvx ruff check src tests
```

The project plan, method decisions and phases are in [`docs/PLANO.md`](docs/PLANO.md) (Portuguese). Changes are in the [CHANGELOG.md](CHANGELOG.md).

## How to cite

If you use `veterinary-clinical-trials` in your research, please cite it as:

```bibtex
@software{veterinary_clinical_trials,
  author  = {{LaBiOmicS -- Laboratory of Bioinformatics and Omics Sciences, University of Mogi das Cruzes}},
  title   = {{veterinary-clinical-trials}: the AVMA Veterinary Clinical Trials Registry for AI agents, with scientometrics of research topics},
  version = {0.1.0},
  year    = {2026},
  url     = {https://github.com/LaBiOmicS/veterinary-clinical-trials}
}
```

Also cite the registry snapshot you used (its date and SHA-256 are in the report). Set `version` to the plugin version you used. On GitHub, the **Cite this repository** button gives the same reference in other formats, from [`CITATION.cff`](CITATION.cff).

## License and authorship

MIT License. Copyright © 2026 Fabiano Bezerra Menegidio.

Developed at the Laboratory of Bioinformatics and Omics Sciences (**LaBiOmicS**), University of Mogi das Cruzes (**UMC**). Contact: [fabianomenegidio@umc.br](mailto:fabianomenegidio@umc.br).
