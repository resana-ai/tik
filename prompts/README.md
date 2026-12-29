# Prompts of Tik

Every prompt is a versioned JSON file (`prompts/tik/<name>.json`) with its evaluation set
(`prompts/tik/evals/<name>.jsonl`). The services register them with Core `ai`
(`PUT /platform/v1/ai/prompts/prompts/tik/<name>`) at start-up; Core versions them by content digest, and
two suites run the rules that answer without a model on the same examples:
`packages/py-common/tests/test_redaction_fraud.py` (sensitive mentions) and `apps/api/tests/unit/test_prompt_evals.py`
(wording of a discrepancy). No model name appears anywhere, and Tik never calls a model directly.

Not measured yet: the release bars below for a model's own answers. The sets here are far smaller than the bars ask for.
`match-employer-name` is registered with Core, but no part of Tik calls it yet: employer names are compared by a person.

| Prompt                 | Used by                    | Release bar (spec §7)                                                           | Without a model                                                                |
| ---------------------- | -------------------------- | ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| `summarize-references` | checks worker (references) | 100% of sentences with a valid citation; faithfulness ≥ 95% in the weekly audit | referee answers shown after rule-based redaction, labelled «summary not ready» |
| `explain-discrepancy`  | API                        | 0 judgement or accusation in 300 judged samples; nothing outside the input      | fixed template «claimed … ; verified …»                                        |
| `redact-sensitive`     | checks worker              | recall ≥ 95%, precision ≥ 85% on 1,000 labelled samples                         | `tik_common.redaction` rules (the floor under any model)                       |
| `match-employer-name`  | nothing yet                | accuracy ≥ 98% on 1,000 pairs                                                   | a person compares the names                                                    |

Name matching and every check result are deterministic: no model decides a result.
