#!/usr/bin/env python3
"""
File Verification Script
Check your CSV files and identify transactional tables
"""

import os
import pandas as pd

def check_csv_files():
    """Check all CSV files in data/documents folder"""
    
    data_path = 'data/documents'
    
    if not os.path.exists(data_path):
        print(f"❌ Directory '{data_path}' not found!")
        return False
    
    csv_files = [f for f in os.listdir(data_path) if f.endswith('.csv')]
    
    if len(csv_files) == 0:
        print(f"❌ No CSV files found in '{data_path}'!")
        return False
    
    print(f"📁 Found {len(csv_files)} CSV files in {data_path}:")
    print("=" * 80)
    
    # Expected transactional tables
    expected_transactional = [
        'sell_thru_salesorder_10records',
        'sellin_primary_ytd_10records', 
        'sellout_10records'
    ]
    
    found_transactional = []
    other_files = []
    
    # Categorize files
    for file in sorted(csv_files):
        table_name = file.replace('.csv', '')
        
        # Check file size and preview
        file_path = os.path.join(data_path, file)
        try:
            df = pd.read_csv(file_path)
            record_count = len(df)
            columns = list(df.columns)
            
            is_transactional = table_name in expected_transactional
            
            if is_transactional:
                status = "🔄 TRANSACTIONAL"
                found_transactional.append(file)
            else:
                status = "📋 DIMENSIONAL"
                other_files.append(file)
            
            print(f"{status:<20} | {file:<40} | {record_count:>3} records | {len(columns):>2} cols")
            
        except Exception as e:
            print(f"❌ ERROR          | {file:<40} | Cannot read: {e}")
    
    print("=" * 80)
    
    # Summary
    print(f"\n📊 SUMMARY:")
    print(f"   Total files: {len(csv_files)}")
    print(f"   Transactional tables found: {len(found_transactional)}/3")
    print(f"   Other tables: {len(other_files)}")
    
    # Check for missing transactional tables
    missing_transactional = []
    for expected in expected_transactional:
        expected_file = f"{expected}.csv"
        if expected_file not in csv_files:
            missing_transactional.append(expected_file)
    
    if missing_transactional:
        print(f"\n⚠️  MISSING TRANSACTIONAL TABLES:")
        for missing in missing_transactional:
            print(f"   ❌ {missing}")
        
        print(f"\n🔍 SEARCHING FOR SIMILAR NAMES:")
        # Try to find files with similar names
        for missing in missing_transactional:
            base_name = missing.replace('.csv', '').replace('_10records', '')
            print(f"\n   Looking for files similar to '{base_name}':")
            
            similar_files = []
            for file in csv_files:
                if any(word in file.lower() for word in base_name.split('_')):
                    similar_files.append(file)
            
            if similar_files:
                for similar in similar_files:
                    print(f"      📄 {similar}")
            else:
                print(f"      ❌ No similar files found")
    else:
        print(f"\n✅ All expected transactional tables found!")
    
    print(f"\n💡 EXPECTED TRANSACTIONAL TABLE NAMES:")
    for expected in expected_transactional:
        found_status = "✅" if f"{expected}.csv" in csv_files else "❌"
        print(f"   {found_status} {expected}.csv")
    
    return len(missing_transactional) == 0

def show_file_contents(filename):
    """Show first few rows of a specific file"""
    file_path = os.path.join('data/documents', filename)
    
    if not os.path.exists(file_path):
        print(f"❌ File not found: {filename}")
        return
    
    try:
        df = pd.read_csv(file_path)
        print(f"\n📄 File: {filename}")
        print(f"   Records: {len(df)}")
        print(f"   Columns: {len(df.columns)}")
        print(f"\n📋 Column Names:")
        for i, col in enumerate(df.columns, 1):
            print(f"   {i:2d}. {col}")
        
        print(f"\n📊 Sample Data (first 3 rows):")
        print(df.head(3).to_string(index=False))
        
    except Exception as e:
        print(f"❌ Error reading {filename}: {e}")

def main():
    """Main function"""
    print("🔍 CSV File Verification Tool")
    print("=" * 50)
    
    success = check_csv_files()
    
    if not success:
        print(f"\n❌ Issues found with your CSV files.")
        print(f"   Please check the file names and ensure they match exactly:")
        print(f"   - sell_thru_salesorder_10records.csv")
        print(f"   - sellin_primary_ytd_10records.csv") 
        print(f"   - sellout_10records.csv")
    
    # Interactive mode to inspect files
    while True:
        print(f"\n" + "="*50)
        filename = input("Enter filename to inspect (or 'quit' to exit): ").strip()
        
        if filename.lower() in ['quit', 'exit', 'q']:
            break
        
        if not filename.endswith('.csv'):
            filename += '.csv'
        
        show_file_contents(filename)

if __name__ == "__main__":
    main()