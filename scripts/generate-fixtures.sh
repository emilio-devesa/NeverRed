#!/bin/sh
# Regenera los casos de referencia ejecutando el código original de la 2.9.1.
# Necesita Node.js y Python 3. No edites los JSON a mano.
#
# Uso: scripts/generate-fixtures.sh
set -eu

cd "$(dirname "$0")/.."
tag="v2.9.1"
output="NeverRedKit/Tests/NeverRedCoreTests/Fixtures"
source="$(mktemp -d "${TMPDIR:-/tmp}/neverred-fixtures.XXXXXX")"
trap 'rm -rf "${source:?}"' EXIT

git archive "$tag" lib/contabilidad.js backend/auth.py backend/money.py | tar -x -C "$source"

node scripts/fixtures/accounting.mjs "$source/lib/contabilidad.js" >"$source/accounting.json"
PYTHONDONTWRITEBYTECODE=1 python3 scripts/fixtures/validation.py "$source/backend" \
  >"$source/validation.json"

mkdir -p "$output"
cp "$source/accounting.json" "$source/validation.json" "$output/"
printf 'Casos generados desde %s en %s\n' "$tag" "$output"
