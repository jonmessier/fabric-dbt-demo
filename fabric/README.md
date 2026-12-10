# fabric/

Fabric items in Fabric's Git format, one `<name>.<Type>` folder each with its `.platform` ([ADR 0003](../docs/decisions/0003-deploy-fabric-items-from-main.md)):
the notebooks `nb_ingest_bronze`, `nb_dbt_freshness`, `nb_dbt_alert`, `nb_dbt_notify`, the pipeline
`pl_daily_load`, the semantic model `LPB Analytics` and the report `LPB Sales and Distribution`.

- **Deployed** by `.\tasks.ps1 deploy -Env <env>` (`scripts/deploy.py`, fabric-cicd) to every workspace.
  `parameter.yml` sets the environment's IDs; the files hold zeros on `main`.
- **Edited** here, on a branch, and merged to `main` by pull request. The report can be styled in the browser
  in Dev and pulled back with `.\tasks.ps1 export-report -Env dev`; anything else edited in Fabric is
  overwritten by the next deploy. No workspace is connected to Git.
- **Only these four item types** (Notebook, DataPipeline, SemanticModel, Report) belong here; the deploy
  refuses anything else. The lakehouse, warehouse, dbt job and tutorial notebooks are deployed by their
  own scripts.
- Keep the bytes as Fabric writes them (`.editorconfig`): `# ` for blank lines in notebook markdown cells,
  no final newline in most JSON and TMDL files.
