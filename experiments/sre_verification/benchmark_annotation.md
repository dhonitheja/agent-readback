# Development annotation workflow

Use only the three development captures. Do not open held-out captures yet.
An independent author writes a JSON array of atomic claims with incident, claim_id and claim_text strings. Use opaque incident IDs. Do not generate gold labels from verifier output. Keep files outside the repository and keep model predictions hidden from annotators.

Example claim manifest (illustrative, not a benchmark):
```json
[{"incident":"dev1","claim_id":"c1","claim_text":"At capture, the specified pod had zero restarts."}]
```

Run benchmark_annotation.py prepare --claims <manifest.json> --output <reviewer-a.json>.
Repeat for reviewer B. Record the printed claim SHA256 separately before annotation.
Each reviewer reads the original claim and permitted capture independently and fills verdict and evidence_note. Cite exact command/line or JSON pointer; for missing evidence describe what was searched. Labels: VERIFIED, CONTRADICTED, UNSUPPORTED, INSUFFICIENT_TELEMETRY, NOT_VERIFIABLE, LITERAL_PRESENT (literal presence only, not factual endorsement).

Run benchmark_annotation.py agreement --claims <manifest.json> --claims-sha256 <hash> --annotations <reviewer-a.json> --second <reviewer-b.json> --output <agreement.json>.
Adjudicate disagreements without viewing predictions. Save final annotations separately.
Run benchmark_annotation.py freeze --claims <manifest.json> --claims-sha256 <hash> --annotations <adjudicated.json> --output <oracle.json>.
Record oracle SHA256 independently before scoring. The CLI checks coverage and hashes, not reviewer independence or correctness. Cohen kappa is undefined when expected agreement is one. This workflow does not authorize held-out access or external calls.
