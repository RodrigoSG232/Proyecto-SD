from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_ID = 9_223_372_036_854_775_807
PositiveId = Annotated[int, Field(gt=0, le=MAX_ID)]


class PriceChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    precio_nuevo: str = Field(pattern=r"^(0|[1-9]\d{0,9})(\.\d{1,2})?$")
    version_esperada: str = Field(pattern=r"^[1-9]\d{0,18}$")
    motivo: str | None = Field(default=None, max_length=1000)

    @field_validator("version_esperada")
    @classmethod
    def valid_version(cls, value):
        if int(value) >= MAX_ID:
            raise ValueError("Versión fuera de rango")
        return value

    @field_validator("motivo")
    @classmethod
    def normalize_reason(cls, value):
        return value.strip() or None if value is not None else None

    @property
    def amount(self):
        return Decimal(self.precio_nuevo).quantize(Decimal("0.01"))


def json_row(row: dict):
    """BIGINT como cadenas JSON; dinero decimal exacto, fechas con zona."""
    result = {}
    for key, value in row.items():
        if isinstance(value, Decimal):
            value = format(value, ".2f")
        elif isinstance(value, datetime):
            value = value.isoformat()
        elif value is not None and (
            key.startswith("id_") or key in {"version", "version_precio", "version_sincronizada"}
        ):
            value = str(value)
        result[key] = value
    return result
