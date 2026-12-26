"""What a buyer asked for, as checked data: the shape every extractor must return (step 4.3).

Plain code, no AI. Whoever reads the message (pattern code now, an LLM later) has to
hand back exactly this, or Pydantic refuses it. Two rules run through it:
  None   the buyer did not say it, so somebody may have to ask
  OTHER  the buyer did say it, and it is something we do not sell
"""
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

OTHER = "OTHER"
ProductType = Literal["ELB90", "ELB45", "TEE", "REDC", "REDE", "CAP", "STUB", "FLGSO", "FLGWN", "CPL", "UNI", "NIP", "OTHER"]
Grade = Literal["304", "304L", "316", "316L", "OTHER"]
# Pipe sizes buyers can really ask for. We stock 15 to 150; the rest are still valid requests.
Size = Literal[6, 8, 10, 15, 20, 25, 32, 40, 50, 65, 80, 100, 125, 150, 200, 250, 300, 350, 400, 450, 500, 600]
Schedule = Literal["S5", "S10", "S20", "S40", "S80", "S160"]
PressureClass = Literal[150, 300, 600, 900, 1500, 2500, 3000, 6000]
Unit = Literal["pcs", "kg", "mtr", "set"]
Certificate = Literal["MTC", "IBR", "TPI", "OTHER"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RequirementLine(_Strict):
    """One item: one product in one size and grade."""
    product_type: ProductType | None = None
    grade: Grade | None = None
    size_nb_mm: Size | None = None
    schedule: Schedule | None = None
    quantity: Annotated[int, Field(ge=1, le=1_000_000)] | None = None
    unit: Unit | None = None
    small_end_nb_mm: Size | None = None        # reducers: "2 x 1 inch" is 50 and 25
    pressure_class: PressureClass | None = None  # flanges and forged fittings: 150#, 3000#

    @model_validator(mode="after")
    def _makes_sense(self):
        if not self.model_fields_set or all(v is None for v in self.model_dump().values()):
            raise ValueError("a line must state at least one detail")
        if self.small_end_nb_mm and self.size_nb_mm and self.small_end_nb_mm >= self.size_nb_mm:
            raise ValueError("the small end of a reducer must be smaller than the large end")
        return self


class Requirement(_Strict):
    lines: tuple[RequirementLine, ...] = ()
    delivery_city: str | None = None
    needed_by: date | None = None          # the buyer gave a date
    needed_in_days: Annotated[int, Field(ge=0, le=730)] | None = None  # the buyer gave a number of days
    urgent: bool = False
    certifications: tuple[Certificate, ...] = ()
    budget_inr_per_pc: Annotated[Decimal, Field(gt=0)] | None = None
    same_as_before: bool = False           # "same as last time": look up the past order, never guess it

    def due(self, received_at: datetime) -> date | None:
        """The date it is needed. The reader only reads; the date sum is done here, in code."""
        if self.needed_by is not None:
            return self.needed_by
        return None if self.needed_in_days is None else received_at.date() + timedelta(days=self.needed_in_days)


class Usage(_Strict):
    """What one reading cost. All zero for plain code."""
    model: str = "plain-code"
    prompt_version: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: Decimal = Decimal(0)
    seconds: float = 0.0


class Extraction(_Strict):
    requirement: Requirement
    usage: Usage = Usage()


class ExtractorError(RuntimeError):
    """The reader could not give a valid answer. The enquiry then goes to a person; it is never guessed."""


class ProviderTrouble(ExtractorError):
    """No answer because of the connection or the provider, not because of the message. Worth trying again later."""


class Extractor(Protocol):
    name: str

    def extract(self, message: str, received_at: datetime) -> Extraction: ...
