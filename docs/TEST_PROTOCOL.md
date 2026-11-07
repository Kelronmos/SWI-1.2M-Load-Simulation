# SWI 1.2M Load Simulation Protocol

Purpose:
Measure a bounded, locally executed synthetic workload of 1,200,000
records. No real student or personal data is used.

Measurements:
- elapsed wall time and records per second
- process CPU time
- process and system memory snapshots
- dataset byte size and storage consumption
- checkpoint throughput
- independently replayed integrity chain
- dataset and exported archive SHA-256

Execution:
Python standard library only. Records are written incrementally
in batches of 10,000 to avoid retaining the entire dataset in RAM.

Limitations:
This tests a synthetic record-generation and integrity workload.
It does not execute SWI authorization gates or establish production
readiness, independent certification, or real-world application capacity.

PASS means only that the specified synthetic run completed and its
record count and integrity chain were verified.
