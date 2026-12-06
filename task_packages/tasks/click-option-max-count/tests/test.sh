#!/bin/bash
# Harbor verifier: install hidden tests, run feature + regression suites,
# write the reward to /logs/verifier/reward.txt.
#   any pass_to_pass failure -> 0.0, else share of passing fail_to_pass tests.
mkdir -p /logs/verifier
cd /repo
python /tests/run_tests.py \
    --repo /repo \
    --tests-dir /tests \
    --out /logs/verifier/results.json \
    --reward-file /logs/verifier/reward.txt
