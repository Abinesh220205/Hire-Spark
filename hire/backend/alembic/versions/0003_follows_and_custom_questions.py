"""one-way follows, recruiter-created questions, question language

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "follows",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("follower_id", sa.Integer(), nullable=False),
        sa.Column("followee_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["follower_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["followee_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("follower_id", "followee_id"),
    )
    op.create_index("ix_follows_follower_id", "follows", ["follower_id"])
    op.create_index("ix_follows_followee_id", "follows", ["followee_id"])
    with op.batch_alter_table("questions") as b:
        b.add_column(sa.Column("language", sa.String(15), nullable=False, server_default="python"))
        b.add_column(sa.Column("job_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("created_by", sa.Integer(), nullable=True))
        b.create_index("ix_questions_job_id", ["job_id"])
        b.create_foreign_key("fk_questions_job", "jobs", ["job_id"], ["id"], ondelete="CASCADE")
        b.create_foreign_key("fk_questions_creator", "users", ["created_by"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    with op.batch_alter_table("questions") as b:
        b.drop_constraint("fk_questions_creator", type_="foreignkey")
        b.drop_constraint("fk_questions_job", type_="foreignkey")
        b.drop_index("ix_questions_job_id")
        b.drop_column("created_by")
        b.drop_column("job_id")
        b.drop_column("language")
    op.drop_table("follows")
