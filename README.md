# Cost Optimization of the Free Nutritious Meals (MBG) Menu for Grade 4–6 Students

Final project for **Optimization Techniques (Teknik Optimasi)** — B.Sc. Data Science, Universitas Negeri Surabaya (Academic Year 2026/2027).

## Overview
This project designs a single school lunch portion for grade 4–6 students in Surabaya at the **minimum food cost** while meeting nutrient standards and food-group portion limits (the classic *diet problem*). The problem is a linear program with 29 decision variables (grams of each ingredient) and 22 constraints (11 `<=`, 11 `>=`): lower/upper bounds on energy, protein, fat and carbohydrate, plus lower/upper bounds on the portions (exchange units, SP) of 7 food groups.

It is solved with the **Big-M and Two-Phase simplex methods implemented from scratch** (`src/solver.py`), validated against HiGHS (`scipy.optimize.linprog`), and analyzed through **duality (shadow prices)**, **price and right-hand-side ranging**, and **policy scenarios**.

## Deliverables
| Item | Link |
|---|---|
| Video presentation | [Google Drive](https://drive.google.com/file/d/1PaA5aCo9dTWvWjIs9eM-QBMJcHAAS2Jk/view?usp=drivesdk) |
| Slides | [Google Drive](https://drive.google.com/file/d/1HwdJD5kWgzFcST9jhdkwkWYsRcAbJPaj/view?usp=drive_link) |
| Report | [Google Drive](https://drive.google.com/file/d/1Ete9wrgI7VsMvPWlP9XrEC2PDVnzlZkU/view?usp=drive_link) |

## Key results
| Item | Result |
|---|---|
| Minimum cost per portion | **Rp6,194.07** (62% of the Rp10,000 reference) |
| Optimal menu (9 of 29 ingredients, 388.9 g) | Rice 168.3 g, milk 60.0 g, banana 50.0 g, water spinach 40.1 g, tempeh 25.0 g, chicken 16.4 g, egg 10.5 g, spinach 9.9 g, cooking oil 8.8 g |
| Iterations | Big-M 33, Two-Phase 31 (17 + 14), HiGHS 9 |
| Agreement with HiGHS | cost difference below 3e-11; all feasibility, complementary-slackness and strong-duality checks pass |
| Solution | unique and nondegenerate (9 positive variables, 9 active constraints) |
| Largest shadow price | milk portion lower bound: Rp4,325.87 per SP |
| Big-M stability | M = 1e6 to 1e12 reach the optimum; M <= 1e3 is too small and reports infeasibility |

Scenario costs (`results/skenario.csv`): no food-group constraints Rp2,534; ingredient caps = 1 household measure Rp6,413; fat SP upper bound 1.5 / 1.0 Rp6,563 / Rp7,559; guideline SP ±20% Rp7,561; guideline SP exactly: infeasible.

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
│   ├── 01_eda.ipynb            # exploratory data analysis
│   ├── 02_preprocessing.ipynb  # builds data/processed/ (c, A, G, bounds)
│   └── 03_skenario.ipynb       # policy scenarios and sensitivity curves
├── figures/          # EDA, convergence and scenario figures
├── results/          # solver, sensitivity and scenario outputs (CSV)
├── src/
│   ├── data_model.py    # read model parameters (data/processed or Excel), build the LP constraints
│   ├── solver.py        # Big-M and Two-Phase simplex, implemented from scratch
│   ├── validasi.py      # HiGHS reference solution, feasibility and optimality checks
│   ├── sensitivitas.py  # price and right-hand-side ranging, verified with HiGHS
│   └── main.py          # entry point: runs the solver and writes results/ and figures/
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

## Reproducing the results
```bash
git clone https://github.com/dewiazizah968/optimasi-biaya-menu-mbg.git
cd optimasi-biaya-menu-mbg
pip install -r requirements.txt
```
Run everything from the repository root (tested with Python 3.12):

```bash
python src/main.py                      # solver: Big-M, Two-Phase, HiGHS, checks, effect of M, convergence plot
python src/main.py --M 1e9              # try another Big-M value
python src/main.py --sumber excel       # read the Excel file directly instead of data/processed/
python src/sensitivitas.py              # price and RHS ranging -> results/sensitivitas_*.csv
```
The notebooks are run in order (*Restart and Run All*): `01_eda`, `02_preprocessing`, `03_skenario`. Notebook paths are relative to the `notebooks/` folder, and they run in VS Code, Jupyter or Google Colab.

By default the solver reads the parameters from `data/processed/` and checks them against the raw Excel file before solving.

### Outputs
| File | Content |
|---|---|
| `results/perbandingan_metode.csv`, `menu_optimal.csv` | method comparison and optimal menu |
| `results/harga_bayangan.csv`, `verifikasi_optimalitas.csv` | shadow prices (duals) and optimality checks |
| `results/variasi_M.csv`, `log_iterasi_*.csv` | effect of M and iteration logs |
| `results/sensitivitas_harga.csv`, `sensitivitas_rhs.csv` | stability ranges of ingredient prices and constraint right-hand sides |
| `results/skenario*.csv` | scenario costs, compositions and sweep curves |
| `figures/grafik_konvergensi.png`, `skenario_*.png`, EDA figures | convergence, scenario and EDA plots |

## Algorithm workflow
1. `data_model.py` reads the parameters and builds the constraint rows (`<=` and `>=`).
2. `solver.py` builds the standard-form tableau (slack, surplus and artificial columns) and runs the simplex with the Dantzig rule and a Bland fallback against cycling, using either the Big-M penalty or the two phases.
3. Shadow prices are read from the reduced costs of the slack and surplus columns of the final tableau.
4. `validasi.py` compares the solution with HiGHS and checks primal and dual feasibility, complementary slackness and strong duality.
5. `sensitivitas.py` uses the final basis and tableau to compute price and right-hand-side ranges, and verifies them by re-solving with HiGHS.

## Team workflow
- Each member works on their own **branch** and opens a **Pull Request** into `main`.
- Before committing, run each notebook top to bottom (*Restart and Run All*) and make sure it finishes without errors.
- Never commit tokens, passwords, or PDF/DOCX files.

## Status
- [x] Stage 1 — Problem selection, dataset, and mathematical model
- [x] EDA (`01_eda.ipynb`)
- [x] Preprocessing (`02_preprocessing.ipynb`)
- [x] Solver implementation and validation
- [x] Sensitivity analysis and scenarios
- [x] Report and slides