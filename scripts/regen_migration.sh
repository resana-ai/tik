#!/usr/bin/env bash
# Regenerate revision 0001 from the models while the schema is still pre-release:
#   scripts/regen_migration.sh   (needs TIK_DATABASE_URL pointing at an EMPTY database)
set -euo pipefail
cd "$(dirname "$0")/../apps/api"
uv run python -m tik_api.migrate downgrade base || true
rm -f src/tik_api/migrations/versions/0001_initial_schema.py
uv run alembic -c alembic.ini revision --autogenerate -m "initial schema" --rev-id 0001
python3 - <<'PY'
import pathlib
p = pathlib.Path("src/tik_api/migrations/versions/0001_initial_schema.py")
t = p.read_text()
t = t.replace("from sqlalchemy.dialects import postgresql\n", "from sqlalchemy.dialects import postgresql\n\nfrom tik_api.migrations.security import apply_security, remove_security\n", 1)
t = t.replace("    # ### end Alembic commands ###\n\n\ndef downgrade", "    # ### end Alembic commands ###\n    apply_security()\n\n\ndef downgrade", 1)
t = t.replace("def downgrade() -> None:\n", "def downgrade() -> None:\n    remove_security()\n", 1)
p.write_text(t)
PY
uv run python -m tik_api.migrate upgrade head
