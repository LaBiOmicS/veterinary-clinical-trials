---
name: vct-guide
description: >-
  Use when the user asks about veterinary clinical trials or studies for animals — finding a trial for a dog,
  cat, horse or exotic pet, counting or comparing veterinary studies, or reading a study's eligibility,
  outcomes, funding or results — in the AVMA Veterinary Clinical Trials Registry (veterinaryclinicaltrials.org,
  formerly the AVMA Animal Health Studies Database), or mentions a VCT code (VCT + 8 digits). Also in
  Portuguese and Spanish (ensaios clínicos veterinários, estudios clínicos veterinarios). Guides the vct_* MCP tools.
---

# AVMA Veterinary Clinical Trials Registry — guide for the vct_* tools

The registry is small (~860 studies), public and read-only. Most studies run at North American veterinary
schools and specialty hospitals; ~85% are canine and about half are oncology. Studies are identified by a
**VCT code**: `VCT` + 8 digits, where the two digits after `VCT` are the registration year (`VCT16…` = 2016;
studies migrated from the old AVMA database all start with VCT16).

## Tools

| Tool | Use it for |
|---|---|
| `vct_search_studies` | Ranked full-text search + exact filters; compact index, paginated with `nextPageToken`. |
| `vct_get_study_count` | Totals and `groupBy` breakdowns (status, species, primaryField, subfield, interventionType, financialIncentive). Cheap. |
| `vct_get_field_values` | Valid labels and counts for categorical filters. Call before filtering on a label you have not seen. |
| `vct_get_field_definitions` | What each returned field means. |
| `vct_get_study_record` | One study in full: diagnosis, intervention, inclusion/exclusion, design, outcomes, benefits/risks, funding, investigators, sites (with `nearLocation` distances), links. |
| `vct_get_study_results` | Posted results text/documents for up to 20 studies, plus declared outcomes and links. |
| `vct_find_eligible` | Animal patient → recruiting candidates (species + conditions + optional location), each with criteria, sites and contacts. |

## Rules that avoid wrong answers

1. **Filters are exact labels.** `species`, `primaryField`, `subfield`, `interventionType` and
   `financialIncentive` match category labels exactly (case-insensitive). A disease name belongs in `query`
   (or `conditions`), not in `subfield`, unless it is one of the labels from `vct_get_field_values`
   (e.g. `Osteosarcoma or bone tumor`, `Lymphoma or leukemia`, `Osteoarthritis`).
2. **Combine both for recall.** Full-text `query` finds studies whose text mentions a term; a `subfield`
   label finds studies the registrant categorised. When counting a disease, report which one you used.
3. **Status vocabulary** is only `RECRUITING`, `COMPLETED`, `COMPLETED_WITH_RESULTS`, `SUSPENDED`, `PENDING`.
   There are no phases, enrollment counts, actual completion dates or "active, not recruiting". Records do
   carry the planned start and end dates declared by the registrant (`dates.start`, `dates.end`); say they
   are planned dates. Do not invent the rest. Many old studies stayed `COMPLETED` without ever posting results.
4. **Results are rare.** `hasResults` is true only for `COMPLETED_WITH_RESULTS`, and even then the results
   text can be empty. When `resultsPosted` is false, say so and point to the study links / literature search
   (title or investigator on PubMed) instead of summarising outcomes as if they were findings.
5. **Eligibility is never machine-checked.** `vct_find_eligible` matches species, status, location and a
   text search. Read each candidate's inclusion/exclusion criteria against what the user told you, flag what
   is unknown (prior treatment, staging, lab values, weight, temperament) and separate "likely fits" from
   "check with the team".
6. **Location.** `near`/`location` take a 5-digit US ZIP code or lat/lon, radius in miles (default 100).
   Only lat/lon gives per-site `distanceMi`. For users outside the US, say most sites are in the US/Canada and
   search without a location first.
7. **Cost.** `financialIncentive` tells owners who pays (fully funded, partially funded, unfunded…) —
   mention it in every recommendation to an owner.
8. **Investigator organisation** is often missing (the hosting account is AVMA); infer the institution only
   from the site list or links, and say so.

## Answering pet owners

Write in the user's language. For each suggested study give: title + VCT code, why it may fit, key
inclusion/exclusion points, cost coverage, nearest site(s), and the sign-up page URL. Always close with:
the decision to enrol is made with the animal's veterinarian and the study team; this tool gives
information, not veterinary advice.

## Answering researchers

Use `vct_get_study_count` with `groupBy` for landscapes (e.g. recruiting oncology by species,
intervention types for osteoarthritis), and state the denominator and the date of the query. The registry
is voluntary: counts describe registered studies, not all veterinary trials.

For a full scientometric study of a topic (selection, screening, analyses compared with the rest of the
registry, report in PT/EN/ES), follow the `vct-topic-screening` skill: the plugin computes every number.
