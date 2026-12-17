# Readback SRE exploratory evaluation protocol

No paid model runs or held-out scoring are authorized by this document.
Freeze case IDs and oracle labels before scoring. Existing split: three development and seven held-out captures; not randomized. Report this limitation. Do not tune on held-out cases.

Compare an unverified investigator, a separate LLM judge, and deterministic verification on identical reports. Independently annotate atomic claims and evidence before scoring. Include unsupported claims, contradictions, missing evidence and unchecked narrative.

Primary metrics: verification macro F1 >= 0.80; improvement over judge >= 0.10 absolute; false flags on verified claims <= 0.10; baseline unsupported or contradicted >= 0.10; human agreement Cohen kappa >= 0.70; zero observed leakage. Also report false-VERIFIED rate, abstention rate and semantic claim coverage. Bootstrap by incident, 10,000 resamples, seed 42; seven incidents are exploratory, not production validation.

Operating budget $27, hard cap $30. Stop on leakage or missing authorization. No held-out access from development runtime. OS enforcement and case-ID hash freeze remain prerequisites.
