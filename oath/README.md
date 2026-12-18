# Oath

Evaluation toolkit for RAG systems: retrieval metrics, citation checks, LLM-as-judge
calibrated against human labels, bootstrap confidence intervals and CI regression gates.

Status: early. `oath.schema` defines the gold-set format (`GoldItem`) and `oath.gold` checks
a gold set (duplicates, empty fields, unknown chunk IDs) and summarises it. Metrics, the
runner and the CLI arrive in week 2.
