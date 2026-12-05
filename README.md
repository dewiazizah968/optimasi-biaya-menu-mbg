# Cost Optimization of the Free Nutritious Meals (MBG) Menu for Grade 4–6 Students

Final project for **Optimization Techniques (Teknik Optimasi)** — B.Sc. Data Science, Universitas Negeri Surabaya (Academic Year 2026/2027).

## Overview
This project designs a single school lunch portion for grade 4–6 students in Surabaya at the **minimum food cost** while meeting nutrient standards and food-group portion limits (the classic *diet problem*). The problem is formulated as a linear program (29 decision variables, 22 constraints) and solved with the **Big-M and Two-Phase simplex methods implemented from scratch**. Results are validated against HiGHS (`scipy.optimize.linprog`) and analyzed through **duality (shadow prices)** and **price sensitivity analysis**.

## Team — Group 10
| Name | Student ID |
|---|---|
| Dewi Isarotul Azizah | 23031554069 |
| Ayu Ghaniyatur Rohmah | 23031554178 |
| Ikhrima Atusifah | 23031554181 |

## Repository structure
```
optimasi-biaya-menu-mbg/
├── data/
│   ├── raw/          # raw data (Excel)
│   └── processed/    # model parameters produced by preprocessing
├── notebooks/
│   ├── 01_eda.ipynb
│   └── 02_preprocessing.ipynb
├── figures/          # EDA and analysis figures
├── results/          # solver outputs (CSV)
├── src/
│   ├── data_model.py # read model parameters (data/processed or Excel), build the LP constraints
│   ├── solver.py     # Big-M and Two-Phase simplex, implemented from scratch
│   ├── validasi.py   # HiGHS reference solution, feasibility and optimality checks
│   └── main.py       # entry point: runs everything and writes results/ and figures/
├── requirements.txt
└── README.md
```
## Data
`data/raw/Data MBG_SD 4-6_FINAL.xlsx` contains the nutrient standards, ingredient list and portion limits, nutrient composition, and ingredient prices. Sources:
- Technical Guidelines for the Governance of the Free Nutritious Meals Program (National Nutrition Agency Decree No. 401.1 of 2025, FY 2026) and the 2025 Revision-1 guidelines
- Indonesian Minister of Health Regulation No. 41 of 2014 on Balanced Nutrition Guidelines
- Indonesian Food Composition Table (TKPI) 2017, Ministry of Health
- Traditional market price list of Surabaya (average of 7 markets, 27 November 2026), complemented by Shopee/Google prices for items not listed

The source documents (PDF) are not included in this repository.

## Getting started
```bash
git clone https://github.com/dewiazizah968/optimasi-biaya-menu-mbg.git
cd optimasi-biaya-menu-mbg
pip install -r requirements.txt
jupyter notebook notebooks/
```
The notebooks run in VS Code, Jupyter, or Google Colab. Data paths in the notebooks are relative to the `notebooks/` folder.

## Running the solver
```bash
python src/main.py                      # default: reads data/processed/, M = 1e6
python src/main.py --M 1e9              # try another Big-M value
python src/main.py --sumber excel       # read the Excel file directly instead
```
By default the solver reads the parameters produced by `notebooks/02_preprocessing.ipynb` (`data/processed/`) and checks them against the raw Excel file before solving.
Outputs: `results/*.csv` (method comparison, optimal menu, shadow prices, optimality checks, effect of M, iteration logs) and `figures/grafik_konvergensi.png`.

## Team workflow
- Each member works on their own **branch** (`eda`, `preprocessing`, etc.) and opens a **Pull Request** into `main`.
- Before committing, run each notebook top to bottom (*Restart and run all*) and make sure it finishes without errors.
- Never commit tokens, passwords, or PDF/DOCX files.

## Status
- [x] Stage 1 — Problem selection, dataset, and mathematical model
- [x] EDA (`01_eda.ipynb`)
- [x] Preprocessing (`02_preprocessing.ipynb`)
- [x] Solver implementation and validation
- [ ] Sensitivity analysis and visualization
- [ ] Report and slides