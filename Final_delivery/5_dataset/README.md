# Dataset and labels (brief p.5)

The brief asks for the generator, the dataset and the labels, for reproducibility.

**The generator** is code in this repo:

| What | Where |
|---|---|
| Synthetic world | `simulation/principals/` |
| Run orchestrator and labels by construction | `simulation/orchestrator/` |
| Fitted generator | `simulation/generator/` |
| Dataset builder | `simulation/dataset/` |
| Dataset card | `data/DATASET_CARD.md` |

**The logs and labels** are packed into one archive by the lead. No AI session runs this step, because it reads the read-locked `data/runs/` folder:

```
python kya.py dataset pack --out Final_delivery/5_dataset/kya-dataset-v1.zip
```

The command prints file counts and the archive's SHA-256. Unzip the archive at the repo root, then:

```
python kya.py world write
python kya.py dataset check
python kya.py eval reproduce
```

`eval reproduce` retrains every model, checks each one against the hashes recorded at the freeze, and rebuilds every table.

**Dataset v2** (v1 plus batch B2, the card batch that retrained fusion on hijacked agents; `docs/decisions/batch-b2.md`) is a second archive, packed by the lead the same way:

```
python kya.py dataset pack --v2 --out Final_delivery/5_dataset/kya-dataset-v2.zip
```

It holds everything in v1's archive, because v2's check runs v1's check first. It adds batch B2's logs and labels, its run records and world edits, and the round-2 card ids (`data/b2/`). It also adds v2's frozen split (`data/splits_v2/`) and what each B2 agent printed. Unzip it at the repo root instead of v1's archive, then:

```
python kya.py world write
python kya.py dataset check --v2
python kya.py train fusion --dataset v2
python kya.py eval v2-report
```

`eval v2-report` rebuilds `results/v2_retrained/` and reads no test split. The live system stays on v1's frozen models; v2's single test read is already recorded in `results/fusion_v2/test.json` and is never repeated.
