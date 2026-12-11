"""Request and response bodies for /goals. A purchase is a goal of kind "purchase" (ADR 0004)."""

import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from app.schemas.common import (
    IsoDate,
    Name,
    NonNegativeCents,
    PositiveCents,
    Priority,
    RequestModel,
    ReservedCents,
)
from nextpay_engine import GoalKind


class GoalRequest(RequestModel):
    """A whole goal: POST creates it, PUT replaces it. Every field is required."""

    name: Name
    kind: GoalKind
    target_cents: PositiveCents
    current_cents: Annotated[
        NonNegativeCents, Field(description="Saved so far. May exceed the target.")
    ]
    priority: Priority
    deadline: Annotated[
        IsoDate | None,
        Field(
            description=(
                "null: no deadline. An emergency fund's deadline is its target date (ADR 0022): "
                "sent as null on POST, it is set to 6 months from today."
            )
        ),
    ]


class GoalReplaceRequest(GoalRequest):
    """PUT: an emergency fund must keep a target date (ADR 0022)."""

    @field_validator("deadline")
    @classmethod
    def emergency_fund_has_a_date(cls, deadline: date | None, info: ValidationInfo) -> date | None:
        if deadline is None and info.data.get("kind") is GoalKind.EMERGENCY:
            raise ValueError("An emergency fund needs a target date")
        return deadline


class GoalResponse(BaseModel):
    id: uuid.UUID
    name: str
    kind: GoalKind
    target_cents: int
    current_cents: int
    priority: int
    deadline: date | None
    reserved_cents: ReservedCents
    created_at: datetime
    updated_at: datetime


class GoalListResponse(BaseModel):
    items: list[GoalResponse]
