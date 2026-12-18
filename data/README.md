# PaySim & Batch Sample Data

## Using the Official Public PaySim Dataset

1. Download **PaySim Synthetic Financial Datasets for Fraud Detection** (`PS_20174392719_1491204439857_log.csv`) from Kaggle:
   https://www.kaggle.com/datasets/ealaxi/paysim1
2. Place the CSV file at:
   `data/paysim.csv`
3. Run the reproducible training pipeline:
   ```bash
   python -m ml.train --data data/paysim.csv --max-rows 250000
   ```
   *(Omit `--max-rows` to train on the full 6.3M-row dataset if your machine has sufficient RAM.)*
4. Restart the backend (or click **Sync Registry** in **ML Model Performance** as an Admin) to load the newly trained models, metrics, curves, and SHAP explainers.

## Columns Expected (PaySim Schema)

`step, type, amount, nameOrig, oldbalanceOrg, newbalanceOrig, nameDest, oldbalanceDest, newbalanceDest, isFraud, isFlaggedFraud`

> **Leakage safeguard:** `isFlaggedFraud`, `nameOrig`, and `nameDest` raw identifiers are never passed as model features. Only `dest_is_merchant` (`nameDest.startswith("M")`) and leak-free numerical/temporal features computed identically at training and inference time are used.
>
> **Fallback when CSV is absent:** Running `python -m ml.train` without `--data` generates a reproducible PaySim-schema synthetic benchmark dataset (`dataset_source: "synthetic_paysim_schema"`). The RiskLens UI explicitly displays whether the active model was trained on the real PaySim CSV or the synthetic schema benchmark.
