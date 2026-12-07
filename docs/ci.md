# CI notes

The workflow `.github/workflows/api-contract.yml` runs on pull requests and on pushes to
`main`. It pins oasdiff `v1.42.0` (the same version verified locally) and installs it from the
official release archive. Steps: install deps -> verify snapshots are current -> per-module
JUnit -> full pytest -> breaking gate -> upload JUnit artifacts.
