# OPT-02 — Conditional invocation review

Review frozen selector/evidence/integer_evidence and OPT-01 results.
Existing routes: protection and scope guards; anchored evidence;
duration declaration/abstention; lexical and syntactic integer evidence;
semantic head including KEEP; candidate limits; morphology filtering;
singleton bypass; per-request parse/semantic/PLL caches; scored-span cap.
Numeric-context overrides and structural protection occur upstream of
hybrid choice. H2e packs only after guards, candidate filtering and
budget checks. No-provider 214/370, parser-only 112/370, encoder
without PLL 38/370, PLL 6/370 in OPT-01. Thus 88.11% already avoid
encoder/PLL (separate from parsing).
No evidence justifies additional forced semantic choices, dropping
KEEP, score truncation, or reducing candidate budgets while claiming
semantic equivalence. A singleton within a class is not necessarily
a singleton semantic interpretation. Changing routing can change
abstention or final realization even if selected candidates match.
Do not tune thresholds on these 185 CAL inputs. Defer quality-changing
routing to separately specified experiments with broader DEV and
independent locked evaluation; revisit after Standard Extension.
OPT-02 source review complete; no routing changes implemented.
Proceed OPT-10 controlled comparison before runtime integration.
