from typing import Literal

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel

from app.core.security import require_admin_session
from app.core.timezone import resolve_client_timezone
from app.services.events_service import events_summary


class EventTypeCount(BaseModel):
    event_type: str
    count: int


class EventDayCount(BaseModel):
    day: str
    count: int


class RecentEvent(BaseModel):
    event_id: str
    event_type: str
    user_id: str | None
    group_id: str | None
    challenge_id: str | None
    timestamp: int
    received_time_used: bool


class EventsSummary(BaseModel):
    available: bool
    total_events: int
    users: int
    groups: int
    by_type: list[EventTypeCount]
    by_day: list[EventDayCount]
    recent: list[RecentEvent]
    days: int
    timezone: str
    from_date: str
    through_date: str


router = APIRouter(prefix="/api/admin/analytics/events", tags=["analytics"],
                   dependencies=[Depends(require_admin_session)])


@router.get("/summary", response_model=EventsSummary)
def summary(days: Literal["7", "30", "90"] = "30",
            x_client_timezone: str | None = Header(None)):
    return events_summary(int(days), resolve_client_timezone(x_client_timezone))
