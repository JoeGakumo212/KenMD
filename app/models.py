from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, utcnow


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    first_name: Mapped[str] = mapped_column(String(80))
    middle_name: Mapped[str] = mapped_column(String(80), default="")
    last_name: Mapped[str] = mapped_column(String(80))
    staff_no: Mapped[str] = mapped_column(String(40), unique=True)
    id_number: Mapped[str] = mapped_column(String(40), default="")
    job_title: Mapped[str] = mapped_column(String(120), default="")
    department: Mapped[str] = mapped_column(String(120), default="")
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    company_email: Mapped[str] = mapped_column(String(180), default="")
    personal_email: Mapped[str] = mapped_column(String(180), default="")
    mobile_phone: Mapped[str] = mapped_column(String(40), default="")
    alt_phone: Mapped[str] = mapped_column(String(40), default="")
    residential_address: Mapped[str] = mapped_column(String(180), default="")
    postal_address: Mapped[str] = mapped_column(String(180), default="")
    post_code: Mapped[str] = mapped_column(String(20), default="")
    city: Mapped[str] = mapped_column(String(80), default="")
    leave_balance: Mapped[Decimal] = mapped_column(Numeric(6, 1), default=Decimal("21.0"))
    carry_forward: Mapped[Decimal] = mapped_column(Numeric(6, 1), default=Decimal("0.0"))
    leave_scheduled: Mapped[Decimal] = mapped_column(Numeric(6, 1), default=Decimal("0.0"))
    role: Mapped[str] = mapped_column(String(20), default="employee")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    leave_applications = relationship("LeaveApplication", back_populates="user")
    leave_plans = relationship("LeavePlan", back_populates="user")
    activity_plans = relationship("ActivityPlan", back_populates="user")
    timesheets = relationship("Timesheet", back_populates="user")
    transport_requests = relationship("TransportRequest", back_populates="user")
    appraisals = relationship("Appraisal", back_populates="user")
    grievances = relationship("Grievance", back_populates="user")
    requisitions = relationship("EmployeeRequisition", back_populates="user")
    procurement_requests = relationship("ProcurementRequest", back_populates="user")
    finance_requests = relationship("FinanceRequest", back_populates="user")
    payslips = relationship("Payslip", back_populates="user")
    p9_records = relationship("P9Record", back_populates="user")

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(part for part in parts if part).strip()

    @property
    def display_first_name(self) -> str:
        return self.first_name or self.full_name

    @property
    def welcome_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def is_superuser(self) -> bool:
        return self.role == "superuser"


class LeaveApplication(Base):
    __tablename__ = "leave_applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    leave_type: Mapped[str] = mapped_column(String(40))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    days: Mapped[Decimal] = mapped_column(Numeric(6, 1))
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="Pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User", back_populates="leave_applications")


class LeavePlan(Base):
    __tablename__ = "leave_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    leave_type: Mapped[str] = mapped_column(String(40), default="Annual")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="Planned")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User", back_populates="leave_plans")


class ActivityPlan(Base):
    __tablename__ = "activity_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    title: Mapped[str] = mapped_column(String(180))
    activities: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="Draft")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User", back_populates="activity_plans")


class Timesheet(Base):
    __tablename__ = "timesheets"
    __table_args__ = (UniqueConstraint("user_id", "week_start", name="uq_timesheet_week"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="Draft")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User", back_populates="timesheets")
    lines = relationship("TimesheetLine", back_populates="timesheet", cascade="all, delete-orphan")


class TimesheetLine(Base):
    __tablename__ = "timesheet_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    timesheet_id: Mapped[int] = mapped_column(ForeignKey("timesheets.id"), index=True)
    work_date: Mapped[date] = mapped_column(Date)
    hours: Mapped[Decimal] = mapped_column(Numeric(4, 1), default=Decimal("0.0"))
    task: Mapped[str] = mapped_column(String(255), default="")

    timesheet = relationship("Timesheet", back_populates="lines")


class TransportRequest(Base):
    __tablename__ = "transport_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    travel_date: Mapped[date] = mapped_column(Date)
    origin: Mapped[str] = mapped_column(String(120))
    destination: Mapped[str] = mapped_column(String(120))
    purpose: Mapped[str] = mapped_column(Text, default="")
    passengers: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="Pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User", back_populates="transport_requests")


class Appraisal(Base):
    __tablename__ = "appraisals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    period: Mapped[str] = mapped_column(String(40))
    goals: Mapped[str] = mapped_column(Text, default="")
    achievements: Mapped[str] = mapped_column(Text, default="")
    self_score: Mapped[int] = mapped_column(Integer, default=0)
    supervisor_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="Draft")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User", back_populates="appraisals")


class Grievance(Base):
    __tablename__ = "grievances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category: Mapped[str] = mapped_column(String(60))
    subject: Mapped[str] = mapped_column(String(180))
    details: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="Open")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User", back_populates="grievances")


class EmployeeRequisition(Base):
    __tablename__ = "employee_requisitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    item: Mapped[str] = mapped_column(String(180))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    justification: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="Pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User", back_populates="requisitions")


class ProcurementRequest(Base):
    __tablename__ = "procurement_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_type: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(30), default="Pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User", back_populates="procurement_requests")


class FinanceRequest(Base):
    __tablename__ = "finance_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    request_type: Mapped[str] = mapped_column(String(60))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    purpose: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="Pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user = relationship("User", back_populates="finance_requests")


class Payslip(Base):
    __tablename__ = "payslips"
    __table_args__ = (UniqueConstraint("user_id", "year", "month", name="uq_payslip_period"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    basic_pay: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    allowances: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    gross_pay: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    paye: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    nssf: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    shif: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    housing_levy: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    other_deductions: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    net_pay: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    user = relationship("User", back_populates="payslips")


class P9Record(Base):
    __tablename__ = "p9_records"
    __table_args__ = (UniqueConstraint("user_id", "year", name="uq_p9_year"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    year: Mapped[int] = mapped_column(Integer)
    taxable_pay: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    tax_paid: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    nssf: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    shif: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    housing_levy: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))

    user = relationship("User", back_populates="p9_records")


class PortalDocument(Base):
    __tablename__ = "portal_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(180))
    category: Mapped[str] = mapped_column(String(80), default="HR")
    description: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
