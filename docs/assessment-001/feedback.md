# Assessment 001 feedback (verbatim)

Received from the module team after the Assessment 001 presentation. Reproduced
verbatim; no personal data included.

> Project: Manuel AI. Problem area explained well. Relevant cited sources. Clear
> proposed AI workflow with AI responsibility boundaries stated. Good comparison
> of alternative approaches/tools. Proof of concept is well presented and
> supported with evidence of initial code exploration. Clear pilot / rollout
> strategy with a shadow-mode pilot recommended. Good use of PESTEL, identifiying
> multiple potential issues per category. DSIT-informed risk analysis very good.
> Excellent timing. Evidence of a thorough approach throughout - great work.
>
> ASSESSMENT CRITERIA BREAKDOWN: Intro: A // Proposed Solution: A // Obstacles: A+
> // Business Case: A // Communication: A

## How this feedforward is used in Assessment 002

The feedback contains no explicit corrective actions. It is used as follows
(see `docs/design-decisions.md` for the dated decisions):

| Feedback point | Use in 002 |
|---|---|
| AI responsibility boundaries stated | Boundaries enforced in code, not only stated: deterministic safety screen before AI, schema-constrained output, deterministic routing, mandatory human approval (tested). |
| PoC supported by "initial code exploration" | 001 keyword prototype preserved as V0 baseline; V1 replaces keyword matching with real LLM extraction and is compared against V0 on shared cases. |
| Shadow-mode pilot recommended | PoC records staff approve/edit/reject decisions as non-identifying metadata — the data a shadow-mode pilot would need. |
| DSIT-informed risk analysis | 001 risks R3 (privacy/security) and R4 (model/API failure) carried into the 002 privacy and security evaluation, extended with OWASP LLM Top 10 mapping and test evidence. |
