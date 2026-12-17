"""add users table

Revision ID: 0d62ae2d52ce
Revises: 4876b4336c55
Create Date: 2026-01-31 01:23:56.658754

"""
from alembic import op
import sqlalchemy as sa



# revision identifiers, used by Alembic.
revision = '0d62ae2d52ce'
down_revision = '4876b4336c55'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(50), nullable=False, unique=True),
        sa.Column("email", sa.String(50), nullable=False, unique=True),
        sa.Column("hashed_password", sa.String, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )

def downgrade():
    op.drop_table("users")


