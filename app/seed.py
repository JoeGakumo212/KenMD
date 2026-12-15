from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.helpers import monday_of
from app.models import (
    ActivityPlan,
    Appraisal,
    FinanceRequest,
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


def migrate(db: Session) -> None:
    columns = {row[0] for row in db.execute(text("SHOW COLUMNS FROM users"))}
    if "role" not in columns:
        db.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'employee'"))
        db.commit()
    if "id_number" not in columns:
        db.execute(text("ALTER TABLE users ADD COLUMN id_number VARCHAR(40) NOT NULL DEFAULT ''"))
        db.commit()


def ensure_superuser(db: Session) -> None:
    admin = db.query(User).filter(User.email == "admin@kenmd.local").first()
    if admin is not None:
        if admin.role != "superuser":
            admin.role = "superuser"
            db.commit()
        return
    db.add(
        User(
            email="admin@kenmd.local",
            password_hash=hash_password("Admin@2026"),
            first_name="KenMD",
            middle_name="",
            last_name="Admin",
            staff_no="KMD/001",
            job_title="Super user",
            department="Human Resource",
            company_email="admin@kenmd.local",
            leave_balance=Decimal("21.0"),
            carry_forward=Decimal("0.0"),
            leave_scheduled=Decimal("0.0"),
            role="superuser",
        )
    )
    db.commit()


def seed(db: Session) -> None:
    migrate(db)
    ensure_superuser(db)
    if db.query(User).filter(User.email == "joseph.gakumo@kenmd.local").first():
        return

    user = User(
        email="joseph.gakumo@kenmd.local",
        password_hash=hash_password("KenMD@2026"),
        first_name="Joseph",
        middle_name="Munyui",
        last_name="Gakumo",
        staff_no="KMD/076",
        job_title="HealthIT Intern",
        department="Product & Implementation",
        date_of_birth=date(1995, 5, 20),
        company_email="joseph.gakumo@kenmd.local",
        personal_email="gakumomunyui@gmail.com",
        mobile_phone="0791279635",
        alt_phone="",
        residential_address="164",
        postal_address="Nairobi",
        post_code="20117",
        city="Naivasha",
        leave_balance=Decimal("21.0"),
        carry_forward=Decimal("0.0"),
        leave_scheduled=Decimal("0.0"),
        role="employee",
    )
    db.add(user)
    db.flush()

    today = date.today()
    week = monday_of(today)

    db.add(
        LeavePlan(
            user_id=user.id,
            leave_type="Annual",
            start_date=today + timedelta(days=21),
            end_date=today + timedelta(days=25),
            notes="Family visit after the clinic go-live window.",
            status="Planned",
        )
    )
    db.add(
        ActivityPlan(
            user_id=user.id,
            week_start=week,
            title="Clinic onboarding support",
            activities="Support SHA claim checks, train two nurses on KenMD EMR, and close open HMIS tickets.",
            status="Submitted",
        )
    )

    timesheet = Timesheet(user_id=user.id, week_start=week, status="Draft", notes="Implementation week")
    db.add(timesheet)
    db.flush()
    tasks = [
        "Stand-up and ticket triage",
        "EMR workflow testing",
        "Facility support visit",
        "SHA / AfyaLink checks",
        "Weekly activity report",
        "",
        "",
    ]
    hours = [8, 8, 8, 8, 8, 0, 0]
    for index, task in enumerate(tasks):
        db.add(
            TimesheetLine(
                timesheet_id=timesheet.id,
                work_date=week + timedelta(days=index),
                hours=Decimal(hours[index]),
                task=task,
            )
        )

    db.add(
        TransportRequest(
            user_id=user.id,
            travel_date=today + timedelta(days=3),
            origin="KenMD Office, Nairobi",
            destination="Naivasha Sub-County Hospital",
            purpose="EMR go-live support",
            passengers=2,
            status="Pending",
        )
    )
    db.add(
        Appraisal(
            user_id=user.id,
            period=f"{today.year} Mid-year",
            goals="Complete clinic onboarding playbook and reduce support turnaround.",
            achievements="Supported two facility deployments and documented SHA claim steps.",
            self_score=4,
            status="Submitted",
        )
    )
    db.add(
        ProcurementRequest(
            user_id=user.id,
            request_type="Stores Requisition",
            description="Laptop charger and HDMI adapter for facility demos",
            amount=Decimal("8500.00"),
            status="Pending",
        )
    )
    db.add(
        FinanceRequest(
            user_id=user.id,
            request_type="Imprest",
            amount=Decimal("12000.00"),
            purpose="Field travel for Naivasha support visit",
            status="Pending",
        )
    )

    for offset, month in enumerate((today.month - 2, today.month - 1, today.month)):
        year = today.year
        if month <= 0:
            month += 12
            year -= 1
        basic = Decimal("85000.00")
        allowances = Decimal("15000.00")
        gross = basic + allowances
        paye = Decimal("14200.00")
        nssf = Decimal("2160.00")
        shif = Decimal("2750.00")
        housing = Decimal("1500.00")
        net = gross - paye - nssf - shif - housing
        db.add(
            Payslip(
                user_id=user.id,
                year=year,
                month=month,
                basic_pay=basic,
                allowances=allowances,
                gross_pay=gross,
                paye=paye,
                nssf=nssf,
                shif=shif,
                housing_levy=housing,
                net_pay=net,
            )
        )

    db.add(
        P9Record(
            user_id=user.id,
            year=today.year,
            taxable_pay=Decimal("1100000.00"),
            tax_paid=Decimal("156200.00"),
            nssf=Decimal("23760.00"),
            shif=Decimal("30250.00"),
            housing_levy=Decimal("16500.00"),
        )
    )
    db.add(
        P9Record(
            user_id=user.id,
            year=today.year - 1,
            taxable_pay=Decimal("980000.00"),
            tax_paid=Decimal("128400.00"),
            nssf=Decimal("21600.00"),
            shif=Decimal("26400.00"),
            housing_levy=Decimal("14700.00"),
        )
    )

    documents = [
        (
            "Staff Handbook",
            "HR",
            "Working hours, conduct, and employee benefits at KenMD.",
            "KenMD staff work Monday to Friday, 8:00 a.m. to 5:00 p.m. Remote support is arranged with the supervisor. All staff follow the Mock Limited code of conduct and patient confidentiality rules.",
        ),
        (
            "Leave Policy",
            "HR",
            "Annual, sick, compassionate, and parental leave rules.",
            "Annual leave is 21 working days per year. Applications should be submitted at least five working days before the start date, except for sick leave. Carry-forward is approved by HR.",
        ),
        (
            "Medical Cover Guide",
            "HR",
            "How to use the staff medical scheme.",
            "Staff medical cover is administered through the company scheme. Present your staff number at accredited facilities and notify HR for inpatient admissions.",
        ),
        (
            "ICT Acceptable Use",
            "ICT",
            "Use of KenMD systems, email, and patient data.",
            "KenMD EMR, HMIS, and SHA tools are for authorised work only. Do not share passwords. Report suspected data incidents to ICT the same day.",
        ),
    ]
    for title, category, description, body in documents:
        db.add(PortalDocument(title=title, category=category, description=description, body=body))

    db.commit()
