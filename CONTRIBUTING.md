# Contributing

Run `make check` before proposing a change. Keep the model input separate from evaluation labels and never add credentials, local account data or private logs.

A policy, prompt, retrieval, fixture, renderer or grader change is an experiment change. Add the reason, source, tests and a fresh measurement directory. Do not overwrite published results or tune hidden labels to make a model pass. Preserve the difference between a fictional story score, a stub run and a real provider measurement.

The canonical manuscript and companion site are separate projects. Changes here do not silently alter either. When the source and implementation differ, update `docs/ALIGNMENT.md`.

Pull requests should describe the affected behavior, demonstrate it with a meaningful failure case and record what was tested. A clean offline suite does not establish live model quality.
