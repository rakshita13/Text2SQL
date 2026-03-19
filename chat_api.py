# chat_api.py - Complete FastAPI Chat API with Simple Persistence and Dashboard Integration
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Any, Union
from datetime import datetime
import uuid
import logging
import asyncio
import json
import re
import requests
from contextlib import asynccontextmanager
from enum import Enum

# Import your existing pipeline and persistence
from main import Text2SQLPipeline
from simple_persistence import SimpleChatPersistence

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Dashboard-related Enums and Models (copied from dashboard_api)
class DashboardItemType(str, Enum):
    QUERY_RESULT = "query_result"
    CHART = "chart"
    METRIC = "metric"
    INSIGHT = "insight"

class DashboardVisibility(str, Enum):
    PRIVATE = "private"
    SHARED = "shared"
    PUBLIC = "public"

class ChartType(str, Enum):
    BAR = "bar"
    LINE = "line"
    PIE = "pie"
    TABLE = "table"
    METRIC_CARD = "metric_card"
    SCATTER = "scatter"

# Pydantic Models for Request/Response
class ChatRequest(BaseModel):
    query: str = Field(..., description="User's natural language query", min_length=1)
    user_email: str = Field(..., description="User's email address")
    conversation_id: Optional[str] = Field(None, description="Existing conversation ID for context")
    include_insights: bool = Field(True, description="Whether to include data insights")
    
    class Config:
        schema_extra = {
            "example": {
                "query": "What is the product-wise sales YTD?",
                "user_email": "user@company.com",
                "conversation_id": "conv_123",
                "include_insights": True
            }
        }

class DataInsights(BaseModel):
    total_rows: int
    key_metrics: Dict[str, Union[int, float, str]] = {}
    trends: List[str] = []
    top_performers: List[Dict[str, Any]] = []
    summary: str = ""
    
    class Config:
        schema_extra = {
            "example": {
                "total_rows": 25,
                "key_metrics": {
                    "total_sales": 2500000,
                    "average_per_product": 100000,
                    "growth_rate": "15.3%"
                },
                "trends": [
                    "Strong YTD growth in electronics category",
                    "Q4 showing acceleration in premium products",
                    "Regional performance varies significantly"
                ],
                "top_performers": [
                    {"name": "Product A", "value": 500000, "context": "Leading in premium segment"},
                    {"name": "Product B", "value": 350000, "context": "Consistent performer across regions"}
                ],
                "summary": "Sales analysis reveals strong performance with 15.3% YTD growth driven by premium products. Recommendations: Focus marketing on top performers, investigate regional disparities."
            }
        }

class PipelineSteps(BaseModel):
    semantic_processing: Dict[str, Any] = {}
    template_matching: Dict[str, Any] = {}
    access_validation: Dict[str, Any] = {}
    sql_generation: Dict[str, Any] = {}
    sql_execution: Dict[str, Any] = {}

class ChatResponse(BaseModel):
    success: bool
    conversation_id: str
    query_id: str
    
    # Core Response Data
    original_query: str
    sql_query: Optional[str] = None
    
    # Results
    data: List[Dict[str, Any]] = []
    row_count: int = 0
    columns: List[str] = []
    
    # Insights (if requested)
    insights: Optional[DataInsights] = None
    
    # Metadata
    execution_time: float = 0.0
    corrections_applied: List[Dict[str, Any]] = []
    pipeline_steps: Optional[PipelineSteps] = None
    
    # Error handling
    error: Optional[str] = None
    error_type: Optional[str] = None
    
    # Timestamps
    timestamp: datetime
    
    class Config:
        schema_extra = {
            "example": {
                "success": True,
                "conversation_id": "conv_123",
                "query_id": "query_456",
                "original_query": "What is the product-wise sales YTD?",
                "sql_query": "SELECT product_name, SUM(sales_amount) FROM sales WHERE date >= '2024-01-01' GROUP BY product_name;",
                "data": [{"product_name": "Product A", "sum": 150000}],
                "row_count": 5,
                "columns": ["product_name", "sum"],
                "insights": {
                    "total_rows": 5,
                    "key_metrics": {"total_sales": 750000},
                    "summary": "Top performing product shows 35% growth YTD"
                },
                "execution_time": 2.5,
                "timestamp": "2024-08-01T10:30:00"
            }
        }

# Dashboard Integration Models
class SaveToDashboardRequest(BaseModel):
    conversation_id: str
    query_id: str
    user_email: str
    original_query: str
    sql_query: str
    data: List[Dict[str, Any]]
    columns: List[str]
    row_count: int
    insights: Optional[Dict] = None
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    chart_type: ChartType = Field(default=ChartType.TABLE)
    tags: List[str] = Field(default=[])
    is_pinned: bool = Field(default=False)

class DashboardItemInput(BaseModel):
    """Input model for creating dashboard items from chat results"""
    
    # Source Information
    conversation_id: str = Field(..., description="Source conversation ID")
    query_id: str = Field(..., description="Source query ID")
    user_email: str = Field(..., description="User email")
    
    # Query Context
    original_query: str = Field(..., description="Original natural language query")
    sql_query: str = Field(..., description="Generated SQL query")
    
    # Results Data
    data: List[Dict[str, Any]] = Field(..., description="Query result data")
    columns: List[str] = Field(..., description="Column names")
    row_count: int = Field(..., description="Number of rows returned")
    
    # Insights (Optional)
    insights: Optional[Dict[str, Any]] = Field(None, description="AI-generated insights")
    
    # Dashboard Configuration
    title: str = Field(..., description="Dashboard item title", min_length=1, max_length=200)
    description: Optional[str] = Field(None, description="Dashboard item description", max_length=500)
    dashboard_type: DashboardItemType = Field(default=DashboardItemType.QUERY_RESULT, description="Type of dashboard item")
    chart_type: Optional[ChartType] = Field(None, description="Chart visualization type")
    visibility: DashboardVisibility = Field(default=DashboardVisibility.PRIVATE, description="Visibility level")
    
    # Metadata
    tags: List[str] = Field(default=[], description="Tags for categorization")
    is_pinned: bool = Field(default=False, description="Whether item is pinned")

# Enhanced Dashboard Persistence Manager (simplified version for chat API)
class DashboardManager:
    """Simplified dashboard manager for direct integration with chat API"""
    
    def __init__(self, simple_persistence: SimpleChatPersistence):
        self.persistence = simple_persistence
        self.dashboard_collection = self.persistence.db.dashboard_items
        self._create_dashboard_indexes()
    
    def _create_dashboard_indexes(self):
        """Create indexes specific to dashboard operations"""
        try:
            # Basic indexes for dashboard collection
            self.dashboard_collection.create_index([("user_email", 1)])
            self.dashboard_collection.create_index([("dashboard_id", 1)])
            self.dashboard_collection.create_index([("created_at", -1)])
            self.dashboard_collection.create_index([("user_email", 1), ("created_at", -1)])
            logger.info("✅ Dashboard indexes created")
        except Exception as e:
            logger.warning(f"⚠️ Dashboard index creation warning: {e}")
    
    def create_dashboard_item(self, item_input: DashboardItemInput) -> str:
        """Create a new dashboard item"""
        try:
            dashboard_id = str(uuid.uuid4())
            now = datetime.utcnow()
            
            # Limit data for storage (first 1000 rows)
            data_to_store = item_input.data[:1000] if item_input.data else []
            
            dashboard_doc = {
                "dashboard_id": dashboard_id,
                "user_email": item_input.user_email,
                
                # Source information
                "conversation_id": item_input.conversation_id,
                "query_id": item_input.query_id,
                
                # Content
                "title": item_input.title,
                "description": item_input.description,
                "dashboard_type": item_input.dashboard_type.value,
                "chart_type": item_input.chart_type.value if item_input.chart_type else None,
                
                # Query context
                "original_query": item_input.original_query,
                "sql_query": item_input.sql_query,
                
                # Data
                "data": data_to_store,
                "columns": item_input.columns,
                "row_count": item_input.row_count,
                "data_truncated": len(item_input.data) > 1000 if item_input.data else False,
                
                # Insights
                "insights": item_input.insights,
                
                # Metadata
                "tags": item_input.tags,
                "visibility": item_input.visibility.value,
                "is_pinned": item_input.is_pinned,
                "is_favorite": False,
                
                # Timestamps
                "created_at": now,
                "updated_at": now,
                "last_accessed": now,
                
                # Statistics
                "access_count": 1
            }
            
            self.dashboard_collection.insert_one(dashboard_doc)
            
            logger.info(f"📊 Dashboard item created: {dashboard_id} for {item_input.user_email}")
            return dashboard_id
            
        except Exception as e:
            logger.error(f"❌ Failed to create dashboard item: {e}")
            raise
    
    def get_user_dashboard_items(self, user_email: str, limit: int = 50) -> List[Dict]:
        """Get user's dashboard items"""
        try:
            items = list(
                self.dashboard_collection.find(
                    {"user_email": user_email},
                    {"_id": 0}
                ).sort([("is_pinned", -1), ("updated_at", -1)])
                .limit(limit)
            )
            
            return items
            
        except Exception as e:
            logger.error(f"❌ Failed to get dashboard items: {e}")
            return []

# Global service instances
pipeline_instance = None
simple_persistence = None
dashboard_manager = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan - startup and shutdown"""
    global pipeline_instance, simple_persistence, dashboard_manager
    
    # Startup
    try:
        logger.info("🚀 Initializing Text2SQL Pipeline...")
        pipeline_instance = Text2SQLPipeline()
        logger.info("✅ Text2SQL Pipeline initialized successfully")
        
        logger.info("🗄️ Initializing Simple Persistence...")
        simple_persistence = SimpleChatPersistence()
        logger.info("✅ Simple Persistence initialized successfully")
        
        logger.info("📊 Initializing Dashboard Manager...")
        dashboard_manager = DashboardManager(simple_persistence)
        logger.info("✅ Dashboard Manager initialized successfully")
        
        yield
    except Exception as e:
        logger.error(f"❌ Failed to initialize services: {e}")
        raise
    finally:
        # Shutdown
        if pipeline_instance:
            try:
                pipeline_instance.close_connections()
                logger.info("✅ Pipeline connections closed")
            except Exception as e:
                logger.error(f"❌ Error closing pipeline connections: {e}")
        
        if simple_persistence:
            try:
                simple_persistence.close_connection()
                logger.info("✅ Simple persistence connection closed")
            except Exception as e:
                logger.error(f"❌ Error closing persistence connection: {e}")

# Initialize FastAPI app
app = FastAPI(
    title="Text2SQL Chat API with Dashboard Integration",
    description="Convert natural language queries to SQL with data insights, conversation persistence, and dashboard creation",
    version="2.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure based on your frontend URL in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Main Chat API Endpoint
@app.post("/chat", response_model=ChatResponse, summary="Process Natural Language Query")
async def chat_query(
    request: ChatRequest,
    background_tasks: BackgroundTasks
) -> ChatResponse:
    """
    Process a natural language query and return SQL with results and insights.
    Automatically handles conversation persistence in MongoDB.
    
    This endpoint:
    1. Creates/updates user session in MongoDB
    2. Creates/updates conversation with conversation_id
    3. Processes natural language through the Text2SQL pipeline
    4. Executes the generated SQL query
    5. Returns results with optional insights
    6. Handles errors and corrections automatically
    """
    
    # Generate unique IDs
    query_id = str(uuid.uuid4())
    start_time = datetime.now()
    
    logger.info(f"🔍 Processing chat query: '{request.query}' for user: {request.user_email}")
    
    try:
        # Validate services are initialized
        if not pipeline_instance:
            raise HTTPException(
                status_code=503, 
                detail="Text2SQL pipeline not initialized. Please try again later."
            )
        
        if not simple_persistence:
            raise HTTPException(
                status_code=503, 
                detail="Persistence service not available. Please try again later."
            )
        
        # Handle conversation persistence
        conversation_id = request.conversation_id
        if not conversation_id:
            # Create new conversation
            conversation_id = simple_persistence.create_conversation(
                request.user_email,
                request.query[:50] + "..." if len(request.query) > 50 else request.query
            )
            logger.info(f"💬 New conversation created: {conversation_id}")
        else:
            # Update existing conversation
            simple_persistence.update_conversation(conversation_id, request.query)
            logger.info(f"💬 Conversation updated: {conversation_id}")
        
        # Process query through your existing pipeline
        logger.info("🧠 Running Text2SQL pipeline...")
        pipeline_result = pipeline_instance.process_query(request.query, request.user_email)
        
        # Calculate execution time
        execution_time = (datetime.now() - start_time).total_seconds()
        
        # Prepare base response
        response_data = {
            "success": pipeline_result["success"],
            "conversation_id": conversation_id,
            "query_id": query_id,
            "original_query": request.query,
            "sql_query": pipeline_result.get("sql_query"),
            "execution_time": execution_time,
            "corrections_applied": pipeline_result.get("corrections_applied", []),
            "timestamp": datetime.now()
        }
        
        if pipeline_result["success"]:
            # Extract results
            final_result = pipeline_result.get("final_result", {})
            data = final_result.get("data", [])
            columns = final_result.get("columns", [])
            row_count = final_result.get("row_count", 0)
            
            response_data.update({
                "data": data,
                "columns": columns,
                "row_count": row_count
            })
            
            # Generate LLM-powered insights if requested
            if request.include_insights and data:
                logger.info("🤖 Generating LLM-powered insights...")
                insights = await generate_llm_insights(
                    data=data, 
                    columns=columns, 
                    original_query=request.query,
                    sql_query=pipeline_result.get("sql_query", "")
                )
                response_data["insights"] = insights
            
            # Include pipeline steps for debugging (optional)
            if pipeline_result.get("steps"):
                response_data["pipeline_steps"] = PipelineSteps(**pipeline_result["steps"])
            
            logger.info(f"✅ Query processed successfully: {row_count} rows returned")
            
        else:
            # Handle errors
            error_msg = pipeline_result.get("error", "Unknown error occurred")
            response_data.update({
                "error": error_msg,
                "error_type": classify_error_type(error_msg),
                "data": [],
                "columns": [],
                "row_count": 0
            })
            
            logger.error(f"❌ Query processing failed: {error_msg}")
        
        # Create response object
        chat_response = ChatResponse(**response_data)
        
        return chat_response
        
    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        # Handle unexpected errors
        execution_time = (datetime.now() - start_time).total_seconds()
        logger.error(f"❌ Unexpected error in chat API: {e}")
        
        error_response = ChatResponse(
            success=False,
            conversation_id=request.conversation_id or str(uuid.uuid4()),
            query_id=query_id,
            original_query=request.query,
            error=f"Internal server error: {str(e)}",
            error_type="system_error",
            execution_time=execution_time,
            timestamp=datetime.now(),
            data=[],
            columns=[],
            row_count=0
        )
        
        return error_response

# Dashboard Integration Endpoints

@app.post("/chat/save-to-dashboard", summary="Save Chat Result to Dashboard")
async def save_chat_result_to_dashboard(request: SaveToDashboardRequest):
    """
    Save chat result directly to dashboard.
    This is called from the frontend with the complete chat result data.
    """
    try:
        if not dashboard_manager:
            raise HTTPException(status_code=503, detail="Dashboard service not available")
        
        logger.info(f"📊 Saving to dashboard: '{request.title}' for {request.user_email}")
        
        # Create dashboard item input
        dashboard_input = DashboardItemInput(
            conversation_id=request.conversation_id,
            query_id=request.query_id,
            user_email=request.user_email,
            original_query=request.original_query,
            sql_query=request.sql_query,
            data=request.data,
            columns=request.columns,
            row_count=request.row_count,
            insights=request.insights,
            title=request.title,
            description=request.description,
            dashboard_type=DashboardItemType.QUERY_RESULT,
            chart_type=request.chart_type,
            visibility=DashboardVisibility.PRIVATE,
            tags=request.tags,
            is_pinned=request.is_pinned
        )
        
        # Create dashboard item using the dashboard manager
        dashboard_id = dashboard_manager.create_dashboard_item(dashboard_input)
        
        return {
            "success": True,
            "dashboard_id": dashboard_id,
            "message": "Successfully saved to dashboard",
            "title": request.title
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to save to dashboard: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/users/{user_email}/dashboard-items", summary="Get User Dashboard Items")
async def get_user_dashboard_items(user_email: str, limit: int = 50):
    """Get user's dashboard items (simplified version)"""
    try:
        if not dashboard_manager:
            raise HTTPException(status_code=503, detail="Dashboard service not available")
        
        items = dashboard_manager.get_user_dashboard_items(user_email, limit)
        
        return {
            "user_email": user_email,
            "total_items": len(items),
            "items": items
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to get dashboard items: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Persistence API Endpoints (from original implementation)
@app.get("/users/{user_email}/conversations", summary="Get User Conversations")
async def get_user_conversations(user_email: str, limit: int = 20):
    """Get user's conversation history from MongoDB"""
    try:
        if not simple_persistence:
            raise HTTPException(status_code=503, detail="Persistence service not available")
        
        conversations = simple_persistence.get_user_conversations(user_email, limit)
        return {
            "user_email": user_email,
            "total_conversations": len(conversations),
            "conversations": conversations
        }
    except Exception as e:
        logger.error(f"❌ Failed to get conversations: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/conversations/{conversation_id}", summary="Get Conversation Info")
async def get_conversation_info(conversation_id: str):
    """Get detailed information about a specific conversation"""
    try:
        if not simple_persistence:
            raise HTTPException(status_code=503, detail="Persistence service not available")
        
        conversation = simple_persistence.get_conversation_info(conversation_id)
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")
        
        return conversation
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to get conversation info: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/conversations/{conversation_id}", summary="Delete Conversation")
async def delete_conversation(conversation_id: str, user_email: str):
    """Delete a conversation (with ownership verification)"""
    try:
        if not simple_persistence:
            raise HTTPException(status_code=503, detail="Persistence service not available")
        
        success = simple_persistence.delete_conversation(conversation_id, user_email)
        if not success:
            raise HTTPException(status_code=404, detail="Conversation not found or access denied")
        
        return {"message": "Conversation deleted successfully", "conversation_id": conversation_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to delete conversation: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/users/{user_email}/info", summary="Get User Info")
async def get_user_info(user_email: str):
    """Get user information and create user if doesn't exist"""
    try:
        if not simple_persistence:
            raise HTTPException(status_code=503, detail="Persistence service not available")
        
        user_info = simple_persistence.get_user_info(user_email)
        if not user_info:
            # Create user if doesn't exist
            user_info = simple_persistence.create_user_session(user_email)
        
        return user_info
    except Exception as e:
        logger.error(f"❌ Failed to get user info: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/users/{user_email}/session", summary="Create User Session")
async def create_user_session(user_email: str):
    """Explicitly create or update user session"""
    try:
        if not simple_persistence:
            raise HTTPException(status_code=503, detail="Persistence service not available")
        
        user_info = simple_persistence.create_user_session(user_email)
        return user_info
    except Exception as e:
        logger.error(f"❌ Failed to create user session: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Health Check Endpoint
@app.get("/health", summary="Health Check")
async def health_check():
    """Check if the API, pipeline, and database are healthy"""
    try:
        health_status = {
            "status": "healthy",
            "timestamp": datetime.now(),
            "services": {}
        }
        
        # Check pipeline status
        pipeline_status = "ready" if pipeline_instance else "not_initialized"
        health_status["services"]["text2sql_pipeline"] = pipeline_status
        
        # Check pipeline database connections
        if pipeline_instance:
            mongo_status = "connected" if hasattr(pipeline_instance, 'mongo_client') else "disconnected"
            pg_status = "connected" if (hasattr(pipeline_instance, 'pg_connection') and 
                                     not pipeline_instance.pg_connection.closed) else "disconnected"
            health_status["services"]["mongodb_pipeline"] = mongo_status
            health_status["services"]["postgresql"] = pg_status
        
        # Check simple persistence
        if simple_persistence:
            try:
                simple_persistence.collection.find_one({}, {"_id": 1})
                health_status["services"]["mongodb_persistence"] = "connected"
            except Exception:
                health_status["services"]["mongodb_persistence"] = "disconnected"
        else:
            health_status["services"]["mongodb_persistence"] = "not_initialized"
        
        # Check dashboard manager
        if dashboard_manager:
            try:
                dashboard_manager.dashboard_collection.find_one({}, {"_id": 1})
                health_status["services"]["dashboard_manager"] = "connected"
            except Exception:
                health_status["services"]["dashboard_manager"] = "disconnected"
        else:
            health_status["services"]["dashboard_manager"] = "not_initialized"
        
        # Overall health assessment
        unhealthy_services = [k for k, v in health_status["services"].items() 
                            if v in ["unhealthy", "not_initialized", "disconnected"]]
        
        if unhealthy_services:
            health_status["status"] = "degraded"
            health_status["issues"] = unhealthy_services
        
        return health_status
        
    except Exception as e:
        return {
            "status": "unhealthy",
            "timestamp": datetime.now(),
            "error": str(e)
        }

# Helper Functions
async def generate_llm_insights(
    data: List[Dict[str, Any]], 
    columns: List[str], 
    original_query: str,
    sql_query: str
) -> DataInsights:
    """Generate intelligent insights using LLM from actual query results"""
    try:
        if not data:
            return DataInsights(total_rows=0, summary="No data returned")
        
        # Prepare data summary for LLM
        data_preview = data[:10]  # First 10 rows for context
        row_count = len(data)
        
        # Create insights prompt
        insights_prompt = f"""
Analyze the following SQL query results and provide business insights:

ORIGINAL QUESTION: {original_query}
SQL QUERY EXECUTED: {sql_query}
TOTAL ROWS: {row_count}
COLUMNS: {', '.join(columns)}

SAMPLE DATA (first 10 rows):
{format_data_for_llm(data_preview)}

Please provide:
1. KEY METRICS: Extract 3-5 most important numerical insights
2. TRENDS: Identify any patterns, growth, or concerning trends
3. TOP PERFORMERS: Highlight top 3 standout items/categories
4. BUSINESS SUMMARY: 2-3 sentence executive summary of findings
5. ACTIONABLE RECOMMENDATIONS: 2-3 specific business recommendations

Format your response as JSON:
{{
    "key_metrics": {{"metric_name": value, ...}},
    "trends": ["trend1", "trend2", ...],
    "top_performers": [{{"name": "item", "value": number, "context": "explanation"}}, ...],
    "summary": "executive summary text",
    "recommendations": ["recommendation1", "recommendation2", ...]
}}
"""

        # Get LLM insights using the same OpenAI client from pipeline
        if not pipeline_instance or not hasattr(pipeline_instance, 'openai_client'):
            logger.warning("⚠️ OpenAI client not available, using basic insights")
            return generate_basic_insights(data, columns, original_query)
        
        logger.info("🤖 Generating LLM-powered insights...")
        
        response = pipeline_instance.openai_client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a business intelligence analyst. Analyze data and provide actionable insights in JSON format. Be specific with numbers and practical with recommendations."},
                {"role": "user", "content": insights_prompt}
            ],
            temperature=0.3,
            max_tokens=1000
        )
        
        # Parse LLM response
        llm_response = response.choices[0].message.content.strip()
        
        # Clean and parse JSON
        llm_response = clean_json_response(llm_response)
        
        try:
            parsed_insights = json.loads(llm_response)
            
            # Create DataInsights object from LLM response
            insights = DataInsights(
                total_rows=row_count,
                key_metrics=parsed_insights.get("key_metrics", {}),
                trends=parsed_insights.get("trends", []),
                top_performers=parsed_insights.get("top_performers", []),
                summary=parsed_insights.get("summary", "Analysis completed")
            )
            
            # Add recommendations to summary if available
            recommendations = parsed_insights.get("recommendations", [])
            if recommendations:
                insights.summary += f" | Recommendations: {'; '.join(recommendations[:2])}"
            
            logger.info("✅ LLM insights generated successfully")
            return insights
            
        except json.JSONDecodeError as e:
            logger.error(f"❌ Failed to parse LLM response as JSON: {e}")
            # Fallback to basic insights
            return generate_basic_insights(data, columns, original_query)
        
    except Exception as e:
        logger.error(f"❌ Error generating LLM insights: {e}")
        return generate_basic_insights(data, columns, original_query)

def format_data_for_llm(data: List[Dict[str, Any]]) -> str:
    """Format data rows for LLM consumption"""
    try:
        if not data:
            return "No data available"
        
        # Convert to readable format
        formatted_rows = []
        for i, row in enumerate(data, 1):
            row_str = f"Row {i}: " + ", ".join([f"{k}={v}" for k, v in row.items()])
            formatted_rows.append(row_str)
        
        return "\n".join(formatted_rows)
    except Exception as e:
        return f"Data formatting error: {e}"

def clean_json_response(response: str) -> str:
    """Clean LLM response to extract valid JSON"""
    try:
        # Remove markdown code blocks
        response = response.replace("```json", "").replace("```", "")
        
        # Extract JSON object
        import re
        json_match = re.search(r'\{.*\}', response, re.DOTALL)
        if json_match:
            return json_match.group(0)
        
        return response.strip()
    except Exception:
        return response

def generate_basic_insights(data: List[Dict[str, Any]], columns: List[str], original_query: str) -> DataInsights:
    """Fallback basic insights when LLM is unavailable"""
    try:
        insights = DataInsights(total_rows=len(data))
        
        # Basic numeric analysis
        numeric_columns = []
        for col in columns:
            if data and data[0].get(col) is not None:
                try:
                    float(data[0][col])
                    numeric_columns.append(col)
                except (ValueError, TypeError):
                    pass
        
        # Calculate basic metrics
        for col in numeric_columns[:3]:
            values = [float(row.get(col, 0)) for row in data if row.get(col) is not None]
            if values:
                insights.key_metrics[f"{col}_total"] = sum(values)
                insights.key_metrics[f"{col}_average"] = sum(values) / len(values)
        
        # Basic summary
        insights.summary = f"Basic analysis: {len(data)} records with {len(numeric_columns)} numeric metrics"
        insights.trends = ["Basic analysis - upgrade to LLM insights for detailed trends"]
        insights.top_performers = data[:3] if data else []
        
        return insights
        
    except Exception as e:
        logger.error(f"❌ Error in basic insights: {e}")
        return DataInsights(total_rows=len(data) if data else 0, summary="Insights generation failed")

def classify_error_type(error_message: str) -> str:
    """Classify error types for better error handling"""
    error_lower = error_message.lower()
    
    if "access" in error_lower or "permission" in error_lower:
        return "access_denied"
    elif "column" in error_lower and "not exist" in error_lower:
        return "schema_error"
    elif "table" in error_lower and "not exist" in error_lower:
        return "schema_error"
    elif "syntax" in error_lower:
        return "sql_syntax_error"
    elif "template" in error_lower:
        return "template_matching_error"
    elif "semantic" in error_lower:
        return "semantic_processing_error"
    else:
        return "general_error"

# Error Handlers
@app.exception_handler(404)
async def not_found_handler(request, exc):
    return JSONResponse(
        status_code=404,
        content={"error": "Endpoint not found", "detail": "The requested endpoint does not exist"}
    )

@app.exception_handler(500)
async def internal_error_handler(request, exc):
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "detail": "An unexpected error occurred"}
    )

if __name__ == "__main__":
    import uvicorn
    
    logger.info("🚀 Starting Text2SQL Chat API with Dashboard Integration...")
    uvicorn.run(
        "chat_api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )