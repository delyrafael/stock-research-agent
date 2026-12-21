# research-agent
idea: Stock/crypto research agent (multi-agent): agent terpisah untuk berita, data teknikal, fundamental, dan sentimen. Satu agent supervisor menggabungkannya menjadi laporan. ini di luar gen21
product: standalone (non-Gen21)   branch: main   approval: gated
framework: Claude Agent SDK   standard: lightweight
| stage | status | attempt | output | note |
|---|---|---|---|---|
| 1 spec | PASS (G1 approved) | 2 | spec.md | |
| 2 design | PASS (G2 approved: D-01, D-06, D-07) | 3 | prd.md, design.md | |
| 3 plan | done | 3 | plan.md | T0-T19, 22/22 AC |
| 4 plan-qc | FAIL x3, STOPPED | 3 | plan-qc-3.md | pengguna memutuskan (2026-12-21): lanjut dengan versi ramping |
| 5 dev T0 | PASS | 1 | spike-result.md | S1-S6 lulus lewat OpenRouter |
| 5 dev | DONE (versi ramping) | 1 | src/, tests/ (144 tes offline), docs/examples/ | penyimpangan dari plan: implementation-notes.md |
