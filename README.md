# PROLONG: Prolog Long-Horizon Reasoning Benchmark

This repository contains the code and data for:
- **[Reasoning Models Lose their Way with Long Deduction](https://openreview.net/pdf?id=kuF1yS8Pxu)**
(3rd AI for Math Workshop @ ICML 2026)
- **Probing for Long-Horizon Deductive Reasoning Capabilities in
Language Models with Prolog** (EMNLP 2026 Findings)

Our dataset **PROLONG** tests deductive reasoning over Prolog-style logic programs while
systematically varying *reasoning depth* (0–22) and context length (up to
~62k tokens). 

This release contains the *generation script*, the *benchmark
dataset*, and *raw per-model predictions*.

## Contents

```
.
├── generate_programs.py          # builds the benchmark from scratch (Algorithm 1)
├── prolong_benchmark/
│   └── dataset_0_22.jsonl        # 2,400-query benchmark (even depths 0–22)
└── preds/
    └── preds_prolong_<model>.csv # raw predictions for one model

```

## Dataset
### `dataset_0_22.jsonl`

This file contains one JSON object per line, where each line corresponds to a query, with a total of 2,400 queries. There are 200 queries per depth (100 provable + 100 unprovable), across depths 0, 2, 4, ..., 22. 
 Each pair of consecutive rows (`..._positive` / `..._negative`) shares the same underlying program (`base_id`) and differs only in the target query and its label. 

 The following fields are present in the file:

| field                        | type   | description |
|------------------------------|--------|--------------|
| `example_id`                 | str    | unique row id, e.g. `d20_p0_clean_positive` |
| `base_id`                    | str    | id of the underlying program (shared by the positive/negative pairs), e.g. `d20_p0` |
| `depth`                      | int    | target reasoning depth (0–22, even) |
| `set_breadth`                | int    | max breadth used at generation time (`max_breadth` config) |
| `target_arity`               | int    | arity (1 or 2) of the query predicate |
| `target_kind`                | str    | `"positive"` or `"negative"` |
| `query`                      | str    | full query line, e.g. `"?- jn(zy, mcd)."` |
| `label`                      | bool   | gold answer (`true` = provable, `false` = not) |
| `ctx_str`                    | str    | the Prolog program: rules + facts, shuffled, joined by newline |
| `base_shape`                 | str    | canonical dependency-graph shape id for the program |
| `pos_target`                 | str    | the provable query for this program |
| `neg_target`                 | str    | the unprovable query for this program |
| `missing_fact_for_negative`  | str    | the fact that was mutated/removed to make `neg_target` fail |
| `num_base_rules`             | int    | rule count in the underlying program |
| `num_base_facts`             | int    | fact count in the underlying program |

The full prompt sent to models consists of the fixed system prompt (see Appendix C of the paper),
followed by `ctx_str` and then `query` on its own line. It can be found in each of the `preds_prolong_<model>.csv` files.


## Data Generation
### `generate_programs.py`

This file contains all the necessary code to regenerate the benchmark from scratch, with the possibility to set new depths/breadths/seeds. 
The core pieces include:

- **`Context.generate_rule`** — the recursive generator (Algorithm 1):
  builds a definite-clause Prolog program of exact target depth `N`, with
  per-rule breadth sampled from `Poisson(λ=2.5)` capped at `max_breadth`,
  guaranteeing one branch hits depth `N` exactly while sibling branches are
  sampled up to `N-1`.
- **`Context.add_neg_target`** — builds the matched unprovable variant: it
  remaps the query's constants, copies the facts, and mutates one fact's
  argument to a fresh "poison" constant so the query can no longer be
  proven. The mutated fact is recorded as `missing_fact_for_negative`.
- **`generate_prolog_dataset(...)`** — the driver: loops over
  `range(min_target_depth, max_target_depth + 1, depth_step)`, generates
  `examples_per_depth` programs per depth, and writes `dataset_flat.jsonl`
  (one row per query, per the schema above) into `base_dir`.


## Model Predictions
### `preds_prolong_<model>.csv`

In each file corresponding to one model evaluation, each row contains a query the model was scored on, with 200 rows per depth. Each CSV file contains the following columns:

| column                       | type          | description |
|-------------------------------|---------------|--------------|
| `model`                      | str           | model identifier, e.g. `"Qwen3.5-4B"` |
| `example_id`                 | str           | matches `example_id` in `dataset_0_22.jsonl` |
| `depth`                      | int           | copied from the dataset, for convenience |
| `query`                      | str           | copied from the dataset |
| `label`                      | 0 or 1        | gold answer (int-cast of the dataset's boolean `label`) |
| `prediction`                 | str           | full raw model completion |
| `final_answer`               | 0, 1, or NaN  | parsed from the last `\boxed{0\|1}` in `prediction`; `NaN` = no boxed answer found |
| `missing_fact_for_negative`  | str           | copied from the dataset |
| `num_generated_tokens`       | int           | completion tokens actually generated |
| `num_prompt_tokens`          | int           | prompt tokens for this example |
| `is_correct`                 | bool          | `final_answer == label` (always `False` when `final_answer` is `NaN`) |
| `finish_reason`              | str           | `"stop"` (model emitted a natural stop) or `"length"` (hit the output-token cap) |
| `prompt`                     | str           | the exact prompt sent to the model, including the chat template |

All model predictions saved in the CSV files are produced using the benchmark in `prolong_benchmark/dataset_0_22.jsonl`. 


## Setup and Data Reproducibility

```bash
# python>=3.10
pip install numpy tqdm
python generate_programs.py
# writes prolong_evals_0_22_test/dataset_flat.jsonl by default
```

To reproduce a dataset with the same config as this release, call `generate_prolog_dataset` with:

```python
generate_prolog_dataset(
    examples_per_depth=100,
    min_target_depth=0,
    max_target_depth=22,
    depth_step=2,
    base_dir="prolong_evals_0_22_test",
)
```


## Citing

```bibtex
@inproceedings{alnegheimish2026prolong,
  title     = {Reasoning Models Lose their Way with Long Deduction},
  author    = {Al-Negheimish, Hadeel and Ilieva, Jasna and Kim, Yoon},
  booktitle = {3rd AI for Math Workshop, 43rd International Conference on Machine Learning (ICML)},
  year      = {2026}
}
```

## License

Code: MIT. Data: CC-BY 4.0 (fully synthetic; no personal or copyrighted content).
