#!/bin/sh
# Regenera los casos de referencia ejecutando el código original de la 2.9.1.
# Necesita Node.js, Python 3 y Xcode. No edites los JSON a mano.
#
# Uso: scripts/generate-fixtures.sh
set -eu

cd "$(dirname "$0")/.."
tag="v2.9.1"
output="NeverRedKit/Tests/NeverRedCoreTests/Fixtures"
exchange="NeverRedKit/Tests/NeverRedStoreTests/Fixtures"
market="NeverRedKit/Tests/NeverRedMarketTests/Fixtures"
telemetry="NeverRedKit/Tests/NeverRedTelemetryTests/Fixtures"
source="$(mktemp -d "${TMPDIR:-/tmp}/neverred-fixtures.XXXXXX")"
trap 'rm -rf "${source:?}"' EXIT

git archive "$tag" lib/contabilidad.js backend \
  js/core/constants.mjs js/data/backup.mjs | tar -x -C "$source"

node scripts/fixtures/accounting.mjs "$source/lib/contabilidad.js" >"$source/accounting.json"
PYTHONDONTWRITEBYTECODE=1 python3 scripts/fixtures/validation.py "$source/backend" \
  >"$source/validation.json"
PYTHONDONTWRITEBYTECODE=1 NEVERRED_DB="$source/unused.db" \
  python3 scripts/fixtures/market.py "$source/backend" >"$source/market.json"
PYTHONDONTWRITEBYTECODE=1 python3 scripts/fixtures/telemetry.py "$source/backend" \
  >"$source/telemetry.json"

# Archivo que exporta la app nativa, para importarlo con el código de la 2.9.1.
NEVERRED_EXPORT_SAMPLE="$source/native.json" \
  swift test --package-path NeverRedKit --filter ExportCoderTests/sampleForLegacy >"$source/log" 2>&1 ||
  { cat "$source/log" >&2; exit 1; }
node scripts/fixtures/exchange.mjs "$source/js/data/backup.mjs" "$source/lib/contabilidad.js" \
  "$source/native.json" >"$source/pending.json"
PYTHONDONTWRITEBYTECODE=1 python3 scripts/fixtures/exchange.py "$source/backend" \
  <"$source/pending.json" >"$source/exchange.json"

mkdir -p "$output" "$exchange" "$market" "$telemetry"
cp "$source/accounting.json" "$source/validation.json" "$output/"
cp "$source/exchange.json" "$exchange/"
cp "$source/market.json" "$market/"
cp "$source/telemetry.json" "$telemetry/"
printf 'Casos generados desde %s en %s, %s, %s y %s\n' \
  "$tag" "$output" "$exchange" "$market" "$telemetry"
