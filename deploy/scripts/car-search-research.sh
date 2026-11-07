#!/usr/bin/env bash
# car-search research worker: hands one queued model-year to Claude Code.
#
# Runs from car-search-research.timer every 2 minutes as root (docker compose
# needs it); the claude call itself runs as ec2-user, whose HOME holds the
# Claude Code login (Ben's subscription) — same auth the agent units use.
# Only WebSearch/WebFetch are allowed: the run may read the web, never touch
# the box. One job per fire; the lock keeps fires from overlapping.
set -uo pipefail
cd /data/apps/config
DATA=/data/apps/car-search-data
LOG="$DATA/research.log"
MODEL="${CAR_SEARCH_RESEARCH_MODEL:-sonnet}"
exec 9>"$DATA/.research.lock"
flock -n 9 || exit 0

# Two queues, research first: a shortlist ranking waits for its dossiers anyway.
KIND=research
JOB=$(docker compose exec -T car-search car-search research-next 2>>"$LOG") || exit 0
if [ -z "$JOB" ]; then
  KIND=shortlist
  JOB=$(docker compose exec -T car-search car-search shortlist-next 2>>"$LOG") || exit 0
fi
[ -n "$JOB" ] || exit 0
ID=$(printf '%s' "$JOB" | python3 -c 'import sys,json; print(json.load(sys.stdin)["id"])')
LABEL=$(printf '%s' "$JOB" | python3 -c 'import sys,json; j=json.load(sys.stdin); print(j.get("kind","research"), j.get("year",""), j.get("make",""), j.get("model_key",""), (str(len(j["vins"]))+" cars") if "vins" in j else "")')
# The ranking run reads only its prompt: no tools at all.
TOOLS="WebSearch,WebFetch"; [ "$KIND" = shortlist ] && TOOLS=""

PROMPT_FILE=$(mktemp /tmp/car-search-research.XXXXXX)
printf '%s' "$JOB" | python3 -c 'import sys,json; sys.stdout.write(json.load(sys.stdin)["prompt"])' > "$PROMPT_FILE"
chmod 644 "$PROMPT_FILE"
echo "=== $(date -u '+%F %T') $KIND job $ID: $LABEL (model $MODEL)" >> "$LOG"

# Claude Code as ec2-user: login PATH via bash -l, subscription auth (no API
# key / Bedrock env), JSON envelope so the result and cost come back cleanly.
# The prompt goes in on stdin: a shortlist ranking runs past the kernel's
# per-argument limit (128 KiB) when passed as an argument.
OUT=$(sudo -u ec2-user -H env -u ANTHROPIC_API_KEY -u CLAUDE_CODE_USE_BEDROCK -u AWS_BEARER_TOKEN_BEDROCK \
      CAR_SEARCH_RESEARCH_PROMPT="$PROMPT_FILE" \
      timeout 1500 bash -lc 'claude -p \
        --model "'"$MODEL"'" --output-format json --max-turns 60 \
        --allowedTools "'"$TOOLS"'" \
        --disallowedTools "mcp__*,Bash,Edit,Write,NotebookEdit,Read,Glob,Grep" < "$CAR_SEARCH_RESEARCH_PROMPT"' 2>>"$LOG")
STATUS=$?
rm -f "$PROMPT_FILE"
echo "--- claude exit=$STATUS, $(printf '%s' "$OUT" | wc -c) bytes" >> "$LOG"

if [ $STATUS -ne 0 ] || [ -z "$OUT" ]; then
  docker compose exec -T car-search car-search "$KIND-fail" "$ID" "claude exit $STATUS" >> "$LOG" 2>&1
  exit 0
fi
printf '%s' "$OUT" | docker compose exec -T car-search car-search "$KIND-save" "$ID" >> "$LOG" 2>&1
