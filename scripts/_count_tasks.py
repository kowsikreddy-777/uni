import sys; sys.path.insert(0,'.')
# Count Celery beat schedule entries
from app.workers.celery_app import celery_app
schedule = celery_app.conf.beat_schedule
print(f"Celery beat scheduled tasks: {len(schedule)}")
for name, cfg in schedule.items():
    print(f"  {name}: {cfg['task'].split('.')[-1]}")

# Count routes
from app.api.v1.router import api_router
routes = [r for r in api_router.routes]
print(f"\nAPI routes in router: {len(routes)}")

# Count unique HTTP methods+paths
from fastapi.routing import APIRoute
http_routes = [r for r in api_router.routes if isinstance(r, APIRoute)]
print(f"HTTP routes (APIRoute): {len(http_routes)}")
