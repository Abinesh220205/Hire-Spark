"""profile views, saved posts, group chat, notification links, settings, ads, payments, courses, resume maker

Revision ID: 0005
Revises: 0004
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, Sequence[str], None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOW = sa.func.now()


def _ts():
    return [sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False)]


def upgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("settings", sa.JSON(), nullable=True))
    with op.batch_alter_table("user_profiles") as b:
        b.add_column(sa.Column("open_to_work", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column("languages", sa.JSON(), nullable=True))
        b.add_column(sa.Column("accent", sa.String(9), nullable=True))
        b.add_column(sa.Column("phone", sa.String(30), nullable=True))
    with op.batch_alter_table("companies") as b:
        b.add_column(sa.Column("tagline", sa.String(200), nullable=True))
        b.add_column(sa.Column("founded_year", sa.Integer(), nullable=True))
        b.add_column(sa.Column("specialties", sa.JSON(), nullable=True))
        b.add_column(sa.Column("benefits", sa.JSON(), nullable=True))
        b.add_column(sa.Column("cover_url", sa.String(500), nullable=True))
        b.add_column(sa.Column("logo_url", sa.String(500), nullable=True))
        b.add_column(sa.Column("is_platform", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("education") as b:
        b.add_column(sa.Column("grade_type", sa.String(12), nullable=True))
        b.add_column(sa.Column("score", sa.Float(), nullable=True))
        b.add_column(sa.Column("grade_max", sa.Float(), nullable=True))
    with op.batch_alter_table("notifications") as b:
        b.add_column(sa.Column("link", sa.String(300), nullable=True))

    op.create_table("profile_views",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("viewer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("day", sa.String(10), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.UniqueConstraint("viewer_id", "profile_id", "day"))
    op.create_index("ix_profile_views_viewer_id", "profile_views", ["viewer_id"])
    op.create_index("ix_profile_views_profile_id", "profile_views", ["profile_id"])

    op.create_table("saved_posts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("post_id", sa.Integer(), sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.UniqueConstraint("user_id", "post_id"))
    op.create_index("ix_saved_posts_user_id", "saved_posts", ["user_id"])
    op.create_index("ix_saved_posts_post_id", "saved_posts", ["post_id"])

    op.create_table("chat_groups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")), *_ts())
    op.create_table("chat_group_members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("chat_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(10), nullable=False, server_default="member"),
        sa.Column("last_read_id", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("group_id", "user_id"))
    op.create_index("ix_chat_group_members_group_id", "chat_group_members", ["group_id"])
    op.create_index("ix_chat_group_members_user_id", "chat_group_members", ["user_id"])
    op.create_table("group_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("chat_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False))
    op.create_index("ix_group_messages_group_id", "group_messages", ["group_id"])

    op.create_table("company_badges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("awarded_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.UniqueConstraint("company_id", "code"))
    op.create_index("ix_company_badges_company_id", "company_badges", ["company_id"])

    op.create_table("ads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(120), nullable=False), sa.Column("body", sa.String(300)),
        sa.Column("image_url", sa.String(500)), sa.Column("link_url", sa.String(500)),
        sa.Column("cta", sa.String(30), nullable=False, server_default="Learn more"),
        sa.Column("audience", sa.String(12), nullable=False, server_default="all"),
        sa.Column("placement", sa.String(10), nullable=False, server_default="both"),
        sa.Column("accent", sa.String(9)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("starts_at", sa.DateTime(timezone=True)), sa.Column("ends_at", sa.DateTime(timezone=True)),
        sa.Column("impressions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("clicks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")), *_ts())

    op.create_table("products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False), sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text()), sa.Column("audience", sa.String(12), nullable=False),
        sa.Column("interval", sa.String(8), nullable=False, server_default="once"),
        sa.Column("price_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_days", sa.Integer()), sa.Column("features", sa.JSON()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()), *_ts())
    op.create_index("ix_products_code", "products", ["code"], unique=True)

    op.create_table("orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="SET NULL")),
        sa.Column("product_code", sa.String(60), nullable=False), sa.Column("title", sa.String(160), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(10), nullable=False, server_default="created"),
        sa.Column("gateway", sa.String(10), nullable=False, server_default="test"),
        sa.Column("gateway_order_id", sa.String(80)), sa.Column("gateway_payment_id", sa.String(80)),
        sa.Column("invoice_no", sa.String(30), unique=True),
        sa.Column("paid_at", sa.DateTime(timezone=True)), *_ts())
    op.create_index("ix_orders_user_id", "orders", ["user_id"])
    op.create_index("ix_orders_product_code", "orders", ["product_code"])
    op.create_index("ix_orders_status", "orders", ["status"])
    op.create_index("ix_orders_gateway_order_id", "orders", ["gateway_order_id"])

    op.create_table("entitlements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE")),
        sa.Column("product_code", sa.String(60), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="SET NULL")),
        sa.Column("starts_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)))
    op.create_index("ix_entitlements_user_id", "entitlements", ["user_id"])
    op.create_index("ix_entitlements_company_id", "entitlements", ["company_id"])
    op.create_index("ix_entitlements_product_code", "entitlements", ["product_code"])

    op.create_table("courses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(160), nullable=False), sa.Column("summary", sa.String(300)),
        sa.Column("description", sa.Text()), sa.Column("category", sa.String(40), nullable=False),
        sa.Column("level", sa.String(15), nullable=False, server_default="beginner"),
        sa.Column("instructor", sa.String(100)),
        sa.Column("duration_hours", sa.Float(), nullable=False, server_default="1"),
        sa.Column("price_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("modules", sa.JSON(), nullable=False), sa.Column("accent", sa.String(9)),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.true()), *_ts())
    op.create_index("ix_courses_category", "courses", ["category"])
    op.create_table("course_enrollments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("completed", sa.JSON(), nullable=False), *_ts(),
        sa.UniqueConstraint("course_id", "user_id"))
    op.create_index("ix_course_enrollments_course_id", "course_enrollments", ["course_id"])
    op.create_index("ix_course_enrollments_user_id", "course_enrollments", ["user_id"])

    op.create_table("resume_docs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("template", sa.String(20), nullable=False, server_default="classic"),
        sa.Column("data", sa.JSON(), nullable=False), *_ts())
    op.create_index("ix_resume_docs_user_id", "resume_docs", ["user_id"])
    op.create_table("career_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_role", sa.String(120), nullable=False), sa.Column("report", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False))
    op.create_index("ix_career_reports_user_id", "career_reports", ["user_id"])


def downgrade() -> None:
    for t in ("career_reports", "resume_docs", "course_enrollments", "courses", "entitlements", "orders", "products", "ads",
              "company_badges", "group_messages", "chat_group_members", "chat_groups", "saved_posts", "profile_views"):
        op.drop_table(t)
    with op.batch_alter_table("notifications") as b:
        b.drop_column("link")
    with op.batch_alter_table("education") as b:
        for c in ("grade_max", "score", "grade_type"):
            b.drop_column(c)
    with op.batch_alter_table("companies") as b:
        for c in ("is_platform", "logo_url", "cover_url", "benefits", "specialties", "founded_year", "tagline"):
            b.drop_column(c)
    with op.batch_alter_table("user_profiles") as b:
        for c in ("phone", "accent", "languages", "open_to_work"):
            b.drop_column(c)
    with op.batch_alter_table("users") as b:
        b.drop_column("settings")
