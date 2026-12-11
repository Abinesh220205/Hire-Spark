"""recruiter-authored interview questions, course exercises, career guides, video ads, profile featured/services

Revision ID: 0006
Revises: 0005
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOW = sa.func.now()


def _ts():
    return [sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False)]


def upgrade() -> None:
    with op.batch_alter_table("ads") as b:
        b.add_column(sa.Column("video_url", sa.String(500), nullable=True))
    with op.batch_alter_table("interviews") as b:
        b.add_column(sa.Column("question_started_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "interview_questions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_id", sa.Integer, sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("prompt", sa.Text, nullable=False),
        sa.Column("position", sa.Integer, nullable=False, server_default="0"),
        sa.Column("seconds", sa.Integer, nullable=False, server_default="120"),
        sa.Column("created_by", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL")),
        *_ts(),
    )
    op.create_table(
        "course_submissions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("course_id", sa.Integer, sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("module_index", sa.Integer, nullable=False),
        sa.Column("answer", sa.Text, nullable=False),
        sa.Column("file_url", sa.String(500)),
        sa.Column("status", sa.String(10), nullable=False, server_default="submitted"),
        sa.Column("score", sa.Integer),
        sa.Column("feedback", sa.Text),
        sa.Column("reviewed_by", sa.Integer, sa.ForeignKey("users.id", ondelete="SET NULL")),
        *_ts(),
        sa.UniqueConstraint("course_id", "user_id", "module_index"),
    )
    op.create_table(
        "career_guides",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("category", sa.String(40), nullable=False, server_default="General", index=True),
        sa.Column("summary", sa.String(300)),
        sa.Column("body", sa.Text),
        sa.Column("video_url", sa.String(500)),
        sa.Column("thumbnail_url", sa.String(500)),
        sa.Column("is_premium", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("is_published", sa.Boolean, nullable=False, server_default=sa.true()),
        *_ts(),
    )
    op.create_table(
        "profile_featured",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("text", sa.Text),
        sa.Column("image_url", sa.String(500)),
        sa.Column("video_url", sa.String(500)),
        sa.Column("link_url", sa.String(500)),
        sa.Column("position", sa.Integer, nullable=False, server_default="0"),
        *_ts(),
    )
    op.create_table(
        "profile_services",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("price_text", sa.String(60)),
        sa.Column("link_url", sa.String(500)),
        *_ts(),
    )


def downgrade() -> None:
    for t in ("profile_services", "profile_featured", "career_guides", "course_submissions", "interview_questions"):
        op.drop_table(t)
    with op.batch_alter_table("interviews") as b:
        b.drop_column("question_started_at")
    with op.batch_alter_table("ads") as b:
        b.drop_column("video_url")
