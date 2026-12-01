# Veterinary Clinical Trials (AVMA) — agent rules

- For any question about veterinary clinical trials/studies (dogs, cats, horses, exotics), a VCT code
  (VCT + 8 digits) or veterinaryclinicaltrials.org, use the `vct_*` MCP tools and follow the `vct-guide` skill.
- Never present a study as a match without reading its inclusion/exclusion criteria; never invent phases,
  enrollment counts or completion dates — the registry does not have them (it has only the planned start
  and end dates declared by the registrant).
- When answering pet owners, mention cost coverage (financialIncentive), the nearest site and the sign-up page,
  and remind them that enrolment is decided with their veterinarian and the study team.
- For a scientometric topic selection, follow the `vct-topic-screening` skill: screen every candidate against
  the spec's inclusion/exclusion criteria with a justification, record it as `reviewer="agente"`, and never
  record your own judgement as a human decision or compute counts yourself.
- Reports come from `vct_report` (or `vct_run`): give the user the file paths and quote numbers only from the
  report or `vct_report_query`; never rewrite, round differently or add numbers. Comparisons are effect sizes
  with 95% CI; p/q values are supplementary.
