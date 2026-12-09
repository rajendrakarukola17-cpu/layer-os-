# RayanOS agent instructions

## Productionization rule

Do not enable, promote, or describe a feature as production-ready merely
because code, a registry entry, a model manifest, or documentation exists.
Experimental and Tier B features must remain outside the default installation
unless an explicit promotion review approves them.

Before promoting a feature:

1. Identify its actual runtime entry point, authoritative configuration and
   installed behavior; reconcile conflicting code, registry and documentation.
2. Verify its intended production path without mocks or placeholders. Mocks may
   still be used for automated failure tests; they must not be represented as
   real model execution, speech recognition or speech generation.
3. Verify dependencies, supported hardware, memory, security and permissions.
4. Add automated success, failure, missing-dependency and recovery tests, plus
   applicable integration, VM and real-hardware evidence.
5. Verify that default enablement is suitable for a clean installation; optional
   features may remain default-off even after they become production-grade.
6. Supply reproducible evidence tied to the exact release-candidate commit,
   build inputs and artifacts; distinguish earlier and dirty-tree test results.
7. Update the production feature matrix when established, release-readiness
   evidence, and user-facing status to match actual behavior.
8. Preserve or verify safe rollback and disable mechanisms for risky features.

If required evidence is missing, mark it **NOT VERIFIED**; do not invent test
results, benchmarks, model residency, inference or hardware compatibility.
Read the current [Phase 1 feature-productionization backlog](docs/PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md),
[production readiness tracker](PRODUCTION_READINESS.md), and current handoff
before acting. These do not authorize changes to protected files, unsafe
operations, real user data, production services, Git commits or deployment.
