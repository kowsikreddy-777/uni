import docx

doc = docx.Document('UPMP_Documentation.docx')

print("=== TABLES ===")
print(f"Total tables: {len(doc.tables)}")

for i, table in enumerate(doc.tables):
    print(f"\n--- Table {i} ---")
    for row in table.rows:
        cells = [c.text.strip().replace('\n', ' ') for c in row.cells]
        print(' | '.join(cells))
