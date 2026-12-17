"""Private request list filters for each member of an organisation."""

import sqlalchemy as sa
from alembic import op

from tik_api.migrations.rls import enable_rls

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "request_views",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(40), nullable=False),
        sa.Column("user_id", sa.String(80), nullable=False),
        sa.Column("payload_enc", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_request_views_tenant_id", "request_views", ["tenant_id"])
    op.create_index("ix_request_views_owner", "request_views", ["user_id", "tenant_id"])
    enable_rls("request_views")


def downgrade() -> None:
    op.drop_table("request_views")
