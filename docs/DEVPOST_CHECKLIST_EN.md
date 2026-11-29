# Devpost handoff — 2 - Diamond Dogs

## Ready-to-copy summary

**Project name:** 2 - Diamond Dogs

**Product:** Signal & Sense

**Repository:** https://github.com/AntonDolozin/HACKATHON-2026-PM

Signal & Sense investigates incidents by comparing competing explanations against records from independent sources. Our live prototype combines a Java/Spring Boot API, Redis persistence and a separate Python analytics service. It calculates statistics, traces evidence chains, preserves counter-evidence and returns insufficient data when a cause is not sufficiently supported. The finance demo and 24-case benchmark are synthetic. The app can also sample the tabular CSV files restored under `analytics_service/datasets/`; for those it reports a measured association, not a causal root cause, and their provenance/licence is not recorded, so they stay outside the submission ZIP. Default results use transparent deterministic rules; optional ML confidence and Groq explanations are experimental and are not claimed as measured real-world accuracy.

## Checklist

- [x] Reproducible live startup with honest build metadata.
- [x] Three-minute presenter script: DEMO_EN.md.
- [x] Frozen synthetic benchmark and separate expected labels: BENCHMARK_EN.md and data/benchmark.
- [x] Explicit data scope: synthetic benchmark plus restored local tables with unrecorded provenance, both described in data/README.md.
- [x] Local tabular dataset catalog and measured-association diagnosis: docs/DIAGNOSIS.md.
- [ ] Review the generated screenshots and browser report in docs/demo.
- [ ] Backup video: manual team task, explicitly excluded from automated work by the user.
- [ ] Decide whether to mention the tabular dataset mode in the pitch; if yes, repeat the limitation that it is observational and the restored files are not in the ZIP.
- [ ] Commit the reviewed changes and rebuild from that final commit. Record its full SHA in the Devpost form.
- [ ] Run scripts/package_submission.py and confirm the resulting archive is below the form's 35 MB limit. Videos are distributed separately from the source ZIP.
- [ ] Open the actual event's Devpost form; confirm the team name and all required team members.
- [ ] Upload the source ZIP and selected screenshots; add a team-recorded video later if desired and if the form permits.
- [ ] Confirm the event deadline/timezone and publication terms in the form. An earlier planning note mentioned 17:00; this document does not assert the form is still open.
- [ ] Submit and keep the accepted-submission URL/receipt.

## Current external status

**Not submitted or verified by this repository change.** The user explicitly excluded Devpost access/submission and automated video creation. No platform action was taken. Do not mark the external checkbox complete without a receipt. The team must also review media and approve the final submission content. Local files and a checklist are not proof of platform acceptance.
