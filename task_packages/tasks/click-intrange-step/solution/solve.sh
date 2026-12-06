#!/bin/bash
# Oracle: apply the reference implementation to the repository.
set -euo pipefail
cd /repo
git apply --whitespace=nowarn /solution/solution.patch
echo "reference solution applied"
