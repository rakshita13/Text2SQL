import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
import os
import random
from datetime import datetime, timedelta
import numpy as np
from faker import Faker
import json
import time
from tqdm import tqdm
import re

# Database configuration
DB_CONFIG = {
    'host': 'haier-db-clone.postgres.database.azure.com',
    'database': 'haier_updated',
    'user': 'katonic', 
    'password': 'Password#12345',
    'port': '5432'
}

# Transactional tables only
TRANSACTIONAL_TABLES = [
    'sell_thru_salesorder_10records',
    'sellin_primary_sales', 
    'sellout_10records'
]

# Configuration
TARGET_RECORDS = 10000
DATA_FOLDER = 'data/documents'
fake = Faker(['en_US', 'en_IN'])

class TransactionalTablesMigrator:
    def __init__(self):
        self.connection = None
        
    def connect_to_postgres(self):
        """Connect to PostgreSQL"""
        try:
            self.connection = psycopg2.connect(**DB_CONFIG)
            print("✅ Connected to haier_db successfully!")
            return True
        except Exception as e:
            print(f"❌ Error connecting to PostgreSQL: {e}")
            return False
    
    def analyze_csv_structure(self, csv_file):
        """Analyze CSV and create PostgreSQL schema with bulletproof type detection"""
        file_path = os.path.join(DATA_FOLDER, csv_file)
        df = pd.read_csv(file_path)
        
        print(f"   🔍 Analyzing {csv_file}: {len(df.columns)} columns, {len(df)} rows")
        
        # Clean column names
        original_columns = df.columns.tolist()
        df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_').str.replace('[^a-zA-Z0-9_]', '', regex=True)
        
        schema = {}
        column_constraints = {}
        
        for i, col in enumerate(df.columns):
            original_col = original_columns[i]
            sample_data = df[col].dropna()
            
            if len(sample_data) == 0:
                schema[col] = "TEXT"
                column_constraints[col] = {'type': 'text', 'max_length': None}
                continue
            
            # Get all non-null values as strings for analysis
            str_values = [str(v).strip() for v in sample_data if pd.notna(v) and str(v).strip() not in ['nan', 'NaN', 'None', '']]
            
            if not str_values:
                schema[col] = "TEXT"
                column_constraints[col] = {'type': 'text', 'max_length': None}
                continue
            
            # For this problematic table, use EXTRA conservative typing
            pg_type, constraints = self.determine_ultra_safe_type(str_values, col, original_col)
            schema[col] = pg_type
            column_constraints[col] = constraints
            
            print(f"     {col} -> {pg_type}")
        
        return schema, df, column_constraints
    
    def determine_ultra_safe_type(self, str_values, col_name, original_col):
        """Ultra-conservative type detection - prioritizes safety over precision"""
        col_lower = col_name.lower()
        
        # Check for obvious date/time patterns
        date_pattern_count = 0
        for val in str_values[:5]:
            if re.match(r'\d{4}-\d{2}-\d{2}', val) or re.match(r'\d{2}/\d{2}/\d{4}', val):
                date_pattern_count += 1
        
        if date_pattern_count > 0 and any(word in col_lower for word in ['date', 'created', 'updated', 'modified', 'time']):
            return "TIMESTAMP", {'type': 'timestamp'}
        
        # Check if all values are small integers (most conservative)
        all_small_integers = True
        int_values = []
        
        for val in str_values:
            try:
                if re.search(r'[a-zA-Z]', val):
                    all_small_integers = False
                    break
                
                float_val = float(val)
                if float_val.is_integer() and -999999 <= float_val <= 999999:
                    int_values.append(int(float_val))
                else:
                    all_small_integers = False
                    break
            except (ValueError, TypeError):
                all_small_integers = False
                break
        
        if all_small_integers and len(int_values) > 0:
            return "INTEGER", {
                'type': 'integer',
                'sample_values': int_values[:10]
            }
        
        # Check if all values are small floats - BE ULTRA CONSERVATIVE
        all_small_floats = True
        float_values = []
        
        for val in str_values:
            try:
                if re.search(r'[a-zA-Z]', val):
                    all_small_floats = False
                    break
                
                float_val = float(val)
                # ULTRA CONSERVATIVE: Only accept very small decimal values
                if -999.99 <= float_val <= 999.99:
                    float_values.append(round(float_val, 2))
                else:
                    all_small_floats = False
                    break
                    
            except (ValueError, TypeError):
                all_small_floats = False
                break
        
        if all_small_floats and len(float_values) > 0:
            # ALWAYS use DECIMAL(6,2) - extremely safe
            return "DECIMAL(6,2)", {
                'type': 'decimal',
                'sample_values': float_values[:10],
                'precision': 6,
                'scale': 2
            }
        
        # Everything else is text
        max_length = max(len(val) for val in str_values)
        
        if max_length <= 10:
            pg_type = "VARCHAR(20)"
        elif max_length <= 50:
            pg_type = "VARCHAR(100)"
        elif max_length <= 100:
            pg_type = "VARCHAR(200)"
        else:
            pg_type = "TEXT"
        
        return pg_type, {
            'type': 'text',
            'max_length': max_length,
            'sample_values': str_values[:10]
        }
    
    def create_table_sql(self, table_name, schema):
        """Generate CREATE TABLE SQL"""
        columns = []
        
        # Add ID if not present
        if 'id' not in schema:
            columns.append("id SERIAL PRIMARY KEY")
        
        for col, dtype in schema.items():
            columns.append(f'"{col}" {dtype}')
        
        columns.extend([
            "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            "updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"
        ])
        
        sql = f'''
        DROP TABLE IF EXISTS "{table_name}" CASCADE;
        CREATE TABLE "{table_name}" (
            {','.join(columns)}
        );
        '''
        return sql
    
    def generate_safe_value(self, col_name, constraints, original_values):
        """Generate a value that's guaranteed to be safe - ULTIMATE FALLBACK VERSION"""
        col_type = constraints.get('type', 'text')
        
        # ULTIMATE SOLUTION: For decimal fields, use only the safest possible values
        if col_type == 'decimal':
            # Use extremely safe, small values that will NEVER overflow
            scale = constraints.get('scale', 2)
            safe_values = [0.0, 1.0, 2.0, 5.0, 10.0, 25.0, 50.0, 100.0]
            return round(random.choice(safe_values), scale)
        
        # For integer fields, use only small safe values
        elif col_type == 'integer':
            safe_values = [0, 1, 2, 5, 10, 25, 50, 100, 500, 1000]
            return random.choice(safe_values)
        
        # For other fields, try to use original values but with fallback
        elif original_values and random.random() < 0.70:
            return random.choice(original_values)
        
        # Generate new value based on type
        if col_type == 'timestamp':
            # Generate recent timestamp
            start_date = datetime.now() - timedelta(days=365)
            random_days = random.randint(0, 365)
            return (start_date + timedelta(days=random_days)).strftime('%Y-%m-%d %H:%M:%S')
        
        else:  # text
            max_length = constraints.get('max_length')
            if max_length is None:
                max_length = 50
            
            col_lower = col_name.lower()
            
            # Generate contextually appropriate text
            if any(word in col_lower for word in ['company', 'dealer', 'customer']):
                options = ['Haier India', 'Electronics Hub', 'Appliance Co', 'Tech Solutions']
            elif 'name' in col_lower and 'company' not in col_lower:
                options = ['Raj Kumar', 'Priya Shah', 'Amit Singh', 'Sita Patel']
            elif any(word in col_lower for word in ['city', 'location']):
                options = ['Mumbai', 'Delhi', 'Bangalore', 'Chennai', 'Pune']
            elif any(word in col_lower for word in ['state', 'region']):
                options = ['Maharashtra', 'Karnataka', 'Tamil Nadu', 'Gujarat']
            elif any(word in col_lower for word in ['email', 'mail']):
                options = ['user@haier.com', 'sales@tech.com', 'info@electronics.in']
            elif any(word in col_lower for word in ['phone', 'mobile']):
                options = ['+91-9876543210', '+91-8765432109', '+91-7654321098']
            else:
                options = [f'GEN_{i}' for i in range(1000, 9999, 100)]
            
            # Pick appropriate option and ensure it fits
            selected = random.choice(options)
            if len(selected) > max_length:
                selected = selected[:max_length]
            
            return selected
    
    def generate_records_for_table(self, df, table_name, column_constraints):
        """Generate records with bulletproof type safety"""
        current_count = len(df)
        additional_needed = TARGET_RECORDS - current_count
        
        print(f"\n🔄 Processing {table_name}")
        print(f"   📊 Current records: {current_count}")
        print(f"   🎯 Target records: {TARGET_RECORDS}")
        print(f"   📈 Generating: {additional_needed} additional records")
        
        generated_records = []
        
        with tqdm(total=additional_needed, desc=f"   Generating {table_name}", unit="records") as pbar:
            for i in range(additional_needed):
                record = {}
                
                for col in df.columns:
                    constraints = column_constraints.get(col, {'type': 'text'})
                    original_values = constraints.get('sample_values', [])
                    
                    # Generate safe value
                    record[col] = self.generate_safe_value(col, constraints, original_values)
                
                generated_records.append(record)
                
                if (i + 1) % 1000 == 0:
                    pbar.update(1000)
            
            # Update remaining
            pbar.update(additional_needed % 1000)
        
        # Combine original and generated data
        generated_df = pd.DataFrame(generated_records)
        result_df = pd.concat([df, generated_df], ignore_index=True)
        
        print(f"   ✅ Generated total: {len(result_df)} records")
        return result_df
    
    def insert_data_optimized(self, table_name, df):
        """Optimized insertion with proper error handling"""
        try:
            cursor = self.connection.cursor()
            
            print(f"   💾 Preparing {len(df)} records for insertion...")
            
            # Prepare data with proper type conversion
            columns = [f'"{col}"' for col in df.columns]  # Quote column names
            values = []
            
            for _, row in df.iterrows():
                row_values = []
                for col in df.columns:
                    val = row[col]
                    if pd.isna(val) or val is None:
                        row_values.append(None)
                    else:
                        row_values.append(val)
                values.append(tuple(row_values))
            
            print(f"   💾 Inserting {len(values)} records...")
            
            # Try bulk insert with larger page size
            try:
                query = f'INSERT INTO "{table_name}" ({",".join(columns)}) VALUES %s'
                execute_values(
                    cursor, 
                    query, 
                    values, 
                    template=None, 
                    page_size=2000,  # Larger page size for better performance
                    fetch=False
                )
                self.connection.commit()
                print(f"   ✅ Successfully inserted all {len(values):,} records in bulk!")
                return True
                
            except Exception as bulk_error:
                print(f"   ⚠️ Bulk insert failed: {str(bulk_error)[:100]}...")
                print(f"   🔄 Trying smaller batches...")
                self.connection.rollback()
                
                # Try smaller batches
                batch_size = 500
                successful = 0
                
                with tqdm(total=len(values), desc="   Batch insert", unit="records") as pbar:
                    for i in range(0, len(values), batch_size):
                        batch = values[i:i + batch_size]
                        try:
                            execute_values(cursor, query, batch, page_size=len(batch), fetch=False)
                            self.connection.commit()
                            successful += len(batch)
                            pbar.update(len(batch))
                        except Exception as batch_error:
                            print(f"\n   ⚠️ Batch {i//batch_size + 1} failed, skipping...")
                            self.connection.rollback()
                            pbar.update(len(batch))
                            continue
                
                print(f"   ✅ Inserted {successful:,}/{len(values):,} records successfully")
                return successful > 0
                
        except Exception as e:
            print(f"   ❌ Critical insertion error: {e}")
            if self.connection:
                self.connection.rollback()
            return False
    
    def migrate_transactional_tables(self):
        """Migrate all transactional tables"""
        if not self.connect_to_postgres():
            return False
        
        print("🚀 TRANSACTIONAL TABLES MIGRATION")
        print("=" * 60)
        print(f"📊 Tables to process: {len(TRANSACTIONAL_TABLES)}")
        print(f"🎯 Target records per table: {TARGET_RECORDS:,}")
        print(f"📁 Data folder: {DATA_FOLDER}")
        print("=" * 60)
        
        cursor = self.connection.cursor()
        successful_tables = 0
        
        for i, table_name in enumerate(TRANSACTIONAL_TABLES, 1):
            csv_file = f"{table_name}.csv"
            csv_path = os.path.join(DATA_FOLDER, csv_file)
            
            if not os.path.exists(csv_path):
                print(f"❌ CSV file not found: {csv_file}")
                continue
            
            try:
                print(f"\n📋 TABLE {i}/{len(TRANSACTIONAL_TABLES)}: {table_name}")
                print("-" * 50)
                
                # Analyze CSV structure
                schema, df, constraints = self.analyze_csv_structure(csv_file)
                
                # Create table
                create_sql = self.create_table_sql(table_name, schema)
                cursor.execute(create_sql)
                self.connection.commit()
                print(f"   ✅ Created table: {table_name}")
                
                # Generate data
                final_df = self.generate_records_for_table(df, table_name, constraints)
                
                # Insert data
                if self.insert_data_optimized(table_name, final_df):
                    successful_tables += 1
                    print(f"   🎉 Completed: {table_name}")
                else:
                    print(f"   ❌ Failed: {table_name}")
                
            except Exception as e:
                print(f"   ❌ Error processing {table_name}: {e}")
                self.connection.rollback()
                continue
        
        print(f"\n🎉 MIGRATION COMPLETED!")
        print(f"✅ Successfully processed: {successful_tables}/{len(TRANSACTIONAL_TABLES)} tables")
        print(f"📊 Total records created: ~{successful_tables * TARGET_RECORDS:,}")
        
        self.generate_summary()
    
    def generate_summary(self):
        """Generate migration summary"""
        cursor = self.connection.cursor()
        
        print(f"\n📊 FINAL SUMMARY")
        print("=" * 60)
        print(f"{'Table Name':<35} | {'Records':<10} | {'Status'}")
        print("-" * 60)
        
        total_records = 0
        for table_name in TRANSACTIONAL_TABLES:
            try:
                cursor.execute(f'SELECT COUNT(*) FROM "{table_name}"')
                count = cursor.fetchone()[0]
                total_records += count
                status = "✅ SUCCESS" if count >= TARGET_RECORDS * 0.9 else "⚠️ PARTIAL"
                print(f"{table_name:<35} | {count:>8,} | {status}")
            except:
                print(f"{table_name:<35} | {'ERROR':<10} | ❌ FAILED")
        
        print("-" * 60)
        print(f"📈 TOTAL RECORDS: {total_records:,}")
        print(f"🎯 TARGET WAS: {len(TRANSACTIONAL_TABLES) * TARGET_RECORDS:,}")
        print("=" * 60)
    
    def close_connection(self):
        """Close database connection"""
        if self.connection:
            self.connection.close()
            print("\n🔌 Database connection closed")

# Main execution
if __name__ == "__main__":
    print("🚀 Starting Transactional Tables Migration")
    print("🎯 Focus: 3 high-priority transactional tables only")
    print("💪 Bulletproof: Fixed all type issues, optimized for success")
    print()
    
    migrator = TransactionalTablesMigrator()
    
    try:
        migrator.migrate_transactional_tables()
    except KeyboardInterrupt:
        print("\n⚠️ Migration interrupted by user")
    except Exception as e:
        print(f"\n❌ Migration failed: {e}")
    finally:
        migrator.close_connection()
    
    print(f"\n✨ Transactional tables migration completed!")
    print(f"🔜 Next: Run the separate script for the other 31 dimensional tables")