from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Str200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Str2000 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
CheckType = Literal["identity", "degree", "employment", "certificate", "reference"]
Purpose = Literal["pre_employment", "contractor_engagement", "onboarding"]
Locale = Literal["fa", "en"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Money(BaseModel):
    amount: int
    currency: Literal["IRR"] = "IRR"


class Bilingual(BaseModel):
    fa: str
    en: str


class OkOut(BaseModel):
    ok: bool = True


class Detail(BaseModel):
    detail: dict[str, Any] = Field(default_factory=dict)
