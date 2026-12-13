# Measurement collection acceptance matrix

Status is implementation / verification; fixture tests are not live evidence.
Source and test: `evaluation/collectors/`, `research_ml/interactive.py`, and
`tests/ml/test_measurement_collectors.py`, unless otherwise noted.

| Gate | Requirement | Implementation | Verification | Remaining work |
|---|---|---|---|---|
| C01 | Versioned schemas | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Complete fields, timestamp and availability validation; reconcile generic schemas. |
| C02 | Experiment metadata | PARTIAL | NOT_RUN | Complete metadata and verify; configuration stored on run creation. |
| C03 | GNN prediction | PARTIAL | VERIFIED_ACTUAL_EXECUTION | Multi-node-type and richer masks/configuration tests. |
| C04 | RIC-Rule prediction | PARTIAL | VERIFIED_ACTUAL_EXECUTION | Complete rule/threshold metadata and timings. |
| C05 | MicroRCA prediction | PARTIAL | VERIFIED_ACTUAL_EXECUTION | Full observation and timing context. |
| C06 | BARO prediction | PARTIAL | VERIFIED_ACTUAL_EXECUTION | Causal cutoff and change point capture. |
| C07 | Sage prediction | PARTIAL | VERIFIED_ACTUAL_EXECUTION | Training and checkpoint context. |
| C08 | Annotation separation | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Validate explicit supervision fields and leakage boundaries. |
| C09 | GNN training collection | PARTIAL | VERIFIED_ACTUAL_EXECUTION | Task losses, checkpoint hooks, phase durations, failures. |
| C10 | Sage training collection | PARTIAL | VERIFIED_ACTUAL_EXECUTION | Checkpoint hooks, phase durations, failures. |
| C11 | Calibration and fitting | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Method-specific configuration and estimated outputs. |
| C12 | Checkpoint events | PARTIAL | NOT_RUN | Wire save and restore, checksums and selection. |
| C13 | Fault events | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Source-specific lifecycle and verified onset mapping. |
| C14 | Diagnosis events | NOT_IMPLEMENTED | NOT_RUN | Add lifecycle and timestamps. |
| C15 | Recovery events | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Actual historical source, action/retry/rollback semantics. |
| C16 | Functional verification | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Source-specific independent evidence and stabilization rules. |
| C17 | KPM adapters | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Parse real KPM source and preserve units and counters. |
| C18 | Processing adapters | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Parse actual xApp processing observations. |
| C19 | Communication and health | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Specific lineage, freshness, state validation. |
| C20 | Timestamp and identity validation | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Complete all record validation and clock domains. |
| C21 | Persistence and reload | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Schema and corruption coverage. |
| C22 | Interrupted resume and deduplication | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Further malformed, conflict and process-interruption tests. |
| C23 | Manifest | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Source coverage, start/end, validation and availability. |
| C24 | Offline separation | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Clean-checkout import test. |
| C25 | Notebook examples | NOT_IMPLEMENTED | NOT_RUN | Add executable example. |
| C26 | Collector tests | PARTIAL | VERIFIED_ENGINEERING_FIXTURE | Add comprehensive edge cases and source records. |
| C27 | Regression suite | COMPLETE | VERIFIED_ENGINEERING_FIXTURE | 120 unit tests (3 skipped); 30 ML tests passed. |
| C28 | Clean checkout | NOT_IMPLEMENTED | NOT_RUN | Run clean-checkout tests. |
| C29 | Documentation | PARTIAL | NOT_RUN | Document full contracts and mappings as implemented. |
| C30 | Git synchronization | PARTIAL | NOT_RUN | Commit and verify remote. |
