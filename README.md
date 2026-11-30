# Executable 4C/ID Sequencing Audit and Generators for Cloud Computing

Code, skill hierarchy data, summary outputs, and figure-generation scripts for designing and computationally auditing a four-component instructional design (4C/ID) blueprint for an undergraduate cloud computing course.

## Repository Contents

- `wt4cid/`: Core Python package implementing the executable architecture model (`model.py`, `reqs.py`, `build.py`), requirement-sensitive interactivity (`metrics.py`), sequence enumeration and selection (`seq2.py`, `seqsel.py`), task-class pools and completion levels (`pools.py`), counterfactual-screened transfer items (`items.py`), and cluster-trial design simulation (`power2.py`).
- `scripts/`:
  - `test_model.py`: Runs the 25 semantic unit tests and verifies reference solutions across all 108 admissible feature sets and the redesign set (2,180 tasks).
  - `test_power.py`: Seeded smoke test for the cluster-trial power simulator.
  - `seq_run.py`: Enumerates task-class sequences for a specified condition and shard (`canon`, `pair`, `draw1`–`draw8`, `noport`, `noiamwild`, `wrongref`, `resource`, `imgcheck`).
  - `bank_v2.py`: Generates the near and far transfer item bank (`results/items_v2.csv`) and parallel assessment forms (`results/forms_v2.csv`, `results/forms_v2_summary.json`).
  - `power2_run.py`: Runs the ADEMP design-analysis power grid, robustness scenarios, and MDES curves (`grid`, `robust`, `mdes`).
  - `analysis2.py`: Recomputes stage profiles, sequence selection, robustness summaries, task pools, design tasks, and `results/numbers_v2.json`.
  - `figures2.py`: Generates Figures 1–6 (`.pdf`, `.png`, `.tif`) from `data/` and `results/`.
- `data/skill_hierarchy.json`: Proposed 4C/ID constituent skill hierarchy (7 non-recurrent and 16 recurrent skills).
- `results/`: Released CSV/JSON outputs and canonical sequence enumeration shards (`results/seq2/canon_s0.csv.gz`–`canon_s5.csv.gz`). To keep the repository lightweight, the 15 additional sensitivity enumeration shard files (`pair`, `draw1`–`draw8`, `noport`, `noiamwild`, `wrongref`, `resource`, `imgcheck`) are omitted and can be regenerated via `scripts/seq_run.py` prior to re-running `scripts/analysis2.py`.

## Figure-to-Script Mapping

| Output | Script | Primary Inputs | Outputs Written (`OUTDIR`) |
|---|---|---|---|
| Figure 1 (4C/ID blueprint) | `scripts/figures2.py` | Built-in blueprint layout | `Fig1.pdf`, `Fig1.png`, `Fig1.tif` |
| Figure 2 (Skill hierarchy) | `scripts/figures2.py` | `data/skill_hierarchy.json`, `results/numbers_v2.json` | `Fig2.pdf`, `Fig2.png`, `Fig2.tif` |
| Figure 3 (Interactivity profiles) | `scripts/figures2.py` | `results/stage_table_v2.csv`, `results/numbers_v2.json` | `Fig3.pdf`, `Fig3.png`, `Fig3.tif` |
| Figure 4 (Sequence space & front) | `scripts/figures2.py` | `results/seq2/canon_s0.csv.gz`–`canon_s5.csv.gz`, `results/numbers_v2.json` | `Fig4.pdf`, `Fig4.png`, `Fig4.tif` |
| Figure 5 (Task pools & item bank) | `scripts/figures2.py` | `results/pool_summary_v2.csv`, `results/items_v2.csv`, `results/numbers_v2.json` | `Fig5.pdf`, `Fig5.png`, `Fig5.tif` |
| Figure 6 (Power & MDES curves) | `scripts/figures2.py` | `results/power2_grid.csv`, `results/power2_mdes.csv` | `Fig6.pdf`, `Fig6.png`, `Fig6.tif` |

## Environment and Installation

Tested with Python 3.11+ and the packages listed in `requirements.txt` (`numpy`, `pandas`, `scipy`, `matplotlib`).

```bash
pip install -r requirements.txt
```

## Quick Verification and Usage

Run all commands from the repository root with deterministic hashing and single-threaded BLAS:

```bash
export PYTHONHASHSEED=0
export OMP_NUM_THREADS=1

# 1. Verify executable model semantics and reference solutions (< 1 min)
python scripts/test_model.py

# 2. Run design-analysis simulator smoke test (~10 s)
python scripts/test_power.py

# 3. Regenerate Figures 1–6 into ./figs_out
python scripts/figures2.py ./figs_out

# 4. (Optional) Recompute full sequence enumeration, item bank, power grid, and summary tables
# python scripts/seq_run.py <COND> <SHARD> <NSHARDS>
# python scripts/bank_v2.py
# python scripts/power2_run.py grid|robust|mdes
# python scripts/analysis2.py
```

## License

MIT License (see `LICENSE`).
