from uuid import UUID
from typing import Annotated
from fastapi import APIRouter, Depends

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate, UserResponse
from app.services.user import UserService

router = APIRouter()
AdminOrAbove = Annotated[User, Depends(has_role(Role.ADMIN, Role.SUPER_ADMIN))]
AnyUser = Annotated[User, Depends(get_current_user)]
ManagerOrAbove = Annotated[User, Depends(has_role(Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: AnyUser):
    return current_user


@router.patch("/me", response_model=UserResponse)
async def update_me(payload: UserUpdate, db: DBSession, current_user: AnyUser):
    svc = UserService(db)
    return await svc.update_user(user_id=current_user.id, tenant_id=str(current_user.tenant_id), payload=payload)


@router.post("/me/device-token")
async def register_device_token(
    body: dict,
    db: DBSession,
    current_user: AnyUser,
):
    """Register FCM device token for push notifications."""
    from app.utils.response import success_response
    token = body.get("device_token", "").strip()
    if not token:
        from app.core.exceptions import BadRequestError
        raise BadRequestError("device_token is required")
    current_user.device_token = token
    await db.commit()
    return success_response({"device_token": token}, "Device token registered")


@router.get("/workload", response_model=list[dict])
async def team_workload(
    db: DBSession,
    tenant_id: TenantID,
    current_user: Annotated[User, Depends(has_role(Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))],
):
    """Team workload view — open tasks per employee."""
    svc = UserService(db)
    return await svc.get_workload(tenant_id=tenant_id)


@router.get("/stats", response_model=dict)
async def get_user_stats(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    """Employee stats — totals by role, status, department."""
    from sqlalchemy import select, func
    from app.models.user import User as UserModel
    from app.utils.response import success_response as sr

    base = (UserModel.tenant_id == tenant_id, UserModel.is_deleted == False, UserModel.role != 'client')

    total_r = await db.execute(select(func.count()).where(*base))
    total = total_r.scalar_one()

    active_r = await db.execute(select(func.count()).where(*base, UserModel.is_active == True))
    active = active_r.scalar_one()

    role_rows = await db.execute(
        select(UserModel.role, func.count().label("cnt")).where(*base).group_by(UserModel.role)
    )
    by_role = {r.role: r.cnt for r in role_rows.all()}

    dept_rows = await db.execute(
        select(UserModel.department, func.count().label("cnt"))
        .where(*base, UserModel.department != None)
        .group_by(UserModel.department)
        .order_by(func.count().desc())
        .limit(8)
    )
    by_dept = {r.department: r.cnt for r in dept_rows.all()}

    return sr({
        "total": total,
        "active": active,
        "inactive": total - active,
        "by_role": by_role,
        "by_department": by_dept,
        "admins": by_role.get("admin", 0),
        "managers": by_role.get("manager", 0),
        "employees": by_role.get("employee", 0),
    })


@router.get("", response_model=dict)
async def list_users(
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    search: str | None = None,
    role: str | None = None,
    department: str | None = None,
    is_active: bool | None = None,
    sort_by: str = "full_name",
    sort_order: str = "asc",
    page: int = 1,
    page_size: int = 24,
):
    from app.utils.response import success_response as sr
    svc = UserService(db)
    result = await svc.list_users(
        tenant_id=tenant_id,
        search=search,
        role=role,
        department=department,
        is_active=is_active,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return sr(result)


@router.post("", response_model=UserResponse, status_code=201)
async def create_user(payload: UserCreate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    from app.api.v1.endpoints.subscriptions import check_user_limit
    await check_user_limit(tenant_id, db)
    svc = UserService(db)
    return await svc.create_user(tenant_id=tenant_id, payload=payload)


@router.delete("/{user_id}", status_code=204)
async def deactivate_user(user_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    svc = UserService(db)
    await svc.deactivate_user(user_id=user_id, tenant_id=tenant_id)


from app.schemas.user import UserResponse
from app.utils.response import success_response
from app.core.exceptions import NotFoundError


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(user_id: UUID, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    """Get a single user by ID."""
    from app.repositories.user import UserRepository
    repo = UserRepository(db)
    user = await repo.get_by_id(user_id, tenant_id)
    if not user:
        raise NotFoundError("User not found")
    return user


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(user_id: UUID, payload: UserUpdate, db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    """Admin update of any user profile."""
    svc = UserService(db)
    return await svc.update_user(user_id=user_id, tenant_id=str(tenant_id), payload=payload)


@router.patch("/{user_id}/status", response_model=dict)
async def toggle_user_status(
    user_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
    is_active: bool = True,
):
    """Activate or deactivate an employee."""
    from app.utils.response import success_response as sr
    svc = UserService(db)
    user = await svc.update_user(
        user_id=user_id,
        tenant_id=str(tenant_id),
        payload=UserUpdate(is_active=is_active),
    )
    return sr({"id": str(user.id), "is_active": user.is_active},
              f"Employee {'activated' if is_active else 'deactivated'}")


# ── Performance Reviews ───────────────────────────────────────────────────────

@router.post("/{user_id}/performance-reviews", status_code=201)
async def create_performance_review(
    user_id: UUID,
    db: DBSession, tenant_id: TenantID,
    current_user: ManagerOrAbove,
    review_period: str = "Q1-2025",
    rating: str = "4.0",
    goals: str | None = None,
    achievements: str | None = None,
    areas_of_improvement: str | None = None,
    comments: str | None = None,
):
    """Create a performance review for an employee (SOW: performance tracking)."""
    from app.models.user import PerformanceReview
    from app.repositories.base import BaseRepository
    from datetime import datetime, timezone
    repo = BaseRepository(PerformanceReview, db)
    review = await repo.create(
        tenant_id=tenant_id,
        user_id=user_id,
        reviewer_id=current_user.id,
        review_period=review_period,
        rating=rating,
        goals=goals,
        achievements=achievements,
        areas_of_improvement=areas_of_improvement,
        comments=comments,
        review_date=datetime.now(timezone.utc),
    )
    return success_response({
        "id": str(review.id),
        "user_id": str(review.user_id),
        "review_period": review.review_period,
        "rating": review.rating,
        "created_at": review.created_at.isoformat(),
    })


@router.get("/{user_id}/performance-reviews")
async def list_performance_reviews(
    user_id: UUID,
    db: DBSession, tenant_id: TenantID,
    current_user: ManagerOrAbove,
):
    """List performance reviews for an employee."""
    from app.models.user import PerformanceReview
    from app.repositories.base import BaseRepository
    from sqlalchemy import select
    repo = BaseRepository(PerformanceReview, db)
    stmt = select(PerformanceReview).where(
        PerformanceReview.user_id == user_id,
        PerformanceReview.tenant_id == tenant_id,
        PerformanceReview.is_deleted == False,
    ).order_by(PerformanceReview.review_date.desc())
    reviews = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(r.id),
        "review_period": r.review_period,
        "rating": r.rating,
        "reviewer_id": str(r.reviewer_id),
        "review_date": r.review_date.isoformat(),
    } for r in reviews])
