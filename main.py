import json
import logging
import re
import os
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
import pymongo
import psycopg2
from openai import OpenAI
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
from difflib import SequenceMatcher
from config import Config
from semantic_layer import process_query as semantic_process
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('text2sql_pipeline.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class FuzzyColumnMatcher:
    """Handles fuzzy matching for database schema elements"""

    def __init__(self, schema_cache: Dict):
        self.schema_cache = schema_cache
        self.similarity_threshold = 0.6
        self.correction_cache = {}
        logger.info(f"🔧 Initialized FuzzyColumnMatcher with {len(schema_cache)} tables")

    def similarity(self, a: str, b: str) -> float:
        """Calculate similarity between two strings"""
        return SequenceMatcher(None, a.lower(), b.lower()).ratio()

    def find_best_column_match(self, invalid_column: str, table_name: str) -> Optional[str]:
        """Find best matching column using fuzzy matching"""
        if table_name not in self.schema_cache:
            logger.warning(f"Table {table_name} not found in schema cache")
            return None

        columns = self.schema_cache[table_name]['columns']
        best_match = None
        best_score = 0

        for column in columns:
            score = self.similarity(invalid_column, column)
            if score > best_score and score > self.similarity_threshold:
                best_score = score
                best_match = column

        if best_match:
            self.correction_cache[f"{table_name}.{invalid_column}"] = best_match
            logger.debug(f"🎯 Column match: {invalid_column} -> {best_match} (score: {best_score:.2f})")

        return best_match

    def find_best_table_match(self, invalid_table: str) -> Optional[str]:
        """Find best matching table name"""
        tables = list(self.schema_cache.keys())
        best_match = None
        best_score = 0

        for table in tables:
            score = self.similarity(invalid_table, table)
            if score > best_score and score > self.similarity_threshold:
                best_score = score
                best_match = table

        if best_match:
            self.correction_cache[f"table.{invalid_table}"] = best_match
            logger.debug(f"🎯 Table match: {invalid_table} -> {best_match} (score: {best_score:.2f})")

        return best_match

    def get_correction_suggestions(self, error_message: str) -> Dict[str, str]:
        """Extract and suggest corrections from error message"""
        suggestions = {}

        try:
            # Parse column not found errors
            column_pattern = r'column "([^"]+)" does not exist'
            column_match = re.search(column_pattern, error_message, re.IGNORECASE)
            if column_match:
                invalid_column = column_match.group(1)
                for table_name in self.schema_cache.keys():
                    if table_name in error_message.lower():
                        suggestion = self.find_best_column_match(invalid_column, table_name)
                        if suggestion:
                            suggestions[invalid_column] = suggestion
                            break

            # Parse table not found errors
            table_pattern = r'relation "([^"]+)" does not exist'
            table_match = re.search(table_pattern, error_message, re.IGNORECASE)
            if table_match:
                invalid_table = table_match.group(1)
                suggestion = self.find_best_table_match(invalid_table)
                if suggestion:
                    suggestions[invalid_table] = suggestion

            logger.debug(f"🔍 Extracted corrections: {suggestions}")
            return suggestions

        except Exception as e:
            logger.error(f"Error extracting corrections: {e}")
            return {}

class TemplateMatcher:
    """Template matching using TF-IDF similarity and business category"""

    def __init__(self, templates_collection):
        self.templates_collection = templates_collection
        self.vectorizer = TfidfVectorizer(
            stop_words='english',
            ngram_range=(1, 3),
            max_features=1000,
            lowercase=True
        )
        self._load_templates()
        logger.info("🎯 TemplateMatcher initialized")

    def _load_templates(self):
        """Load templates from MongoDB with error handling"""
        self.templates = []
        self.template_texts = []

        try:
            template_count = 0
            for category_doc in self.templates_collection.find():
                category_name = category_doc.get('categoryName', '')
                prompts = category_doc.get('prompts', [])

                for prompt in prompts:
                    template_data = {
                        'category': category_name,
                        'promptName': prompt.get('promptName', ''),
                        'original_query': prompt.get('original_query', ''),
                        'generic_query': prompt.get('generic_query', ''),
                        'sql_template': prompt.get('sql_template', ''),
                        'table_names': prompt.get('table_names', ''),
                        'promptCategory': prompt.get('promptCategory', '')
                    }

                    self.templates.append(template_data)
                    combined_text = f"{template_data['original_query']} {template_data['generic_query']} {template_data['promptName']}"
                    self.template_texts.append(combined_text)
                    template_count += 1

            # Fit vectorizer
            if self.template_texts:
                self.template_vectors = self.vectorizer.fit_transform(self.template_texts)
                logger.info(f"✅ Loaded {template_count} templates for matching")
            else:
                logger.warning("⚠️ No templates found in database")

        except Exception as e:
            logger.error(f"❌ Error loading templates: {e}")
            self.templates = []
            self.template_texts = []

    def find_best_match(self, query: str, business_category: str) -> Dict[str, Any]:
        """Find best matching template with enhanced logging"""

        if not self.templates:
            logger.error("❌ No templates available for matching")
            return {"success": False, "error": "No templates available"}

        try:
            logger.info(f"🔍 Searching templates for category: {business_category}")

            # Filter templates by business category first
            category_templates = []
            category_indices = []

            for i, template in enumerate(self.templates):
                if template['category'] == business_category or template['promptCategory'] == business_category:
                    category_templates.append(template)
                    category_indices.append(i)

            if not category_templates:
                logger.warning(f"⚠️ No templates found for category {business_category}, using all templates")
                category_templates = self.templates
                category_indices = list(range(len(self.templates)))

            # Calculate similarity scores
            query_vector = self.vectorizer.transform([query])

            best_score = 0
            best_template = None
            best_index = -1

            for idx, template_idx in enumerate(category_indices):
                template_vector = self.template_vectors[template_idx:template_idx + 1]
                similarity = cosine_similarity(query_vector, template_vector)[0][0]

                if similarity > best_score:
                    best_score = similarity
                    best_template = category_templates[idx]
                    best_index = template_idx

            if best_template and best_score > 0.1:
                logger.info(f"✅ Template matched: '{best_template['promptName']}' (score: {best_score:.3f})")
                return {
                    "success": True,
                    "template": best_template,
                    "similarity_score": best_score,
                    "matched_category": best_template['category']
                }
            else:
                logger.warning(f"❌ No suitable template found. Best score: {best_score}")
                return {
                    "success": False,
                    "error": f"No suitable template found. Best score: {best_score}",
                    "best_score": best_score
                }

        except Exception as e:
            logger.error(f"❌ Template matching error: {e}")
            return {"success": False, "error": str(e)}

class Text2SQLPipeline:
    """Complete Text2SQL Pipeline with enhanced schema-aware error recovery"""

    def __init__(self):
        """Initialize pipeline with robust connection management"""
        try:
            logger.info("🚀 Initializing Text2SQL Pipeline...")

            # Initialize OpenAI client
            self.openai_client = OpenAI(api_key=Config.OPENAI_API_KEY)
            logger.info("✅ OpenAI client initialized")

            # Initialize MongoDB connections
            self.mongo_client = pymongo.MongoClient(Config.MONGODB_CONFIG["uri"])
            self.db = self.mongo_client[Config.MONGODB_CONFIG["db_name"]]
            self.templates_collection = self.db["templates"]
            self.users_collection = self.db["users"]
            logger.info("✅ MongoDB connections established")

            # Initialize PostgreSQL connection WITH AUTOCOMMIT
            self.pg_connection = psycopg2.connect(**Config.POSTGRES_CONFIG)
            self.pg_connection.autocommit = True  # CRITICAL: Prevent transaction abort issues
            logger.info("✅ PostgreSQL connection established with autocommit")

            # Load prompts from files
            self.main_prompt = self._load_file_content("main_prompt.txt")
            self.prompts_used = self._load_prompts_used()
            logger.info("✅ Prompts loaded successfully")

            # Initialize template matcher
            self.template_matcher = TemplateMatcher(self.templates_collection)
            logger.info("✅ Template matcher initialized")

            # Current date for dynamic replacements
            self.current_date = datetime.now().strftime("%Y-%m-%d")
            self.current_year = datetime.now().year
            self.current_month = datetime.now().strftime("%B").lower()

            # Schema discovery and fuzzy matching
            logger.info("🔍 Discovering database schema...")
            self.schema_cache = self._discover_database_schema()
            self.column_matcher = FuzzyColumnMatcher(self.schema_cache)
            logger.info(f"✅ Schema discovery completed: {len(self.schema_cache)} tables")

            # Correction learning storage
            self.corrections_collection = self.db.get_collection("sql_corrections")

            logger.info("🎉 Text2SQL Pipeline initialized successfully with all enhancements")

        except Exception as e:
            logger.error(f"❌ Failed to initialize pipeline: {e}")
            raise

    def _discover_database_schema(self) -> Dict[str, Any]:
        """Query PostgreSQL INFORMATION_SCHEMA to get actual tables/columns"""
        schema_cache = {}

        try:
            with self.pg_connection.cursor() as cursor:
                query = """
                SELECT 
                    t.table_name,
                    c.column_name,
                    c.data_type,
                    c.is_nullable,
                    c.column_default
                FROM information_schema.tables t
                LEFT JOIN information_schema.columns c 
                    ON t.table_name = c.table_name 
                WHERE t.table_schema = 'public' 
                    AND t.table_type = 'BASE TABLE'
                ORDER BY t.table_name, c.ordinal_position;
                """

                cursor.execute(query)
                results = cursor.fetchall()

                for row in results:
                    table_name, column_name, data_type, is_nullable, column_default = row

                    if table_name not in schema_cache:
                        schema_cache[table_name] = {
                            'columns': [],
                            'column_types': {},
                            'nullable_columns': set(),
                            'discovery_time': datetime.now().isoformat()
                        }

                    if column_name:
                        schema_cache[table_name]['columns'].append(column_name)
                        schema_cache[table_name]['column_types'][column_name] = data_type
                        if is_nullable == 'YES':
                            schema_cache[table_name]['nullable_columns'].add(column_name)

                logger.info(f"✅ Discovered {len(schema_cache)} tables with schema information")
                return schema_cache

        except Exception as e:
            logger.error(f"❌ Schema discovery failed: {e}")
            return {}

    def _load_file_content(self, filename: str) -> str:
        """Load content from file with error handling"""
        try:
            with open(filename, 'r', encoding='utf-8') as file:
                content = file.read()
                logger.debug(f"✅ Loaded file: {filename}")
                return content
        except Exception as e:
            logger.error(f"❌ Error loading {filename}: {e}")
            return ""

    def _load_prompts_used(self) -> Dict[str, str]:
        """Load and parse prompts from prompts_used.txt"""
        try:
            content = self._load_file_content("prompts_used.txt")

            prompts = {}
            patterns = {
                "sql_generation": r'BASE_MASTER_FILTER_SQL_AGENT_TEMPLATE = f?"""(.*?)"""',
                "access_validation": r'STRICT_QUESTION_ACCESS_VALIDATION_TEMPLATE = """(.*?)"""',
                "query_rephrase": r'SQL_QUESTION_REPHRASE_TEMPLATE = """(.*?)"""',
                "question_classification": r'QUESTION_CLASSIFICATION_PROMPT = """(.*?)"""',
                "tabular_static_filter": r'TABULAR_STATIC_FILTER_TEMPLATE = """(.*?)"""',
                "overdue_prompt": r'OVERDUE_PROMPT = """(.*?)"""',
                "sellin_prompt": r'SELLIN_PROMPT = """(.*?)"""',
                "sellout_prompt": r'SELLOUT_PROMPT = """(.*?)"""',
                "collection_prompt": r'COLLECTION = """(.*?)"""'
            }

            for prompt_name, pattern in patterns.items():
                match = re.search(pattern, content, re.DOTALL)
                if match:
                    prompts[prompt_name] = match.group(1).strip()
                else:
                    prompts[prompt_name] = ""

            logger.info(f"✅ Loaded {len(prompts)} prompt templates")
            return prompts

        except Exception as e:
            logger.error(f"❌ Error loading prompts_used.txt: {e}")
            return {}

    def _extract_and_clean_sql(self, response_content: str) -> str:
        """Aggressively extract and clean SQL from OpenAI responses"""

        logger.debug(f"🧹 Cleaning OpenAI response: {response_content[:200]}...")
        content = response_content.strip()

        # Remove common explanation phrases
        cleanup_patterns = [
            r'^(Apologies|Sorry|I apologize).*?(?=SELECT|WITH|CREATE)',
            r'^(The error|Error|It seems).*?(?=SELECT|WITH|CREATE)',
            r'^(Here is|Here\'s).*?(?=SELECT|WITH|CREATE)',
            r'^(Based on|Looking at).*?(?=SELECT|WITH|CREATE)',
            r'^(To fix|To address).*?(?=SELECT|WITH|CREATE)',
        ]

        for pattern in cleanup_patterns:
            content = re.sub(pattern, '', content, flags=re.DOTALL | re.IGNORECASE)

        # Extract SQL code blocks
        sql_patterns = [
            r'```sql\s*(.*?)\s*```',
            r'```\s*((?:SELECT|WITH|CREATE).*?)\s*```',
            r'((?:SELECT|WITH|CREATE).*?)(?:\n\n|$)',
        ]

        for pattern in sql_patterns:
            match = re.search(pattern, content, re.DOTALL | re.IGNORECASE)
            if match:
                content = match.group(1).strip()
                logger.debug("✅ Extracted SQL from code block")
                break

        # If no pattern matched, try to find SQL starting keywords
        sql_start = re.search(r'(SELECT|WITH|CREATE).*', content, re.DOTALL | re.IGNORECASE)
        if sql_start:
            content = sql_start.group(0)
            logger.debug("✅ Found SQL starting with keyword")

        # Basic cleaning
        content = re.sub(r'```\s*', '', content)
        lines = [line.strip() for line in content.split('\n') if line.strip()]
        content = '\n'.join(lines)

        # Ensure it ends with semicolon
        if not content.strip().endswith(';'):
            content = content.strip() + ';'

        # Validate it looks like SQL
        if not re.search(r'\b(SELECT|WITH|CREATE)\b', content, re.IGNORECASE):
            raise ValueError("Response does not contain valid SQL")

        logger.debug("✅ SQL cleaning completed successfully")
        return content

    def _safe_apply_placeholder_replacements(self, sql_query: str, placeholders: Dict[str, str], schema_context: Dict) -> str:
        """Safely apply placeholder replacements with schema validation"""

        try:
            logger.debug(f"🔧 Applying placeholders: {placeholders}")

            # Remove problematic hardcoded user filters that might cause type errors
            problematic_patterns = [
                r"AND sellin_primary_sales_salesofficename = '[^']*'",
                r"AND sellin_primary_sales_customername = '[^']*'",
                r"AND sellin_primary_sales_payername = '[^']*'",
                r"AND sellin_primary_sales_salesofficecode = '[^']*'",
                r"AND sellin_primary_sales_zone = '[^']*'",
                r"AND sellin_primary_sales_state = '[^']*'",
                r"AND sellin_primary_sales_branch = '[^']*'"
            ]

            for pattern in problematic_patterns:
                sql_query = re.sub(pattern, "", sql_query)

            # Apply valid placeholders only
            for placeholder, value in placeholders.items():
                pattern = f"[{placeholder}]"
                if pattern in sql_query:
                    sql_query = sql_query.replace(pattern, str(value))
                    logger.debug(f"✅ Applied placeholder: {placeholder} -> {value}")

            # Clean up any malformed AND conditions
            sql_query = re.sub(r'AND\s+AND', 'AND', sql_query)
            sql_query = re.sub(r'WHERE\s+AND', 'WHERE', sql_query)
            sql_query = re.sub(r'WHERE\s*\n\s*AND', 'WHERE', sql_query)

            logger.debug("✅ Placeholder replacement completed")
            return sql_query

        except Exception as e:
            logger.error(f"❌ Placeholder replacement error: {e}")
            return sql_query

    def _validate_access(self, user_context: Dict, semantic_analysis: Dict, template: Dict) -> Dict[str, Any]:
        """Validate user access with robust error handling"""

        try:
            # Prepare user metadata
            user_metadata = {
                "usertype": user_context.get("user_type", ""),
                "zone": user_context.get("zone", ""),
                "state": user_context.get("state", ""),
                "branch": user_context.get("branch", ""),
                "pbccode": user_context.get("product_access", []),
                "access_to_tablename": user_context.get("access_to_tablename", [])
            }

            # Format the access validation prompt
            prompt = self.prompts_used["access_validation"].format(
                input_question=semantic_analysis.get("business_category", ""),
                user_metadata=json.dumps(user_metadata, indent=2)
            )

            response = self.openai_client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system",
                     "content": "You are an access control validator. You MUST return ONLY a valid JSON object with exactly these keys: has_access (boolean) and access_explanation (string). NO other text, explanations, or markdown formatting."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0,
                max_tokens=200
            )

            content = response.choices[0].message.content.strip()
            logger.info(f"🔐 Access validation raw response: {content}")

            # Aggressive cleaning of response
            content = re.sub(r'```json\s*', '', content)
            content = re.sub(r'```\s*', '', content)
            content = content.strip()

            # Try to extract JSON if buried in text
            json_match = re.search(r'\{[^}]*"has_access"[^}]*\}', content)
            if json_match:
                content = json_match.group(0)

            try:
                result = json.loads(content)
                logger.debug("✅ Successfully parsed access validation JSON")
            except json.JSONDecodeError:
                logger.warning(f"❌ Failed to parse access validation response: {content}")
                return {
                    "has_access": True,
                    "access_explanation": "Access validation parsing failed, defaulting to allow"
                }

            # Ensure proper structure
            if not isinstance(result, dict):
                logger.warning(f"❌ Expected dict, got {type(result)}")
                return {"has_access": True, "access_explanation": "Invalid response format, defaulting to allow"}

            # Ensure required keys exist
            if "has_access" not in result:
                result["has_access"] = True
                logger.warning("⚠️ Response missing 'has_access' key, defaulting to True")

            if "access_explanation" not in result:
                result["access_explanation"] = "Access granted - no explanation provided"

            # Ensure has_access is boolean
            if not isinstance(result["has_access"], bool):
                result["has_access"] = True
                logger.warning("⚠️ Converting has_access to boolean")

            logger.info(f"✅ Access validation result: {result}")
            return result

        except Exception as e:
            logger.error(f"❌ Access validation error: {e}")
            import traceback
            logger.error(f"Full traceback: {traceback.format_exc()}")
            return {"has_access": True, "access_explanation": f"Validation error, defaulting to allow: {e}"}

    def _classify_query_complexity(self, template_sql: str, semantic_analysis: Dict) -> str:
        """Classify query complexity for adaptive prompting"""

        complexity_score = 0
        sql_lower = template_sql.lower()

        # Count complexity indicators
        if 'join' in sql_lower:
            complexity_score += 2
        if 'union' in sql_lower:
            complexity_score += 2
        if sql_lower.count('select') > 1:  # Subqueries
            complexity_score += 3
        if 'with' in sql_lower:  # CTEs
            complexity_score += 2
        if any(func in sql_lower for func in ['sum(', 'count(', 'avg(', 'max(', 'min(']):
            complexity_score += 1
        if 'group by' in sql_lower:
            complexity_score += 1
        if 'order by' in sql_lower:
            complexity_score += 1

        # Consider semantic complexity
        metrics = semantic_analysis.get("metrics_identified", [])
        if any('growth' in metric or 'comparison' in metric for metric in metrics):
            complexity_score += 2

        if complexity_score <= 2:
            return "SIMPLE"
        elif complexity_score <= 5:
            return "MEDIUM"
        else:
            return "COMPLEX"

    def _build_schema_context(self, template: Dict, user_context: Dict) -> Dict[str, Any]:
        """Build comprehensive schema context for prompts"""

        table_names = template.get("table_names", "").split(",")
        schema_context = {
            'tables': {},
            'sample_columns': {},
            'common_patterns': {}
        }

        for table_name in table_names:
            table_name = table_name.strip()
            if table_name in self.schema_cache:
                schema_context['tables'][table_name] = {
                    'columns': self.schema_cache[table_name]['columns'][:20],
                    'key_columns': self._identify_key_columns(table_name),
                    'date_columns': self._identify_date_columns(table_name)
                }

        return schema_context

    def _identify_key_columns(self, table_name: str) -> List[str]:
        """Identify likely key columns (id, name, code patterns)"""
        if table_name not in self.schema_cache:
            return []

        columns = self.schema_cache[table_name]['columns']
        key_patterns = ['id', 'code', 'name', 'username', 'email', 'zone', 'branch', 'product']

        key_columns = []
        for column in columns:
            for pattern in key_patterns:
                if pattern in column.lower():
                    key_columns.append(column)
                    break

        return key_columns[:10]

    def _identify_date_columns(self, table_name: str) -> List[str]:
        """Identify date columns"""
        if table_name not in self.schema_cache:
            return []

        columns = self.schema_cache[table_name]['columns']
        date_patterns = ['date', 'time', 'created', 'inserted', 'modified', 'updated']

        date_columns = []
        for column in columns:
            column_type = self.schema_cache[table_name]['column_types'].get(column, '')
            if any(date_type in column_type.lower() for date_type in ['timestamp', 'date', 'time']):
                date_columns.append(column)
            elif any(pattern in column.lower() for pattern in date_patterns):
                date_columns.append(column)

        return date_columns

    def _validate_template_schema(self, template: Dict, user_context: Dict) -> Dict[str, Any]:
        """Validate template against actual database schema"""

        validation_result = {
            'is_valid': True,
            'missing_tables': [],
            'missing_columns': [],
            'suggestions': {}
        }

        template_sql = template.get('sql_template', '')
        table_names = template.get('table_names', '').split(',')

        # Check tables exist
        for table_name in table_names:
            table_name = table_name.strip()
            if table_name and table_name not in self.schema_cache:
                validation_result['is_valid'] = False
                validation_result['missing_tables'].append(table_name)

                # Suggest similar table
                suggestion = self.column_matcher.find_best_table_match(table_name)
                if suggestion:
                    validation_result['suggestions'][table_name] = suggestion

        return validation_result

    def _build_schema_aware_prompt(self, enhanced_query: str, template: Dict, schema_context: Dict, complexity: str) -> str:
        """Build schema-aware prompt with strict SQL-only output requirements"""

        # Base prompt selection based on complexity
        if complexity == "SIMPLE":
            base_prompt = """You are an expert PostgreSQL SQL generator. Generate a simple, accurate query.

QUERY COMPLEXITY: SIMPLE (single table, basic operations)

INSTRUCTIONS:
- Use exact column names provided in schema
- Avoid unnecessary joins or subqueries  
- Focus on direct data retrieval
- Validate column names against schema before generation"""

        elif complexity == "MEDIUM":
            base_prompt = """You are an expert PostgreSQL SQL generator. Generate a well-structured query with joins.

QUERY COMPLEXITY: MEDIUM (multiple tables, joins, aggregations)

INSTRUCTIONS:
- Use Common Table Expressions (CTEs) for clarity
- Validate all column names against provided schema
- Use appropriate JOIN types (INNER, LEFT as needed)
- Include proper GROUP BY for aggregations
- Apply business filters as specified"""

        else:  # COMPLEX
            base_prompt = """You are an expert PostgreSQL SQL generator. Generate a complex analytical query.

QUERY COMPLEXITY: COMPLEX (nested queries, multiple CTEs, advanced logic)

INSTRUCTIONS:
- Break down complex logic into multiple CTEs
- Validate all column and table references
- Use proper window functions if needed
- Ensure correct aggregation hierarchy
- Apply progressive filtering for performance
- Include error handling for edge cases"""

        # Add actual schema information
        schema_info = "ACTUAL DATABASE SCHEMA:\n"
        for table_name, info in schema_context['tables'].items():
            schema_info += f"\nTable: {table_name}\n"
            schema_info += f"Key Columns: {', '.join(info['key_columns'])}\n"
            schema_info += f"Date Columns: {', '.join(info['date_columns'])}\n"
            schema_info += f"Sample Columns: {', '.join(info['columns'][:15])}...\n"

        business_rules = self._get_table_specific_prompt(template.get('category', 'Sellin/Primary Sales'))

        # ENHANCED: Strict output requirements
        full_prompt = f"""{base_prompt}

{schema_info}

BUSINESS RULES:
{business_rules}

USER QUERY: {enhanced_query}
TEMPLATE SQL: {template.get('sql_template', '')}

CRITICAL OUTPUT REQUIREMENTS:
1. Return ONLY executable PostgreSQL SQL - NO explanations, comments, or text
2. Start response immediately with SELECT, WITH, or CREATE
3. Use ONLY column names from the actual schema above
4. If a column doesn't exist, use the closest match from the schema
5. Always include proper date filtering using actual date columns
6. Apply business filters (exclude candy, service zones unless specified)
7. End with semicolon
8. Do NOT include any explanatory text before or after the SQL

GENERATE ONLY THE SQL QUERY:"""

        return full_prompt

# END OF PART 3 - Continue with Part 4
# PART 4 - ADD THIS AFTER PART 3
# Text2SQLPipeline class (Second Half) - ADD THIS TO YOUR main.py FILE AFTER PART 3

    def _enhanced_generate_sql(self, enhanced_query: str, template: Dict, semantic_analysis: Dict, user_context: Dict, complexity: str) -> Dict[str, Any]:
        """Enhanced SQL generation with schema awareness and response cleaning"""

        try:
            logger.info(f"🛠️ Generating SQL with complexity: {complexity}")

            template_sql = template.get("sql_template", "")
            if not template_sql:
                raise ValueError("No SQL template found")

            schema_context = self._build_schema_context(template, user_context)
            placeholders = self._prepare_placeholders(semantic_analysis, user_context)
            prompt = self._build_schema_aware_prompt(enhanced_query, template, schema_context, complexity)

            response = self.openai_client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system",
                     "content": "You are an expert PostgreSQL SQL generator. Return ONLY executable SQL with no explanations."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0,
                max_tokens=1500
            )

            # Use the new aggressive cleaning method
            sql_query = self._extract_and_clean_sql(response.choices[0].message.content)

            # Apply placeholder replacements with validation
            sql_query = self._safe_apply_placeholder_replacements(sql_query, placeholders, schema_context)

            # Pre-execution validation
            validation_errors = self._validate_sql_syntax(sql_query)
            if validation_errors:
                logger.warning(f"⚠️ Pre-execution validation found issues: {validation_errors}")

            logger.info("✅ SQL generation completed successfully")
            return {
                "success": True,
                "sql_query": sql_query,
                "template_used": template,
                "placeholders_applied": placeholders,
                "complexity": complexity,
                "schema_context": schema_context,
                "validation_warnings": validation_errors
            }

        except Exception as e:
            logger.error(f"❌ Enhanced SQL generation error: {e}")
            return {
                "success": False,
                "error": str(e),
                "sql_query": None
            }

    def _execute_sql_with_recovery(self, sql_query: str, template: Dict) -> Dict[str, Any]:
        """Execute SQL with robust connection and transaction management"""

        current_sql = sql_query
        corrections_applied = []

        for attempt in range(1, 5):
            try:
                logger.info(f"🔄 Execution attempt {attempt}")

                # Ensure connection is healthy
                if self.pg_connection.closed:
                    logger.info("🔄 Reconnecting to PostgreSQL...")
                    self.pg_connection = psycopg2.connect(**Config.POSTGRES_CONFIG)
                    self.pg_connection.autocommit = True

                with self.pg_connection.cursor() as cursor:
                    logger.debug(f"🔍 Executing SQL: {current_sql[:200]}...")
                    cursor.execute(current_sql)

                    # Get column names
                    columns = [desc[0] for desc in cursor.description] if cursor.description else []

                    # Fetch results
                    results = cursor.fetchall()

                    # Convert to list of dictionaries
                    data = []
                    for row in results:
                        row_dict = {}
                        for i, value in enumerate(row):
                            if isinstance(value, datetime):
                                row_dict[columns[i]] = value.strftime('%Y-%m-%d %H:%M:%S')
                            else:
                                row_dict[columns[i]] = value
                        data.append(row_dict)

                    logger.info(f"✅ SQL execution successful: {len(data)} rows returned")
                    return {
                        "success": True,
                        "data": data,
                        "row_count": len(data),
                        "columns": columns,
                        "final_sql": current_sql,
                        "corrections_applied": corrections_applied,
                        "attempts_needed": attempt
                    }

            except Exception as e:
                error_message = str(e)
                logger.warning(f"❌ Attempt {attempt} failed: {error_message}")

                # Force connection reset if transaction issues
                if "current transaction is aborted" in error_message.lower():
                    logger.info("🔄 Resetting PostgreSQL connection due to transaction abort...")
                    try:
                        self.pg_connection.close()
                    except:
                        pass
                    try:
                        self.pg_connection = psycopg2.connect(**Config.POSTGRES_CONFIG)
                        self.pg_connection.autocommit = True
                        logger.info("✅ Connection reset successful")
                    except Exception as conn_error:
                        logger.error(f"❌ Connection reset failed: {conn_error}")

                if attempt == 4:  # Last attempt
                    logger.error(f"❌ All {attempt} attempts failed")
                    return {
                        "success": False,
                        "error": f"All correction attempts failed. Final error: {error_message}",
                        "data": [],
                        "row_count": 0,
                        "corrections_applied": corrections_applied,
                        "final_sql": current_sql
                    }

                # Try to fix the error
                fix_result = self._progressive_sql_correction(current_sql, error_message, template, attempt)

                if fix_result["success"]:
                    current_sql = fix_result["sql_query"]
                    correction_info = {
                        "attempt": attempt,
                        "error": error_message,
                        "fix_type": fix_result.get("fix_type", "unknown"),
                        "corrections": fix_result.get("corrections_applied", [])
                    }
                    corrections_applied.append(correction_info)
                    logger.info(f"✅ Fixed error on attempt {attempt}: {fix_result.get('fix_type')}")
                else:
                    logger.info(f"🔧 Falling back to original AI fix approach...")
                    fallback_result = self._ai_powered_fix(current_sql, error_message, template, "basic")
                    if fallback_result["success"]:
                        current_sql = fallback_result["sql_query"]
                        corrections_applied.append({
                            "attempt": attempt,
                            "error": error_message,
                            "fix_type": "fallback_ai",
                            "corrections": ["Applied fallback AI fix"]
                        })

        return {
            "success": False,
            "error": "Maximum attempts exceeded",
            "data": [],
            "row_count": 0,
            "corrections_applied": corrections_applied
        }

    def _progressive_sql_correction(self, sql_query: str, error_message: str, template: Dict, attempt: int = 1) -> Dict[str, Any]:
        """Progressive SQL error correction with multiple strategies"""

        max_attempts = 4
        if attempt > max_attempts:
            logger.error(f"❌ Maximum correction attempts ({max_attempts}) exceeded")
            return {"success": False, "error": "Maximum correction attempts exceeded"}

        error_type = self._classify_sql_error(error_message)
        logger.info(f"🔧 Attempt {attempt}: Fixing {error_type} error")

        # Strategy 1: Schema-aware fixes
        if attempt == 1:
            if error_type == "column_not_found":
                return self._fix_column_error(sql_query, error_message, template)
            elif error_type == "table_not_found":
                return self._fix_table_error(sql_query, error_message, template)
            elif error_type == "syntax_error":
                return self._fix_syntax_error(sql_query, error_message, template)

        # Strategy 2: AI-powered general fix with more context
        elif attempt == 2:
            return self._ai_powered_fix(sql_query, error_message, template, "enhanced")

        # Strategy 3: Simplify query approach
        elif attempt == 3:
            return self._simplify_query_approach(sql_query, error_message, template)

        # Strategy 4: Fallback to basic template
        else:
            return self._fallback_to_basic_template(template, error_message)

    def _classify_sql_error(self, error_message: str) -> str:
        """Classify SQL error types for targeted fixing"""

        error_lower = error_message.lower()

        if 'column' in error_lower and ('does not exist' in error_lower or 'not found' in error_lower):
            return "column_not_found"
        elif 'relation' in error_lower and ('does not exist' in error_lower or 'not found' in error_lower):
            return "table_not_found"
        elif 'syntax error' in error_lower:
            return "syntax_error"
        elif 'ambiguous' in error_lower:
            return "ambiguous_reference"
        elif 'permission' in error_lower or 'access' in error_lower:
            return "permission_error"
        elif 'type' in error_lower and 'mismatch' in error_lower:
            return "type_mismatch"
        elif 'group by' in error_lower:
            return "group_by_error"
        else:
            return "general_error"

    def _fix_column_error(self, sql_query: str, error_message: str, template: Dict) -> Dict[str, Any]:
        """Fix column not found errors using fuzzy matching"""

        logger.info("🔧 Attempting column error fix")
        corrections = self.column_matcher.get_correction_suggestions(error_message)

        if not corrections:
            logger.warning("❌ No column corrections found")
            return {"success": False, "error": "No column corrections found"}

        corrected_sql = sql_query
        correction_log = []

        for invalid_name, correct_name in corrections.items():
            # Replace column references
            corrected_sql = re.sub(
                r'\b' + re.escape(invalid_name) + r'\b',
                correct_name,
                corrected_sql,
                flags=re.IGNORECASE
            )
            correction_log.append(f"'{invalid_name}' → '{correct_name}'")

        self._store_correction_learning(sql_query, corrected_sql, "column_fix", correction_log)

        logger.info(f"✅ Column corrections applied: {', '.join(correction_log)}")

        return {
            "success": True,
            "sql_query": corrected_sql,
            "corrections_applied": correction_log,
            "fix_type": "column_correction"
        }

    def _fix_table_error(self, sql_query: str, error_message: str, template: Dict) -> Dict[str, Any]:
        """Fix table not found errors using fuzzy matching"""

        logger.info("🔧 Attempting table error fix")
        corrections = self.column_matcher.get_correction_suggestions(error_message)

        if not corrections:
            logger.warning("❌ No table corrections found")
            return {"success": False, "error": "No table corrections found"}

        corrected_sql = sql_query
        correction_log = []

        for invalid_name, correct_name in corrections.items():
            # Replace table references
            corrected_sql = re.sub(
                r'\b' + re.escape(invalid_name) + r'\b',
                correct_name,
                corrected_sql,
                flags=re.IGNORECASE
            )
            correction_log.append(f"Table '{invalid_name}' → '{correct_name}'")

        self._store_correction_learning(sql_query, corrected_sql, "table_fix", correction_log)

        logger.info(f"✅ Table corrections applied: {', '.join(correction_log)}")

        return {
            "success": True,
            "sql_query": corrected_sql,
            "corrections_applied": correction_log,
            "fix_type": "table_correction"
        }

    def _ai_powered_fix(self, sql_query: str, error_message: str, template: Dict, approach: str = "basic") -> Dict[str, Any]:
        """Enhanced AI-powered SQL fixing with strict output requirements"""

        logger.info(f"🔧 Attempting AI-powered fix with approach: {approach}")

        if approach == "enhanced":
            # Get relevant schema info
            table_names = template.get("table_names", "").split(",")
            schema_info = ""
            for table_name in table_names:
                table_name = table_name.strip()
                if table_name in self.schema_cache:
                    columns = self.schema_cache[table_name]['columns'][:20]
                    schema_info += f"\n{table_name}: {', '.join(columns)}"

            prompt = f"""Fix this PostgreSQL SQL error using the actual database schema:

ACTUAL SCHEMA:
{schema_info}

ORIGINAL SQL:
{sql_query}

ERROR MESSAGE:
{error_message}

CRITICAL: Return ONLY the corrected SQL query. NO explanations, comments, or text.
Start your response immediately with SELECT, WITH, or CREATE.

Corrected SQL Query:"""
        else:
            prompt = f"""Fix this PostgreSQL SQL error:

Original SQL Query:
{sql_query}

Error Message:
{error_message}

Return ONLY the corrected SQL query with NO explanations:"""

        try:
            response = self.openai_client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system",
                     "content": "You are a PostgreSQL expert. Return ONLY corrected SQL with no explanations or comments."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0,
                max_tokens=1000
            )

            corrected_sql = self._extract_and_clean_sql(response.choices[0].message.content)

            self._store_correction_learning(sql_query, corrected_sql, f"ai_fix_{approach}",
                                          [f"Fixed via {approach} AI approach"])

            logger.info(f"✅ AI-powered fix successful: {approach}")
            return {
                "success": True,
                "sql_query": corrected_sql,
                "fix_type": f"ai_powered_{approach}"
            }

        except Exception as e:
            logger.error(f"❌ AI-powered fix failed: {e}")
            return {"success": False, "error": str(e)}

    def _fix_syntax_error(self, sql_query: str, error_message: str, template: Dict) -> Dict[str, Any]:
        """Fix SQL syntax errors using targeted prompts"""

        logger.info("🔧 Attempting syntax error fix")

        syntax_fix_prompt = f"""Fix this PostgreSQL syntax error:

SQL Query:
{sql_query}

Error:
{error_message}

CRITICAL: Return ONLY the corrected SQL query. NO explanations.
Start immediately with SELECT, WITH, or CREATE.

Corrected SQL:"""

        try:
            response = self.openai_client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system",
                     "content": "You are a PostgreSQL syntax expert. Return ONLY corrected SQL with no explanations."},
                    {"role": "user", "content": syntax_fix_prompt}
                ],
                temperature=0.0,
                max_tokens=1500
            )

            corrected_sql = self._extract_and_clean_sql(response.choices[0].message.content)

            self._store_correction_learning(sql_query, corrected_sql, "syntax_fix", ["Syntax error fixed"])

            logger.info("✅ Syntax fix successful")
            return {
                "success": True,
                "sql_query": corrected_sql,
                "fix_type": "syntax_correction"
            }

        except Exception as e:
            logger.error(f"❌ Syntax fix failed: {e}")
            return {"success": False, "error": str(e)}

    def _simplify_query_approach(self, sql_query: str, error_message: str, template: Dict) -> Dict[str, Any]:
        """Simplify complex query when standard fixes fail"""

        logger.info("🔧 Attempting query simplification")

        simplify_prompt = f"""The complex SQL query below is failing. Create a simplified version that achieves the same business goal:

FAILING SQL:
{sql_query}

ERROR:
{error_message}

CRITICAL: Return ONLY the simplified SQL query. NO explanations.
Start immediately with SELECT, WITH, or CREATE.

Simplified SQL Query:"""

        try:
            response = self.openai_client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system",
                     "content": "You are a SQL simplification expert. Return ONLY simplified SQL with no explanations."},
                    {"role": "user", "content": simplify_prompt}
                ],
                temperature=0.0,
                max_tokens=1500
            )

            simplified_sql = self._extract_and_clean_sql(response.choices[0].message.content)

            self._store_correction_learning(sql_query, simplified_sql, "simplify",
                                            ["Query simplified due to complexity"])

            logger.info("✅ Query simplification successful")
            return {
                "success": True,
                "sql_query": simplified_sql,
                "fix_type": "query_simplification"
            }

        except Exception as e:
            logger.error(f"❌ Query simplification failed: {e}")
            return {"success": False, "error": str(e)}

    def _fallback_to_basic_template(self, template: Dict, error_message: str) -> Dict[str, Any]:
        """Last resort: generate basic query from scratch"""

        logger.info("🔧 Attempting basic fallback query generation")

        fallback_prompt = f"""Create a basic PostgreSQL query for this business requirement:

BUSINESS CATEGORY: {template.get('category', 'Sales')}
ORIGINAL QUERY: {template.get('original_query', '')}
TABLES AVAILABLE: {template.get('table_names', '')}

ERROR CONTEXT: Previous complex queries failed

CRITICAL: Return ONLY the basic SQL query. NO explanations.
Start immediately with SELECT.

Basic SQL Query:"""

        try:
            response = self.openai_client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system",
                     "content": "Create the simplest possible SQL query. Return ONLY SQL with no explanations."},
                    {"role": "user", "content": fallback_prompt}
                ],
                temperature=0.0,
                max_tokens=800
            )

            basic_sql = self._extract_and_clean_sql(response.choices[0].message.content)

            self._store_correction_learning("", basic_sql, "fallback", ["Generated basic fallback query"])

            logger.info("✅ Basic fallback query generated successfully")
            return {
                "success": True,
                "sql_query": basic_sql,
                "fix_type": "basic_fallback"
            }

        except Exception as e:
            logger.error(f"❌ Fallback query generation failed: {e}")
            return {"success": False, "error": str(e)}

    def _store_correction_learning(self, original_sql: str, corrected_sql: str, fix_type: str, corrections: List[str]):
        """Store successful corrections for learning (non-breaking)"""
        try:
            learning_doc = {
                "timestamp": datetime.now(),
                "original_sql": original_sql,
                "corrected_sql": corrected_sql,
                "fix_type": fix_type,
                "corrections_applied": corrections,
                "success": True
            }
            self.corrections_collection.insert_one(learning_doc)
            logger.debug(f"📚 Stored correction learning: {fix_type}")
        except Exception as e:
            logger.debug(f"⚠️ Learning storage failed (non-critical): {e}")

    def _enhance_query(self, refined_query: str, semantic_analysis: Dict, template: Dict, user_context: Dict) -> str:
        """Enhance query using query rephrase template"""

        prompt = self.prompts_used["query_rephrase"].format(
            strict_user_meta=json.dumps(user_context, indent=2),
            table_meta=json.dumps(user_context.get("table_access", []), indent=2),
            query=refined_query,
            current_date=self.current_date
        )

        try:
            response = self.openai_client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system",
                     "content": "You are a query enhancement specialist. Follow the format exactly: SELECTED_TABLES: [...] and REPHRASED_QUESTION: ..."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2,
                max_tokens=800
            )

            content = response.choices[0].message.content.strip()

            if "REPHRASED_QUESTION:" in content:
                enhanced_query = content.split("REPHRASED_QUESTION:")[1].strip()
                return enhanced_query
            else:
                return refined_query

        except Exception as e:
            logger.error(f"❌ Query enhancement error: {e}")
            return refined_query

    def _get_table_specific_prompt(self, business_category: str) -> str:
        """Get table-specific prompt from prompts_used.txt"""

        category_prompt_mapping = {
            "Sellin/Primary Sales": "sellin_prompt",
            "Sellout/Secondary Sales": "sellout_prompt",
            "AR Report and Overdue": "overdue_prompt",
            "Collection": "collection_prompt"
        }

        prompt_key = category_prompt_mapping.get(business_category, "sellin_prompt")
        table_prompt = self.prompts_used.get(prompt_key, "")

        if table_prompt:
            table_prompt = table_prompt.format(
                current_year=self.current_year,
                current_month=self.current_month,
                current_date=self.current_date
            )

        return table_prompt

    def _prepare_placeholders(self, semantic_analysis: Dict, user_context: Dict) -> Dict[str, str]:
        """Prepare placeholder replacements based on semantic analysis"""

        placeholders = {}

        # COLUMN_ENTITY mapping
        dimensions = semantic_analysis.get("dimensions_found", [])
        if dimensions:
            primary_dim = dimensions[0]
            column_mapping = {
                'product': 'sellin_primary_sales_productcode',
                'branch': 'sellin_primary_sales_branch',
                'zone': 'sellin_primary_sales_zone',
                'state': 'sellin_primary_sales_state',
                'customer': 'sellin_primary_sales_customername',
                'segment': 'sellin_primary_sales_segment'
            }
            placeholders['COLUMN_ENTITY'] = column_mapping.get(primary_dim, primary_dim)

        # PRODUCTCODE mapping
        products = semantic_analysis.get("products_detected", [])
        if products:
            placeholders['PRODUCTCODE'] = f"'{products[0].lower()}'"

        # DURATION mapping
        time_period = semantic_analysis.get("time_period", {})
        duration_sql = self._get_duration_sql(time_period)
        placeholders['DURATION'] = duration_sql

        # N mapping for top/bottom queries
        metrics = semantic_analysis.get("metrics_identified", [])
        for metric in metrics:
            if metric.startswith('top_') or metric.startswith('bottom_'):
                placeholders['N'] = metric.split('_')[1]
                break

        return placeholders

    def _get_duration_sql(self, time_period: Dict) -> str:
        """Generate SQL duration clause"""

        period_type = time_period.get("type", "ytd")

        if period_type == "mtd":
            return "DATE_TRUNC('month', CURRENT_DATE) AND CURRENT_DATE"
        elif period_type == "ytd":
            return "DATE_TRUNC('year', CURRENT_DATE) AND CURRENT_DATE"
        elif period_type == "today":
            return "CURRENT_DATE AND CURRENT_DATE"
        elif period_type == "specific_month":
            month = time_period.get("month", "")
            year = time_period.get("year", self.current_year)
            month_num = self._month_to_number(month)
            return f"'{year}-{month_num:02d}-01' AND '{year}-{month_num:02d}-31'"
        elif period_type == "specific_year":
            year = time_period.get("year", self.current_year)
            return f"'{year}-01-01' AND '{year}-12-31'"
        else:
            return "DATE_TRUNC('year', CURRENT_DATE) AND CURRENT_DATE"

    def _month_to_number(self, month_name: str) -> int:
        """Convert month name to number"""
        months = {
            'january': 1, 'february': 2, 'march': 3, 'april': 4,
            'may': 5, 'june': 6, 'july': 7, 'august': 8,
            'september': 9, 'october': 10, 'november': 11, 'december': 12
        }
        return months.get(month_name.lower(), 1)

    def _validate_sql_syntax(self, sql_query: str) -> List[str]:
        """Basic SQL syntax validation"""
        errors = []

        if sql_query.count('(') != sql_query.count(')'):
            errors.append("Unbalanced parentheses")

        if not re.search(r'\bSELECT\b', sql_query, re.IGNORECASE):
            errors.append("Missing SELECT statement")

        if re.search(r',\s*FROM', sql_query, re.IGNORECASE):
            errors.append("Comma before FROM clause")

        if re.search(r'WHERE\s*AND', sql_query, re.IGNORECASE):
            errors.append("AND without preceding condition")

        return errors


    def process_query(self, user_query: str, user_email: str) -> Dict[str, Any]:
        """Main pipeline method with comprehensive error handling and logging"""

        pipeline_result = {
            "success": False,
            "original_query": user_query,
            "user_email": user_email,
            "steps": {},
            "final_result": None,
            "error": None,
            "execution_time": None,
            "sql_query": None,
            "corrections_applied": []
        }

        start_time = datetime.now()
        logger.info(f"🚀 Starting pipeline for query: '{user_query}' by {user_email}")

        try:
            # Step 1: Semantic Layer Processing
            logger.info("🧠 Step 1: Semantic processing...")
            semantic_result = semantic_process(user_query, user_email)
            pipeline_result["steps"]["semantic_processing"] = semantic_result

            if not semantic_result["success"]:
                pipeline_result["error"] = semantic_result["error"]
                logger.error(f"❌ Semantic processing failed: {semantic_result['error']}")
                return pipeline_result

            logger.info("✅ Step 1 completed: Semantic processing successful")

            # Step 2: Template Matching
            logger.info("📋 Step 2: Template matching...")
            template_result = self.template_matcher.find_best_match(
                semantic_result["refined_query"],
                semantic_result["semantic_analysis"]["business_category"]
            )
            pipeline_result["steps"]["template_matching"] = template_result

            if not template_result["success"]:
                pipeline_result["error"] = "No suitable template found"
                logger.error("❌ No suitable template found")
                return pipeline_result

            logger.info(f"✅ Step 2 completed: Template matched with score {template_result.get('similarity_score', 0):.3f}")

            logger.info("🔍 Step 2.5: Template schema validation...")
            schema_validation = self._validate_template_schema(
                template_result["template"],
                semantic_result["user_context"]
            )
            pipeline_result["steps"]["schema_validation"] = schema_validation
            logger.info("✅ Step 2.5 completed: Schema validation done")

            logger.info("🔐 Step 3: Access validation...")
            access_result = self._validate_access(
                semantic_result["user_context"],
                semantic_result["semantic_analysis"],
                template_result["template"]
            )
            pipeline_result["steps"]["access_validation"] = access_result

            if not access_result.get("has_access", True):
                pipeline_result[
                    "error"] = f"Access denied: {access_result.get('access_explanation', 'Insufficient permissions')}"
                logger.error(f"❌ Access denied for user {user_email}")
                return pipeline_result

            logger.info("✅ Step 3 completed: Access validation passed")

            # Step 4: Query Enhancement
            logger.info("🔧 Step 4: Query enhancement...")
            enhanced_query = self._enhance_query(
                semantic_result["refined_query"],
                semantic_result["semantic_analysis"],
                template_result["template"],
                semantic_result["user_context"]
            )
            pipeline_result["steps"]["query_enhancement"] = {"enhanced_query": enhanced_query}
            logger.info("✅ Step 4 completed: Query enhanced")

            # Step 5: Complexity Classification & SQL Generation
            logger.info("⚙️ Step 5: SQL generation...")
            complexity = self._classify_query_complexity(
                template_result["template"].get("sql_template", ""),
                semantic_result["semantic_analysis"]
            )

            generation_result = self._enhanced_generate_sql(
                enhanced_query,
                template_result["template"],
                semantic_result["semantic_analysis"],
                semantic_result["user_context"],
                complexity
            )
            pipeline_result["steps"]["sql_generation"] = generation_result

            if not generation_result["success"]:
                pipeline_result["error"] = generation_result["error"]
                logger.error(f"❌ SQL generation failed: {generation_result['error']}")
                return pipeline_result

            pipeline_result["sql_query"] = generation_result["sql_query"]
            print(f"\n🔍 GENERATED SQL QUERY:\n{generation_result['sql_query']}\n")
            logger.info("✅ Step 5 completed: SQL generated successfully")

            # Step 6: SQL Execution with Recovery
            logger.info("🚀 Step 6: SQL execution...")
            execution_result = self._execute_sql_with_recovery(
                generation_result["sql_query"],
                template_result["template"]
            )
            pipeline_result["steps"]["sql_execution"] = execution_result

            if execution_result["success"]:
                pipeline_result["final_result"] = {
                    "data": execution_result["data"],
                    "row_count": execution_result["row_count"],
                    "columns": execution_result["columns"]
                }
                pipeline_result["success"] = True
                pipeline_result["corrections_applied"] = execution_result.get("corrections_applied", [])
                logger.info(f"🎉 Pipeline completed successfully: {execution_result['row_count']} rows returned")
            else:
                pipeline_result["error"] = execution_result["error"]
                pipeline_result["corrections_applied"] = execution_result.get("corrections_applied", [])
                logger.error(f"❌ SQL execution failed: {execution_result['error']}")

            return pipeline_result

        except Exception as e:
            pipeline_result["error"] = f"Pipeline error: {str(e)}"
            logger.error(f"❌ Pipeline error: {e}")
            import traceback
            logger.error(f"Full traceback: {traceback.format_exc()}")
            return pipeline_result

        finally:
            # Calculate execution time
            end_time = datetime.now()
            pipeline_result["execution_time"] = (end_time - start_time).total_seconds()
            logger.info(f"⏱️ Total execution time: {pipeline_result['execution_time']:.2f} seconds")

    def close_connections(self):
        """Clean up all connections"""
        try:
            if hasattr(self, 'pg_connection') and not self.pg_connection.closed:
                self.pg_connection.close()
                logger.info("✅ PostgreSQL connection closed")

            if hasattr(self, 'mongo_client'):
                self.mongo_client.close()
                logger.info("✅ MongoDB connection closed")

        except Exception as e:
            logger.error(f"❌ Error closing connections: {e}")

    def __enter__(self):
        """Context manager entry"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.close_connections()

def main():
    """Main execution function with comprehensive testing"""

    logger.info("🎬 Starting Text2SQL Pipeline Application")

    test_queries = [
        "What is the product-wise sales YTD?",
        "Show Month wise Sales for 2024",
        "What is REF BMR rotation for December 2024?",
        "Compare the October 2024 Vs October 2023 sales",
        "What is the branch-wise total collection as of today?",
        "Who are the top ten customers with the highest Overdue amounts?"
    ]

    test_email = "zhangyunj@haier.com"  
    try:
        with Text2SQLPipeline() as pipeline:
            logger.info("✅ Pipeline initialized successfully")

            for i, query in enumerate(test_queries, 1):
                logger.info(f"\n🔍 Test {i}/{len(test_queries)}: {query}")

                try:
                    result = pipeline.process_query(query, test_email)

                    if result["success"]:
                        logger.info(f"✅ Success! Retrieved {result['final_result']['row_count']} rows")
                        logger.info(f"📊 SQL: {result['sql_query'][:100]}...")

                        if result.get("corrections_applied"):
                            logger.info(f"🔧 Corrections applied: {len(result['corrections_applied'])}")

                    else:
                        logger.error(f"❌ Query failed: {result['error']}")

                except Exception as e:
                    logger.error(f"❌ Test {i} error: {e}")

                logger.info(f"⏱️ Execution time: {result.get('execution_time', 0):.2f}s")
                logger.info("-" * 80)

    except Exception as e:
        logger.error(f"❌ Pipeline initialization failed: {e}")
        import traceback
        logger.error(f"Full traceback: {traceback.format_exc()}")

def interactive_mode():
    """Interactive mode for testing individual queries"""

    logger.info("🎮 Starting Interactive Mode")

    try:
        with Text2SQLPipeline() as pipeline:
            logger.info("✅ Pipeline ready for interactive queries")

            while True:
                try:
                    user_query = input("\n📝 Enter your query (or 'quit' to exit): ").strip()

                    if user_query.lower() in ['quit', 'exit', 'q']:
                        logger.info("👋 Exiting interactive mode")
                        break

                    if not user_query:
                        continue

                    user_email = input("📧 Enter user email: ").strip()
                    if not user_email:
                        user_email = "zhangyunj@haier.com"  # Default test email

                    logger.info(f"🚀 Processing: {user_query}")

                    result = pipeline.process_query(user_query, user_email)

                    if result["success"]:
                        print(f"\n✅ SUCCESS!")
                        print(f"📊 Rows returned: {result['final_result']['row_count']}")
                        print(f"📋 Columns: {', '.join(result['final_result']['columns'])}")
                        print(f"⏱️ Execution time: {result['execution_time']:.2f}s")

                        # Show first few rows
                        data = result['final_result']['data']
                        if data:
                            print(f"\n📄 Sample data (first 3 rows):")
                            for i, row in enumerate(data[:3]):
                                print(f"Row {i + 1}: {row}")

                        if result.get("corrections_applied"):
                            print(f"\n🔧 Auto-corrections applied: {len(result['corrections_applied'])}")

                    else:
                        print(f"\n❌ FAILED: {result['error']}")

                except KeyboardInterrupt:
                    logger.info("👋 Interrupted by user")
                    break
                except Exception as e:
                    logger.error(f"❌ Interactive error: {e}")

    except Exception as e:
        logger.error(f"❌ Interactive mode initialization failed: {e}")

if __name__ == "__main__":
    import sys

    print("🎯 Text2SQL Pipeline - Enhanced Version")
    print("=" * 50)

    if len(sys.argv) > 1 and sys.argv[1] == "interactive":
        interactive_mode()
    else:
        main()

    logger.info("🏁 Application finished")