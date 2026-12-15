import os
from contextlib import asynccontextmanager
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, joinedload
from starlette.middleware.sessions import SessionMiddleware

from app.auth import hash_password, login_user, logout_user, require_csrf, require_user, verify_password
from app.config import APP_NAME, BASE_DIR, SESSION_SECRET
from app.database import Base, SessionLocal, engine, get_db, wait_for_db
from app.helpers import (
    LEAVE_TYPES,
    MONTHS,
    WEEKDAYS,
    flash,
    monday_of,
    page_context,
    parse_date,
    redirect,
    refresh_leave_scheduled,
    working_days,
)
from app.models import (
    ActivityPlan,
    Appraisal,
    EmployeeRequisition,
    FinanceRequest,
    Grievance,
    LeaveApplication,
    LeavePlan,
    P9Record,
    Payslip,
    PortalDocument,
    ProcurementRequest,
    Timesheet,
    TimesheetLine,
    TransportRequest,
    User,
)
from app.seed import seed

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


def prepare_database() -> None:
    wait_for_db()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        prepare_database()
        app.state.database_error = None
    except Exception:
        if os.environ.get("VERCEL"):
            app.state.database_error = (
                "KenMD cannot reach its MySQL database. In the Vercel project, "
                "set DATABASE_URL to a hosted MySQL address, then redeploy."
            )
        else:
            app.state.database_error = "KenMD cannot reach MySQL. Start it with ./dev and open the portal again."
    yield


app = FastAPI(title=APP_NAME, lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET, same_site="lax", https_only=False)


@app.middleware("http")
async def require_database(request: Request, call_next):
    message = getattr(request.app.state, "database_error", None)
    if message:
        return HTMLResponse(
            status_code=503,
            content=(
                "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
                "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
                "<title>KenMD</title></head>"
                "<body style=\"margin:0;min-height:100vh;display:grid;place-items:center;"
                "font-family:Georgia,serif;background:#f6f3ec;color:#14332c\">"
                "<main style=\"max-width:440px;padding:32px\">"
                "<p style=\"letter-spacing:.08em;text-transform:uppercase;font-size:12px;color:#18715c\">KenMD EMR</p>"
                f"<h1 style=\"font-size:28px;font-weight:500;margin:8px 0 12px\">Database not connected</h1>"
                f"<p style=\"line-height:1.5\">{message}</p></main></body></html>"
            ),
        )
    return await call_next(request)


app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(BASE_DIR / "app" / "static" / "favicon.ico")


def render(request: Request, db: Session, template: str, user: User | None = None, **extra):
    return templates.TemplateResponse(template, page_context(request, db, user, **extra))


def signed_in(request: Request, db: Session) -> User | RedirectResponse:
    try:
        return require_user(request, db)
    except HTTPException:
        return redirect("/login")


def signed_in_admin(request: Request, db: Session) -> User | RedirectResponse:
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    if not user.is_superuser:
        flash(request, "Only a super user can manage staff accounts.", "error")
        return redirect("/dashboard")
    return user


def money_value(raw: str) -> Decimal:
    try:
        return Decimal(raw or "0")
    except (InvalidOperation, TypeError):
        return Decimal("0")


def staff_form_values(
    request: Request,
    db: Session,
    *,
    current: User | None,
    first_name: str,
    middle_name: str,
    last_name: str,
    staff_no: str,
    id_number: str,
    job_title: str,
    department: str,
    email: str,
    password: str,
    date_of_birth: str,
    leave_balance: str,
    role: str,
    password_required: bool,
) -> dict | RedirectResponse:
    email = email.strip().lower()
    staff_no = staff_no.strip().upper()
    id_number = id_number.strip().upper()
    role = "superuser" if role == "superuser" else "employee"
    back = f"/admin/employees/{current.id}" if current else "/admin/employees"
    if not first_name.strip() or not last_name.strip() or not email or not staff_no:
        flash(request, "First name, last name, staff number, and work email are required.", "error")
        return redirect(back)
    if password_required and len(password) < 8:
        flash(request, "Set a temporary password of at least 8 characters.", "error")
        return redirect(back)
    if password and len(password) < 8:
        flash(request, "A new password needs at least 8 characters.", "error")
        return redirect(back)
    email_taken = db.query(User).filter(User.email == email)
    number_taken = db.query(User).filter(User.staff_no == staff_no)
    if current is not None:
        email_taken = email_taken.filter(User.id != current.id)
        number_taken = number_taken.filter(User.id != current.id)
    if email_taken.first():
        flash(request, "That work email is already in use.", "error")
        return redirect(back)
    if number_taken.first():
        flash(request, "That staff number is already in use.", "error")
        return redirect(back)
    if id_number:
        identity_taken = db.query(User).filter(User.id_number == id_number)
        if current is not None:
            identity_taken = identity_taken.filter(User.id != current.id)
        if identity_taken.first():
            flash(request, "That ID or passport number is already in use.", "error")
            return redirect(back)
    return {
        "email": email,
        "first_name": first_name.strip(),
        "middle_name": middle_name.strip(),
        "last_name": last_name.strip(),
        "staff_no": staff_no,
        "id_number": id_number,
        "job_title": job_title.strip(),
        "department": department.strip(),
        "date_of_birth": parse_date(date_of_birth) if date_of_birth else None,
        "company_email": email,
        "leave_balance": money_value(leave_balance),
        "role": role,
        "password": password,
    }


@app.exception_handler(401)
async def unauthorized_handler(request: Request, _exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return HTMLResponse("Sign in to continue.", status_code=401)
    return redirect("/login")


@app.exception_handler(400)
async def bad_request_handler(request: Request, exc: HTTPException):
    flash(request, str(exc.detail or "The form could not be saved."), "error")
    referer = request.headers.get("referer") or ""
    if request.url.path == "/login" or "/login" in referer:
        return redirect("/login")
    return redirect(referer or "/dashboard")


@app.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    return redirect("/dashboard")


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    user = None
    try:
        user = require_user(request, db)
    except HTTPException:
        user = None
    if user:
        return redirect("/dashboard")
    return render(request, db, "login.html")


@app.post("/login")
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf: str = Form(""),
    db: Session = Depends(get_db),
):
    require_csrf(request, csrf)
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        flash(request, "Those sign-in details did not match a KenMD account.", "error")
        return redirect("/login")
    login_user(request, user)
    flash(request, f"Welcome back, {user.display_first_name}.")
    return redirect("/dashboard")


@app.post("/logout")
def logout(request: Request, csrf: str = Form("")):
    require_csrf(request, csrf)
    logout_user(request)
    return redirect("/login")


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    refresh_leave_scheduled(db, user)
    db.commit()
    return render(request, db, "dashboard.html", user, page="dashboard")


@app.get("/admin/employees", response_class=HTMLResponse)
def employee_list(request: Request, db: Session = Depends(get_db)):
    user = signed_in_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    staff = db.query(User).order_by(User.role.desc(), User.first_name, User.last_name).all()
    return render(request, db, "employees.html", user, page="employees", staff=staff)


@app.post("/admin/employees")
def employee_create(
    request: Request,
    csrf: str = Form(""),
    first_name: str = Form(""),
    middle_name: str = Form(""),
    last_name: str = Form(""),
    staff_no: str = Form(""),
    id_number: str = Form(""),
    job_title: str = Form(""),
    department: str = Form(""),
    email: str = Form(""),
    password: str = Form(""),
    date_of_birth: str = Form(""),
    leave_balance: str = Form("21"),
    role: str = Form("employee"),
    db: Session = Depends(get_db),
):
    user = signed_in_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    values = staff_form_values(
        request,
        db,
        current=None,
        first_name=first_name,
        middle_name=middle_name,
        last_name=last_name,
        staff_no=staff_no,
        id_number=id_number,
        job_title=job_title,
        department=department,
        email=email,
        password=password,
        date_of_birth=date_of_birth,
        leave_balance=leave_balance,
        role=role,
        password_required=True,
    )
    if isinstance(values, RedirectResponse):
        return values
    password = values.pop("password")
    db.add(User(password_hash=hash_password(password), **values))
    db.commit()
    flash(request, f"{values['first_name']} {values['last_name']} can now sign in.")
    return redirect("/admin/employees")


@app.get("/admin/employees/{staff_id}", response_class=HTMLResponse)
def employee_edit_page(staff_id: int, request: Request, db: Session = Depends(get_db)):
    user = signed_in_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    staff = db.get(User, staff_id)
    if staff is None:
        flash(request, "That staff account was not found.", "error")
        return redirect("/admin/employees")
    return render(request, db, "employee_edit.html", user, page="employees", staff=staff)


@app.post("/admin/employees/{staff_id}")
def employee_update(
    staff_id: int,
    request: Request,
    csrf: str = Form(""),
    first_name: str = Form(""),
    middle_name: str = Form(""),
    last_name: str = Form(""),
    staff_no: str = Form(""),
    id_number: str = Form(""),
    job_title: str = Form(""),
    department: str = Form(""),
    email: str = Form(""),
    password: str = Form(""),
    date_of_birth: str = Form(""),
    leave_balance: str = Form("21"),
    role: str = Form("employee"),
    db: Session = Depends(get_db),
):
    user = signed_in_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    staff = db.get(User, staff_id)
    if staff is None:
        flash(request, "That staff account was not found.", "error")
        return redirect("/admin/employees")
    values = staff_form_values(
        request,
        db,
        current=staff,
        first_name=first_name,
        middle_name=middle_name,
        last_name=last_name,
        staff_no=staff_no,
        id_number=id_number,
        job_title=job_title,
        department=department,
        email=email,
        password=password,
        date_of_birth=date_of_birth,
        leave_balance=leave_balance,
        role=role,
        password_required=False,
    )
    if isinstance(values, RedirectResponse):
        return values
    if staff.id == user.id and values["role"] != "superuser":
        flash(request, "You cannot remove your own super user role.", "error")
        return redirect(f"/admin/employees/{staff.id}")
    password = values.pop("password")
    for key, value in values.items():
        setattr(staff, key, value)
    if password:
        staff.password_hash = hash_password(password)
    db.commit()
    flash(request, f"{staff.full_name} was updated.")
    return redirect("/admin/employees")


@app.post("/admin/employees/{staff_id}/status")
def employee_status(staff_id: int, request: Request, csrf: str = Form(""), db: Session = Depends(get_db)):
    user = signed_in_admin(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    staff = db.get(User, staff_id)
    if staff is None:
        flash(request, "That staff account was not found.", "error")
        return redirect("/admin/employees")
    if staff.id == user.id:
        flash(request, "You cannot deactivate your own super user account.", "error")
        return redirect("/admin/employees")
    staff.is_active = not staff.is_active
    db.commit()
    state = "activated" if staff.is_active else "deactivated"
    flash(request, f"{staff.full_name} was {state}.")
    return redirect("/admin/employees")


@app.get("/settings", response_class=HTMLResponse)
@app.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    return render(request, db, "profile.html", user, page="settings")


@app.post("/settings")
@app.post("/profile")
def profile_save(
    request: Request,
    csrf: str = Form(""),
    personal_email: str = Form(""),
    mobile_phone: str = Form(""),
    alt_phone: str = Form(""),
    residential_address: str = Form(""),
    postal_address: str = Form(""),
    post_code: str = Form(""),
    city: str = Form(""),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    user.personal_email = personal_email.strip()
    user.mobile_phone = mobile_phone.strip()
    user.alt_phone = alt_phone.strip()
    user.residential_address = residential_address.strip()
    user.postal_address = postal_address.strip()
    user.post_code = post_code.strip()
    user.city = city.strip()
    db.commit()
    flash(request, "Your profile details were updated.")
    return redirect("/settings")


@app.post("/settings/password")
def password_save(
    request: Request,
    csrf: str = Form(""),
    current_password: str = Form(""),
    new_password: str = Form(""),
    confirm_password: str = Form(""),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    if not verify_password(current_password, user.password_hash):
        flash(request, "The current password is not correct.", "error")
        return redirect("/settings")
    if len(new_password) < 8:
        flash(request, "Choose a new password of at least 8 characters.", "error")
        return redirect("/settings")
    if new_password != confirm_password:
        flash(request, "The new password and confirmation do not match.", "error")
        return redirect("/settings")
    user.password_hash = hash_password(new_password)
    db.commit()
    flash(request, "Your password was changed.")
    return redirect("/settings")


@app.get("/hr/leave", response_class=HTMLResponse)
def leave_list(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = (
        db.query(LeaveApplication)
        .filter(LeaveApplication.user_id == user.id)
        .order_by(LeaveApplication.created_at.desc())
        .all()
    )
    return render(
        request,
        db,
        "leave.html",
        user,
        page="leave",
        items=items,
        leave_types=LEAVE_TYPES,
        today=date.today().isoformat(),
    )


@app.post("/hr/leave")
def leave_create(
    request: Request,
    csrf: str = Form(""),
    leave_type: str = Form(...),
    start_date: str = Form(...),
    end_date: str = Form(...),
    reason: str = Form(""),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    start = parse_date(start_date)
    end = parse_date(end_date)
    days = working_days(start, end)
    if days <= 0:
        flash(request, "Choose a valid leave period with at least one working day.", "error")
        return redirect("/hr/leave")
    db.add(
        LeaveApplication(
            user_id=user.id,
            leave_type=leave_type,
            start_date=start,
            end_date=end,
            days=days,
            reason=reason.strip(),
            status="Pending",
        )
    )
    refresh_leave_scheduled(db, user)
    db.commit()
    flash(request, "Leave application submitted for approval.")
    return redirect("/hr/leave")


@app.post("/hr/leave/{item_id}/cancel")
def leave_cancel(item_id: int, request: Request, csrf: str = Form(""), db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    item = db.get(LeaveApplication, item_id)
    if item and item.user_id == user.id and item.status == "Pending":
        item.status = "Cancelled"
        refresh_leave_scheduled(db, user)
        db.commit()
        flash(request, "Leave application cancelled.")
    return redirect("/hr/leave")


@app.get("/hr/leave-planner", response_class=HTMLResponse)
def leave_planner(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = (
        db.query(LeavePlan)
        .filter(LeavePlan.user_id == user.id)
        .order_by(LeavePlan.start_date.asc())
        .all()
    )
    return render(request, db, "leave_planner.html", user, page="leave-planner", items=items, leave_types=LEAVE_TYPES)


@app.post("/hr/leave-planner")
def leave_plan_create(
    request: Request,
    csrf: str = Form(""),
    leave_type: str = Form("Annual"),
    start_date: str = Form(...),
    end_date: str = Form(...),
    notes: str = Form(""),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    start = parse_date(start_date)
    end = parse_date(end_date)
    if end < start:
        flash(request, "The planned end date cannot be before the start date.", "error")
        return redirect("/hr/leave-planner")
    db.add(
        LeavePlan(
            user_id=user.id,
            leave_type=leave_type,
            start_date=start,
            end_date=end,
            notes=notes.strip(),
        )
    )
    db.commit()
    flash(request, "Leave plan saved.")
    return redirect("/hr/leave-planner")


@app.get("/hr/activity-plans", response_class=HTMLResponse)
def activity_plans(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = (
        db.query(ActivityPlan)
        .filter(ActivityPlan.user_id == user.id)
        .order_by(ActivityPlan.week_start.desc())
        .all()
    )
    return render(
        request,
        db,
        "activity_plans.html",
        user,
        page="activity-plans",
        items=items,
        week_start=monday_of().isoformat(),
    )


@app.post("/hr/activity-plans")
def activity_plan_create(
    request: Request,
    csrf: str = Form(""),
    week_start: str = Form(...),
    title: str = Form(...),
    activities: str = Form(""),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    db.add(
        ActivityPlan(
            user_id=user.id,
            week_start=monday_of(parse_date(week_start)),
            title=title.strip(),
            activities=activities.strip(),
            status="Submitted",
        )
    )
    db.commit()
    flash(request, "Weekly activity plan submitted.")
    return redirect("/hr/activity-plans")


@app.get("/hr/timesheets", response_class=HTMLResponse)
def timesheets(request: Request, db: Session = Depends(get_db), week: str | None = None):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    week_start = monday_of(parse_date(week) if week else date.today())
    sheet = (
        db.query(Timesheet)
        .options(joinedload(Timesheet.lines))
        .filter(Timesheet.user_id == user.id, Timesheet.week_start == week_start)
        .first()
    )
    if sheet is None:
        sheet = Timesheet(user_id=user.id, week_start=week_start, status="Draft")
        db.add(sheet)
        db.flush()
        for index in range(7):
            db.add(
                TimesheetLine(
                    timesheet_id=sheet.id,
                    work_date=week_start + timedelta(days=index),
                    hours=Decimal("0.0"),
                    task="",
                )
            )
        db.commit()
        sheet = (
            db.query(Timesheet)
            .options(joinedload(Timesheet.lines))
            .filter(Timesheet.id == sheet.id)
            .first()
        )
    lines = sorted(sheet.lines, key=lambda line: line.work_date)
    history = (
        db.query(Timesheet)
        .filter(Timesheet.user_id == user.id)
        .order_by(Timesheet.week_start.desc())
        .limit(8)
        .all()
    )
    return render(
        request,
        db,
        "timesheets.html",
        user,
        page="timesheets",
        sheet=sheet,
        lines=lines,
        history=history,
        weekdays=WEEKDAYS,
        prev_week=(week_start - timedelta(days=7)).isoformat(),
        next_week=(week_start + timedelta(days=7)).isoformat(),
    )


@app.post("/hr/timesheets")
async def timesheet_save(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    form = await request.form()
    require_csrf(request, str(form.get("csrf") or ""))
    sheet_id = int(form.get("sheet_id"))
    sheet = db.get(Timesheet, sheet_id)
    if sheet is None or sheet.user_id != user.id:
        flash(request, "Timesheet not found.", "error")
        return redirect("/hr/timesheets")
    if sheet.status == "Submitted":
        flash(request, "This timesheet has already been submitted.", "error")
        return redirect(f"/hr/timesheets?week={sheet.week_start.isoformat()}")
    sheet.notes = str(form.get("notes") or "").strip()
    action = str(form.get("action") or "save")
    for line in sheet.lines:
        hours_raw = str(form.get(f"hours_{line.id}") or "0")
        try:
            hours = Decimal(hours_raw)
        except InvalidOperation:
            hours = Decimal("0")
        line.hours = max(Decimal("0"), min(hours, Decimal("24")))
        line.task = str(form.get(f"task_{line.id}") or "").strip()
    if action == "submit":
        sheet.status = "Submitted"
        flash(request, "Timesheet submitted.")
    else:
        flash(request, "Timesheet saved.")
    db.commit()
    return redirect(f"/hr/timesheets?week={sheet.week_start.isoformat()}")


@app.get("/hr/transport", response_class=HTMLResponse)
def transport_list(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = (
        db.query(TransportRequest)
        .filter(TransportRequest.user_id == user.id)
        .order_by(TransportRequest.travel_date.desc())
        .all()
    )
    return render(request, db, "transport.html", user, page="transport", items=items, today=date.today().isoformat())


@app.post("/hr/transport")
def transport_create(
    request: Request,
    csrf: str = Form(""),
    travel_date: str = Form(...),
    origin: str = Form(...),
    destination: str = Form(...),
    purpose: str = Form(""),
    passengers: int = Form(1),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    db.add(
        TransportRequest(
            user_id=user.id,
            travel_date=parse_date(travel_date),
            origin=origin.strip(),
            destination=destination.strip(),
            purpose=purpose.strip(),
            passengers=max(1, passengers),
        )
    )
    db.commit()
    flash(request, "Transport request submitted.")
    return redirect("/hr/transport")


@app.get("/hr/appraisals", response_class=HTMLResponse)
def appraisals(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = db.query(Appraisal).filter(Appraisal.user_id == user.id).order_by(Appraisal.created_at.desc()).all()
    return render(request, db, "appraisals.html", user, page="appraisals", items=items, year=date.today().year)


@app.post("/hr/appraisals")
def appraisal_create(
    request: Request,
    csrf: str = Form(""),
    period: str = Form(...),
    goals: str = Form(""),
    achievements: str = Form(""),
    self_score: int = Form(3),
    comments: str = Form(""),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    db.add(
        Appraisal(
            user_id=user.id,
            period=period.strip(),
            goals=goals.strip(),
            achievements=achievements.strip(),
            self_score=max(1, min(self_score, 5)),
            comments=comments.strip(),
            status="Submitted",
        )
    )
    db.commit()
    flash(request, "Appraisal submitted.")
    return redirect("/hr/appraisals")


@app.get("/hr/grievances", response_class=HTMLResponse)
def grievances(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = db.query(Grievance).filter(Grievance.user_id == user.id).order_by(Grievance.created_at.desc()).all()
    return render(request, db, "grievances.html", user, page="grievances", items=items)


@app.post("/hr/grievances")
def grievance_create(
    request: Request,
    csrf: str = Form(""),
    category: str = Form(...),
    subject: str = Form(...),
    details: str = Form(""),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    db.add(
        Grievance(
            user_id=user.id,
            category=category.strip(),
            subject=subject.strip(),
            details=details.strip(),
        )
    )
    db.commit()
    flash(request, "Grievance submitted to HR.")
    return redirect("/hr/grievances")


@app.get("/hr/requisitions", response_class=HTMLResponse)
def requisitions(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = (
        db.query(EmployeeRequisition)
        .filter(EmployeeRequisition.user_id == user.id)
        .order_by(EmployeeRequisition.created_at.desc())
        .all()
    )
    return render(request, db, "requisitions.html", user, page="requisitions", items=items)


@app.post("/hr/requisitions")
def requisition_create(
    request: Request,
    csrf: str = Form(""),
    item: str = Form(...),
    quantity: int = Form(1),
    justification: str = Form(""),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    db.add(
        EmployeeRequisition(
            user_id=user.id,
            item=item.strip(),
            quantity=max(1, quantity),
            justification=justification.strip(),
        )
    )
    db.commit()
    flash(request, "Employee requisition submitted.")
    return redirect("/hr/requisitions")


@app.get("/procurement", response_class=HTMLResponse)
def procurement(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = (
        db.query(ProcurementRequest)
        .filter(ProcurementRequest.user_id == user.id)
        .order_by(ProcurementRequest.created_at.desc())
        .all()
    )
    return render(request, db, "procurement.html", user, page="procurement", items=items)


@app.post("/procurement")
def procurement_create(
    request: Request,
    csrf: str = Form(""),
    request_type: str = Form(...),
    description: str = Form(...),
    amount: str = Form("0"),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    db.add(
        ProcurementRequest(
            user_id=user.id,
            request_type=request_type.strip(),
            description=description.strip(),
            amount=money_value(amount),
        )
    )
    db.commit()
    flash(request, "Procurement request submitted.")
    return redirect("/procurement")


@app.get("/finance", response_class=HTMLResponse)
def finance(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = (
        db.query(FinanceRequest)
        .filter(FinanceRequest.user_id == user.id)
        .order_by(FinanceRequest.created_at.desc())
        .all()
    )
    return render(request, db, "finance.html", user, page="finance", items=items)


@app.post("/finance")
def finance_create(
    request: Request,
    csrf: str = Form(""),
    request_type: str = Form(...),
    amount: str = Form("0"),
    purpose: str = Form(""),
    db: Session = Depends(get_db),
):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    require_csrf(request, csrf)
    db.add(
        FinanceRequest(
            user_id=user.id,
            request_type=request_type.strip(),
            amount=money_value(amount),
            purpose=purpose.strip(),
        )
    )
    db.commit()
    flash(request, "Finance request submitted.")
    return redirect("/finance")


@app.get("/reports/p9", response_class=HTMLResponse)
def p9_list(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = db.query(P9Record).filter(P9Record.user_id == user.id).order_by(P9Record.year.desc()).all()
    return render(request, db, "p9.html", user, page="p9", items=items)


@app.get("/reports/p9/{year}", response_class=HTMLResponse)
def p9_detail(year: int, request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    record = db.query(P9Record).filter(P9Record.user_id == user.id, P9Record.year == year).first()
    if record is None:
        flash(request, "P9 form not found for that year.", "error")
        return redirect("/reports/p9")
    return render(request, db, "p9_detail.html", user, page="p9", record=record)


@app.get("/reports/payslip", response_class=HTMLResponse)
def payslip_list(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = (
        db.query(Payslip)
        .filter(Payslip.user_id == user.id)
        .order_by(Payslip.year.desc(), Payslip.month.desc())
        .all()
    )
    return render(request, db, "payslip.html", user, page="payslip", items=items, months=MONTHS)


@app.get("/reports/payslip/{payslip_id}", response_class=HTMLResponse)
def payslip_detail(payslip_id: int, request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    item = db.get(Payslip, payslip_id)
    if item is None or item.user_id != user.id:
        flash(request, "Payslip not found.", "error")
        return redirect("/reports/payslip")
    return render(request, db, "payslip_detail.html", user, page="payslip", item=item, months=MONTHS)


@app.get("/reports/downloads", response_class=HTMLResponse)
def downloads(request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    items = db.query(PortalDocument).order_by(PortalDocument.category, PortalDocument.title).all()
    return render(request, db, "downloads.html", user, page="downloads", items=items)


@app.get("/reports/downloads/{doc_id}", response_class=HTMLResponse)
def download_detail(doc_id: int, request: Request, db: Session = Depends(get_db)):
    user = signed_in(request, db)
    if isinstance(user, RedirectResponse):
        return user
    item = db.get(PortalDocument, doc_id)
    if item is None:
        flash(request, "Document not found.", "error")
        return redirect("/reports/downloads")
    return render(request, db, "download_detail.html", user, page="downloads", item=item)
