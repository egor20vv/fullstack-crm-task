"""Relational CRM model with run-local original numeric identifiers."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from common.database.metadata import metadata


pipelines = Table(
    "pipelines",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("name", String, nullable=False),
    Column("allows_primary", Boolean, nullable=False),
)
stages = Table(
    "stages",
    metadata,
    Column("id", String, primary_key=True),
    Column("semantics", String, nullable=False),
    Column("priority", Integer),
)
currencies = Table(
    "currencies",
    metadata,
    Column("code", String(3), primary_key=True),
    CheckConstraint("code ~ '^[A-Z]{3}$'", name="code"),
)

deals = Table(
    "deals",
    metadata,
    Column("run_id", Uuid, ForeignKey("runs.id"), primary_key=True),
    Column("id", BigInteger, primary_key=True, autoincrement=False),
    Column("title", String, nullable=False),
    Column("category_id", Integer, ForeignKey("pipelines.id"), nullable=False),
    Column("stage_id", String, ForeignKey("stages.id"), nullable=False),
    Column("source_description", Text),
    Column("opportunity", Numeric(14, 2)),
    Column("currency_id", String(3), ForeignKey("currencies.code")),
    Column("closed", Boolean, nullable=False, server_default=text("false")),
    Column("assigned_by_id", BigInteger),
    Column("source_id", String),
    Column("comments", Text),
    Column("custom_fields", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    Column(
        "updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    Column("version", Integer, nullable=False, server_default=text("1")),
    Column("merged_into_id", BigInteger),
    ForeignKeyConstraint(["run_id", "merged_into_id"], ["deals.run_id", "deals.id"]),
    CheckConstraint("id > 0 AND version > 0", name="identity_version"),
    CheckConstraint("opportunity >= 0", name="opportunity"),
    CheckConstraint("merged_into_id <> id", name="not_self"),
    CheckConstraint(
        "merged_into_id IS NULL OR (category_id = 4 AND stage_id = 'DUPLICATE')",
        name="merged_duplicate",
    ),
)
Index("ix_deals_run_merged_into", deals.c.run_id, deals.c.merged_into_id)
Index(
    "ix_deals_run_pipeline_stage", deals.c.run_id, deals.c.category_id, deals.c.stage_id
)

contacts = Table(
    "contacts",
    metadata,
    Column("run_id", Uuid, ForeignKey("runs.id"), primary_key=True),
    Column("id", BigInteger, primary_key=True, autoincrement=False),
    Column("first_name", String),
    Column("last_name", String),
    Column("middle_name", String),
    Column("birthdate", Date),
    Column("assigned_by_id", BigInteger),
    Column("source_id", String),
    Column("comments", Text),
    Column("custom_fields", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    Column(
        "updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    Column("version", Integer, nullable=False, server_default=text("1")),
    CheckConstraint("id > 0 AND version > 0", name="identity_version"),
)

communications = Table(
    "contact_communications",
    metadata,
    Column("run_id", Uuid, primary_key=True),
    Column("id", BigInteger, primary_key=True, autoincrement=False),
    Column("contact_id", BigInteger, nullable=False),
    Column("type", String, nullable=False),
    Column("value_type", String, nullable=False),
    Column("value", String, nullable=False),
    Column("normalized_value", String),
    Column("provider", String),
    Column("normalization_version", Integer),
    ForeignKeyConstraint(["run_id", "contact_id"], ["contacts.run_id", "contacts.id"]),
    CheckConstraint("type IN ('PHONE', 'EMAIL', 'IM')", name="communication_type"),
)
Index(
    "ix_communications_normalized",
    communications.c.run_id,
    communications.c.type,
    communications.c.normalized_value,
)
Index("ix_communications_contact", communications.c.run_id, communications.c.contact_id)

deal_contacts = Table(
    "deal_contacts",
    metadata,
    Column("run_id", Uuid, primary_key=True),
    Column("deal_id", BigInteger, primary_key=True),
    Column("contact_id", BigInteger, primary_key=True),
    Column("is_primary", Boolean, nullable=False),
    Column("sort", Integer, nullable=False, server_default=text("0")),
    ForeignKeyConstraint(["run_id", "deal_id"], ["deals.run_id", "deals.id"]),
    ForeignKeyConstraint(["run_id", "contact_id"], ["contacts.run_id", "contacts.id"]),
    CheckConstraint("sort >= 0", name="sort"),
)
Index(
    "uq_deal_contacts_primary",
    deal_contacts.c.run_id,
    deal_contacts.c.deal_id,
    unique=True,
    postgresql_where=deal_contacts.c.is_primary,
)
Index("ix_deal_contacts_contact", deal_contacts.c.run_id, deal_contacts.c.contact_id)

files = Table(
    "files",
    metadata,
    Column("run_id", Uuid, ForeignKey("runs.id"), primary_key=True),
    Column("id", BigInteger, primary_key=True, autoincrement=False),
    Column("name", String, nullable=False),
    Column("storage_key", String, nullable=False),
    Column("mime_type", String, nullable=False),
    Column("size", BigInteger, nullable=False),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    UniqueConstraint("run_id", "storage_key"),
    CheckConstraint("id > 0 AND size >= 0", name="identity_size"),
)

deal_files = Table(
    "deal_files",
    metadata,
    Column("run_id", Uuid, primary_key=True),
    Column("deal_id", BigInteger, primary_key=True),
    Column("role", String, primary_key=True),
    Column("file_id", BigInteger, primary_key=True),
    Column("is_current", Boolean, nullable=False, server_default=text("false")),
    ForeignKeyConstraint(["run_id", "deal_id"], ["deals.run_id", "deals.id"]),
    ForeignKeyConstraint(["run_id", "file_id"], ["files.run_id", "files.id"]),
)
Index("ix_deal_files_file", deal_files.c.run_id, deal_files.c.file_id)

deal_payment_refs = Table(
    "deal_payment_refs",
    metadata,
    Column("run_id", Uuid, primary_key=True),
    Column("deal_id", BigInteger, primary_key=True),
    Column("payment_kind", String, primary_key=True),
    Column("namespace", String, primary_key=True),
    Column("external_id", String, primary_key=True),
    ForeignKeyConstraint(["run_id", "deal_id"], ["deals.run_id", "deals.id"]),
    CheckConstraint("payment_kind IN ('enrollment', 'tuition')", name="kind"),
)
Index(
    "ix_deal_payment_refs_lookup",
    deal_payment_refs.c.run_id,
    deal_payment_refs.c.namespace,
    deal_payment_refs.c.payment_kind,
    deal_payment_refs.c.external_id,
)

entity_counters = Table(
    "entity_counters",
    metadata,
    Column("run_id", Uuid, ForeignKey("runs.id"), primary_key=True),
    Column("entity", String, primary_key=True),
    Column("last_id", BigInteger, nullable=False),
    CheckConstraint("last_id > 0", name="last_id"),
)

review_cases = Table(
    "review_cases",
    metadata,
    Column("run_id", Uuid, primary_key=True),
    Column("id", Uuid, primary_key=True),
    Column("incoming_deal_id", BigInteger, nullable=False),
    Column("status", String, nullable=False),
    Column("comparison", JSONB, nullable=False),
    Column("version", Integer, nullable=False, server_default=text("1")),
    Column("resolution", JSONB),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    ForeignKeyConstraint(["run_id", "incoming_deal_id"], ["deals.run_id", "deals.id"]),
)
Index(
    "ix_review_open_incoming",
    review_cases.c.run_id,
    review_cases.c.incoming_deal_id,
    postgresql_where=review_cases.c.status == "OPEN",
)

deal_relations = Table(
    "deal_relations",
    metadata,
    Column("run_id", Uuid, primary_key=True),
    Column("left_deal_id", BigInteger, primary_key=True),
    Column("right_deal_id", BigInteger, primary_key=True),
    Column("kind", String, primary_key=True),
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    ForeignKeyConstraint(
        ["run_id", "left_deal_id"],
        ["deals.run_id", "deals.id"],
        name="fk_deal_relations_left",
    ),
    ForeignKeyConstraint(
        ["run_id", "right_deal_id"],
        ["deals.run_id", "deals.id"],
        name="fk_deal_relations_right",
    ),
    CheckConstraint("left_deal_id <> right_deal_id", name="distinct"),
)
Index(
    "ix_relations_distinct_group",
    deal_relations.c.run_id,
    deal_relations.c.left_deal_id,
    deal_relations.c.right_deal_id,
    postgresql_where=deal_relations.c.kind == "distinct",
)
