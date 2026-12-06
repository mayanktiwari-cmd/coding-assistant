FROM python:3.13-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Repository pinned at the task's base commit (8.1.8).
RUN git clone https://github.com/pallets/click.git /repo \
    && cd /repo \
    && git checkout --quiet 934813e4d421071a1b3db3973c02fe2721359a6e \
    && git config user.email "taskforge@example.invalid" \
    && git config user.name "TaskForge"

WORKDIR /repo
RUN pip install --no-cache-dir -e . "pytest==8.3.4"
