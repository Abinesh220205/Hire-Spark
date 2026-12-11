"""job windows/vacancies/interview mode, round schedules, recordings, fill-in-the-blank, google login, post video

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 0003 created `follows` without the updated_at column the model has: repair it.
    with op.batch_alter_table("follows") as b:
        b.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("google_sub", sa.String(64), nullable=True))
        b.create_index("ix_users_google_sub", ["google_sub"], unique=True)
    with op.batch_alter_table("jobs") as b:
        b.add_column(sa.Column("vacancies", sa.Integer(), nullable=False, server_default="1"))
        b.add_column(sa.Column("apply_start", sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column("apply_deadline", sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column("interview_mode", sa.String(10), nullable=False, server_default="online"))
        b.create_index("ix_jobs_apply_deadline", ["apply_deadline"])
    with op.batch_alter_table("questions") as b:
        b.add_column(sa.Column("accepted", sa.JSON(), nullable=True))
    with op.batch_alter_table("posts") as b:
        b.add_column(sa.Column("video_url", sa.String(500), nullable=True))
    op.create_table(
        "round_schedules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("job_id", "kind"),
    )
    op.create_index("ix_round_schedules_job_id", "round_schedules", ["job_id"])
    op.create_table(
        "recordings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("ref_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("stored_path", sa.String(500), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("kind", "ref_id", "seq"),
    )
    op.create_index("ix_recordings_ref_id", "recordings", ["ref_id"])
    op.create_index("ix_recordings_user_id", "recordings", ["user_id"])


def downgrade() -> None:
    with op.batch_alter_table("follows") as b:
        b.drop_column("updated_at")
    op.drop_table("recordings")
    op.drop_table("round_schedules")
    with op.batch_alter_table("posts") as b:
        b.drop_column("video_url")
    with op.batch_alter_table("questions") as b:
        b.drop_column("accepted")
    with op.batch_alter_table("jobs") as b:
        b.drop_index("ix_jobs_apply_deadline")
        b.drop_column("interview_mode")
        b.drop_column("apply_deadline")
        b.drop_column("apply_start")
        b.drop_column("vacancies")
    with op.batch_alter_table("users") as b:
        b.drop_index("ix_users_google_sub")
        b.drop_column("google_sub")
