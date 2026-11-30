#!/bin/bash
# Run from repository root. Normal HOME only for workbook inspection/extraction.
set -u
export TMPDIR=/private/tmp
step=$1; shift
start=$(date +%s)
if [[ "$step" == extract* || "$step" == workbook* ]]; then
  "$@" > "docs/rehearsal/evidence/$step.log" 2>&1
  result=$?
else
  HOME=$(mktemp -d /private/tmp/nvm304-home.XXXXXX) "$@" > "docs/rehearsal/evidence/$step.log" 2>&1
  result=$?
fi
finish=$(date +%s)
printf '%s\t%s\t%s\t%s\t%s\n' "$step" "$start" "$finish" "$((finish-start))" "$result" >> docs/rehearsal/evidence/timing.tsv
cat "docs/rehearsal/evidence/$step.log"
exit "$result"
