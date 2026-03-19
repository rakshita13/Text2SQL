# dashboard_api.py - Dashboard API for saving and managing chat query results
from fastapi import FastAPI, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timedelta
from enum import Enum
import uuid
import logging
from simple_persistence import SimpleChatPersistence

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Enums for dashboard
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

# Pydantic Models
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
    
    class Config:
        schema_extra = {
            "example": {
                "conversation_id": "conv_123",
                "query_id": "query_456",
                "user_email": "user@company.com",
                "original_query": "Show me sales by region this quarter",
                "sql_query": "SELECT region, SUM(sales) as total_sales FROM sales WHERE quarter = 'Q4' GROUP BY region",
                "data": [
                    {"region": "North", "total_sales": 150000},
                    {"region": "South", "total_sales": 120000}
                ],
                "columns": ["region", "total_sales"],
                "row_count": 2,
                "insights": {
                    "key_metrics": {"total_sales": 270000},
                    "summary": "North region leads with 56% of total sales"
                },
                "title": "Q4 Sales by Region",
                "description": "Regional sales performance for Q4 2024",
                "dashboard_type": "query_result",
                "chart_type": "bar",
                "tags": ["sales", "regional", "q4"],
                "is_pinned": True
            }
        }

class DashboardItem(BaseModel):
    """Dashboard item response model"""
    
    # Identifiers
    dashboard_id: str
    user_email: str
    
    # Source Information
    conversation_id: str
    query_id: str
    
    # Content
    title: str
    description: Optional[str]
    dashboard_type: DashboardItemType
    chart_type: Optional[ChartType]
    
    # Query Context
    original_query: str
    sql_query: str
    
    # Data (first 100 rows for performance)
    data_preview: List[Dict[str, Any]]
    columns: List[str]
    row_count: int
    
    # Insights
    insights: Optional[Dict[str, Any]]
    
    # Metadata
    tags: List[str]
    visibility: DashboardVisibility
    is_pinned: bool
    is_favorite: bool = False
    
    # Timestamps
    created_at: datetime
    updated_at: datetime
    last_accessed: Optional[datetime]
    
    # Statistics
    access_count: int = 0

class DashboardItemUpdate(BaseModel):
    """Model for updating dashboard items"""
    title: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    chart_type: Optional[ChartType] = None
    tags: Optional[List[str]] = None
    visibility: Optional[DashboardVisibility] = None
    is_pinned: Optional[bool] = None
    is_favorite: Optional[bool] = None

class DashboardSummary(BaseModel):
    """Dashboard summary statistics"""
    user_email: str
    total_items: int
    pinned_items: int
    favorite_items: int
    items_by_type: Dict[str, int]
    recent_activity: List[Dict[str, Any]]
    most_accessed: List[Dict[str, Any]]

# Enhanced Dashboard Persistence Manager
class DashboardPersistenceManager:
    """Extended persistence manager specifically for dashboard operations"""
    
    def __init__(self):
        self.persistence = SimpleChatPersistence()
        self.dashboard_collection = self.persistence.db.dashboard_items
        self._create_dashboard_indexes()
    
    def _create_dashboard_indexes(self):
        """Create indexes specific to dashboard operations"""
        try:
            # Basic indexes
            self.dashboard_collection.create_index([("user_email", 1)])
            self.dashboard_collection.create_index([("dashboard_id", 1)], unique=True)
            self.dashboard_collection.create_index([("created_at", -1)])
            self.dashboard_collection.create_index([("updated_at", -1)])
            
            # Compound indexes for common queries
            self.dashboard_collection.create_index([("user_email", 1), ("created_at", -1)])
            self.dashboard_collection.create_index([("user_email", 1), ("is_pinned", -1)])
            self.dashboard_collection.create_index([("user_email", 1), ("dashboard_type", 1)])
            
            # Search indexes
            self.dashboard_collection.create_index([("user_email", 1), ("tags", 1)])
            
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
    
    def get_dashboard_item(self, dashboard_id: str, user_email: str, increment_access: bool = True) -> Optional[Dict]:
        """Get a specific dashboard item"""
        try:
            # Update access count and timestamp if requested
            if increment_access:
                self.dashboard_collection.update_one(
                    {"dashboard_id": dashboard_id, "user_email": user_email},
                    {
                        "$inc": {"access_count": 1},
                        "$set": {"last_accessed": datetime.utcnow()}
                    }
                )
            
            item = self.dashboard_collection.find_one(
                {"dashboard_id": dashboard_id, "user_email": user_email},
                {"_id": 0}
            )
            
            return item
            
        except Exception as e:
            logger.error(f"❌ Failed to get dashboard item: {e}")
            return None
    
    def get_user_dashboard_items(self, 
                                user_email: str, 
                                dashboard_type: Optional[str] = None,
                                tags: Optional[List[str]] = None,
                                is_pinned: Optional[bool] = None,
                                limit: int = 50,
                                offset: int = 0) -> List[Dict]:
        """Get user's dashboard items with filtering"""
        try:
            # Build query
            query = {"user_email": user_email}
            
            if dashboard_type:
                query["dashboard_type"] = dashboard_type
            
            if tags:
                query["tags"] = {"$in": tags}
            
            if is_pinned is not None:
                query["is_pinned"] = is_pinned
            
            # Execute query with pagination
            items = list(
                self.dashboard_collection.find(
                    query,
                    {"_id": 0}
                ).sort([("is_pinned", -1), ("updated_at", -1)])
                .skip(offset)
                .limit(limit)
            )
            
            return items
            
        except Exception as e:
            logger.error(f"❌ Failed to get dashboard items: {e}")
            return []
    
    def update_dashboard_item(self, dashboard_id: str, user_email: str, updates: Dict) -> bool:
        """Update dashboard item"""
        try:
            # Add updated timestamp
            updates["updated_at"] = datetime.utcnow()
            
            result = self.dashboard_collection.update_one(
                {"dashboard_id": dashboard_id, "user_email": user_email},
                {"$set": updates}
            )
            
            return result.modified_count > 0
            
        except Exception as e:
            logger.error(f"❌ Failed to update dashboard item: {e}")
            return False
    
    def delete_dashboard_item(self, dashboard_id: str, user_email: str) -> bool:
        """Delete dashboard item"""
        try:
            result = self.dashboard_collection.delete_one({
                "dashboard_id": dashboard_id,
                "user_email": user_email
            })
            
            return result.deleted_count > 0
            
        except Exception as e:
            logger.error(f"❌ Failed to delete dashboard item: {e}")
            return False
    
    def get_dashboard_summary(self, user_email: str) -> Dict:
        """Get dashboard summary statistics"""
        try:
            # Basic counts
            total_items = self.dashboard_collection.count_documents({"user_email": user_email})
            pinned_items = self.dashboard_collection.count_documents({"user_email": user_email, "is_pinned": True})
            favorite_items = self.dashboard_collection.count_documents({"user_email": user_email, "is_favorite": True})
            
            # Items by type
            type_pipeline = [
                {"$match": {"user_email": user_email}},
                {"$group": {"_id": "$dashboard_type", "count": {"$sum": 1}}}
            ]
            type_results = list(self.dashboard_collection.aggregate(type_pipeline))
            items_by_type = {item["_id"]: item["count"] for item in type_results}
            
            # Recent activity (last 10 items)
            recent_activity = list(
                self.dashboard_collection.find(
                    {"user_email": user_email},
                    {"dashboard_id": 1, "title": 1, "created_at": 1, "dashboard_type": 1, "_id": 0}
                ).sort("created_at", -1).limit(10)
            )
            
            # Most accessed items
            most_accessed = list(
                self.dashboard_collection.find(
                    {"user_email": user_email},
                    {"dashboard_id": 1, "title": 1, "access_count": 1, "last_accessed": 1, "_id": 0}
                ).sort("access_count", -1).limit(5)
            )
            
            return {
                "user_email": user_email,
                "total_items": total_items,
                "pinned_items": pinned_items,
                "favorite_items": favorite_items,
                "items_by_type": items_by_type,
                "recent_activity": recent_activity,
                "most_accessed": most_accessed
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to get dashboard summary: {e}")
            return {}
    
    def search_dashboard_items(self, user_email: str, search_term: str, limit: int = 20) -> List[Dict]:
        """Search dashboard items by title, description, or tags"""
        try:
            # Create text search query
            query = {
                "user_email": user_email,
                "$or": [
                    {"title": {"$regex": search_term, "$options": "i"}},
                    {"description": {"$regex": search_term, "$options": "i"}},
                    {"tags": {"$regex": search_term, "$options": "i"}},
                    {"original_query": {"$regex": search_term, "$options": "i"}}
                ]
            }
            
            items = list(
                self.dashboard_collection.find(
                    query,
                    {"_id": 0}
                ).sort("updated_at", -1).limit(limit)
            )
            
            return items
            
        except Exception as e:
            logger.error(f"❌ Failed to search dashboard items: {e}")
            return []

# Initialize FastAPI app
app = FastAPI(
    title="Dashboard API",
    description="Create and manage dashboards from chat query results",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global dashboard manager
dashboard_manager = None

@app.on_event("startup")
async def startup_event():
    """Initialize dashboard manager on startup"""
    global dashboard_manager
    try:
        logger.info("🚀 Initializing Dashboard Manager...")
        dashboard_manager = DashboardPersistenceManager()
        logger.info("✅ Dashboard Manager initialized successfully")
    except Exception as e:
        logger.error(f"❌ Failed to initialize Dashboard Manager: {e}")
        raise

@app.on_event("shutdown")
async def shutdown_event():
    """Clean up on shutdown"""
    global dashboard_manager
    if dashboard_manager:
        try:
            dashboard_manager.persistence.close_connection()
            logger.info("✅ Dashboard Manager connections closed")
        except Exception as e:
            logger.error(f"❌ Error closing Dashboard Manager connections: {e}")

# Dashboard API Endpoints

@app.post("/dashboard", response_model=Dict[str, str], summary="Create Dashboard Item")
async def create_dashboard_item(item_input: DashboardItemInput):
    """
    Create a new dashboard item from chat query results.
    
    This endpoint takes the complete chat query result and creates a dashboard item
    that can be visualized, shared, and managed separately.
    """
    try:
        if not dashboard_manager:
            raise HTTPException(status_code=503, detail="Dashboard service not available")
        
        logger.info(f"📊 Creating dashboard item: '{item_input.title}' for {item_input.user_email}")
        
        dashboard_id = dashboard_manager.create_dashboard_item(item_input)
        
        return {
            "dashboard_id": dashboard_id,
            "message": "Dashboard item created successfully",
            "title": item_input.title
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to create dashboard item: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/dashboard/{dashboard_id}", response_model=DashboardItem, summary="Get Dashboard Item")
async def get_dashboard_item(dashboard_id: str, user_email: str):
    """Get a specific dashboard item by ID"""
    try:
        if not dashboard_manager:
            raise HTTPException(status_code=503, detail="Dashboard service not available")
        
        item = dashboard_manager.get_dashboard_item(dashboard_id, user_email)
        
        if not item:
            raise HTTPException(status_code=404, detail="Dashboard item not found")
        
        # Convert to response model
        dashboard_item = DashboardItem(
            dashboard_id=item["dashboard_id"],
            user_email=item["user_email"],
            conversation_id=item["conversation_id"],
            query_id=item["query_id"],
            title=item["title"],
            description=item.get("description"),
            dashboard_type=DashboardItemType(item["dashboard_type"]),
            chart_type=ChartType(item["chart_type"]) if item.get("chart_type") else None,
            original_query=item["original_query"],
            sql_query=item["sql_query"],
            data_preview=item.get("data", [])[:100],  # First 100 rows for preview
            columns=item["columns"],
            row_count=item["row_count"],
            insights=item.get("insights"),
            tags=item["tags"],
            visibility=DashboardVisibility(item["visibility"]),
            is_pinned=item["is_pinned"],
            is_favorite=item.get("is_favorite", False),
            created_at=item["created_at"],
            updated_at=item["updated_at"],
            last_accessed=item.get("last_accessed"),
            access_count=item.get("access_count", 0)
        )
        
        return dashboard_item
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to get dashboard item: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/users/{user_email}/dashboard", response_model=List[DashboardItem], summary="Get User Dashboard Items")
async def get_user_dashboard_items(
    user_email: str,
    dashboard_type: Optional[DashboardItemType] = None,
    tags: Optional[str] = Query(None, description="Comma-separated tags"),
    is_pinned: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0)
):
    """Get user's dashboard items with optional filtering"""
    try:
        if not dashboard_manager:
            raise HTTPException(status_code=503, detail="Dashboard service not available")
        
        # Parse tags
        tag_list = [tag.strip() for tag in tags.split(",")] if tags else None
        
        items = dashboard_manager.get_user_dashboard_items(
            user_email=user_email,
            dashboard_type=dashboard_type.value if dashboard_type else None,
            tags=tag_list,
            is_pinned=is_pinned,
            limit=limit,
            offset=offset
        )
        
        # Convert to response models
        dashboard_items = []
        for item in items:
            dashboard_item = DashboardItem(
                dashboard_id=item["dashboard_id"],
                user_email=item["user_email"],
                conversation_id=item["conversation_id"],
                query_id=item["query_id"],
                title=item["title"],
                description=item.get("description"),
                dashboard_type=DashboardItemType(item["dashboard_type"]),
                chart_type=ChartType(item["chart_type"]) if item.get("chart_type") else None,
                original_query=item["original_query"],
                sql_query=item["sql_query"],
                data_preview=item.get("data", [])[:20],  # First 20 rows for list view
                columns=item["columns"],
                row_count=item["row_count"],
                insights=item.get("insights"),
                tags=item["tags"],
                visibility=DashboardVisibility(item["visibility"]),
                is_pinned=item["is_pinned"],
                is_favorite=item.get("is_favorite", False),
                created_at=item["created_at"],
                updated_at=item["updated_at"],
                last_accessed=item.get("last_accessed"),
                access_count=item.get("access_count", 0)
            )
            dashboard_items.append(dashboard_item)
        
        return dashboard_items
        
    except Exception as e:
        logger.error(f"❌ Failed to get user dashboard items: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/dashboard/{dashboard_id}", summary="Update Dashboard Item")
async def update_dashboard_item(
    dashboard_id: str,
    user_email: str,
    updates: DashboardItemUpdate
):
    """Update dashboard item properties"""
    try:
        if not dashboard_manager:
            raise HTTPException(status_code=503, detail="Dashboard service not available")
        
        # Convert to dict and remove None values
        update_dict = {k: v for k, v in updates.dict().items() if v is not None}
        
        # Convert enums to values
        if "chart_type" in update_dict:
            update_dict["chart_type"] = update_dict["chart_type"].value
        if "visibility" in update_dict:
            update_dict["visibility"] = update_dict["visibility"].value
        
        success = dashboard_manager.update_dashboard_item(dashboard_id, user_email, update_dict)
        
        if not success:
            raise HTTPException(status_code=404, detail="Dashboard item not found or no changes made")
        
        return {"message": "Dashboard item updated successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to update dashboard item: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/dashboard/{dashboard_id}", summary="Delete Dashboard Item")
async def delete_dashboard_item(dashboard_id: str, user_email: str):
    """Delete a dashboard item"""
    try:
        if not dashboard_manager:
            raise HTTPException(status_code=503, detail="Dashboard service not available")
        
        success = dashboard_manager.delete_dashboard_item(dashboard_id, user_email)
        
        if not success:
            raise HTTPException(status_code=404, detail="Dashboard item not found")
        
        return {"message": "Dashboard item deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to delete dashboard item: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/users/{user_email}/dashboard/summary", response_model=DashboardSummary, summary="Get Dashboard Summary")
async def get_dashboard_summary(user_email: str):
    """Get dashboard summary and statistics for a user"""
    try:
        if not dashboard_manager:
            raise HTTPException(status_code=503, detail="Dashboard service not available")
        
        summary = dashboard_manager.get_dashboard_summary(user_email)
        
        return DashboardSummary(**summary)
        
    except Exception as e:
        logger.error(f"❌ Failed to get dashboard summary: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/users/{user_email}/dashboard/search", response_model=List[DashboardItem], summary="Search Dashboard Items")
async def search_dashboard_items(
    user_email: str,
    q: str = Query(..., description="Search term"),
    limit: int = Query(20, ge=1, le=50)
):
    """Search dashboard items by title, description, tags, or query text"""
    try:
        if not dashboard_manager:
            raise HTTPException(status_code=503, detail="Dashboard service not available")
        
        items = dashboard_manager.search_dashboard_items(user_email, q, limit)
        
        # Convert to response models (simplified for search results)
        dashboard_items = []
        for item in items:
            dashboard_item = DashboardItem(
                dashboard_id=item["dashboard_id"],
                user_email=item["user_email"],
                conversation_id=item["conversation_id"],
                query_id=item["query_id"],
                title=item["title"],
                description=item.get("description"),
                dashboard_type=DashboardItemType(item["dashboard_type"]),
                chart_type=ChartType(item["chart_type"]) if item.get("chart_type") else None,
                original_query=item["original_query"],
                sql_query=item["sql_query"],
                data_preview=[],  # No data for search results
                columns=item["columns"],
                row_count=item["row_count"],
                insights=item.get("insights"),
                tags=item["tags"],
                visibility=DashboardVisibility(item["visibility"]),
                is_pinned=item["is_pinned"],
                is_favorite=item.get("is_favorite", False),
                created_at=item["created_at"],
                updated_at=item["updated_at"],
                last_accessed=item.get("last_accessed"),
                access_count=item.get("access_count", 0)
            )
            dashboard_items.append(dashboard_item)
        
        return dashboard_items
        
    except Exception as e:
        logger.error(f"❌ Failed to search dashboard items: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Health Check
@app.get("/health", summary="Health Check")
async def health_check():
    """Check if the dashboard API is healthy"""
    try:
        health_status = {
            "status": "healthy",
            "timestamp": datetime.utcnow(),
            "services": {}
        }
        
        # Check dashboard manager
        if dashboard_manager:
            try:
                # Test database connection
                dashboard_manager.persistence.collection.find_one({}, {"_id": 1})
                health_status["services"]["dashboard_persistence"] = "connected"
            except Exception:
                health_status["services"]["dashboard_persistence"] = "disconnected"
        else:
            health_status["services"]["dashboard_persistence"] = "not_initialized"
        
        # Overall health
        if health_status["services"]["dashboard_persistence"] != "connected":
            health_status["status"] = "unhealthy"
        
        return health_status
        
    except Exception as e:
        return {
            "status": "unhealthy",
            "timestamp": datetime.utcnow(),
            "error": str(e)
        }

if __name__ == "__main__":
    import uvicorn
    
    logger.info("🚀 Starting Dashboard API...")
    uvicorn.run(
        "dashboard_api:app",
        host="0.0.0.0",
        port=8001,
        reload=True,
        log_level="info"
    )