from app.db.session import engine
from sqlalchemy import text

tables_to_check = ['conf_paises', 'conf_departamentos', 'conf_municipios']

with engine.connect() as conn:
    print("--- TABLES ---")
    result = conn.execute(text('SHOW TABLES'))
    all_tables = [row[0] for row in result]
    print(all_tables)
    
    for table in tables_to_check:
        if table in all_tables:
            print(f"\n--- COLUMNS FOR {table} ---")
            result = conn.execute(text(f'DESCRIBE {table}'))
            for row in result:
                print(row)
        else:
            print(f"\nTable {table} NOT FOUND")
