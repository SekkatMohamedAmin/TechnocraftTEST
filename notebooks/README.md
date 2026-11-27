# Experimental Notebooks (`notebooks/`)

This directory holds **exploratory and Kaggle-compatible Jupyter notebooks** (e.g., threshold exploration, visualization of similarity distributions, CPU vs. Kaggle benchmark runs).

## Rules
1. **Reusable logic belongs in `ai/`**, not inside notebooks. Notebooks should import functions from `ai.detection`, `ai.recognition`, `ai.matching`, `ai.liveness`, and `ai.evaluation`.
2. **CPU-first**: All notebooks must run cleanly on standard CPU (local 16 GB RAM or Kaggle CPU). GPU must never be required.
3. **Data safety**: Never commit real personal biometric images or outputs containing personal data inside `.ipynb` cell outputs.
