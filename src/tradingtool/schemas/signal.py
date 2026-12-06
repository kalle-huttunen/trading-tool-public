"""Signal value objects — the intent emitted by a strategy.

Strategies return list[Signal]. The execution engine translates intent
into concrete broker orders. See design Section 6.3.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class TargetWeight(BaseModel):
    """Target a fraction of strategy equity in this ticker."""

    model_config = ConfigDict(frozen=True)

    kind: Annotated[str, Field(default="target_weight", frozen=True)] = "target_weight"
    ticker: str
    weight: Annotated[float, Field(ge=0.0, le=1.0)]


class TargetShares(BaseModel):
    """Target an absolute share count (signed: negative = short)."""

    model_config = ConfigDict(frozen=True)

    kind: Annotated[str, Field(default="target_shares", frozen=True)] = "target_shares"
    ticker: str
    qty: int


class Exit(BaseModel):
    """Close any position in this ticker."""

    model_config = ConfigDict(frozen=True)

    kind: Annotated[str, Field(default="exit", frozen=True)] = "exit"
    ticker: str


Signal = TargetWeight | TargetShares | Exit
