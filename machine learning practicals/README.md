# AI/ML Internship — Machine Learning Practicals

Organized workspace for all AI/ML Python practicals, notebooks, datasets, charts, reports, and the final Streamlit prediction app.

## Folder Structure

| Folder | Internship Stage | Practicals | Key Files |
| :--- | :--- | :--- | :--- |
| `01_Level_1_Data_Cleaning_and_EDA/` | Level 1 — Clean a Dataset & Create Analytical Charts (2026-12-22) | Practicals 1–5 | `sales_analysis.ipynb`, `Level_1_Report.pdf`, `raw_sales.csv`, `data/cleaned_sales.csv`, `reports/eda_charts.png` |
| `02_Level_2_Baseline_Models/` | Level 2 — Baseline ML Models & Residual Diagnostics (2026-12-24) | Practicals 6–9 | `model_training.ipynb`, `data/cleaned_sales.csv`, `reports/actual_vs_pred.png`, `reports/residuals.png` |
| `03_Level_3_Model_Comparison_and_Tuning/` | Level 3 — Compare 3 Models & Hyperparameter Tuning (2026-12-28) | Practicals 10–13 | `practical_one.ipynb`, `Level_3_Report.pdf`, `raw_sales.csv`, `chart_category.png`, `feature_imp.png` |
| `04_Level_4_Inference_and_Streamlit_App/` | Level 4 — Final Inference Pipeline & Portfolio Demo (2026-12-28) | Practicals 14–15 | `app.py`, `model_bundle.pkl`, `cleaned_sales.csv`, `requirements.txt`, `Level_4_Report.pdf`, `streamlit_ui.png` |
| `data/` | Shared Master Dataset | — | `raw_sales.csv` (canonical copy of the 518-row raw sales dataset) |

## Notes

- Each folder is **self-contained**: `sales_analysis.ipynb`, `model_training.ipynb`, `practical_one.ipynb`, and `app.py` include the exact relative data/output paths they expect, so they run without modifying any notebook or script code.
- `03_Level_3_Model_Comparison_and_Tuning/practical_one.ipynb` contains both the 3-model comparison (Linear Regression, Decision Tree, Random Forest) and the 5-fold `GridSearchCV` tuning + `joblib` export used by Level 4.

## Setup & Running

### 1. Install Dependencies
```powershell
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Run the Notebooks
Open any `.ipynb` file in VS Code / Jupyter (`01_Level_1_Data_Cleaning_and_EDA/sales_analysis.ipynb`, `02_Level_2_Baseline_Models/model_training.ipynb`, or `03_Level_3_Model_Comparison_and_Tuning/practical_one.ipynb`) and run cells with its folder as the working directory.

### 3. Run the Streamlit Web App
```powershell
streamlit run 04_Level_4_Inference_and_Streamlit_App/app.py
```
