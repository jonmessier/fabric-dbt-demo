# fabric/

Fabric items in Fabric's Git format, one `<name>.<Type>` folder each with its `.platform` (ADR 0003):
the notebooks `nb_ingest_bronze`, `nb_dbt_freshness`, `nb_dbt_alert`, `nb_dbt_notify`, the pipeline
`pl_daily_load`, the semantic model `LPB Analytics` and the report `LPB Sales and Distribution`.

- **Deployed** by `.\tasks.ps1 deploy -Env <env>` (`scripts/deploy.py`, fabric-cicd) to every workspace.
  `parameter.yml` sets the environment's IDs; the files hold zeros on `main`.
- **Edited** in the Git-connected workspace `LPB-Data-Sandbox` (branch `ws/sandbox`), or here by hand.
  Changes reach `main` by pull request. `LPB-Data-Dev`, Test and Prod are never connected to Git.
- **Only these four item types** (Notebook, DataPipeline, SemanticModel, Report) belong here; the deploy
  refuses anything else. The lakehouse, warehouse, dbt job and tutorial notebooks are deployed by their
  own scripts: don't commit them from the sandbox.
- Keep the bytes as Fabric writes them (`.editorconfig`): `# ` for blank lines in notebook markdown cells,
  no final newline in most JSON and TMDL files.
