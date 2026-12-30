# NeverRed en Docker. Solo biblioteca estándar de Python, imagen mínima.
# Pinneada por digest (multi-arch): actualízala a propósito, no por sorpresa.
# Lleva también el parche (3.12.x) para que Dependabot avise de cada uno.
FROM python:3.12.16-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

WORKDIR /app

# Allowlist de contexto (AD-19): solo lo que la app sirve en tiempo de
# ejecución. Nunca `COPY . .`: el contexto puede contener la BD, backups,
# claves de mercado o configuración privada.
COPY backend/*.py backend/
COPY index.html privacidad.html condiciones.html styles.css app.js sw.js manifest.webmanifest icon.svg ./
COPY LICENSE AVISOS.md ./
COPY lib/ lib/
COPY js/ js/
COPY assets/ assets/

# El servidor lee HOST/PORT/NEVERRED_DB del entorno (ver backend/server.py)
ENV HOST=0.0.0.0 \
    PORT=8000 \
    NEVERRED_DB=/data/neverred.db

RUN useradd -m app && mkdir -p /data && chown app:app /data
USER app

VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s \
  CMD ["python3", "backend/healthcheck.py"]

CMD ["python3", "backend/server.py"]
