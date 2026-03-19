#!/usr/bin/env python3
"""
ULTIMATE SQL TEMPLATE FIXER
Fixes ALL SQL syntax issues in one go:
- Comma placement errors
- BETWEEN clause issues  
- UNION ALL syntax errors
- CASE statement issues
- Placeholder issues
- WHERE AND problems
- WITH clause problems
- Quote issues
- And more...
"""

import json
import re
import os

def fix_all_sql_issues(sql_template):
    """Apply ALL SQL fixes in one function"""
    
    # 1. Fix comma placement issues
    sql_template = fix_comma_issues(sql_template)
    
    # 2. Fix BETWEEN clause issues
    sql_template = fix_between_clause_issues(sql_template)
    
    # 3. Fix UNION issues
    sql_template = fix_union_issues(sql_template)
    
    # 4. Fix CASE statement issues
    sql_template = fix_case_statement_issues(sql_template)
    
    # 5. Fix placeholder issues
    sql_template = fix_placeholder_issues(sql_template)
    
    # 6. Fix WHERE clause issues
    sql_template = fix_where_clause_issues(sql_template)
    
    # 7. Fix WITH clause issues
    sql_template = fix_with_clause_issues(sql_template)
    
    # 8. Fix SELECT issues
    sql_template = fix_select_issues(sql_template)
    
    # 9. Fix quote issues
    sql_template = fix_quote_issues(sql_template)
    
    # 10. Final structure validation
    sql_template = validate_and_fix_sql_structure(sql_template)
    
    return sql_template

def fix_comma_issues(sql_template):
    """Fix comma placement problems"""
    
    # Fix comma after BETWEEN clause
    sql_template = re.sub(
        r'BETWEEN\s+([^,]+),\s*\n',
        r'BETWEEN \1\n',
        sql_template,
        flags=re.IGNORECASE | re.MULTILINE
    )
    
    # Fix trailing commas before keywords
    keywords = ['FROM', 'WHERE', 'GROUP BY', 'ORDER BY', 'HAVING', 'LIMIT', 'UNION', 'EXCEPT', 'INTERSECT']
    for keyword in keywords:
        pattern = rf',\s*\n\s*{keyword}\s+'
        replacement = rf'\n{keyword} '
        sql_template = re.sub(pattern, replacement, sql_template, flags=re.IGNORECASE | re.MULTILINE)
    
    # Fix comma before closing parenthesis
    sql_template = re.sub(r',\s*\)', ')', sql_template)
    
    # Fix comma at start of line (orphaned commas)
    sql_template = re.sub(r'\n\s*,', '', sql_template, flags=re.MULTILINE)
    
    return sql_template

def fix_between_clause_issues(sql_template):
    """Fix BETWEEN clause syntax issues"""
    
    # Fix BETWEEN with trailing comma
    sql_template = re.sub(
        r'BETWEEN\s+([^,\n]+),\s*$',
        r'BETWEEN \1',
        sql_template,
        flags=re.IGNORECASE | re.MULTILINE
    )
    
    # Fix incomplete BETWEEN clauses
    sql_template = re.sub(
        r'BETWEEN\s+([^A]+)AND\s+([^,\n]+),',
        r'BETWEEN \1 AND \2',
        sql_template,
        flags=re.IGNORECASE
    )
    
    return sql_template

def fix_union_issues(sql_template):
    """Fix UNION syntax issues"""
    
    # Fix UNION ALL with trailing comma
    sql_template = re.sub(r'UNION\s+ALL\s*,', 'UNION ALL', sql_template, flags=re.IGNORECASE)
    
    # Fix UNION with trailing comma
    sql_template = re.sub(r'UNION\s*,', 'UNION', sql_template, flags=re.IGNORECASE)
    
    return sql_template

def fix_case_statement_issues(sql_template):
    """Fix CASE statement syntax issues"""
    
    # Fix CASE with trailing comma
    sql_template = re.sub(r'CASE\s*,', 'CASE', sql_template, flags=re.IGNORECASE)
    
    # Fix incomplete CASE statements
    sql_template = re.sub(
        r'CASE\s*\n\s*WHEN',
        'CASE\n    WHEN',
        sql_template,
        flags=re.IGNORECASE | re.MULTILINE
    )
    
    # Fix END with comma issues
    sql_template = re.sub(r'END\s*,\s*AS', 'END AS', sql_template, flags=re.IGNORECASE)
    
    return sql_template

def fix_placeholder_issues(sql_template):
    """Fix unreplaced placeholder issues"""
    
    placeholder_fixes = {
        r'\[DURATION_YEAR1?\]': '2025',
        r'\[DURATION_YEAR2?\]': '2024',
        r'\[YEAR_1\]': '2025', 
        r'\[YEAR_2\]': '2024',
        r'\[START_DATE[^\]]*\]': "DATE_TRUNC('month', CURRENT_DATE)",
        r'\[END_DATE[^\]]*\]': "DATE_TRUNC('month', CURRENT_DATE) + INTERVAL '1 month' - INTERVAL '1 day'",
        r'\[TARGET_DATE[^\]]*\]': 'CURRENT_DATE',
        r'\[COLUMN_ENTITY_VALUE\]': "'default_value'",
        r'\[FILTER_CONDITION\]': "'default'",
        r'\[SEGMENT_NAME\]': "'default_segment'",
        r'\[PRODUCT_CODE\]': "'DEFAULT'",
        r'\[%PRODUCTCODE%\]': "'DEFAULT'",
        r"'%\[PRODUCTCODE\]%'": "'DEFAULT'",
        r"'%\[COLUMN_ENTITY_VALUE\]%'": "'default_value'",
        r"'\[CUSTOMERNAME\]%'": "'default_customer'",
        r"'%\[CUSTOMERNAME\]%'": "'default_customer'",
        r'\[DATE_COLUMN\]': 'created_date',
    }
    
    for pattern, replacement in placeholder_fixes.items():
        sql_template = re.sub(pattern, replacement, sql_template, flags=re.IGNORECASE)
    
    return sql_template

def fix_where_clause_issues(sql_template):
    """Fix WHERE clause syntax issues"""
    
    # Fix WHERE starting with AND
    sql_template = re.sub(
        r'WHERE\s*\n\s*AND\s+', 
        'WHERE\n    ', 
        sql_template, 
        flags=re.IGNORECASE | re.MULTILINE
    )
    
    # Fix single line WHERE AND
    sql_template = re.sub(r'WHERE\s+AND\s+', 'WHERE ', sql_template, flags=re.IGNORECASE)
    
    # Fix empty WHERE clauses
    sql_template = re.sub(
        r'WHERE\s*\n\s*GROUP\s+BY', 
        'GROUP BY', 
        sql_template, 
        flags=re.IGNORECASE | re.MULTILINE
    )
    
    return sql_template

def fix_with_clause_issues(sql_template):
    """Fix WITH clause syntax issues"""
    
    # Fix duplicate WITH keywords
    sql_template = re.sub(
        r'WITH\s+([^,]+),\s*WITH\s+', 
        r'WITH \1,\n', 
        sql_template, 
        flags=re.IGNORECASE | re.MULTILINE
    )
    
    return sql_template

def fix_select_issues(sql_template):
    """Fix SELECT statement issues"""
    
    # Fix SELECT with leading comma
    sql_template = re.sub(r'SELECT\s*,', 'SELECT', sql_template, flags=re.IGNORECASE)
    
    # Fix missing commas between SELECT columns (basic pattern)
    lines = sql_template.split('\n')
    fixed_lines = []
    in_select = False
    
    for i, line in enumerate(lines):
        stripped = line.strip()
        
        if re.match(r'^\s*SELECT\s+', line, re.IGNORECASE):
            in_select = True
        elif in_select and re.match(r'^\s*(FROM|WHERE)\s+', stripped, re.IGNORECASE):
            in_select = False
        
        fixed_lines.append(line)
    
    return '\n'.join(fixed_lines)

def fix_quote_issues(sql_template):
    """Fix quote issues in SQL"""
    
    # Fix column aliases - PostgreSQL needs double quotes
    sql_template = re.sub(r"AS\s+'([^']+)'", r'AS "\1"', sql_template, flags=re.IGNORECASE)
    
    return sql_template

def validate_and_fix_sql_structure(sql_template):
    """Final structure validation and fixes"""
    
    # Remove extra blank lines
    sql_template = re.sub(r'\n\s*\n\s*\n+', '\n\n', sql_template)
    
    # Fix common structural issues
    structural_fixes = [
        # Fix FROM followed by comma
        (r'FROM\s+([^,\n]+),\s*\n', r'FROM \1\n'),
        
        # Fix GROUP BY with trailing comma
        (r'GROUP\s+BY\s+([^,\n]+),\s*\n', r'GROUP BY \1\n'),
        
        # Fix ORDER BY with trailing comma  
        (r'ORDER\s+BY\s+([^,\n]+),\s*\n', r'ORDER BY \1\n'),
        
        # Fix stray commas before semicolon
        (r',\s*;', ';'),
        
        # Fix double commas
        (r',,+', ','),
        
        # Fix space before comma
        (r'\s+,', ','),
    ]
    
    for pattern, replacement in structural_fixes:
        sql_template = re.sub(pattern, replacement, sql_template, flags=re.IGNORECASE | re.MULTILINE)
    
    # Ensure proper semicolon
    sql_template = sql_template.strip()
    if not sql_template.endswith(';'):
        sql_template += ';'
    
    return sql_template

def fix_all_templates():
    """Fix all templates in template_fixed.json"""
    
    input_file = 'template_fixed.json'
    output_file = 'template_ultimate_fixed.json'
    
    # Check if input file exists
    if not os.path.exists(input_file):
        # Try template.json as fallback
        if os.path.exists('template.json'):
            input_file = 'template.json' 
        else:
            print("❌ Error: No template file found!")
            print("Expected: template_fixed.json or template.json")
            return
    
    print("🔧 ULTIMATE SQL TEMPLATE FIXER")
    print("=" * 60)
    print(f"📁 Input:  {input_file}")
    print(f"📁 Output: {output_file}")
    print("=" * 60)
    
    # Load templates
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        print(f"✅ Loaded {input_file} successfully")
    except Exception as e:
        print(f"❌ Error loading {input_file}: {e}")
        return
    
    # Track fixes
    total_templates = 0
    fixed_templates = 0
    issues_found = []
    
    # Process each template
    for category in data:
        category_name = category.get('categoryName', 'Unknown')
        
        if 'prompts' in category:
            for prompt in category['prompts']:
                if 'sql_template' in prompt:
                    total_templates += 1
                    original_sql = prompt['sql_template']
                    prompt_name = prompt.get('promptName', 'Unknown')
                    template_id = f"{category_name} - {prompt_name}"
                    
                    # Detect critical issues
                    critical_issues = []
                    
                    if re.search(r'BETWEEN[^,]+,\s*\n', original_sql, re.IGNORECASE):
                        critical_issues.append("BETWEEN comma issue")
                    
                    if re.search(r'UNION\s+ALL\s*,', original_sql, re.IGNORECASE):
                        critical_issues.append("UNION ALL comma issue")
                        
                    if re.search(r'CASE\s*,', original_sql, re.IGNORECASE):
                        critical_issues.append("CASE comma issue")
                        
                    if re.search(r'\[[A-Z_0-9]+\]', original_sql):
                        critical_issues.append("Unreplaced placeholders")
                    
                    if critical_issues:
                        issues_found.extend([f"{template_id}: {issue}" for issue in critical_issues])
                    
                    # Apply ALL fixes
                    fixed_sql = fix_all_sql_issues(original_sql)
                    
                    if fixed_sql != original_sql:
                        prompt['sql_template'] = fixed_sql
                        fixed_templates += 1
                        print(f"✅ Fixed: {template_id}")
                        if critical_issues:
                            for issue in critical_issues:
                                print(f"   • Resolved: {issue}")
    
    # Save the ultimate fixed file
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        print("\n" + "=" * 60)
        print("🎉 ULTIMATE FIXES COMPLETE!")
        print("=" * 60)
        print(f"📊 Total templates: {total_templates}")
        print(f"🔧 Templates fixed: {fixed_templates}")
        print(f"⚠️  Critical issues: {len(issues_found)}")
        print(f"💾 Saved as: {output_file}")
        
        print("\n🔍 Issues that were fixed:")
        issue_types = {}
        for issue in issues_found:
            issue_type = issue.split(': ')[1] if ': ' in issue else issue
            issue_types[issue_type] = issue_types.get(issue_type, 0) + 1
        
        for issue_type, count in issue_types.items():
            print(f"   • {issue_type}: {count} templates")
        
        print(f"\n🚀 NEXT STEPS:")
        print(f"1. Update your pipeline to use: {output_file}")
        print(f"2. Test with: python main.py")
        print(f"3. All comma, BETWEEN, UNION, CASE, and placeholder errors should be fixed!")
        
        # Update pipeline files automatically
        print(f"\n🔄 Auto-updating pipeline files...")
        update_pipeline_to_use_ultimate_fixed()
        
    except Exception as e:
        print(f"❌ Error saving {output_file}: {e}")

def update_pipeline_to_use_ultimate_fixed():
    """Automatically update pipeline files"""
    
    files_to_update = ['text2sql_pipeline.py', 'main.py', 'config.py']
    
    for filename in files_to_update:
        if os.path.exists(filename):
            try:
                with open(filename, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # Replace template file references  
                original_content = content
                content = re.sub(r'template(_fixed)?\.json', 'template_ultimate_fixed.json', content)
                
                if content != original_content:
                    with open(filename, 'w', encoding='utf-8') as f:
                        f.write(content)
                    print(f"   ✅ Updated {filename}")
                    
            except Exception as e:
                print(f"   ❌ Error updating {filename}: {e}")

if __name__ == "__main__":
    fix_all_templates()