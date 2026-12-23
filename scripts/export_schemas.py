"""Export the API contract and revised CRM aggregate schemas."""

import json
from pathlib import Path

from modules.crm.application.input import ApplicationInput
from modules.crm.domain.contacts import Contact
from modules.crm.domain.deal import Deal


ROOT = Path(__file__).resolve().parents[1]


def export() -> None:
    """Generate deterministic schemas directly from the models."""
    schemas = {
        ROOT / "frontend/src/data/application.schema.json": (
            ApplicationInput.model_json_schema(mode="validation")
        ),
        ROOT / "docs/additional/deal.schema.json": Deal.model_json_schema(),
        ROOT / "docs/additional/contact.schema.json": Contact.model_json_schema(),
    }
    for path, schema in schemas.items():
        path.write_text(
            json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    export()
