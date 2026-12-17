from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer
from pydantic.alias_generators import to_camel

# Jackson writes BigDecimal as a JSON *number*; pydantic v2 writes Decimal as a
# *string*. The React client does arithmetic on these, so serialize as numbers.
# Keep Decimal in memory: later scoring code needs ROUND_HALF_UP, not float.
Num = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


class CamelModel(BaseModel):
    """Java records serialize camelCase; the existing frontend depends on it."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )
