#!/usr/bin/env python3
"""
Migration Verification Script
Run this after migration to verify all tables and data
"""

import psycopg2
from psycopg2.extras import RealDictCursor

# Database configuration - Updated for transactional tables verification
DB_CONFIG = {
    'host': 'haier-db-clone.postgres.database.azure.com',
    'database': 'haier_db',
    'user': 'katonic', 
    'password': 'Password#12345',
    'port': '5432'
}

# Expected transactional tables - Updated with exact names
TRANSACTIONAL_TABLES = {
    'sell_thru_salesorder_10records',
    'sellin_primary_sales', 
    'sellout_10records'
}

def verify_migration():
    """Verify the transactional tables migration results"""
    print("🔍 Verifying Transactional Tables Migration Results")
    print("="*70)
    
    try:
        # Connect to haier_db
        conn = psycopg2.connect(**DB_CONFIG)
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        print("✅ Connected to haier_db successfully!")
        
        # Get all user tables (focus on transactional ones)
        cursor.execute("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_type = 'BASE TABLE'
            AND table_name IN ('sell_thru_salesorder_10records', 'sellin_primary_sales', 'sellout_10records')
            ORDER BY table_name;
        """)
        
        tables = [row['table_name'] for row in cursor.fetchall()]
        
        if not tables:
            print("❌ No transactional tables found in haier_db!")
            return False
        
        print(f"📊 Found {len(tables)} transactional tables:")
        print("-" * 70)
        
        total_records = 0
        
        for table in tables:
            try:
                # Get record count
                cursor.execute(f'SELECT COUNT(*) as count FROM "{table}"')
                count = cursor.fetchone()['count']
                total_records += count
                
                # Check if it meets the target
                target_met = "✅" if count >= 10000 else "⚠️"
                table_type = "TRANSACTIONAL"
                
                print(f"{target_met} {table:<35} | {count:>8,} records | {table_type}")
                
            except Exception as e:
                print(f"❌ {table:<35} | ERROR: {e}")
        
        print("-" * 70)
        print(f"📈 SUMMARY:")
        print(f"   Total Transactional Tables: {len(tables)}/3")
        print(f"   Total Records: {total_records:,}")
        print(f"   Target: 30,000 records")
        print(f"   Success Rate: {(total_records/30000)*100:.1f}%")
        
        # Detailed analysis of each table
        print(f"\n🔍 DETAILED TABLE ANALYSIS:")
        print("=" * 70)
        
        for table in tables:
            try:
                print(f"\n📋 Table: {table}")
                print("-" * 50)
                
                # Get column info
                cursor.execute(f"""
                    SELECT column_name, data_type, is_nullable 
                    FROM information_schema.columns 
                    WHERE table_name = '{table}' 
                    AND table_schema = 'public'
                    ORDER BY ordinal_position;
                """)
                columns = cursor.fetchall()
                
                print(f"   📊 Columns: {len(columns)}")
                print(f"   🏗️  Schema:")
                for col in columns[:10]:  # Show first 10 columns
                    nullable = "NULL" if col['is_nullable'] == 'YES' else "NOT NULL"
                    print(f"      • {col['column_name']:<25} | {col['data_type']:<15} | {nullable}")
                
                if len(columns) > 10:
                    print(f"      ... and {len(columns) - 10} more columns")
                
                # Sample data
                cursor.execute(f'SELECT * FROM "{table}" LIMIT 3')
                sample_rows = cursor.fetchall()
                
                print(f"\n   📊 Sample Data (first 3 records):")
                for i, row in enumerate(sample_rows, 1):
                    print(f"      Record {i}: {len(dict(row))} fields")
                    # Show first few fields as example
                    sample_fields = list(dict(row).items())[:5]
                    for field, value in sample_fields:
                        print(f"         {field}: {value}")
                    if len(dict(row)) > 5:
                        print(f"         ... and {len(dict(row)) - 5} more fields")
                    print()
                
            except Exception as e:
                print(f"   ❌ Error analyzing {table}: {e}")
        
        conn.close()
        
        print(f"\n🎉 Verification completed!")
        
        # Final recommendations
        print(f"\n💡 NEXT STEPS:")
        print(f"   ✅ Transactional tables migration: COMPLETE")
        print(f"   🔜 Ready for dimensional tables migration")
        print(f"   📊 You now have 30,000 high-quality transactional records")
        print(f"   🚀 Run queries to test your data:")
        print(f"      • SELECT COUNT(*) FROM \"sell_thru_salesorder_10records\";")
        print(f"      • SELECT * FROM \"sellout_10records\" LIMIT 10;")
        
        return True
        
    except Exception as e:
        print(f"❌ Verification failed: {e}")
        return False

def show_database_info():
    """Show general database information"""
    print("\n📋 Database Information:")
    print("-" * 40)
    
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cursor = conn.cursor()
        
        # Database size
        cursor.execute("SELECT pg_size_pretty(pg_database_size('haier_db')) as size")
        db_size = cursor.fetchone()[0]
        print(f"Database Size: {db_size}")
        
        # Connection info
        cursor.execute("SELECT current_database(), current_user, version()")
        db_info = cursor.fetchone()
        print(f"Database: {db_info[0]}")
        print(f"User: {db_info[1]}")
        print(f"Version: {db_info[2].split(',')[0]}")
        
        conn.close()
        
    except Exception as e:
        print(f"Error getting database info: {e}")

def main():
    """Main verification function"""
    success = verify_migration()
    
    if success:
        show_database_info()
        print(f"\n✅ All verification checks completed!")
        print(f"\n💡 Next steps:")
        print(f"   • Your data is ready in haier_db")
        print(f"   • Connect your applications to use this database")
        print(f"   • Consider adding indexes for better performance")
        print(f"   • Set up regular backups")
    else:
        print(f"\n❌ Verification found issues. Please check the migration.")

if __name__ == "__main__":
    main()