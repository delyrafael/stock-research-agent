# research-agent
idea: Stock/crypto research agent (multi-agent): agent terpisah untuk berita, data teknikal, fundamental, dan sentimen. Satu agent supervisor menggabungkannya menjadi laporan. Cocok untuk belajar orkestrasi (LangGraph, CrewAI, atau Claude Agent SDK). ini di luar gen21
product: standalone (non-Gen21)   repo: C:\Users\dely\Documents\Github\repo\stock-research-agent   branch: feature/research-agent   approval: gated
framework: Claude Agent SDK   standard: lightweight (no Gen21 SOP: no Clean Arch/module.yaml, no issue number, no PR to dev)
| stage | status | attempt | output | note |
|---|---|---|---|---|
| 1 spec | PASS (G1 approved) | 2 | spec.md | OpenRouter via Agent SDK = design-time verification gate |
| 2 design | PASS (G2 approved: D-01, D-06, D-07) | 1 | prd.md, design.md | OpenRouter path UNVERIFIED at runtime; spike T0 first |
| 3 plan | done | 1 | plan.md | 18 tasks T0-T17, 22/22 AC traced, T0 spike = hard gate |
| 4 plan-qc | FAIL (0 BLOCKER, 5 MAJOR, 12 MINOR) | 1 | plan-qc-1.md | routed: design (F-04,05,06,13,14) then plan (rest) |
| 2 design | revised (QC1 design findings fixed) | 2 | design.md rev2, prd.md | D-10..D-13, spikes S6,S7 added |
| 3 plan | revised | 2 | plan.md rev2 | 20 tasks T0-T19 |
| 4 plan-qc | FAIL (0 BLOCKER, 2 MAJOR, 10 MINOR) | 2 | plan-qc-2.md | routed: design (F-06,07,10) then plan (rest); one more attempt allowed, 3rd failure = stop |
| 2 design | revised rev3 | 3 | design.md rev3, prd.md | single fail-fast entry, S1 classification, S6 rule |
| 3 plan | revised rev3 | 3 | plan.md rev3 | T0-T19, 22/22 AC |
| 4 plan-qc | FAIL x3 (attempt 3: 0 BLOCKER, 1 MAJOR, 5 MINOR) - STOPPED, awaiting user decision | 3 | plan-qc-3.md | MAJOR = guard seam between __main__.main and cli.run |
