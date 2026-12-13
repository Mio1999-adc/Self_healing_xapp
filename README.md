# Graph-Based Self-Healing of xApps in O-RAN

This project investigates how to detect and diagnose failures affecting xApps in an O-RAN near-real-time RIC. It combines an O-RAN SC RIC testbed with offline graph-based learning to study how application behavior, service dependencies and infrastructure resources relate to failures.

The intended outcome is a self-healing research platform that can identify anomalous components, classify supported failures and rank possible root causes. Recovery recommendations are an intended extension; the research models do not currently perform autonomous recovery.

## Research contributions

The project aims to develop:

- A temporal heterogeneous graph representation of xApps, containers, RIC services and resources, using observed dependencies, communication and resource relationships.
- A performance-aware graph neural network that combines temporal observations with relation-specific message passing for anomaly detection, failure classification and root-cause localization.
- An experimental workflow connecting an O-RAN SC RIC and srsRAN testbed with offline dataset preparation, model development and evaluation.
- A comparison framework for assessing diagnosis methods and the effects of temporal information, graph structure, relationship types and performance-aware weights.

## Comparison methods

| Method | Role in the comparison |
|---|---|
| **RIC-Rule** | A research-defined rule-based diagnosis baseline. |
| **MicroRCA** | A graph-based microservice root-cause localization method. |
| **BARO** | A statistical method combining Bayesian change-point detection and robust root-cause scoring. |
| **Sage** | A learning-based performance debugging method using dependency modeling and counterfactual analysis. |
| **Proposed GNN** | A temporal heterogeneous graph model with performance-aware relational message passing. |

The current MicroRCA-, BARO- and Sage-inspired implementations are research approximations; they have not been verified as faithful reproductions of the original methods. See [the baseline guide](docs/core-baselines.md) for their inputs and limitations.

## Project status

The repository contains the testbed and experimental model components. The graph dataset is not yet accepted for formal training, and the comparison methods have not yet been evaluated as completed scientific experiments. See [the model library guide](docs/core-model-library.md) for the model interfaces and [the Swarm deployment guide](docs/swarm-deployment.md) for the testbed.
