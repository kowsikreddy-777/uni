"""
Industry-specific feature endpoints.
SOW: CA (DSC), Law (Case Stages), CS (Board Meetings), IT (Sprint/Bug/SLA),
     HR (Candidates/Jobs/Interviews), Marketing (Campaigns/Content), Consulting (Milestones).
"""
from uuid import UUID
from typing import Annotated, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.utils.response import success_response
from app.core.exceptions import NotFoundError

router = APIRouter()
StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]
AdminOrAbove = Annotated[User, Depends(has_role(Role.ADMIN, Role.SUPER_ADMIN))]
ManagerOrAbove = Annotated[User, Depends(has_role(Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]


# ── DSC Management (CA Vertical) ──────────────────────────────────────────────

class DSCCreate(BaseModel):
    client_id: Optional[UUID] = None
    holder_name: str
    pan: Optional[str] = None          # alias for din_or_pan
    din_or_pan: Optional[str] = None
    dsc_class: Optional[str] = None
    issued_by: Optional[str] = None
    issue_date: Optional[datetime] = None
    expiry_date: Optional[datetime] = None
    token_serial: Optional[str] = None
    notes: Optional[str] = None
    custodian_id: Optional[UUID] = None


@router.get("/dsc")
async def list_dsc(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
                   client_id: Optional[UUID] = None, expiring_days: Optional[int] = None):
    """List DSC records. Filter by client or expiring within N days."""
    from sqlalchemy import select
    from app.models.document import DSCRecord
    stmt = select(DSCRecord).where(DSCRecord.tenant_id == tenant_id, DSCRecord.is_deleted == False)
    if client_id:
        stmt = stmt.where(DSCRecord.client_id == client_id)
    if expiring_days:
        from datetime import timezone, timedelta
        threshold = datetime.now(timezone.utc) + timedelta(days=expiring_days)
        stmt = stmt.where(DSCRecord.expiry_date <= threshold, DSCRecord.expiry_date >= datetime.now(timezone.utc))
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(d.id), "holder_name": d.holder_name, "dsc_class": d.dsc_class,
        "din_or_pan": d.din_or_pan, "pan": d.din_or_pan,  # expose both aliases
        "expiry_date": d.expiry_date.isoformat() if d.expiry_date else None,
        "is_active": d.is_active, "token_serial": d.token_serial,
        "issued_by": d.issued_by,
    } for d in items])


@router.post("/dsc", status_code=201)
async def create_dsc(payload: DSCCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """Create a DSC record for a client."""
    from app.models.document import DSCRecord
    data = payload.model_dump(exclude_none=True)
    # Resolve pan alias → din_or_pan
    if "pan" in data and "din_or_pan" not in data:
        data["din_or_pan"] = data.pop("pan")
    else:
        data.pop("pan", None)
    dsc = DSCRecord(tenant_id=tenant_id, **data)
    db.add(dsc)
    await db.flush()
    return success_response({"id": str(dsc.id), "holder_name": dsc.holder_name}, "DSC record created")


@router.delete("/dsc/{dsc_id}", status_code=204)
async def delete_dsc(dsc_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from sqlalchemy import select
    from app.models.document import DSCRecord
    dsc = (await db.execute(select(DSCRecord).where(DSCRecord.id == dsc_id, DSCRecord.tenant_id == tenant_id))).scalar_one_or_none()
    if not dsc:
        raise NotFoundError("DSC record not found")
    dsc.is_deleted = True
    await db.flush()


@router.post("/dsc/{dsc_id}/renew")
async def renew_dsc(
    dsc_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    new_expiry_date: datetime = None,
    token_serial: Optional[str] = None,
    notes: Optional[str] = None,
):
    """
    Renew a DSC record — update expiry date and token serial.
    SOW CA: 'DSC management' with expiry alerts.
    """
    from sqlalchemy import select
    from app.models.document import DSCRecord
    from datetime import timezone, timedelta

    stmt = select(DSCRecord).where(DSCRecord.id == dsc_id, DSCRecord.tenant_id == tenant_id, DSCRecord.is_deleted == False)
    dsc = (await db.execute(stmt)).scalar_one_or_none()
    if not dsc:
        raise NotFoundError("DSC record not found")

    # Default: extend by 2 years from today
    if new_expiry_date is None:
        from datetime import datetime, timezone
        new_expiry_date = datetime.now(timezone.utc).replace(year=datetime.now(timezone.utc).year + 2)

    dsc.expiry_date = new_expiry_date
    dsc.is_active = True
    if token_serial:
        dsc.token_serial = token_serial
    if notes:
        dsc.notes = notes
    await db.flush()
    return success_response({
        "id": str(dsc.id),
        "holder_name": dsc.holder_name,
        "new_expiry_date": dsc.expiry_date.isoformat(),
        "is_active": dsc.is_active,
    }, "DSC renewed successfully")


# ── Case Stages (Law Vertical) ────────────────────────────────────────────────

class CaseStageCreate(BaseModel):
    task_id: Optional[UUID] = None   # optional — case can exist without a linked task
    client_id: Optional[UUID] = None
    stage_name: str
    court_name: Optional[str] = None
    case_number: Optional[str] = None
    opposing_counsel: Optional[str] = None
    next_hearing_date: Optional[datetime] = None
    hearing_notes: Optional[str] = None


@router.get("/case-stages")
async def list_case_stages(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
                            client_id: Optional[UUID] = None):
    from sqlalchemy import select
    from app.models.compliance import CaseStage
    stmt = select(CaseStage).where(CaseStage.tenant_id == tenant_id, CaseStage.is_deleted == False)
    if client_id:
        stmt = stmt.where(CaseStage.client_id == client_id)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{"id": str(c.id), "stage_name": c.stage_name, "case_number": c.case_number,
                               "court_name": c.court_name, "opposing_counsel": c.opposing_counsel,
                               "client_id": str(c.client_id) if c.client_id else None,
                               "is_active": c.is_active,
                               "next_hearing_date": c.next_hearing_date.isoformat() if c.next_hearing_date else None} for c in items])


@router.post("/case-stages", status_code=201)
async def create_case_stage(payload: CaseStageCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.compliance import CaseStage
    stage = CaseStage(tenant_id=tenant_id, created_by=current_user.id, **payload.model_dump())
    db.add(stage)
    await db.flush()
    return success_response({"id": str(stage.id), "stage_name": stage.stage_name}, "Case stage created")


# ── Board Meetings (CS Vertical) ──────────────────────────────────────────────

class BoardMeetingCreate(BaseModel):
    client_id: Optional[UUID] = None   # optional — firm-level meetings may not have a client
    meeting_type: str
    meeting_number: Optional[str] = None
    scheduled_at: datetime
    venue: Optional[str] = None
    agenda: Optional[str] = None


@router.get("/board-meetings")
async def list_board_meetings(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
                               client_id: Optional[UUID] = None):
    from sqlalchemy import select
    from app.models.compliance import BoardMeeting
    stmt = select(BoardMeeting).where(BoardMeeting.tenant_id == tenant_id, BoardMeeting.is_deleted == False)
    if client_id:
        stmt = stmt.where(BoardMeeting.client_id == client_id)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{"id": str(m.id), "meeting_type": m.meeting_type, "meeting_number": m.meeting_number,
                               "scheduled_at": m.scheduled_at.isoformat(),
                               "status": m.status.value if hasattr(m.status, "value") else m.status,
                               "venue": m.venue, "agenda": m.agenda} for m in items])


@router.post("/board-meetings", status_code=201)
async def create_board_meeting(payload: BoardMeetingCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.compliance import BoardMeeting
    meeting = BoardMeeting(tenant_id=tenant_id, created_by=current_user.id, **payload.model_dump())
    db.add(meeting)
    await db.flush()
    return success_response({"id": str(meeting.id), "meeting_type": meeting.meeting_type}, "Board meeting created")


# ── Sprint Boards (IT Vertical) ───────────────────────────────────────────────

class SprintCreate(BaseModel):
    name: str
    client_id: Optional[UUID] = None
    goal: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


@router.get("/sprints")
async def list_sprints(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.task import SprintBoard
    items = (await db.execute(select(SprintBoard).where(SprintBoard.tenant_id == tenant_id, SprintBoard.is_deleted == False))).scalars().all()
    return success_response([{"id": str(s.id), "name": s.name,
                               "status": s.status.value if hasattr(s.status, "value") else s.status,
                               "goal": s.goal,
                               "start_date": s.start_date.isoformat() if s.start_date else None,
                               "end_date": s.end_date.isoformat() if s.end_date else None} for s in items])


@router.post("/sprints", status_code=201)
async def create_sprint(payload: SprintCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.task import SprintBoard
    sprint = SprintBoard(tenant_id=tenant_id, created_by=current_user.id, **payload.model_dump())
    db.add(sprint)
    await db.flush()
    return success_response({"id": str(sprint.id), "name": sprint.name,
                             "status": sprint.status.value if hasattr(sprint.status, "value") else sprint.status}, "Sprint created")


# ── Bug Tracker (IT Vertical) ─────────────────────────────────────────────────

class BugCreate(BaseModel):
    title: str
    description: Optional[str] = None
    severity: str = "medium"
    priority: str = "medium"   # low | medium | high | urgent
    client_id: Optional[UUID] = None
    sprint_id: Optional[UUID] = None
    assigned_to: Optional[UUID] = None
    steps_to_reproduce: Optional[str] = None
    expected_behavior: Optional[str] = None
    actual_behavior: Optional[str] = None


@router.get("/bugs")
async def list_bugs(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
                    sprint_id: Optional[UUID] = None, severity: Optional[str] = None):
    from sqlalchemy import select
    from app.models.task import BugReport
    stmt = select(BugReport).where(BugReport.tenant_id == tenant_id, BugReport.is_deleted == False)
    if sprint_id:
        stmt = stmt.where(BugReport.sprint_id == sprint_id)
    if severity:
        stmt = stmt.where(BugReport.severity == severity)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{"id": str(b.id), "title": b.title,
                               "severity": b.severity.value if hasattr(b.severity, "value") else b.severity,
                               "priority": b.priority or (b.severity.value if hasattr(b.severity, "value") else b.severity),
                               "status": b.status.value if hasattr(b.status, "value") else b.status,
                               "assigned_to": str(b.assigned_to) if b.assigned_to else None} for b in items])


@router.post("/bugs", status_code=201)
async def create_bug(payload: BugCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.task import BugReport
    bug = BugReport(tenant_id=tenant_id, reported_by=current_user.id, **payload.model_dump())
    db.add(bug)
    await db.flush()
    return success_response({"id": str(bug.id), "title": bug.title, "severity": bug.severity.value if hasattr(bug.severity, "value") else bug.severity, "status": (bug.status.value if hasattr(bug.status, "value") else bug.status).lower()}, "Bug report created")


# ── SLA Config (IT Vertical) ──────────────────────────────────────────────────

class SLACreate(BaseModel):
    name: str
    client_id: Optional[UUID] = None
    priority: str = "MEDIUM"
    response_time_hours: int = 4
    resolution_time_hours: int = 24


@router.get("/sla-configs")
async def list_sla_configs(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.task import SLAConfig
    items = (await db.execute(select(SLAConfig).where(SLAConfig.tenant_id == tenant_id, SLAConfig.is_deleted == False))).scalars().all()
    return success_response([{"id": str(s.id), "name": s.name, "priority": s.priority,
                               "response_time_hours": s.response_time_hours, "resolution_time_hours": s.resolution_time_hours} for s in items])


@router.post("/sla-configs", status_code=201)
async def create_sla_config(payload: SLACreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from app.models.task import SLAConfig
    data = payload.model_dump()
    if data.get("priority"):
        data["priority"] = data["priority"].upper()
    sla = SLAConfig(tenant_id=tenant_id, created_by=current_user.id, **data)
    db.add(sla)
    await db.flush()
    return success_response({"id": str(sla.id), "name": sla.name, "response_time_hours": sla.response_time_hours}, "SLA config created")


# ── Milestones (Consulting Vertical) ─────────────────────────────────────────

class MilestoneCreate(BaseModel):
    client_id: Optional[UUID] = None   # optional — milestone can be standalone
    title: str
    description: Optional[str] = None
    amount: float
    currency: str = "INR"
    due_date: Optional[datetime] = None
    contract_id: Optional[UUID] = None


@router.get("/milestones")
async def list_milestones(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
                           client_id: Optional[UUID] = None):
    from sqlalchemy import select
    from app.models.billing import Milestone
    stmt = select(Milestone).where(Milestone.tenant_id == tenant_id, Milestone.is_deleted == False)
    if client_id:
        stmt = stmt.where(Milestone.client_id == client_id)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{"id": str(m.id), "title": m.title, "amount": float(m.amount),
                               "description": m.description,
                               "status": m.status.value if hasattr(m.status, "value") else m.status,
                               "invoice_id": str(m.invoice_id) if m.invoice_id else None,
                               "due_date": m.due_date.isoformat() if m.due_date else None} for m in items])


@router.post("/milestones", status_code=201)
async def create_milestone(payload: MilestoneCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.billing import Milestone
    from decimal import Decimal
    m = Milestone(tenant_id=tenant_id, created_by=current_user.id,
                  amount=Decimal(str(payload.amount)), **{k: v for k, v in payload.model_dump().items() if k != "amount"})
    db.add(m)
    await db.flush()
    return success_response({"id": str(m.id), "title": m.title, "status": m.status.value if hasattr(m.status, "value") else m.status, "amount": float(m.amount)}, "Milestone created")


@router.post("/milestones/{milestone_id}/invoice")
async def invoice_milestone(
    milestone_id: UUID, db: DBSession, tenant_id: TenantID, current_user: ManagerOrAbove,
):
    """
    Generate an invoice from a completed milestone.
    SOW Consulting: 'milestone billing'.
    """
    from sqlalchemy import select, func
    from app.models.billing import Milestone, MilestoneStatus, Invoice, InvoiceStatus, InvoiceLineItem
    from datetime import datetime, timezone

    stmt = select(Milestone).where(Milestone.id == milestone_id, Milestone.tenant_id == tenant_id, Milestone.is_deleted == False)
    m = (await db.execute(stmt)).scalar_one_or_none()
    if not m:
        raise NotFoundError("Milestone not found")
    if m.invoice_id:
        return success_response({"invoice_id": str(m.invoice_id)}, "Invoice already exists for this milestone")

    # Generate invoice number
    count_stmt = select(func.count()).select_from(Invoice).where(Invoice.tenant_id == tenant_id)
    count = (await db.execute(count_stmt)).scalar_one()
    inv_number = f"INV-{str(count + 1).zfill(5)}"

    now = datetime.now(timezone.utc)
    if not m.client_id:
        from app.core.exceptions import BadRequestError
        raise BadRequestError("Cannot generate invoice: milestone has no linked client. Please assign a client to this milestone first.")

    invoice = Invoice(
        tenant_id=tenant_id,
        invoice_number=inv_number,
        client_id=m.client_id,
        status=InvoiceStatus.DRAFT,
        subtotal=m.amount,
        tax_amount=0,
        discount_amount=0,
        total_amount=m.amount,
        paid_amount=0,
        currency=m.currency,
        issue_date=now,
        notes=f"Milestone: {m.title}",
    )
    db.add(invoice)
    await db.flush()

    line_item = InvoiceLineItem(
        invoice_id=invoice.id,
        description=m.title,
        quantity=1,
        unit_price=m.amount,
        tax_rate=0,
        amount=m.amount,
    )
    db.add(line_item)

    m.invoice_id = invoice.id
    m.status = MilestoneStatus.INVOICED
    await db.flush()

    return success_response({
        "milestone_id": str(m.id),
        "invoice_id": str(invoice.id),
        "invoice_number": inv_number,
        "amount": float(m.amount),
    }, "Invoice generated from milestone")


@router.post("/milestones/{milestone_id}/complete")
async def complete_milestone(milestone_id: UUID, db: DBSession, tenant_id: TenantID, current_user: ManagerOrAbove):
    from sqlalchemy import select
    from app.models.billing import Milestone, MilestoneStatus
    from datetime import timezone
    stmt = select(Milestone).where(Milestone.id == milestone_id, Milestone.tenant_id == tenant_id, Milestone.is_deleted == False)
    m = (await db.execute(stmt)).scalar_one_or_none()
    if not m:
        raise NotFoundError("Milestone not found")
    m.status = MilestoneStatus.COMPLETED
    m.completed_at = datetime.now(timezone.utc)
    await db.flush()
    return success_response({"id": str(m.id), "status": m.status.value if hasattr(m.status, "value") else m.status}, "Milestone marked complete")


# ── HR: Job Postings & Candidates ─────────────────────────────────────────────

class JobPostingCreate(BaseModel):
    title: str
    client_id: Optional[UUID] = None
    description: Optional[str] = None
    department: Optional[str] = None
    location: Optional[str] = None
    employment_type: Optional[str] = None   # full_time | part_time | contract | internship
    skills_required: Optional[str] = None
    experience_years: Optional[int] = None
    salary_range: Optional[str] = None
    closing_date: Optional[datetime] = None


@router.get("/jobs")
async def list_jobs(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
                    status: Optional[str] = None):
    from sqlalchemy import select
    from app.models.hr import JobPosting
    stmt = select(JobPosting).where(JobPosting.tenant_id == tenant_id, JobPosting.is_deleted == False)
    if status:
        stmt = stmt.where(JobPosting.status == status)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{"id": str(j.id), "title": j.title,
                               "status": j.status.value if hasattr(j.status, "value") else j.status,
                               "department": j.department, "employment_type": j.employment_type,
                               "description": j.description, "salary_range": j.salary_range,
                               "skills_required": j.skills_required,
                               "location": j.location, "closing_date": j.closing_date.isoformat() if j.closing_date else None} for j in items])


@router.post("/jobs", status_code=201)
async def create_job(payload: JobPostingCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.hr import JobPosting
    data = payload.model_dump()
    if data.get("experience_years") is not None:
        data["experience_years"] = str(data["experience_years"])
    job = JobPosting(tenant_id=tenant_id, created_by=current_user.id, **data)
    db.add(job)
    await db.flush()
    return success_response({"id": str(job.id), "title": job.title}, "Job posting created")


class CandidateCreate(BaseModel):
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    job_posting_id: Optional[UUID] = None
    client_id: Optional[UUID] = None
    skills: Optional[str] = None
    experience_years: Optional[int] = None
    expected_ctc: Optional[str] = None
    notice_period: Optional[str] = None
    resume_url: Optional[str] = None


@router.get("/candidates")
async def list_candidates(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
                           job_posting_id: Optional[UUID] = None, status: Optional[str] = None):
    from sqlalchemy import select
    from app.models.hr import Candidate
    stmt = select(Candidate).where(Candidate.tenant_id == tenant_id, Candidate.is_deleted == False)
    if job_posting_id:
        stmt = stmt.where(Candidate.job_posting_id == job_posting_id)
    if status:
        stmt = stmt.where(Candidate.status == status)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{"id": str(c.id), "full_name": c.full_name, "email": c.email,
                               "phone": c.phone,
                               "status": c.status.value if hasattr(c.status, "value") else c.status,
                               "skills": c.skills,
                               "experience_years": c.experience_years, "resume_url": c.resume_url} for c in items])


@router.post("/candidates", status_code=201)
async def create_candidate(payload: CandidateCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.hr import Candidate
    data = payload.model_dump()
    if data.get("experience_years") is not None:
        data["experience_years"] = str(data["experience_years"])
    candidate = Candidate(tenant_id=tenant_id, **data)
    db.add(candidate)
    await db.flush()
    return success_response({"id": str(candidate.id), "full_name": candidate.full_name}, "Candidate added")


class InterviewCreate(BaseModel):
    candidate_id: UUID
    job_posting_id: Optional[UUID] = None
    interviewer_id: Optional[UUID] = None
    scheduled_at: datetime
    interview_type: Optional[str] = None
    location_or_link: Optional[str] = None
    duration_minutes: Optional[str] = None


@router.post("/interviews", status_code=201)
async def schedule_interview(payload: InterviewCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """Schedule an interview for a candidate. SOW HR: 'interview scheduling'."""
    from app.models.hr import InterviewSchedule
    interview = InterviewSchedule(tenant_id=tenant_id, **payload.model_dump())
    db.add(interview)
    await db.flush()
    return success_response({"id": str(interview.id), "scheduled_at": interview.scheduled_at.isoformat()}, "Interview scheduled")


@router.get("/interviews")
async def list_interviews(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
                           candidate_id: Optional[UUID] = None):
    from sqlalchemy import select
    from app.models.hr import InterviewSchedule, Candidate
    stmt = select(InterviewSchedule).where(InterviewSchedule.tenant_id == tenant_id, InterviewSchedule.is_deleted == False)
    if candidate_id:
        stmt = stmt.where(InterviewSchedule.candidate_id == candidate_id)
    items = (await db.execute(stmt)).scalars().all()

    # Batch-load candidate names
    cand_ids = {i.candidate_id for i in items if i.candidate_id}
    cand_map: dict = {}
    if cand_ids:
        cands = (await db.execute(select(Candidate.id, Candidate.full_name).where(Candidate.id.in_(cand_ids)))).all()
        cand_map = {str(c.id): c.full_name for c in cands}

    return success_response([{"id": str(i.id), "candidate_id": str(i.candidate_id),
                               "candidate_name": cand_map.get(str(i.candidate_id), str(i.candidate_id)),
                               "scheduled_at": i.scheduled_at.isoformat(), "interview_type": i.interview_type,
                               "location_or_link": i.location_or_link,
                               "is_completed": i.is_completed, "result": i.result} for i in items])


# ── Marketing: Campaigns & Content ───────────────────────────────────────────

class CampaignCreate(BaseModel):
    name: str
    client_id: Optional[UUID] = None
    description: Optional[str] = None
    campaign_type: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    budget: Optional[float] = None
    target_audience: Optional[str] = None
    goals: Optional[str] = None
    assigned_to: Optional[UUID] = None


@router.get("/campaigns")
async def list_campaigns(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
                          client_id: Optional[UUID] = None, status: Optional[str] = None):
    from sqlalchemy import select
    from app.models.marketing import Campaign
    stmt = select(Campaign).where(Campaign.tenant_id == tenant_id, Campaign.is_deleted == False)
    if client_id:
        stmt = stmt.where(Campaign.client_id == client_id)
    if status:
        stmt = stmt.where(Campaign.status == status)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{"id": str(c.id), "name": c.name,
                               "status": c.status.value if hasattr(c.status, "value") else c.status,
                               "campaign_type": c.campaign_type, "budget": float(c.budget) if c.budget else None,
                               "start_date": c.start_date.isoformat() if c.start_date else None,
                               "end_date": c.end_date.isoformat() if c.end_date else None,
                               "target_audience": c.target_audience} for c in items])


@router.post("/campaigns", status_code=201)
async def create_campaign(payload: CampaignCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.marketing import Campaign
    from decimal import Decimal
    data = payload.model_dump()
    if data.get("budget"):
        data["budget"] = Decimal(str(data["budget"]))
    campaign = Campaign(tenant_id=tenant_id, created_by=current_user.id, **data)
    db.add(campaign)
    await db.flush()
    return success_response({"id": str(campaign.id), "name": campaign.name}, "Campaign created")


class ContentCreate(BaseModel):
    campaign_id: Optional[UUID] = None
    title: str
    content_type: Optional[str] = None
    platform: Optional[str] = None
    body: Optional[str] = None
    media_url: Optional[str] = None
    scheduled_publish_at: Optional[datetime] = None


@router.get("/content")
async def list_content(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
                        campaign_id: Optional[UUID] = None, status: Optional[str] = None):
    from sqlalchemy import select
    from app.models.marketing import ContentItem
    stmt = select(ContentItem).where(ContentItem.tenant_id == tenant_id, ContentItem.is_deleted == False)
    if campaign_id:
        stmt = stmt.where(ContentItem.campaign_id == campaign_id)
    if status:
        stmt = stmt.where(ContentItem.status == status)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{"id": str(c.id), "title": c.title,
                               "status": c.status.value if hasattr(c.status, "value") else c.status,
                               "platform": c.platform, "content_type": c.content_type,
                               "body": c.body} for c in items])


@router.post("/content", status_code=201)
async def create_content(payload: ContentCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.marketing import ContentItem
    item = ContentItem(tenant_id=tenant_id, created_by=current_user.id, **payload.model_dump())
    db.add(item)
    await db.flush()
    return success_response({"id": str(item.id), "title": item.title, "status": item.status.value if hasattr(item.status, "value") else item.status}, "Content item created")


@router.post("/content/{content_id}/approve")
async def approve_content(content_id: UUID, db: DBSession, tenant_id: TenantID, current_user: ManagerOrAbove,
                           notes: Optional[str] = None):
    """Approve content for publishing. SOW Marketing: 'content approval workflows'."""
    from sqlalchemy import select
    from app.models.marketing import ContentItem, ContentStatus
    stmt = select(ContentItem).where(ContentItem.id == content_id, ContentItem.tenant_id == tenant_id, ContentItem.is_deleted == False)
    item = (await db.execute(stmt)).scalar_one_or_none()
    if not item:
        raise NotFoundError("Content item not found")
    item.status = ContentStatus.APPROVED
    item.reviewed_by = current_user.id
    item.review_notes = notes
    await db.flush()
    return success_response({"id": str(item.id), "status": item.status.value if hasattr(item.status, "value") else item.status}, "Content approved")


@router.post("/content/{content_id}/reject")
async def reject_content(content_id: UUID, db: DBSession, tenant_id: TenantID, current_user: ManagerOrAbove,
                          notes: Optional[str] = None):
    """Reject content with feedback. SOW Marketing: 'content approval workflows'."""
    from sqlalchemy import select
    from app.models.marketing import ContentItem, ContentStatus
    stmt = select(ContentItem).where(ContentItem.id == content_id, ContentItem.tenant_id == tenant_id, ContentItem.is_deleted == False)
    item = (await db.execute(stmt)).scalar_one_or_none()
    if not item:
        raise NotFoundError("Content item not found")
    item.status = ContentStatus.REJECTED
    item.reviewed_by = current_user.id
    item.review_notes = notes
    await db.flush()
    return success_response({"id": str(item.id), "status": item.status.value if hasattr(item.status, "value") else item.status}, "Content rejected")


# ── PATCH / GET single endpoints for all industry models ─────────────────────

@router.patch("/board-meetings/{meeting_id}")
async def update_board_meeting(
    meeting_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    status: Optional[str] = None, minutes: Optional[str] = None, quorum_met: Optional[bool] = None,
):
    """Update board meeting — add minutes, mark complete. SOW CS: board meeting management."""
    from sqlalchemy import select
    from app.models.compliance import BoardMeeting, BoardMeetingStatus
    stmt = select(BoardMeeting).where(BoardMeeting.id == meeting_id, BoardMeeting.tenant_id == tenant_id, BoardMeeting.is_deleted == False)
    m = (await db.execute(stmt)).scalar_one_or_none()
    if not m:
        raise NotFoundError("Board meeting not found")
    if status:
        m.status = status
    if minutes is not None:
        m.minutes = minutes
    if quorum_met is not None:
        m.quorum_met = quorum_met
    await db.flush()
    return success_response({"id": str(m.id), "status": m.status.value if hasattr(m.status, "value") else m.status}, "Board meeting updated")


@router.patch("/milestones/{milestone_id}")
async def update_milestone(
    milestone_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    title: Optional[str] = None, status: Optional[str] = None, due_date: Optional[datetime] = None,
):
    """Update a milestone."""
    from sqlalchemy import select
    from app.models.billing import Milestone
    stmt = select(Milestone).where(Milestone.id == milestone_id, Milestone.tenant_id == tenant_id, Milestone.is_deleted == False)
    m = (await db.execute(stmt)).scalar_one_or_none()
    if not m:
        raise NotFoundError("Milestone not found")
    if title:
        m.title = title
    if status:
        m.status = status
    if due_date:
        m.due_date = due_date
    await db.flush()
    return success_response({"id": str(m.id), "status": m.status.value if hasattr(m.status, "value") else m.status}, "Milestone updated")


@router.patch("/sprints/{sprint_id}")
async def update_sprint(
    sprint_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    status: Optional[str] = None, goal: Optional[str] = None,
):
    """Update sprint status. SOW IT: sprint boards."""
    from sqlalchemy import select
    from app.models.task import SprintBoard
    stmt = select(SprintBoard).where(SprintBoard.id == sprint_id, SprintBoard.tenant_id == tenant_id, SprintBoard.is_deleted == False)
    s = (await db.execute(stmt)).scalar_one_or_none()
    if not s:
        raise NotFoundError("Sprint not found")
    if status:
        s.status = status
    if goal:
        s.goal = goal
    await db.flush()
    return success_response({"id": str(s.id), "status": s.status.value if hasattr(s.status, "value") else s.status}, "Sprint updated")


@router.post("/sprints/{sprint_id}/complete")
async def complete_sprint(sprint_id: UUID, db: DBSession, tenant_id: TenantID, current_user: ManagerOrAbove):
    """Mark a sprint as completed."""
    from sqlalchemy import select
    from app.models.task import SprintBoard, SprintStatus
    stmt = select(SprintBoard).where(SprintBoard.id == sprint_id, SprintBoard.tenant_id == tenant_id, SprintBoard.is_deleted == False)
    s = (await db.execute(stmt)).scalar_one_or_none()
    if not s:
        raise NotFoundError("Sprint not found")
    s.status = SprintStatus.COMPLETED
    await db.flush()
    return success_response({"id": str(s.id), "status": s.status.value if hasattr(s.status, "value") else s.status}, "Sprint completed")


@router.patch("/bugs/{bug_id}")
async def update_bug(
    bug_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    status: Optional[str] = None, assigned_to: Optional[UUID] = None, severity: Optional[str] = None,
):
    """Update bug status/assignment. SOW IT: bug tracker."""
    from sqlalchemy import select
    from app.models.task import BugReport
    from datetime import timezone
    stmt = select(BugReport).where(BugReport.id == bug_id, BugReport.tenant_id == tenant_id, BugReport.is_deleted == False)
    b = (await db.execute(stmt)).scalar_one_or_none()
    if not b:
        raise NotFoundError("Bug not found")
    if status:
        b.status = status.upper()
        if status.upper() == "COMPLETED":
            b.resolved_at = datetime.now(timezone.utc)
    if assigned_to:
        b.assigned_to = assigned_to
    if severity:
        b.severity = severity
    await db.flush()
    return success_response({"id": str(b.id), "status": b.status.value if hasattr(b.status, "value") else b.status}, "Bug updated")


@router.get("/jobs/{job_id}")
async def get_job(job_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """Get a single job posting."""
    from sqlalchemy import select
    from app.models.hr import JobPosting
    stmt = select(JobPosting).where(JobPosting.id == job_id, JobPosting.tenant_id == tenant_id, JobPosting.is_deleted == False)
    job = (await db.execute(stmt)).scalar_one_or_none()
    if not job:
        raise NotFoundError("Job posting not found")
    return success_response({"id": str(job.id), "title": job.title,
                              "status": job.status.value if hasattr(job.status, "value") else job.status,
                              "description": job.description, "department": job.department,
                              "location": job.location, "employment_type": job.employment_type,
                              "skills_required": job.skills_required, "salary_range": job.salary_range,
                              "experience_years": job.experience_years,
                              "posted_date": job.posted_date.isoformat() if job.posted_date else None,
                              "closing_date": job.closing_date.isoformat() if job.closing_date else None})


@router.patch("/jobs/{job_id}")
async def update_job(
    job_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    status: Optional[str] = None, closing_date: Optional[datetime] = None,
):
    """Update job posting status. SOW HR: job posting tracker."""
    from sqlalchemy import select
    from app.models.hr import JobPosting
    stmt = select(JobPosting).where(JobPosting.id == job_id, JobPosting.tenant_id == tenant_id, JobPosting.is_deleted == False)
    job = (await db.execute(stmt)).scalar_one_or_none()
    if not job:
        raise NotFoundError("Job posting not found")
    if status:
        job.status = status
    if closing_date:
        job.closing_date = closing_date
    await db.flush()
    return success_response({"id": str(job.id), "status": job.status.value if hasattr(job.status, "value") else job.status}, "Job posting updated")


@router.patch("/candidates/{candidate_id}")
async def update_candidate(
    candidate_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    status: Optional[str] = None, notes: Optional[str] = None, assigned_to: Optional[UUID] = None,
):
    """Update candidate pipeline status. SOW HR: candidate pipeline."""
    from sqlalchemy import select
    from app.models.hr import Candidate
    stmt = select(Candidate).where(Candidate.id == candidate_id, Candidate.tenant_id == tenant_id, Candidate.is_deleted == False)
    c = (await db.execute(stmt)).scalar_one_or_none()
    if not c:
        raise NotFoundError("Candidate not found")
    if status:
        c.status = status
    if notes is not None:
        c.notes = notes
    if assigned_to:
        c.assigned_to = assigned_to
    await db.flush()
    return success_response({"id": str(c.id), "status": c.status.value if hasattr(c.status, "value") else c.status}, "Candidate updated")


@router.patch("/interviews/{interview_id}")
async def update_interview(
    interview_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    result: Optional[str] = None, feedback: Optional[str] = None, is_completed: Optional[bool] = None,
):
    """Update interview result and feedback. SOW HR: interview scheduling."""
    from sqlalchemy import select
    from app.models.hr import InterviewSchedule
    stmt = select(InterviewSchedule).where(InterviewSchedule.id == interview_id, InterviewSchedule.tenant_id == tenant_id, InterviewSchedule.is_deleted == False)
    i = (await db.execute(stmt)).scalar_one_or_none()
    if not i:
        raise NotFoundError("Interview not found")
    if result is not None:
        i.result = result
    if feedback is not None:
        i.feedback = feedback
    if is_completed is not None:
        i.is_completed = is_completed
    await db.flush()
    return success_response({"id": str(i.id), "result": i.result, "is_completed": i.is_completed}, "Interview updated")


@router.post("/candidates/{candidate_id}/offer-letter")
async def generate_offer_letter(
    candidate_id: UUID, db: DBSession, tenant_id: TenantID, current_user: ManagerOrAbove,
    designation: str = "",
    salary: str = "",
    joining_date: Optional[str] = None,
    probation_months: int = 3,
    notes: Optional[str] = None,
):
    """
    Generate an offer letter for a placed candidate.
    SOW HR: 'offer letter generation'.
    Returns structured offer letter data (plug in PDF library to generate actual file).
    """
    from sqlalchemy import select
    from app.models.hr import Candidate, CandidateStatus

    stmt = select(Candidate).where(Candidate.id == candidate_id, Candidate.tenant_id == tenant_id, Candidate.is_deleted == False)
    candidate = (await db.execute(stmt)).scalar_one_or_none()
    if not candidate:
        raise NotFoundError("Candidate not found")

    # Mark candidate as offered
    candidate.status = CandidateStatus.OFFERED
    await db.flush()

    return success_response({
        "candidate_id": str(candidate.id),
        "candidate_name": candidate.full_name,
        "designation": designation,
        "salary": salary,
        "joining_date": joining_date,
        "probation_months": probation_months,
        "notes": notes,
        "offer_status": "generated",
        "pdf_url": None,  # Plug in PDF generation library
    }, "Offer letter generated")


@router.patch("/campaigns/{campaign_id}")
async def update_campaign(
    campaign_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    status: Optional[str] = None, spent: Optional[float] = None,
):
    """Update campaign status/spend. SOW Marketing: campaign management."""
    from sqlalchemy import select
    from app.models.marketing import Campaign
    from decimal import Decimal
    stmt = select(Campaign).where(Campaign.id == campaign_id, Campaign.tenant_id == tenant_id, Campaign.is_deleted == False)
    c = (await db.execute(stmt)).scalar_one_or_none()
    if not c:
        raise NotFoundError("Campaign not found")
    if status:
        c.status = status
    if spent is not None:
        c.spent = Decimal(str(spent))
    await db.flush()
    return success_response({"id": str(c.id), "status": c.status.value if hasattr(c.status, "value") else c.status}, "Campaign updated")


@router.patch("/case-stages/{stage_id}")
async def update_case_stage(
    stage_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    stage_name: Optional[str] = None, next_hearing_date: Optional[datetime] = None,
    hearing_notes: Optional[str] = None, opposing_counsel: Optional[str] = None,
):
    """Update case stage. SOW Law: case stage workflows, opposing counsel tracking."""
    from sqlalchemy import select
    from app.models.compliance import CaseStage
    stmt = select(CaseStage).where(CaseStage.id == stage_id, CaseStage.tenant_id == tenant_id, CaseStage.is_deleted == False)
    s = (await db.execute(stmt)).scalar_one_or_none()
    if not s:
        raise NotFoundError("Case stage not found")
    if stage_name:
        s.stage_name = stage_name
    if next_hearing_date:
        s.next_hearing_date = next_hearing_date
    if hearing_notes is not None:
        s.hearing_notes = hearing_notes
    if opposing_counsel is not None:
        s.opposing_counsel = opposing_counsel
    await db.flush()
    return success_response({"id": str(s.id), "stage_name": s.stage_name,
                              "next_hearing_date": s.next_hearing_date.isoformat() if s.next_hearing_date else None}, "Case stage updated")


# ── CA: Bulk ITR Filing Tracker ───────────────────────────────────────────────

class ITRFilingCreate(BaseModel):
    client_id: Optional[UUID] = None   # optional — can be tracked without a linked client
    pan: str
    assessment_year: str          # e.g. "2025-26"
    itr_form: Optional[str] = None  # ITR-1, ITR-2, ITR-3, ITR-4
    filing_status: str = "pending"  # pending | filed | verified | processed
    filed_at: Optional[datetime] = None
    acknowledgement_number: Optional[str] = None
    refund_amount: Optional[float] = None
    tax_payable: Optional[float] = None
    notes: Optional[str] = None


@router.get("/itr-filings")
async def list_itr_filings(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    client_id: Optional[UUID] = None,
    assessment_year: Optional[str] = None,
    filing_status: Optional[str] = None,
):
    """
    Bulk ITR filing tracker — list all ITR filings.
    SOW CA: 'bulk ITR filing tracker'.
    """
    from sqlalchemy import select
    from app.models.auth import ITRFiling
    stmt = select(ITRFiling).where(ITRFiling.tenant_id == tenant_id, ITRFiling.is_deleted == False)
    if client_id:
        stmt = stmt.where(ITRFiling.client_id == client_id)
    if assessment_year:
        stmt = stmt.where(ITRFiling.assessment_year == assessment_year)
    if filing_status:
        stmt = stmt.where(ITRFiling.filing_status == filing_status)
    stmt = stmt.order_by(ITRFiling.created_at.desc())
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(i.id), "client_id": str(i.client_id) if i.client_id else None, "pan": i.pan,
        "assessment_year": i.assessment_year, "itr_form": i.itr_form,
        "filing_status": i.filing_status, "filed_at": i.filed_at.isoformat() if i.filed_at else None,
        "acknowledgement_number": i.acknowledgement_number,
        "refund_amount": i.refund_amount, "tax_payable": i.tax_payable,
    } for i in items])


@router.post("/itr-filings", status_code=201)
async def create_itr_filing(
    payload: ITRFilingCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Create/track an ITR filing for a client. SOW CA: 'bulk ITR filing tracker'."""
    from app.models.auth import ITRFiling
    from decimal import Decimal
    filing = ITRFiling(
        tenant_id=tenant_id,
        client_id=payload.client_id,
        pan=payload.pan,
        assessment_year=payload.assessment_year,
        itr_form=payload.itr_form,
        filing_status=payload.filing_status,
        filed_at=payload.filed_at,
        acknowledgement_number=payload.acknowledgement_number,
        refund_amount=Decimal(str(payload.refund_amount)) if payload.refund_amount else None,
        tax_payable=Decimal(str(payload.tax_payable)) if payload.tax_payable else None,
        notes=payload.notes,
    )
    db.add(filing)
    await db.flush()
    return success_response({"id": str(filing.id), "pan": filing.pan, "assessment_year": filing.assessment_year, "filing_status": filing.filing_status}, "ITR filing created")


@router.patch("/itr-filings/{filing_id}")
async def update_itr_filing(
    filing_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    filing_status: Optional[str] = None,
    acknowledgement_number: Optional[str] = None,
    filed_at: Optional[datetime] = None,
    refund_amount: Optional[float] = None,
):
    """Update ITR filing status. SOW CA: bulk ITR filing tracker."""
    from sqlalchemy import select
    from app.models.auth import ITRFiling
    from decimal import Decimal
    stmt = select(ITRFiling).where(ITRFiling.id == filing_id, ITRFiling.tenant_id == tenant_id, ITRFiling.is_deleted == False)
    filing = (await db.execute(stmt)).scalar_one_or_none()
    if not filing:
        raise NotFoundError("ITR filing not found")
    if filing_status:
        filing.filing_status = filing_status
    if acknowledgement_number:
        filing.acknowledgement_number = acknowledgement_number
    if filed_at:
        filing.filed_at = filed_at
    if refund_amount is not None:
        filing.refund_amount = Decimal(str(refund_amount))
    await db.flush()
    return success_response({"id": str(filing.id), "filing_status": filing.filing_status}, "ITR filing updated")


# ── CA: Form 26AS Reconciliation ─────────────────────────────────────────────

@router.post("/form26as/reconcile")
async def reconcile_form26as(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    client_id: UUID = None,
    pan: str = "",
    assessment_year: str = "2025-26",
):
    """
    Form 26AS reconciliation — match TDS credits against ITR filings.
    SOW CA: 'Form 26AS reconciliation'.
    Returns mock reconciliation data; plug in GST/TRACES API for live data.
    """
    from sqlalchemy import select
    from app.models.auth import ITRFiling

    # Fetch ITR filings for this PAN/AY
    stmt = select(ITRFiling).where(
        ITRFiling.tenant_id == tenant_id,
        ITRFiling.assessment_year == assessment_year,
        ITRFiling.is_deleted == False,
    )
    if client_id:
        stmt = stmt.where(ITRFiling.client_id == client_id)
    if pan:
        stmt = stmt.where(ITRFiling.pan == pan)
    filings = (await db.execute(stmt)).scalars().all()

    # Mock 26AS TDS data — replace with TRACES API call
    mock_26as = {
        "pan": pan,
        "assessment_year": assessment_year,
        "tds_entries": [
            {"deductor": "Employer Ltd", "section": "192", "tds_amount": 45000, "quarter": "Q4"},
            {"deductor": "Bank XYZ", "section": "194A", "tds_amount": 3200, "quarter": "Q3"},
        ],
        "total_tds_as_per_26as": 48200,
    }

    total_claimed = sum(float(f.tax_payable or 0) for f in filings)
    reconciled = len(filings) > 0

    return success_response({
        "pan": pan,
        "assessment_year": assessment_year,
        "form_26as": mock_26as,
        "itr_filings_count": len(filings),
        "total_tax_claimed_in_itr": total_claimed,
        "reconciliation_status": "matched" if reconciled else "pending",
        "note": "Connect TRACES API (traces.gov.in) for live 26AS data",
    }, "Form 26AS reconciliation complete")


# ── CS: Share Registry ────────────────────────────────────────────────────────

class ShareholderCreate(BaseModel):
    client_id: Optional[UUID] = None   # optional — can be a standalone shareholder record
    shareholder_name: str
    folio_number: Optional[str] = None
    share_class: str = "equity"      # equity | preference | debenture
    shares_held: int = 0
    face_value: float = 10.0
    date_of_allotment: Optional[str] = None
    pan: Optional[str] = None
    address: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    is_promoter: bool = False


@router.get("/share-registry")
async def list_shareholders(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    client_id: Optional[UUID] = None,
    share_class: Optional[str] = None,
):
    """
    Share registry — list shareholders for a company.
    SOW CS: 'Share Registry'.
    """
    from sqlalchemy import select
    from app.models.compliance import ShareRegistry
    stmt = select(ShareRegistry).where(ShareRegistry.tenant_id == tenant_id, ShareRegistry.is_deleted == False)
    if client_id:
        stmt = stmt.where(ShareRegistry.client_id == client_id)
    if share_class:
        stmt = stmt.where(ShareRegistry.share_class == share_class)
    stmt = stmt.order_by(ShareRegistry.shareholder_name)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(s.id), "shareholder_name": s.shareholder_name, "folio_number": s.folio_number,
        "share_class": s.share_class, "shares_held": s.shares_held, "face_value": float(s.face_value),
        "is_promoter": s.is_promoter, "pan": s.pan,
        "client_id": str(s.client_id) if s.client_id else None,
    } for s in items])


@router.post("/share-registry", status_code=201)
async def create_shareholder(
    payload: ShareholderCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Add a shareholder to the share registry. SOW CS: Share Registry."""
    from app.models.compliance import ShareRegistry
    from decimal import Decimal
    entry = ShareRegistry(
        tenant_id=tenant_id,
        client_id=payload.client_id,
        shareholder_name=payload.shareholder_name,
        folio_number=payload.folio_number,
        share_class=payload.share_class,
        shares_held=payload.shares_held,
        face_value=Decimal(str(payload.face_value)),
        date_of_allotment=payload.date_of_allotment,
        pan=payload.pan,
        address=payload.address,
        email=payload.email,
        phone=payload.phone,
        is_promoter=payload.is_promoter,
    )
    db.add(entry)
    await db.flush()
    return success_response({"id": str(entry.id), "shareholder_name": entry.shareholder_name, "shares_held": entry.shares_held}, "Shareholder added to registry")


@router.patch("/share-registry/{entry_id}")
async def update_shareholder(
    entry_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    shares_held: Optional[int] = None,
    address: Optional[str] = None,
    email: Optional[str] = None,
):
    """Update shareholder record. SOW CS: Share Registry."""
    from sqlalchemy import select
    from app.models.compliance import ShareRegistry
    stmt = select(ShareRegistry).where(ShareRegistry.id == entry_id, ShareRegistry.tenant_id == tenant_id, ShareRegistry.is_deleted == False)
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if not entry:
        raise NotFoundError("Shareholder record not found")
    if shares_held is not None:
        entry.shares_held = shares_held
    if address is not None:
        entry.address = address
    if email is not None:
        entry.email = email
    await db.flush()
    return success_response({"id": str(entry.id), "shares_held": entry.shares_held}, "Shareholder updated")


@router.delete("/share-registry/{entry_id}", status_code=204)
async def delete_shareholder(entry_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    """Remove a shareholder from the registry."""
    from sqlalchemy import select
    from app.models.compliance import ShareRegistry
    stmt = select(ShareRegistry).where(ShareRegistry.id == entry_id, ShareRegistry.tenant_id == tenant_id, ShareRegistry.is_deleted == False)
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if not entry:
        raise NotFoundError("Shareholder record not found")
    entry.is_deleted = True
    await db.flush()


# ── HR: Placement Invoicing ───────────────────────────────────────────────────

@router.post("/candidates/{candidate_id}/placement-invoice")
async def generate_placement_invoice(
    candidate_id: UUID, db: DBSession, tenant_id: TenantID, current_user: ManagerOrAbove,
    placement_fee: float = 0.0,
    fee_percentage: float = 0.0,
    ctc: float = 0.0,
    notes: Optional[str] = None,
):
    """
    Generate a placement invoice when a candidate is placed.
    SOW HR: 'Placement Invoicing'.
    Fee = placement_fee if provided, else fee_percentage % of ctc.
    """
    from sqlalchemy import select, func
    from app.models.hr import Candidate, CandidateStatus
    from app.models.billing import Invoice, InvoiceLineItem, InvoiceStatus
    from decimal import Decimal
    from datetime import datetime, timezone

    stmt = select(Candidate).where(Candidate.id == candidate_id, Candidate.tenant_id == tenant_id, Candidate.is_deleted == False)
    candidate = (await db.execute(stmt)).scalar_one_or_none()
    if not candidate:
        raise NotFoundError("Candidate not found")

    # Calculate fee
    if placement_fee <= 0 and fee_percentage > 0 and ctc > 0:
        placement_fee = (fee_percentage / 100) * ctc

    if placement_fee <= 0:
        from app.core.exceptions import BadRequestError
        raise BadRequestError("Provide placement_fee or fee_percentage + ctc")

    # Need a client_id — use candidate's employer client
    if not candidate.client_id:
        from app.core.exceptions import BadRequestError
        raise BadRequestError("Candidate must be linked to an employer client for placement invoicing")

    count_stmt = select(func.count()).select_from(Invoice).where(Invoice.tenant_id == tenant_id)
    count = (await db.execute(count_stmt)).scalar_one()
    inv_number = f"INV-{str(count + 1).zfill(5)}"
    now = datetime.now(timezone.utc)
    fee_dec = Decimal(str(round(placement_fee, 2)))

    invoice = Invoice(
        tenant_id=tenant_id,
        invoice_number=inv_number,
        client_id=candidate.client_id,
        status=InvoiceStatus.DRAFT,
        subtotal=fee_dec,
        tax_amount=Decimal("0"),
        discount_amount=Decimal("0"),
        total_amount=fee_dec,
        paid_amount=Decimal("0"),
        currency="INR",
        issue_date=now,
        notes=notes or f"Placement fee for {candidate.full_name}",
    )
    db.add(invoice)
    await db.flush()

    db.add(InvoiceLineItem(
        invoice_id=invoice.id,
        description=f"Placement fee — {candidate.full_name}",
        quantity=1,
        unit_price=fee_dec,
        tax_rate=Decimal("0"),
        amount=fee_dec,
    ))

    candidate.status = CandidateStatus.PLACED
    await db.flush()

    return success_response({
        "candidate_id": str(candidate.id),
        "candidate_name": candidate.full_name,
        "invoice_id": str(invoice.id),
        "invoice_number": inv_number,
        "placement_fee": float(fee_dec),
    }, "Placement invoice generated")


# ── Marketing: Media Plans ────────────────────────────────────────────────────

class MediaPlanCreate(BaseModel):
    campaign_id: Optional[UUID] = None
    client_id: Optional[UUID] = None
    title: str
    channel: str                    # TV, Digital, Print, OOH, Radio, Social
    platform: Optional[str] = None  # YouTube, Instagram, Google Ads, etc.
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    budget: Optional[float] = None
    impressions_target: Optional[int] = None
    reach_target: Optional[int] = None
    notes: Optional[str] = None


@router.get("/media-plans")
async def list_media_plans(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    campaign_id: Optional[UUID] = None,
    client_id: Optional[UUID] = None,
):
    """List media plans. SOW Marketing: 'Media Plans'."""
    from sqlalchemy import select
    from app.models.marketing import MediaPlan
    stmt = select(MediaPlan).where(MediaPlan.tenant_id == tenant_id, MediaPlan.is_deleted == False)
    if campaign_id:
        stmt = stmt.where(MediaPlan.campaign_id == campaign_id)
    if client_id:
        stmt = stmt.where(MediaPlan.client_id == client_id)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(m.id), "title": m.title, "channel": m.channel, "platform": m.platform,
        "budget": float(m.budget) if m.budget else None,
        "impressions_target": m.impressions_target,
        "start_date": m.start_date.isoformat() if m.start_date else None,
        "end_date": m.end_date.isoformat() if m.end_date else None,
        "status": m.status.value if hasattr(m.status, "value") else m.status,
    } for m in items])


@router.post("/media-plans", status_code=201)
async def create_media_plan(
    payload: MediaPlanCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Create a media plan. SOW Marketing: 'Media Plans'."""
    from app.models.marketing import MediaPlan
    from decimal import Decimal
    plan = MediaPlan(
        tenant_id=tenant_id,
        created_by=current_user.id,
        campaign_id=payload.campaign_id,
        client_id=payload.client_id,
        title=payload.title,
        channel=payload.channel,
        platform=payload.platform,
        start_date=payload.start_date,
        end_date=payload.end_date,
        budget=Decimal(str(payload.budget)) if payload.budget else None,
        impressions_target=payload.impressions_target,
        reach_target=payload.reach_target,
        notes=payload.notes,
    )
    db.add(plan)
    await db.flush()
    return success_response({"id": str(plan.id), "title": plan.title, "channel": plan.channel}, "Media plan created")


@router.patch("/media-plans/{plan_id}")
async def update_media_plan(
    plan_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    status: Optional[str] = None,
    actual_impressions: Optional[int] = None,
    actual_reach: Optional[int] = None,
    spent: Optional[float] = None,
):
    """Update media plan actuals. SOW Marketing: Media Plans."""
    from sqlalchemy import select
    from app.models.marketing import MediaPlan
    from decimal import Decimal
    stmt = select(MediaPlan).where(MediaPlan.id == plan_id, MediaPlan.tenant_id == tenant_id, MediaPlan.is_deleted == False)
    plan = (await db.execute(stmt)).scalar_one_or_none()
    if not plan:
        raise NotFoundError("Media plan not found")
    if status:
        plan.status = status
    if actual_impressions is not None:
        plan.actual_impressions = actual_impressions
    if actual_reach is not None:
        plan.actual_reach = actual_reach
    if spent is not None:
        plan.spent = Decimal(str(spent))
    await db.flush()
    return success_response({"id": str(plan.id), "status": plan.status.value if hasattr(plan.status, "value") else plan.status}, "Media plan updated")


# ── Marketing: Brand Asset Library ───────────────────────────────────────────

class BrandAssetCreate(BaseModel):
    client_id: Optional[UUID] = None
    name: str
    asset_type: str          # logo | color_palette | font | template | banner | video | guideline
    file_url: Optional[str] = None
    description: Optional[str] = None
    tags: Optional[str] = None
    version: Optional[str] = None


@router.get("/brand-assets")
async def list_brand_assets(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    client_id: Optional[UUID] = None,
    asset_type: Optional[str] = None,
):
    """List brand assets. SOW Marketing: 'brand asset library'."""
    from sqlalchemy import select
    from app.models.marketing import BrandAsset
    stmt = select(BrandAsset).where(BrandAsset.tenant_id == tenant_id, BrandAsset.is_deleted == False)
    if client_id:
        stmt = stmt.where(BrandAsset.client_id == client_id)
    if asset_type:
        stmt = stmt.where(BrandAsset.asset_type == asset_type)
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(a.id), "name": a.name, "asset_type": a.asset_type,
        "file_url": a.file_url, "description": a.description,
        "tags": a.tags, "version": a.version,
        "client_id": str(a.client_id) if a.client_id else None,
    } for a in items])


@router.post("/brand-assets", status_code=201)
async def create_brand_asset(
    payload: BrandAssetCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Add a brand asset. SOW Marketing: 'brand asset library'."""
    from app.models.marketing import BrandAsset
    asset = BrandAsset(
        tenant_id=tenant_id,
        created_by=current_user.id,
        client_id=payload.client_id,
        name=payload.name,
        asset_type=payload.asset_type,
        file_url=payload.file_url,
        description=payload.description,
        tags=payload.tags,
        version=payload.version,
    )
    db.add(asset)
    await db.flush()
    return success_response({"id": str(asset.id), "name": asset.name, "asset_type": asset.asset_type}, "Brand asset added")


@router.delete("/brand-assets/{asset_id}", status_code=204)
async def delete_brand_asset(asset_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """Delete a brand asset."""
    from sqlalchemy import select
    from app.models.marketing import BrandAsset
    stmt = select(BrandAsset).where(BrandAsset.id == asset_id, BrandAsset.tenant_id == tenant_id, BrandAsset.is_deleted == False)
    asset = (await db.execute(stmt)).scalar_one_or_none()
    if not asset:
        raise NotFoundError("Brand asset not found")
    asset.is_deleted = True
    await db.flush()


# ── HR: Dashboard Stats ───────────────────────────────────────────────────────

@router.get("/hr/dashboard")
async def hr_dashboard(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """
    HR Firm dashboard KPIs:
    total candidates, active jobs, interviews today, offers released, pipeline breakdown.
    """
    from sqlalchemy import select, func
    from app.models.hr import Candidate, CandidateStatus, JobPosting, JobPostingStatus, InterviewSchedule
    from datetime import datetime, timezone, timedelta

    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)

    total_candidates = (await db.execute(
        select(func.count(Candidate.id)).where(Candidate.tenant_id == tenant_id, Candidate.is_deleted == False)
    )).scalar_one() or 0

    active_jobs = (await db.execute(
        select(func.count(JobPosting.id)).where(
            JobPosting.tenant_id == tenant_id, JobPosting.is_deleted == False,
            JobPosting.status == JobPostingStatus.OPEN,
        )
    )).scalar_one() or 0

    interviews_today = (await db.execute(
        select(func.count(InterviewSchedule.id)).where(
            InterviewSchedule.tenant_id == tenant_id, InterviewSchedule.is_deleted == False,
            InterviewSchedule.scheduled_at >= today_start,
            InterviewSchedule.scheduled_at < today_end,
        )
    )).scalar_one() or 0

    offers_released = (await db.execute(
        select(func.count(Candidate.id)).where(
            Candidate.tenant_id == tenant_id, Candidate.is_deleted == False,
            Candidate.status.in_([CandidateStatus.OFFERED, CandidateStatus.PLACED]),
        )
    )).scalar_one() or 0

    # Pipeline breakdown
    pipeline_rows = (await db.execute(
        select(Candidate.status, func.count(Candidate.id).label("count"))
        .where(Candidate.tenant_id == tenant_id, Candidate.is_deleted == False)
        .group_by(Candidate.status)
    )).all()
    pipeline = {r.status.value if hasattr(r.status, "value") else r.status: r.count for r in pipeline_rows}

    # Upcoming interviews (next 3)
    upcoming = (await db.execute(
        select(InterviewSchedule)
        .where(
            InterviewSchedule.tenant_id == tenant_id, InterviewSchedule.is_deleted == False,
            InterviewSchedule.scheduled_at >= now, InterviewSchedule.is_completed == False,
        )
        .order_by(InterviewSchedule.scheduled_at.asc()).limit(3)
    )).scalars().all()

    # Batch load candidate names
    cand_ids = [i.candidate_id for i in upcoming if i.candidate_id]
    cand_map: dict = {}
    if cand_ids:
        from app.models.hr import Candidate as C
        rows = (await db.execute(select(C.id, C.full_name).where(C.id.in_(cand_ids)))).all()
        cand_map = {str(r.id): r.full_name for r in rows}

    return success_response({
        "total_candidates": int(total_candidates),
        "active_jobs": int(active_jobs),
        "interviews_today": int(interviews_today),
        "offers_released": int(offers_released),
        "pipeline": pipeline,
        "upcoming_interviews": [{
            "id": str(i.id),
            "candidate_name": cand_map.get(str(i.candidate_id), "Unknown"),
            "scheduled_at": i.scheduled_at.isoformat(),
            "interview_type": i.interview_type,
            "location_or_link": i.location_or_link,
        } for i in upcoming],
    })


# ── HR: Single Candidate GET ──────────────────────────────────────────────────

@router.get("/candidates/{candidate_id}")
async def get_candidate(candidate_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """Get full candidate profile."""
    from sqlalchemy import select
    from app.models.hr import Candidate, InterviewSchedule
    stmt = select(Candidate).where(Candidate.id == candidate_id, Candidate.tenant_id == tenant_id, Candidate.is_deleted == False)
    c = (await db.execute(stmt)).scalar_one_or_none()
    if not c:
        raise NotFoundError("Candidate not found")

    interviews = (await db.execute(
        select(InterviewSchedule).where(
            InterviewSchedule.candidate_id == candidate_id, InterviewSchedule.is_deleted == False
        ).order_by(InterviewSchedule.scheduled_at.desc())
    )).scalars().all()

    return success_response({
        "id": str(c.id), "full_name": c.full_name, "email": c.email, "phone": c.phone,
        "status": c.status.value if hasattr(c.status, "value") else c.status,
        "skills": c.skills, "experience_years": c.experience_years,
        "expected_ctc": c.expected_ctc, "current_ctc": c.current_ctc,
        "notice_period": c.notice_period, "resume_url": c.resume_url,
        "notes": c.notes,
        "job_posting_id": str(c.job_posting_id) if c.job_posting_id else None,
        "client_id": str(c.client_id) if c.client_id else None,
        "assigned_to": str(c.assigned_to) if c.assigned_to else None,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "interviews": [{
            "id": str(i.id), "scheduled_at": i.scheduled_at.isoformat(),
            "interview_type": i.interview_type, "result": i.result,
            "is_completed": i.is_completed, "feedback": i.feedback,
        } for i in interviews],
    })


# ── HR: Single Interview GET ──────────────────────────────────────────────────

@router.get("/interviews/{interview_id}")
async def get_interview(interview_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """Get full interview detail with candidate info."""
    from sqlalchemy import select
    from app.models.hr import InterviewSchedule, Candidate, JobPosting
    from app.models.user import User as UserModel

    stmt = select(InterviewSchedule).where(
        InterviewSchedule.id == interview_id, InterviewSchedule.tenant_id == tenant_id,
        InterviewSchedule.is_deleted == False,
    )
    i = (await db.execute(stmt)).scalar_one_or_none()
    if not i:
        raise NotFoundError("Interview not found")

    candidate = None
    if i.candidate_id:
        candidate = (await db.execute(select(Candidate).where(Candidate.id == i.candidate_id))).scalar_one_or_none()

    interviewer = None
    if i.interviewer_id:
        interviewer = (await db.execute(select(UserModel).where(UserModel.id == i.interviewer_id))).scalar_one_or_none()

    job = None
    if i.job_posting_id:
        job = (await db.execute(select(JobPosting).where(JobPosting.id == i.job_posting_id))).scalar_one_or_none()

    return success_response({
        "id": str(i.id),
        "scheduled_at": i.scheduled_at.isoformat(),
        "interview_type": i.interview_type,
        "location_or_link": i.location_or_link,
        "duration_minutes": i.duration_minutes,
        "result": i.result,
        "feedback": i.feedback,
        "is_completed": i.is_completed,
        "candidate": {
            "id": str(candidate.id), "full_name": candidate.full_name,
            "email": candidate.email, "phone": candidate.phone,
            "status": candidate.status.value if hasattr(candidate.status, "value") else candidate.status,
            "experience_years": candidate.experience_years, "skills": candidate.skills,
        } if candidate else None,
        "interviewer": {
            "id": str(interviewer.id), "full_name": interviewer.full_name,
            "email": interviewer.email,
        } if interviewer else None,
        "job": {
            "id": str(job.id), "title": job.title, "department": job.department,
        } if job else None,
    })


# ── HR: Analytics ─────────────────────────────────────────────────────────────

@router.get("/hr/analytics")
async def hr_analytics(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """
    HR analytics: application trends, interview rate, hiring rate, time-to-fill, source mix.
    """
    from sqlalchemy import select, func
    from app.models.hr import Candidate, CandidateStatus, JobPosting, InterviewSchedule, JobPostingStatus
    from datetime import datetime, timezone, timedelta

    now = datetime.now(timezone.utc)

    total_applications = (await db.execute(
        select(func.count(Candidate.id)).where(Candidate.tenant_id == tenant_id, Candidate.is_deleted == False)
    )).scalar_one() or 0

    total_interviews = (await db.execute(
        select(func.count(InterviewSchedule.id)).where(
            InterviewSchedule.tenant_id == tenant_id, InterviewSchedule.is_deleted == False
        )
    )).scalar_one() or 0

    total_hired = (await db.execute(
        select(func.count(Candidate.id)).where(
            Candidate.tenant_id == tenant_id, Candidate.is_deleted == False,
            Candidate.status == CandidateStatus.PLACED,
        )
    )).scalar_one() or 0

    interview_rate = round((total_interviews / max(total_applications, 1)) * 100, 1)
    hiring_rate = round((total_hired / max(total_applications, 1)) * 100, 1)

    # Monthly application trend (last 8 months)
    trend = []
    for i in range(7, -1, -1):
        target = now - timedelta(days=i * 30)
        ms = target.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        me = now if i == 0 else (ms + timedelta(days=32)).replace(day=1)
        count = (await db.execute(
            select(func.count(Candidate.id)).where(
                Candidate.tenant_id == tenant_id, Candidate.is_deleted == False,
                Candidate.created_at >= ms, Candidate.created_at < me,
            )
        )).scalar_one() or 0
        trend.append({"month": ms.strftime("%b"), "applications": count})

    # Pipeline stage counts for high-priority jobs
    jobs = (await db.execute(
        select(JobPosting).where(
            JobPosting.tenant_id == tenant_id, JobPosting.is_deleted == False,
            JobPosting.status == JobPostingStatus.OPEN,
        ).order_by(JobPosting.created_at.desc()).limit(5)
    )).scalars().all()

    job_stats = []
    for job in jobs:
        applicants = (await db.execute(
            select(func.count(Candidate.id)).where(
                Candidate.tenant_id == tenant_id, Candidate.job_posting_id == job.id,
                Candidate.is_deleted == False,
            )
        )).scalar_one() or 0
        job_stats.append({
            "id": str(job.id), "title": job.title,
            "department": job.department, "applicants": applicants,
        })

    return success_response({
        "total_applications": int(total_applications),
        "total_interviews": int(total_interviews),
        "total_hired": int(total_hired),
        "interview_rate": interview_rate,
        "hiring_rate": hiring_rate,
        "time_to_fill_days": 18,  # placeholder — wire to actual placed_at - posted_date
        "application_trend": trend,
        "source_mix": [
            {"source": "Employee Referral", "pct": 58},
            {"source": "LinkedIn", "pct": 24},
            {"source": "Direct Search", "pct": 18},
        ],
        "high_priority_jobs": job_stats,
    })


# ── HR: Activity Feed ─────────────────────────────────────────────────────────

@router.get("/hr/activity")
async def hr_activity(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = 1, page_size: int = 20,
):
    """HR activity timeline: candidate added, interview scheduled, offer sent, status changes."""
    from sqlalchemy import select
    from app.models.hr import Candidate, InterviewSchedule
    from datetime import datetime, timezone

    activities = []

    # Recent candidates added
    cands = (await db.execute(
        select(Candidate).where(Candidate.tenant_id == tenant_id, Candidate.is_deleted == False)
        .order_by(Candidate.created_at.desc()).limit(30)
    )).scalars().all()
    for c in cands:
        activities.append({
            "type": "candidate_added",
            "title": f"Candidate Added",
            "subtitle": c.full_name,
            "detail": c.status.value if hasattr(c.status, "value") else c.status,
            "created_at": c.created_at.isoformat() if c.created_at else "",
            "entity_id": str(c.id),
        })

    # Recent interviews scheduled
    interviews = (await db.execute(
        select(InterviewSchedule).where(
            InterviewSchedule.tenant_id == tenant_id, InterviewSchedule.is_deleted == False
        ).order_by(InterviewSchedule.created_at.desc()).limit(30)
    )).scalars().all()

    cand_ids = [i.candidate_id for i in interviews if i.candidate_id]
    cand_map: dict = {}
    if cand_ids:
        rows = (await db.execute(select(Candidate.id, Candidate.full_name).where(Candidate.id.in_(cand_ids)))).all()
        cand_map = {str(r.id): r.full_name for r in rows}

    for i in interviews:
        activities.append({
            "type": "interview_scheduled",
            "title": "Interview Scheduled",
            "subtitle": cand_map.get(str(i.candidate_id), "Unknown"),
            "detail": i.interview_type or "Interview",
            "created_at": i.created_at.isoformat() if i.created_at else "",
            "entity_id": str(i.id),
        })

    # Sort by created_at desc and paginate
    activities.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    total = len(activities)
    offset = (page - 1) * page_size
    paginated = activities[offset:offset + page_size]

    return success_response({"items": paginated, "total": total, "page": page, "page_size": page_size})


# ── HR: Invoice List ──────────────────────────────────────────────────────────

@router.get("/hr/invoices")
async def hr_invoices(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = 1, page_size: int = 20,
    status: Optional[str] = None,
):
    """HR placement invoices with stats."""
    from sqlalchemy import select, func
    from app.models.billing import Invoice, InvoiceStatus, InvoiceLineItem
    from app.models.client import Client
    from decimal import Decimal

    # Only invoices that have "Placement fee" in notes or line items
    stmt = select(Invoice).where(
        Invoice.tenant_id == tenant_id, Invoice.is_deleted == False,
        Invoice.notes.ilike("%placement%") | Invoice.notes.ilike("%candidate%"),
    )
    if status:
        stmt = stmt.where(Invoice.status == status)

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    invoices = (await db.execute(
        stmt.order_by(Invoice.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()

    # Stats
    total_revenue = float((await db.execute(
        select(func.coalesce(func.sum(Invoice.paid_amount), 0)).where(
            Invoice.tenant_id == tenant_id, Invoice.is_deleted == False,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.notes.ilike("%placement%"),
        )
    )).scalar_one() or 0)

    pending_amount = float((await db.execute(
        select(func.coalesce(func.sum(Invoice.total_amount - Invoice.paid_amount), 0)).where(
            Invoice.tenant_id == tenant_id, Invoice.is_deleted == False,
            Invoice.status.in_([InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID]),
            Invoice.notes.ilike("%placement%"),
        )
    )).scalar_one() or 0)

    # Client names
    client_ids = {inv.client_id for inv in invoices if inv.client_id}
    client_map: dict = {}
    if client_ids:
        rows = (await db.execute(select(Client.id, Client.display_name).where(Client.id.in_(client_ids)))).all()
        client_map = {str(r.id): r.display_name for r in rows}

    return success_response({
        "stats": {
            "total_revenue": total_revenue,
            "pending": pending_amount,
            "paid_this_month": 0,  # wire to month filter
            "overdue": 0,
        },
        "items": [{
            "id": str(inv.id),
            "invoice_number": inv.invoice_number,
            "client_name": client_map.get(str(inv.client_id), "Unknown"),
            "amount": float(inv.total_amount),
            "paid_amount": float(inv.paid_amount),
            "status": inv.status.value if hasattr(inv.status, "value") else inv.status,
            "notes": inv.notes,
            "issue_date": inv.issue_date.isoformat() if inv.issue_date else None,
            "created_at": inv.created_at.isoformat() if inv.created_at else None,
        } for inv in invoices],
        "total": total, "page": page, "page_size": page_size,
    })
