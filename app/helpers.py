from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth import csrf_token, current_user
from app.config import APP_NAME, COMPANY_NAME
from app.models import LeaveApplication, User

LEAVE_TYPES = ["Annual", "Sick", "Compassionate", "Maternity", "Paternity", "Study", "Unpaid"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def money(value) -> str:
    amount = Decimal(value or 0)
    return f"{amount:,.2f}"


def days_label(value) -> str:
    amount = Decimal(value or 0)
    if amount == amount.to_integral_value():
        shown = str(int(amount))
    else:
        shown = f"{amount:.1f}"
    return f"{shown} days"


def fmt_date(value) -> str:
    if not value:
        return ""
    if isinstance(value, datetime):
        value = value.date()
    return value.strftime("%b %d, %Y").replace(" 0", " ")


def parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def working_days(start: date, end: date) -> Decimal:
    if end < start:
        return Decimal("0")
    days = 0
    current = start
    while current <= end:
        if current.weekday() < 5:
            days += 1
        current += timedelta(days=1)
    return Decimal(days)


def monday_of(value: date | None = None) -> date:
    value = value or date.today()
    return value - timedelta(days=value.weekday())


def flash(request: Request, message: str, kind: str = "success") -> None:
    request.session["flash"] = {"message": message, "kind": kind}


def pop_flash(request: Request) -> dict | None:
    return request.session.pop("flash", None)


def redirect(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


def page_context(request: Request, db: Session, user: User | None = None, **extra) -> dict:
    user = user or current_user(request, db)
    path = request.url.path
    return {
        "request": request,
        "app_name": APP_NAME,
        "company_name": COMPANY_NAME,
        "user": user,
        "csrf": csrf_token(request),
        "flash": pop_flash(request),
        "path": path,
        "year": date.today().year,
        "money": money,
        "days_label": days_label,
        "fmt_date": fmt_date,
        **extra,
    }


def refresh_leave_scheduled(db: Session, user: User) -> None:
    pending = (
        db.query(LeaveApplication)
        .filter(
            LeaveApplication.user_id == user.id,
            LeaveApplication.status.in_(["Pending", "Approved"]),
            LeaveApplication.end_date >= date.today(),
        )
        .all()
    )
    total = sum((item.days or Decimal("0")) for item in pending)
    user.leave_scheduled = total
    db.add(user)
