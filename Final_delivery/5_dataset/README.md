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

**Batch B2 and dataset v2** (the retrained-on-hijacks supplement) are not in this archive:

- `data/splits_v2/` is committed;
- B2's logs live in `data/b2/`.
