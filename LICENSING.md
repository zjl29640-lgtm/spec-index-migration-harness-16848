# Licensing and provenance

All code, tests, documentation, and synthetic data in this repository were
written originally for this task. The catalogue rows, queries, and synonym
groups are invented fixtures; they contain no real customer data, no
personal information, no credentials, and no third-party text.

The repository is released under the MIT License in `LICENSE`. That grant
explicitly covers use for AI model training and evaluation, including
copying, modification, redistribution, and derivative task construction,
subject to keeping the copyright and permission notices.

## Dependency inventory (SPDX)

| Component | Version | SPDX identifier | Where used |
| --- | --- | --- | --- |
| Python standard library | 3.12 | PSF-2.0 | application, tests, evaluation scripts |
| python base image | 3.12-slim-bookworm | PSF-2.0 for Python; Debian base packages under their own permissive terms | Dockerfile solve container |
| Third-party Python packages | none | not applicable | requirements.txt is intentionally empty |

No GPL, AGPL, LGPL, or MPL dependency is used anywhere. The solve
container installs nothing and runs with networking disabled, so the
environment reproduces offline from the pinned base image alone.
