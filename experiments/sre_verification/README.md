# Readback SRE — feasibility pilot

Experimental read-only verification of AI-generated Kubernetes incident reports. No benchmark results yet.

## Day 1
Use ten pinned Cloud-OpsBench cases, three development and seven held-out. Keep labels and original paths outside model-facing containers. Preserve genuine telemetry even when it mentions a fault; manually review suspected label leakage. No paid calls until isolation and dataset audit pass.

Run local fixture tests: `python -m unittest discover -s tests` from this directory.
Container image: `docker build -t readback-sre-pilot .`
Offline sandbox check: `docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --mount type=bind,source=ABSOLUTE_SANDBOX_PATH,target=/sandbox,readonly readback-sre-pilot`

The staging helper copies raw telemetry only; tool caches and incident prompts are intentionally not yet admitted. Dataset acquisition, cache audit, coverage profiling, oracle annotation and actual verifier remain pending.
