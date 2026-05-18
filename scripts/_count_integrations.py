import sys, os; sys.path.insert(0,'.')
# Count integration files
integ_dir = 'app/integrations'
files = [f for f in os.listdir(integ_dir) if f.endswith('.py') and f != '__init__.py']
print(f"Integration files: {len(files)}")
for f in sorted(files): print(f"  {f}")

# Count middleware
mw_dir = 'app/middleware'
mw_files = [f for f in os.listdir(mw_dir) if f.endswith('.py') and f != '__init__.py']
print(f"\nMiddleware files: {len(mw_files)}")
for f in sorted(mw_files): print(f"  {f}")

# Count main.py middleware stack
with open('app/main.py') as fh:
    content = fh.read()
mw_count = content.count('add_middleware')
print(f"\nadd_middleware calls in main.py: {mw_count}")
