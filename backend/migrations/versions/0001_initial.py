"""Initial run-scoped CRM schema."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the initial schema and seed business reference data."""
    op.create_table(
        "currencies",
        sa.Column("code", sa.String(length=3), nullable=False),
        sa.CheckConstraint("code ~ '^[A-Z]{3}$'", name=op.f("ck_currencies_code")),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_currencies")),
    )
    op.create_table(
        "pipelines",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("allows_primary", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pipelines")),
    )
    op.create_table(
        "runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column(
            "total_requests", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "processed_requests",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED')",
            name=op.f("ck_runs_status"),
        ),
        sa.CheckConstraint(
            "total_requests >= 0 AND processed_requests BETWEEN 0 AND total_requests",
            name=op.f("ck_runs_progress"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_runs")),
    )
    op.create_table(
        "stages",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("semantics", sa.String(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stages")),
    )
    op.create_table(
        "contacts",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("first_name", sa.String(), nullable=True),
        sa.Column("last_name", sa.String(), nullable=True),
        sa.Column("middle_name", sa.String(), nullable=True),
        sa.Column("birthdate", sa.Date(), nullable=True),
        sa.Column("assigned_by_id", sa.BigInteger(), nullable=True),
        sa.Column("source_id", sa.String(), nullable=True),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column(
            "custom_fields",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint(
            "id > 0 AND version > 0", name=op.f("ck_contacts_identity_version")
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name=op.f("fk_contacts_run_id_runs")
        ),
        sa.PrimaryKeyConstraint("run_id", "id", name=op.f("pk_contacts")),
    )
    op.create_table(
        "deals",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("stage_id", sa.String(), nullable=False),
        sa.Column("source_description", sa.Text(), nullable=True),
        sa.Column("opportunity", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("currency_id", sa.String(length=3), nullable=True),
        sa.Column(
            "closed", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("assigned_by_id", sa.BigInteger(), nullable=True),
        sa.Column("source_id", sa.String(), nullable=True),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column(
            "custom_fields",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("merged_into_id", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "merged_into_id IS NULL OR (category_id = 4 AND stage_id = 'DUPLICATE')",
            name=op.f("ck_deals_merged_duplicate"),
        ),
        sa.CheckConstraint(
            "id > 0 AND version > 0", name=op.f("ck_deals_identity_version")
        ),
        sa.CheckConstraint("merged_into_id <> id", name=op.f("ck_deals_not_self")),
        sa.CheckConstraint("opportunity >= 0", name=op.f("ck_deals_opportunity")),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["pipelines.id"],
            name=op.f("fk_deals_category_id_pipelines"),
        ),
        sa.ForeignKeyConstraint(
            ["currency_id"],
            ["currencies.code"],
            name=op.f("fk_deals_currency_id_currencies"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "merged_into_id"],
            ["deals.run_id", "deals.id"],
            name=op.f("fk_deals_run_id_deals"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name=op.f("fk_deals_run_id_runs")
        ),
        sa.ForeignKeyConstraint(
            ["stage_id"], ["stages.id"], name=op.f("fk_deals_stage_id_stages")
        ),
        sa.PrimaryKeyConstraint("run_id", "id", name=op.f("pk_deals")),
    )
    op.create_index(
        "ix_deals_run_merged_into", "deals", ["run_id", "merged_into_id"], unique=False
    )
    op.create_index(
        "ix_deals_run_pipeline_stage",
        "deals",
        ["run_id", "category_id", "stage_id"],
        unique=False,
    )
    op.create_table(
        "entity_counters",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("entity", sa.String(), nullable=False),
        sa.Column("last_id", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("last_id > 0", name=op.f("ck_entity_counters_last_id")),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name=op.f("fk_entity_counters_run_id_runs")
        ),
        sa.PrimaryKeyConstraint("run_id", "entity", name=op.f("pk_entity_counters")),
    )
    op.create_table(
        "files",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("storage_key", sa.String(), nullable=False),
        sa.Column("mime_type", sa.String(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("id > 0 AND size >= 0", name=op.f("ck_files_identity_size")),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name=op.f("fk_files_run_id_runs")
        ),
        sa.PrimaryKeyConstraint("run_id", "id", name=op.f("pk_files")),
        sa.UniqueConstraint("run_id", "storage_key", name=op.f("uq_files_run_id")),
    )
    op.create_table(
        "requests",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.String(), nullable=False),
        sa.Column("body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("outcome", sa.String(), nullable=True),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "outcome IN ('CREATED', 'AUTO_MERGED', 'REVIEW_REQUIRED', 'ERROR')",
            name=op.f("ck_requests_outcome"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name=op.f("fk_requests_run_id_runs")
        ),
        sa.PrimaryKeyConstraint("run_id", "request_id", name=op.f("pk_requests")),
    )
    op.create_table(
        "audit_events",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.String(), nullable=True),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("decision", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "request_id"],
            ["requests.run_id", "requests.request_id"],
            name=op.f("fk_audit_events_run_id_requests"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name=op.f("fk_audit_events_run_id_runs")
        ),
        sa.PrimaryKeyConstraint("run_id", "id", name=op.f("pk_audit_events")),
    )
    op.create_table(
        "contact_communications",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("contact_id", sa.BigInteger(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("value_type", sa.String(), nullable=False),
        sa.Column("value", sa.String(), nullable=False),
        sa.Column("normalized_value", sa.String(), nullable=True),
        sa.Column("provider", sa.String(), nullable=True),
        sa.Column("normalization_version", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "type IN ('PHONE', 'EMAIL', 'IM')",
            name=op.f("ck_contact_communications_communication_type"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "contact_id"],
            ["contacts.run_id", "contacts.id"],
            name=op.f("fk_contact_communications_run_id_contacts"),
        ),
        sa.PrimaryKeyConstraint("run_id", "id", name=op.f("pk_contact_communications")),
    )
    op.create_index(
        "ix_communications_contact",
        "contact_communications",
        ["run_id", "contact_id"],
        unique=False,
    )
    op.create_index(
        "ix_communications_normalized",
        "contact_communications",
        ["run_id", "type", "normalized_value"],
        unique=False,
    )
    op.create_table(
        "deal_contacts",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("deal_id", sa.BigInteger(), nullable=False),
        sa.Column("contact_id", sa.BigInteger(), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("sort", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("sort >= 0", name=op.f("ck_deal_contacts_sort")),
        sa.ForeignKeyConstraint(
            ["run_id", "contact_id"],
            ["contacts.run_id", "contacts.id"],
            name=op.f("fk_deal_contacts_run_id_contacts"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "deal_id"],
            ["deals.run_id", "deals.id"],
            name=op.f("fk_deal_contacts_run_id_deals"),
        ),
        sa.PrimaryKeyConstraint(
            "run_id", "deal_id", "contact_id", name=op.f("pk_deal_contacts")
        ),
    )
    op.create_index(
        "ix_deal_contacts_contact",
        "deal_contacts",
        ["run_id", "contact_id"],
        unique=False,
    )
    op.create_index(
        "uq_deal_contacts_primary",
        "deal_contacts",
        ["run_id", "deal_id"],
        unique=True,
        postgresql_where="is_primary",
    )
    op.create_table(
        "deal_files",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("deal_id", sa.BigInteger(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("file_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "is_current", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "deal_id"],
            ["deals.run_id", "deals.id"],
            name=op.f("fk_deal_files_run_id_deals"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "file_id"],
            ["files.run_id", "files.id"],
            name=op.f("fk_deal_files_run_id_files"),
        ),
        sa.PrimaryKeyConstraint(
            "run_id", "deal_id", "role", "file_id", name=op.f("pk_deal_files")
        ),
    )
    op.create_index(
        "ix_deal_files_file", "deal_files", ["run_id", "file_id"], unique=False
    )
    op.create_table(
        "deal_payment_refs",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("deal_id", sa.BigInteger(), nullable=False),
        sa.Column("payment_kind", sa.String(), nullable=False),
        sa.Column("namespace", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(), nullable=False),
        sa.CheckConstraint(
            "payment_kind IN ('enrollment', 'tuition')",
            name=op.f("ck_deal_payment_refs_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "deal_id"],
            ["deals.run_id", "deals.id"],
            name=op.f("fk_deal_payment_refs_run_id_deals"),
        ),
        sa.PrimaryKeyConstraint(
            "run_id",
            "deal_id",
            "payment_kind",
            "namespace",
            "external_id",
            name=op.f("pk_deal_payment_refs"),
        ),
    )
    op.create_index(
        "ix_deal_payment_refs_lookup",
        "deal_payment_refs",
        ["run_id", "namespace", "payment_kind", "external_id"],
        unique=False,
    )
    op.create_table(
        "deal_relations",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("left_deal_id", sa.BigInteger(), nullable=False),
        sa.Column("right_deal_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "left_deal_id <> right_deal_id", name=op.f("ck_deal_relations_distinct")
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "left_deal_id"],
            ["deals.run_id", "deals.id"],
            name="fk_deal_relations_left",
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "right_deal_id"],
            ["deals.run_id", "deals.id"],
            name="fk_deal_relations_right",
        ),
        sa.PrimaryKeyConstraint(
            "run_id",
            "left_deal_id",
            "right_deal_id",
            "kind",
            name=op.f("pk_deal_relations"),
        ),
    )
    op.create_table(
        "review_cases",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("incoming_deal_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column(
            "comparison", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("resolution", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["run_id", "incoming_deal_id"],
            ["deals.run_id", "deals.id"],
            name=op.f("fk_review_cases_run_id_deals"),
        ),
        sa.PrimaryKeyConstraint("run_id", "id", name=op.f("pk_review_cases")),
    )
    op.create_table(
        "run_items",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.String(), nullable=True),
        sa.Column("scenario", sa.Text(), nullable=True),
        sa.Column("body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("outcome", sa.String(), nullable=True),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "outcome IN ('CREATED', 'AUTO_MERGED', 'REVIEW_REQUIRED', 'REPLAYED', 'ERROR')",
            name=op.f("ck_run_items_outcome"),
        ),
        sa.CheckConstraint("ordinal >= 0", name=op.f("ck_run_items_ordinal")),
        sa.ForeignKeyConstraint(
            ["run_id", "request_id"],
            ["requests.run_id", "requests.request_id"],
            name=op.f("fk_run_items_run_id_requests"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["runs.id"], name=op.f("fk_run_items_run_id_runs")
        ),
        sa.PrimaryKeyConstraint("run_id", "ordinal", name=op.f("pk_run_items")),
    )
    op.bulk_insert(
        sa.table(
            "pipelines",
            sa.column("id", sa.Integer),
            sa.column("name", sa.String),
            sa.column("allows_primary", sa.Boolean),
        ),
        [
            {"id": 1, "name": "Sales US", "allows_primary": True},
            {"id": 2, "name": "Sales MENA", "allows_primary": True},
            {"id": 3, "name": "Enrollment", "allows_primary": True},
            {"id": 4, "name": "Duplicates", "allows_primary": False},
            {"id": 5, "name": "Reactivation", "allows_primary": False},
        ],
    )
    op.bulk_insert(
        sa.table(
            "stages",
            sa.column("id", sa.String),
            sa.column("semantics", sa.String),
            sa.column("priority", sa.Integer),
        ),
        [
            {"id": "NEW", "semantics": "ACTIVE", "priority": 1},
            {"id": "CONTACTED", "semantics": "ACTIVE", "priority": 2},
            {"id": "IN_PROGRESS", "semantics": "ACTIVE", "priority": 3},
            {"id": "DEMO_SCHEDULED", "semantics": "ACTIVE", "priority": 4},
            {"id": "PAYMENT_PENDING", "semantics": "ACTIVE", "priority": 5},
            {"id": "WON", "semantics": "WON", "priority": None},
            {"id": "LOST", "semantics": "LOST", "priority": None},
            {"id": "DUPLICATE", "semantics": "DUPLICATE", "priority": None},
        ],
    )
    op.bulk_insert(
        sa.table("currencies", sa.column("code", sa.String)),
        [{"code": code} for code in ("USD", "EUR", "GBP", "AED", "SAR")],
    )

    # Deferred checks allow an aggregate and its links to be saved together.
    op.execute("""
        CREATE FUNCTION assert_deal_primary_contact(target_run uuid, target_deal bigint)
        RETURNS void LANGUAGE plpgsql AS $$
        BEGIN
            IF EXISTS (SELECT 1 FROM deals WHERE run_id = target_run AND id = target_deal)
               AND (SELECT count(*) FROM deal_contacts
                    WHERE run_id = target_run AND deal_id = target_deal AND is_primary) <> 1 THEN
                RAISE EXCEPTION 'Deal must have exactly one primary contact' USING ERRCODE = '23514';
            END IF;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION check_deal_primary_contact() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_TABLE_NAME = 'deals' THEN
                PERFORM assert_deal_primary_contact(NEW.run_id, NEW.id);
            ELSE
                IF TG_OP <> 'INSERT' THEN
                    PERFORM assert_deal_primary_contact(OLD.run_id, OLD.deal_id);
                END IF;
                IF TG_OP <> 'DELETE' THEN
                    PERFORM assert_deal_primary_contact(NEW.run_id, NEW.deal_id);
                END IF;
            END IF;
            RETURN NULL;
        END;
        $$
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER deals_require_primary_contact
        AFTER INSERT OR UPDATE ON deals DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION check_deal_primary_contact()
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER deal_contacts_require_primary_contact
        AFTER INSERT OR UPDATE OR DELETE ON deal_contacts DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION check_deal_primary_contact()
    """)
    op.execute("""
        CREATE FUNCTION check_direct_merge_links() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE current_primary bigint;
        BEGIN
            SELECT merged_into_id INTO current_primary FROM deals
            WHERE run_id = NEW.run_id AND id = NEW.id;
            IF current_primary IS NOT NULL AND (
                EXISTS (SELECT 1 FROM deals WHERE run_id = NEW.run_id
                        AND id = current_primary AND merged_into_id IS NOT NULL)
                OR EXISTS (SELECT 1 FROM deals WHERE run_id = NEW.run_id AND merged_into_id = NEW.id)
            ) THEN
                RAISE EXCEPTION 'Merge links must point directly to the primary deal' USING ERRCODE = '23514';
            END IF;
            RETURN NULL;
        END;
        $$
    """)
    op.execute("""
        CREATE CONSTRAINT TRIGGER deals_direct_merge_links
        AFTER INSERT OR UPDATE ON deals DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION check_direct_merge_links()
    """)


def downgrade() -> None:
    """Remove the initial schema."""
    op.execute("DROP TRIGGER deals_direct_merge_links ON deals")
    op.execute("DROP FUNCTION check_direct_merge_links()")
    op.execute("DROP TRIGGER deal_contacts_require_primary_contact ON deal_contacts")
    op.execute("DROP TRIGGER deals_require_primary_contact ON deals")
    op.execute("DROP FUNCTION check_deal_primary_contact()")
    op.execute("DROP FUNCTION assert_deal_primary_contact(uuid, bigint)")
    op.drop_table("run_items")
    op.drop_table("review_cases")
    op.drop_table("deal_relations")
    op.drop_index("ix_deal_payment_refs_lookup", table_name="deal_payment_refs")
    op.drop_table("deal_payment_refs")
    op.drop_index("ix_deal_files_file", table_name="deal_files")
    op.drop_table("deal_files")
    op.drop_index(
        "uq_deal_contacts_primary",
        table_name="deal_contacts",
        postgresql_where="is_primary",
    )
    op.drop_index("ix_deal_contacts_contact", table_name="deal_contacts")
    op.drop_table("deal_contacts")
    op.drop_index("ix_communications_normalized", table_name="contact_communications")
    op.drop_index("ix_communications_contact", table_name="contact_communications")
    op.drop_table("contact_communications")
    op.drop_table("audit_events")
    op.drop_table("requests")
    op.drop_table("files")
    op.drop_table("entity_counters")
    op.drop_index("ix_deals_run_pipeline_stage", table_name="deals")
    op.drop_index("ix_deals_run_merged_into", table_name="deals")
    op.drop_table("deals")
    op.drop_table("contacts")
    op.drop_table("stages")
    op.drop_table("runs")
    op.drop_table("pipelines")
    op.drop_table("currencies")
