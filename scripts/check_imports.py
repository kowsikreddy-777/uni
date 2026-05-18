from app.api.v1.endpoints import billing, tasks, clients, compliance, attendance, documents
from app.api.v1.endpoints import settings as settings_ep
from app.models.tenant import Tenant
from app.main import app
print("All imports OK")
print(f"Billing routes: {[r.path for r in billing.router.routes][:5]}")
