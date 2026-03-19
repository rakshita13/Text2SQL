import pandas as pd
from sqlalchemy import create_engine
import glob
import os

# Database connection
connection_string = "postgresql://katonic:Password%2312345@haier-db-clone.postgres.database.azure.com:5432/haier_updated"
engine = create_engine(connection_string)

# CSV directory path - CHANGE THIS TO YOUR CSV FOLDER PATH
csv_directory = "./data/documents"  # Put your CSV files here

# Get all CSV files
csv_files = glob.glob(os.path.join(csv_directory, "*.csv"))

print(f"Found {len(csv_files)} CSV files")

# Import each CSV as a table
for i, csv_file in enumerate(csv_files, 1):
    # Get table name from filename
    table_name = os.path.splitext(os.path.basename(csv_file))[0].lower().replace(' ', '_')
    
    print(f"[{i}/{len(csv_files)}] Importing {csv_file} as table '{table_name}'...")
    
    try:
        # Read CSV
        df = pd.read_csv(csv_file)
        
        # Clean column names
        df.columns = [col.lower().replace(' ', '_').replace('-', '_') for col in df.columns]
        
        # Import to PostgreSQL
        df.to_sql(
            name=table_name,
            con=engine,
            if_exists='replace',
            index=False
        )
        
        print(f"  ✓ Success! {len(df)} rows imported")
        
    except Exception as e:
        print(f"  ✗ Error: {e}")

print(f"\n🎉 Done! All tables imported to database 'haier_updated'")

# Power BI Connection Details
print(f"""
🔌 POWER BI CONNECTION:
Server: haier-db-clone.postgres.database.azure.com:5432
Database: haier_updated
Username: katonic
Password: Password#12345
""")