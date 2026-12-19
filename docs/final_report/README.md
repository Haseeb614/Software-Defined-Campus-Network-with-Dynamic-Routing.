# Final deliverables

The generated Office documents and presentation are produced by `scripts/generate_deliverables.ps1` from the current source tree and JSON evidence. Regenerate them after a new measured experiment:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\generate_deliverables.ps1
```

The reports intentionally classify the congestion experiment as unresolved because `results/congestion-experiment.json` currently has `passed: false`.
