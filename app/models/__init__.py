# Central model registry — import ALL models here so SQLAlchemy mapper
# and Alembic autogenerate can discover every table in one import.

from app.models.tenant import Tenant, IndustryType, TenantStatus                            # noqa
from app.models.role import Role, UserRole                                                    # noqa
from app.models.user import User, UserRoleEnum, PerformanceReview, UserSettings, SecurityLog  # noqa
from app.models.auth import RefreshToken, AuditLog, ITRFiling, PasswordResetToken             # noqa
from app.models.client import Client, ClientType, ClientStatus, Contact, ClientRelationshipHistory  # noqa
from app.models.task import Task, TaskComment, TaskStatus, TaskPriority, ChecklistItem        # noqa
from app.models.task import SprintBoard, BugReport, SLAConfig, SprintStatus, BugSeverity     # noqa
from app.models.compliance import ComplianceCalendar, ComplianceFrequency, ComplianceStatus   # noqa
from app.models.compliance import BoardMeeting, BoardMeetingStatus, CaseStage, ShareRegistry  # noqa
from app.models.contract import Contract, ContractType, ContractStatus                        # noqa
from app.models.billing import Invoice, InvoiceLineItem, Payment, Expense, CreditNote, Receipt  # noqa
from app.models.billing import InvoiceStatus, PaymentStatus, ExpenseCategory, Milestone, MilestoneStatus  # noqa
from app.models.communication import CommunicationLog, Notification, ChannelType, MessageStatus  # noqa
from app.models.communication import ChatMessage, ClientActivityLog  # noqa
from app.models.document import Document, CredentialVault, DocumentInOutRegister, DSCRecord   # noqa
from app.models.timesheet import TimeEntry, AttendanceRecord                                  # noqa
from app.models.timesheet import TimerStatus, ApprovalStatus                                  # noqa
from app.models.hr import JobPosting, Candidate, InterviewSchedule                            # noqa
from app.models.hr import CandidateStatus, JobPostingStatus                                   # noqa
from app.models.marketing import Campaign, ContentItem, CampaignStatus, ContentStatus         # noqa
from app.models.marketing import MediaPlan, BrandAsset                                        # noqa
from app.models.integration import TenantIntegration                                          # noqa
from app.models.subscription import Plan, TenantSubscription, SubscriptionPayment             # noqa
from app.models.subscription import BillingCycle, SubscriptionStatus, SubPaymentStatus        # noqa

# ── New models added in h8c9d0e1f2g3 migration ────────────────────────────────
from app.models.task import Todo, TaskAuditLog, TaskCustomField, TaskCustomFieldValue, TaskTemplate  # noqa
from app.models.billing import BillingEntity, Proforma, PaymentReminderConfig                 # noqa
from app.models.document import DocumentVersion                                                # noqa
from app.models.communication import WhatsAppTemplate                                          # noqa
from app.models.communication import EmailTemplate, UnsubscribeList                            # noqa
from app.models.client import ServicePackage, ClientServicePackage                            # noqa
from app.models.tenant import TenantWebsite, TenantSMTPConfig                                  # noqa
from app.models.document import CredentialShare                                                # noqa

# ── Super Admin models (coupons, webhook logs, broadcasts) ────────────────────
from app.models.admin import Coupon, CouponRedemption, WebhookLog, GlobalBroadcast, DiscountType, WebhookLogStatus  # noqa
