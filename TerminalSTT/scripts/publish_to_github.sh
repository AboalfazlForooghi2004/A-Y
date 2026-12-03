#!/usr/bin/env bash
set -euo pipefail

if [[ ! -d ".git" ]]; then
  echo "Run this script from the root of the cloned GitHub repository." >&2
  exit 1
fi

files=(
  ".gitignore"
  "README.md"
  "api_v2.py"
  "archive/research-notes/architecture_decision.md"
  "archive/research-notes/architecture_research_notes.md"
  "archive/research-notes/beam10_comparison.md"
  "archive/research-notes/manual_audio_review.md"
  "archive/research-notes/numeric_candidate_scan.md"
  "archive/research-notes/numeric_semantic_audit.md"
  "archive/research-notes/prompt_comparison.md"
  "archive/research-notes/roundtrip_experiment.md"
  "archive/stage2-prototype/README.md"
  "archive/stage2-prototype/STT_Stage2.ipynb"
  "archive/stage2-prototype/api.py"
  "archive/stage2-prototype/llm_client.py"
  "archive/stage2-prototype/requirements.txt"
  "archive/stage2-prototype/stt.py"
  "archive/stage2-prototype/test_contract.py"
  "archive/v1/stt.py"
  "artifacts/evaluation/benchmark_summary.json"
  "artifacts/evaluation/debug_sample_ney_1406.json"
  "artifacts/evaluation/manual_review_summary.json"
  "artifacts/evaluation/microphone_test.json"
  "artifacts/evaluation/model_experiments.json"
  "artifacts/evaluation/semantic_audit_summary.json"
  "artifacts/evaluation/v2_regression_summary.json"
  "artifacts/evaluation/validator_summary.json"
  "artifacts/preprocessing/metrics.json"
  "artifacts/preprocessing/sample.json"
  "artifacts/preprocessing/spectrograms.png"
  "data/README.md"
  "docs/API_CONTRACT.md"
  "docs/DATASETS.md"
  "docs/DEVELOPMENT_LOG.md"
  "docs/EVALUATION.md"
  "docs/EXPERIMENTS.md"
  "docs/ROOT_README_SNIPPET.md"
  "llm_client_v2.py"
  "notebooks/Reliable_Persian_STT_V2.ipynb"
  "notebooks/research/STT_Research_Experiments.ipynb"
  "notebooks/research/STT_Stage2_Colab.ipynb"
  "project_manifest.json"
  "requirements-colab.txt"
  "requirements-preprocessing.txt"
  "requirements.txt"
  "scripts/publish_to_github.sh"
  "stt_v2.py"
  "tests/test_contract_v2.py"
)
git add -- "${files[@]}"
if git diff --cached --quiet; then
  echo "No project changes to commit."
  exit 0
fi
git commit -m "Publish Reliable Persian STT V2"
branch="$(git branch --show-current)"
git push origin "$branch"
echo "Published Reliable Persian STT V2 to origin/$branch"
