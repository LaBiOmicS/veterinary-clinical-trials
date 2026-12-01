---
name: vct-topic-screening
description: >-
  Use when the user wants to select the AVMA registry studies of a research topic for a scientometric
  analysis (e.g. "cienciometria de osteossarcoma canino", "trials on feline CKD for a bibliometric study"),
  to screen them against inclusion/exclusion criteria, or to review false positives of a topic selection.
  Drives vct_topic_select, vct_topic_adjudicate, vct_topic_review, vct_analyze, vct_report, vct_run and
  vct_report_query and vct_monitor. Also in Portuguese and Spanish.
---

# Topic selection and criteria-based screening

The plugin selects and computes; you screen. Never produce counts, percentages or metrics yourself: they
come from the tool outputs and from `triagem.md`.

## Steps

1. **Select.** `vct_topic_select(topic=...)`. Show the user the terms, species, the default criteria (I1, I2…,
   E1, E2…) and the counts. If `dictionary.unmatched_text` is set or the topic is empty, propose English
   terms (`terms`) and run again. Use `suggested_terms` only with the user's agreement. Criteria can be
   changed only by the user (edit `topic.yaml` or pass the spec): ask before changing them.
2. **Screen every candidate.** `vct_topic_adjudicate(selectionDir)`, paged with `offset` until `total` is 0.
   For each study, check each criterion **using only the packet text** (title, diagnosis, keywords, sub-fields,
   snippets with `[[term]]`). Do not use outside knowledge about the study.
   - `incluir`: every inclusion criterion met and no exclusion criterion applied.
   - `excluir`: name the inclusion criteria not met and/or the exclusion criteria applied.
   - `incerto`: the text is not enough. The study stays pending for the user.
   Screen the studies the rule excluded too; the rule can be wrong both ways.
3. **Record.** `vct_topic_review(selectionDir, reviewer="agente", decisions, justifications, criteria)` in
   batches of up to ~25. Justifications are one short sentence quoting the deciding snippet. If a batch is
   rejected, fix the inconsistent items it names and resend the batch.
4. **Hand over.** Tell the user the final n, the pending (`incerto`) studies, the exclusion reasons and the
   path of `triagem.md` / `triagem.csv`. Ask the user to decide the pending studies and to check the audit
   sample (column `amostra_auditoria` in `revisao.csv`); record their decisions with `reviewer="humano"`,
   only when they state or approve them. Human decisions override yours, and the report then shows the
   agent × human agreement (kappa).

5. **Analyze.** When nothing is pending (or the user accepts leaving pending studies out), run
   `vct_analyze(selectionDir)`. Present the returned numbers and warnings as they are, citing results.json;
   you may explain and interpret them, but never compute, round differently or extrapolate numbers.
   Networks and themes come from the same call: describe clusters and themes by their top items as returned,
   mention omitted analyses and unstable clusters from the warnings, and change network parameters
   (`params`) only at the user's request, saying which values were used.

6. **Report.** Run `vct_report(selectionDir, language)` — ask which language (pt, en, es) if the user did not
   say; for an article in English use `en`. It writes report.html, report.docx, report.pdf, figures/ (PNG 300
   dpi + SVG) and supplementary_S1.csv (p and q values). Give the user the paths. To answer questions about
   the report, read values with `vct_report_query(selectionDir, path)` and quote them as returned. Comparisons
   are effect sizes with 95% CI (Newcombe, Hodges–Lehmann, Sen); say that the CIs are not adjusted for
   multiple comparisons and that p/q are in S1. `vct_run` does select → analyze → report in one call and keeps
   any screening already recorded; use it to refresh a report, not to skip the screening.

7. **Update on a newer snapshot.** After `vct_snapshot(action='create')`, `vct_monitor(action='diff')` tells what
   changed in the registry, and `vct_monitor(action='topic', selectionDir=...)` re-runs the topic keeping the
   screening by VCT code. Screen the `new_candidates_to_screen` and re-check the `recheck` studies (text changed)
   on the new selectionDir, then run `vct_report` again. Report the before × after numbers as returned.

## Typical calls

- Topic only as eligibility criterion, clinical sign, complication or secondary outcome → `excluir`, E1.
- Healthy animals, or the topic is a future application/background → `excluir` E2, or `incerto` if unclear.
- Negated mention ("any cancer except mast cell tumor") → `excluir`, E3.
- Wrong species → `excluir`, I2 not met.
