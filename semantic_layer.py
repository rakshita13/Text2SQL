# semantic_layer.py
import re
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
import pymongo
from dataclasses import dataclass
import calendar
from config import Config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class UserContext:
    """User context data class"""
    user_id: str
    usertype: str
    username: str
    access_to_tablename: List[str]
    branch: str
    state: str
    zone: str
    email: str
    product: List[str]
    productcode: List[str]
    table_conditions: Dict[str, str]
    pbccode: str
    userloginid: str

class SemanticLayer:
    """Enhanced Semantic Layer for Text2SQL Pipeline"""
    
    def __init__(self):
        """Initialize semantic layer with MongoDB connections"""
        try:
            # MongoDB connection
            self.mongo_client = pymongo.MongoClient(Config.MONGODB_CONFIG["uri"])
            self.db = self.mongo_client[Config.MONGODB_CONFIG["db_name"]]
            self.users_collection = self.db["users"]
            self.templates_collection = self.db["templates"]
            
            # Current date context
            self.current_date = datetime.now()
            self.current_year = self.current_date.year
            self.current_month = self.current_date.month
            
            # Initialize mappings
            self._initialize_mappings()
            
            logger.info("Semantic layer initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize semantic layer: {e}")
            raise

    def _initialize_mappings(self):
        """Initialize all business mappings"""
        
        # Product code mappings (from template analysis)
        self.product_mappings = {
            'REF': ['refrigerator', 'ref', 'fridge', 'freezer', 'refrigeration'],
            'AC': ['air conditioner', 'ac', 'air conditioning', 'aircon', 'a/c', 'cooling'],
            'WM': ['washing machine', 'wm', 'washer', 'laundry', 'washing'],
            'CE': ['consumer electronics', 'ce', 'tv', 'television', 'electronics'],
            'MWO': ['microwave', 'mwo', 'microwave oven', 'oven'],
            'WH': ['water heater', 'wh', 'heater', 'geyser'],
            'DF': ['deep freezer', 'df', 'deep freeze', 'chest freezer'],
            'CAC': ['commercial ac', 'cac', 'commercial air conditioner'],
            'AP': ['air purifier', 'ap', 'purifier', 'air cleaner'],
            'FL': ['front load', 'front loading'],
            'TL': ['top load', 'top loading'],
            'DC': ['direct cool', 'single door'],
            'FF': ['frost free', 'double door', 'no frost']
        }
        
        # Sales type mappings
        self.sales_type_mappings = {
            'primary': ['sales', 'primary sales', 'sellin', 'sell-in', 'sell in', 'primary'],
            'secondary': ['secondary', 'secondary sales', 'sellout', 'sell-out', 'sell out'],
            'salesthrough': ['salesthrough', 'sales through', 'sell-through', 'sellthru', 'sell thru'],
            'billing': ['billing sales', 'billing', 'invoice', 'invoiced']
        }
        
        # Time period patterns
        self.time_patterns = {
            'MTD': ['mtd', 'month to date', 'current month', 'this month'],
            'YTD': ['ytd', 'year to date', 'this year', 'current year'],
            'today': ['today', 'current day', 'as of today', "today's"],
            'yesterday': ['yesterday', 'previous day'],
            'last_month': ['last month', 'previous month'],
            'last_year': ['last year', 'previous year']
        }
        
        # Business metrics
        self.metric_patterns = {
            'target_achievement': ['target vs achievement', 'target achievement', 'vs target', 'achievement'],
            'growth': ['growth', 'vs', 'compared to', 'year over year', 'y-y', 'yoy'],
            'top_performance': ['top', 'highest', 'best'],
            'bottom_performance': ['bottom', 'lowest', 'worst'],
            'rotation': ['rotation', 'display rotation', 'bmr'],
            'hiend': ['hiend', 'hi-end', 'high end', 'high-end'],
            'contribution': ['contribution', 'share', 'percentage share'],
            'even_billing': ['even billing', 'billing ratio'],
            'overdue': ['overdue', 'od', 'o/d', 'outstanding'],
            'collection': ['collection', 'payment', 'recovery'],
            'ar': ['ar', 'amount receivable', 'receivable'],
            'aging': ['aging', 'ageing', 'age'],
            'pending': ['pending', 'outstanding', 'due'],
            'billing_points': ['billing points', 'billing point']
        }
        
        # Dimension patterns
        self.dimension_patterns = {
            'product': ['product', 'productwise', 'product wise', 'product-wise', 'category'],
            'branch': ['branch', 'branchwise', 'branch wise', 'branch-wise', 'office'],
            'zone': ['zone', 'zonewise', 'zone wise', 'zone-wise', 'region'],
            'state': ['state', 'statewise', 'state wise', 'state-wise'],
            'customer': ['customer', 'customerwise', 'customer wise', 'customer-wise', 'distributor', 'party'],
            'segment': ['segment', 'segmentwise', 'segment wise', 'segment-wise', 'classification'],
            'channel': ['channel', 'channelwise', 'channel wise', 'channel-wise'],
            'month': ['month', 'monthly', 'monthwise', 'month wise', 'month-wise']
        }
        
        # Business categories (matching template structure)
        self.business_categories = {
            'Sellin/Primary Sales': [
                'sales', 'sellin', 'primary', 'revenue', 'billing', 'target', 'achievement', 
                'growth', 'hiend', 'contribution', 'even billing'
            ],
            'Sellout/Secondary Sales': [
                'sellout', 'secondary', 'retail sales', 'rotation'
            ],
            'SalesThrough/Sell-Thru': [
                'salesthrough', 'sales through', 'sell-through', 'sellthru', 'billing points'
            ],
            'Collection': [
                'collection', 'payment', 'recovery', 'receipt'
            ],
            'AR Report and Overdue': [
                'overdue', 'od', 'outstanding', 'ar report', 'arod'
            ],
            'Product Display': [
                'display', 'rotation', 'bmr', 'display rotation', 'display quantity'
            ],
            'Distributor Aging': [
                'aging', 'ageing', 'stock age'
            ],
            'Pending OBD': [
                'pending obd', 'obd', 'outbound delivery'
            ],
            'Pending GRN': [
                'pending grn', 'grn', 'goods received'
            ]
        }

    def get_user_context(self, email: str) -> Optional[UserContext]:
        """Retrieve user context from MongoDB"""
        try:
            user_doc = self.users_collection.find_one({"email": email})
            if not user_doc:
                logger.warning(f"User not found: {email}")
                return None
            
            # Parse JSON fields safely
            def safe_parse_list(field_value):
                if isinstance(field_value, str):
                    try:
                        parsed = json.loads(field_value.replace("'", '"'))
                        return parsed if isinstance(parsed, list) else [parsed]
                    except:
                        return [field_value] if field_value else []
                return field_value if isinstance(field_value, list) else []
            
            def safe_parse_dict(field_value):
                if isinstance(field_value, str):
                    try:
                        return json.loads(field_value.replace("'", '"'))
                    except:
                        return {}
                return field_value if isinstance(field_value, dict) else {}
            
            return UserContext(
                user_id=str(user_doc.get('user_id', '')),
                usertype=user_doc.get('usertype', ''),
                username=user_doc.get('username', ''),
                access_to_tablename=safe_parse_list(user_doc.get('access_to_tablename', [])),
                branch=user_doc.get('branch', ''),
                state=user_doc.get('state', ''),
                zone=user_doc.get('zone', ''),
                email=user_doc.get('email', ''),
                product=safe_parse_list(user_doc.get('product', [])),
                productcode=safe_parse_list(user_doc.get('productcode', [])),
                table_conditions=safe_parse_dict(user_doc.get('table_conditions', {})),
                pbccode=user_doc.get('pbccode', ''),
                userloginid=user_doc.get('userloginid', '')
            )
            
        except Exception as e:
            logger.error(f"Error retrieving user context: {e}")
            return None

    def extract_products(self, query: str) -> List[str]:
        """Extract product codes from query"""
        query_lower = query.lower()
        products = []
        
        for product_code, variations in self.product_mappings.items():
            for variation in variations:
                if re.search(r'\b' + re.escape(variation) + r'\b', query_lower):
                    products.append(product_code)
                    break
        
        return list(set(products))

    def extract_sales_type(self, query: str) -> str:
        """Determine sales type from query"""
        query_lower = query.lower()
        
        # Check for specific sales types in priority order
        for sales_type, keywords in self.sales_type_mappings.items():
            for keyword in keywords:
                if re.search(r'\b' + re.escape(keyword) + r'\b', query_lower):
                    return sales_type
        
        # Default to primary sales
        return 'primary'

    def extract_time_period(self, query: str) -> Tuple[str, Dict[str, Any]]:
        """Extract and normalize time period"""
        query_lower = query.lower()
        
        # Year-over-year comparison
        yoy_pattern = r'(\w+)\s+(20\d{2})\s+vs\s+(\w+)\s+(20\d{2})'
        yoy_match = re.search(yoy_pattern, query_lower)
        if yoy_match:
            month1, year1, month2, year2 = yoy_match.groups()
            return "yoy_comparison", {
                'type': 'yoy_comparison',
                'period1': {'month': month1, 'year': int(year1)},
                'period2': {'month': month2, 'year': int(year2)}
            }
        
        # Specific month and year
        month_year_pattern = r'(january|february|march|april|may|june|july|august|september|october|november|december)\s+(20\d{2})'
        month_year_match = re.search(month_year_pattern, query_lower)
        if month_year_match:
            month_name, year = month_year_match.groups()
            month_num = list(calendar.month_name).index(month_name.title())
            return "specific_month", {
                'type': 'specific_month',
                'month': month_name,
                'year': int(year),
                'month_num': month_num
            }
        
        # Standard time periods
        for period, keywords in self.time_patterns.items():
            for keyword in keywords:
                if re.search(r'\b' + re.escape(keyword) + r'\b', query_lower):
                    return period.lower(), {'type': period.lower()}
        
        # Specific year
        year_match = re.search(r'\b(20\d{2})\b', query)
        if year_match:
            year = int(year_match.group(1))
            return "specific_year", {'type': 'specific_year', 'year': year}
        
        # Default to MTD
        return 'mtd', {'type': 'mtd'}

    def extract_metrics(self, query: str) -> List[str]:
        """Extract metric requirements"""
        query_lower = query.lower()
        metrics = []
        
        for metric_type, patterns in self.metric_patterns.items():
            for pattern in patterns:
                if re.search(r'\b' + re.escape(pattern) + r'\b', query_lower):
                    metrics.append(metric_type)
                    break
        
        # Extract top/bottom numbers
        top_match = re.search(r'top\s+(\d+)', query_lower)
        if top_match:
            metrics.append(f'top_{top_match.group(1)}')
        
        bottom_match = re.search(r'bottom\s+(\d+)', query_lower)
        if bottom_match:
            metrics.append(f'bottom_{bottom_match.group(1)}')
        
        return list(set(metrics))

    def extract_dimensions(self, query: str) -> List[str]:
        """Extract grouping dimensions"""
        query_lower = query.lower()
        dimensions = []
        
        for dimension, patterns in self.dimension_patterns.items():
            for pattern in patterns:
                if re.search(r'\b' + re.escape(pattern) + r'\b', query_lower):
                    dimensions.append(dimension)
                    break
        
        return list(set(dimensions))

    def extract_specific_entities(self, query: str) -> Dict[str, List[str]]:
        """Extract specific entity mentions"""
        entities = {
            'customers': [],
            'branches': [],
            'segments': []
        }
        
        query_lower = query.lower()
        
        # Common customer patterns from templates
        customer_patterns = [
            'reliance retail', 'crown vision', 'vasanth & co', 
            'new sky fairy electronics'
        ]
        
        # Common branch patterns
        branch_patterns = [
            'mumbai', 'delhi', 'bangalore', 'chennai', 'kolkata', 
            'pune', 'agra', 'bhopal'
        ]
        
        # Segment patterns
        segment_patterns = ['fl', 'tl', 'dc', 'ff']
        
        for pattern in customer_patterns:
            if pattern in query_lower:
                entities['customers'].append(pattern.title())
        
        for pattern in branch_patterns:
            if re.search(r'\b' + pattern + r'\b', query_lower):
                entities['branches'].append(pattern.title())
        
        for pattern in segment_patterns:
            if re.search(r'\b' + pattern + r'\b', query_lower):
                entities['segments'].append(pattern.upper())
        
        return entities

    def get_business_category(self, query: str, extracted_info: Dict) -> str:
        """Determine business category for template matching"""
        query_lower = query.lower()
        
        # Priority-based category detection
        category_scores = {}
        
        for category, keywords in self.business_categories.items():
            score = 0
            for keyword in keywords:
                if re.search(r'\b' + re.escape(keyword) + r'\b', query_lower):
                    score += 1
            if score > 0:
                category_scores[category] = score
        
        if category_scores:
            return max(category_scores, key=category_scores.get)
        
        # Default based on sales type
        sales_type = extracted_info.get('sales_type', 'primary')
        if sales_type == 'secondary':
            return 'Sellout/Secondary Sales'
        elif sales_type == 'salesthrough':
            return 'SalesThrough/Sell-Thru'
        else:
            return 'Sellin/Primary Sales'

    def normalize_query_terms(self, query: str, extracted_info: Dict) -> str:
        """Normalize query terms to match template vocabulary"""
        
        # Sales term normalizations
        normalizations = {
            # Sales types
            r'\bsell-in\b': 'sales',
            r'\bsell in\b': 'sales',
            r'\bsellin\b': 'sales',
            r'\bprimary sales\b': 'sales',
            r'\bsell-out\b': 'sellout',
            r'\bsell out\b': 'sellout',
            r'\bsecondary sales\b': 'sellout',
            r'\bsales through\b': 'salesthrough',
            r'\bsell-through\b': 'salesthrough',
            
            # Product terms
            r'\bair conditioner\b': 'AC',
            r'\brefrigerator\b': 'REF',
            r'\bwashing machine\b': 'WM',
            
            # Time terms
            r'\bthis month\b': 'MTD',
            r'\bcurrent month\b': 'MTD',
            r'\bmonth to date\b': 'MTD',
            r'\bthis year\b': 'YTD',
            r'\byear to date\b': 'YTD',
            
            # Dimension terms
            r'\bproductwise\b': 'product-wise',
            r'\bproduct wise\b': 'product-wise',
            r'\bbranchwise\b': 'branch-wise',
            r'\bbranch wise\b': 'branch-wise',
            r'\bzonewise\b': 'zone-wise',
            r'\bzone wise\b': 'zone-wise',
            
            # Other terms
            r'\bhigh end\b': 'Hi-end',
            r'\bhigh-end\b': 'Hi-end',
            r'\bshow me\b': 'show',
            r'\bgive me\b': 'show',
            r'\bwhat\'s\b': 'what is'
        }
        
        for pattern, replacement in normalizations.items():
            query = re.sub(pattern, replacement, query, flags=re.IGNORECASE)
        
        # Add current year to month names without years
        month_pattern = r'\b(january|february|march|april|may|june|july|august|september|october|november|december)\b'
        if re.search(month_pattern, query, re.IGNORECASE) and not re.search(r'\b20\d{2}\b', query):
            query = re.sub(month_pattern, f'\\1 {self.current_year}', query, flags=re.IGNORECASE)
        
        # Clean up formatting
        query = re.sub(r'\s+', ' ', query.strip())
        if query.endswith('?'):
            query = query[:-1]
        
        return query

    def generate_template_context(self, extracted_info: Dict, user_context: UserContext) -> Dict[str, Any]:
        """Generate context for template matching"""
        
        context = {
            'category': extracted_info['business_category'],
            'sales_type': extracted_info['sales_type'],
            'time_period': extracted_info['time_period'],
            'products': extracted_info['products'],
            'dimensions': extracted_info['dimensions'],
            'metrics': extracted_info['metrics'],
            'entities': extracted_info['specific_entities']
        }
        
        # Add placeholder suggestions
        placeholders = {}
        
        if extracted_info['dimensions']:
            primary_dim = extracted_info['dimensions'][0]
            column_mapping = {
                'product': 'sellin_primary_sales_productcode',
                'branch': 'sellin_primary_sales_branch',
                'zone': 'sellin_primary_sales_zone',
                'customer': 'sellin_primary_sales_customername',
                'segment': 'sellin_primary_sales_segment'
            }
            placeholders['COLUMN_ENTITY'] = column_mapping.get(primary_dim, primary_dim)
        
        if extracted_info['products']:
            placeholders['PRODUCTCODE'] = extracted_info['products'][0]
        
        # Extract N for top/bottom queries
        for metric in extracted_info['metrics']:
            if metric.startswith('top_') or metric.startswith('bottom_'):
                placeholders['N'] = metric.split('_')[1]
                break
        
        context['suggested_placeholders'] = placeholders
        
        return context

    def refine_query(self, query: str, user_email: str) -> Dict[str, Any]:
        """Main method to refine natural language query"""
        
        try:
            # Get user context
            user_context = self.get_user_context(user_email)
            if not user_context:
                return {
                    "success": False,
                    "error": "User authentication failed",
                    "message": "Unable to retrieve user context"
                }
            
            # Extract semantic information
            products = self.extract_products(query)
            sales_type = self.extract_sales_type(query)
            time_period_type, time_info = self.extract_time_period(query)
            metrics = self.extract_metrics(query)
            dimensions = self.extract_dimensions(query)
            specific_entities = self.extract_specific_entities(query)
            
            extracted_info = {
                'products': products,
                'sales_type': sales_type,
                'time_period': time_info,
                'metrics': metrics,
                'dimensions': dimensions,
                'specific_entities': specific_entities
            }
            
            # Determine business category
            business_category = self.get_business_category(query, extracted_info)
            extracted_info['business_category'] = business_category
            
            # Normalize query terms
            refined_query = self.normalize_query_terms(query, extracted_info)
            
            # Generate template context
            template_context = self.generate_template_context(extracted_info, user_context)
            
            # User access filters
            user_filters = []
            if user_context.zone:
                user_filters.append(f"Zone: {user_context.zone}")
            if user_context.state:
                user_filters.append(f"State: {user_context.state}")
            if user_context.branch:
                user_filters.append(f"Branch: {user_context.branch}")
            if user_context.productcode:
                user_filters.append(f"Product Access: {', '.join(user_context.productcode)}")
            
            return {
                "success": True,
                "original_query": query,
                "refined_query": refined_query,
                "semantic_analysis": {
                    "products_detected": products,
                    "sales_type": sales_type,
                    "time_period": time_info,
                    "metrics_identified": metrics,
                    "dimensions_found": dimensions,
                    "business_category": business_category,
                    "specific_entities": specific_entities
                },
                "template_context": template_context,
                "user_context": {
                    "user_type": user_context.usertype,
                    "username": user_context.username,
                    "access_filters": user_filters,
                    "table_access": user_context.access_to_tablename,
                    "zone": user_context.zone,
                    "state": user_context.state,
                    "branch": user_context.branch,
                    "product_access": user_context.productcode
                },
                "processing_metadata": {
                    "timestamp": datetime.now().isoformat(),
                    "semantic_version": "2.0",
                    "ready_for_template_matching": True
                }
            }
            
        except Exception as e:
            logger.error(f"Error in query refinement: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Query refinement failed"
            }

    def close_connections(self):
        """Close MongoDB connections"""
        try:
            self.mongo_client.close()
            logger.info("MongoDB connections closed")
        except Exception as e:
            logger.error(f"Error closing connections: {e}")

# Factory function
def create_semantic_layer() -> SemanticLayer:
    """Create semantic layer instance"""
    return SemanticLayer()

# Main processing function
def process_query(query: str, user_email: str) -> Dict[str, Any]:
    """
    Main entry point for semantic processing
    
    Args:
        query: Natural language query
        user_email: User email for context retrieval
    
    Returns:
        Dict with refinement results
    """
    semantic_layer = create_semantic_layer()
    
    try:
        result = semantic_layer.refine_query(query, user_email)
        
        if result["success"]:
            logger.info(f"✅ Query refined successfully")
            logger.info(f"📝 Original: {result['original_query']}")
            logger.info(f"🔧 Refined: {result['refined_query']}")
            logger.info(f"📊 Category: {result['semantic_analysis']['business_category']}")
        else:
            logger.error(f"❌ Query refinement failed: {result.get('error')}")
        
        return result
        
    finally:
        semantic_layer.close_connections()

# Example usage and testing
if __name__ == "__main__":
    # Test queries
    test_queries = [
        "What is the product-wise sales YTD? ",
        "Show Month wise Sales for 2024", 
        "What is REF BMR rotation for December 2024?",
        "Compare the October 2024 Vs October 2023 sales ",
        "What is the BMR rotation for December 2024? "
    ]
    
    test_email = "zhangyunj@haier.com"
    
    for query in test_queries:
        print(f"\n🔍 Testing: {query}")
        result = process_query(query, test_email)
        if result["success"]:
            print(f"✅ Refined: {result['refined_query']}")
            print(f"📊 Category: {result['semantic_analysis']['business_category']}")
        else:
            print(f"❌ Failed: {result['error']}")