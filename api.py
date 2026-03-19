from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import json
import logging
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any
import pymongo
from openai import OpenAI
import pandas as pd
import os
from dotenv import load_dotenv

# Import your existing Text2SQL pipeline
from main import Text2SQLPipeline

load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Text2SQL APIs", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models
class ChatRequest(BaseModel):
    query: str
    user_email: str
    conversation_id: Optional[str] = None

class ChatResponse(BaseModel):
    success: bool
    conversation_id: str
    message_id: str
    sql_query: Optional[str] = None
    data: List[Dict] = []
    row_count: int = 0
    columns: List[str] = []
    insights: str = ""
    execution_time: float = 0.0
    error: Optional[str] = None

class ChartsRequest(BaseModel):
    conversation_id: str
    message_id: str
    chart_type: Optional[str] = "auto"

class ChartConfig(BaseModel):
    chart_type: str
    x_axis: Optional[str] = None
    y_axis: Optional[str] = None
    title: str
    data_columns: List[str] = []
    numeric_columns: List[str] = []
    text_columns: List[str] = []
    data_sample: List[Dict] = []
    total_rows: int = 0

class ChartsResponse(BaseModel):
    success: bool
    chart_config: Optional[ChartConfig] = None
    error: Optional[str] = None

# MongoDB Connection Class (unchanged)
class MongoDBManager:
    def __init__(self):
        self.mongo_uri = "mongodb+srv://cs-user:H7FkCNTtq2i9O7s3@meta-cluster.hdvnn.mongodb.net/?authSource=admin"
        self.mongo_client = pymongo.MongoClient(self.mongo_uri)
        self.db = self.mongo_client["custom-app-db"]
        self.conversations_collection = self.db["text2sql_chat"]
        self.messages_collection = self.db["text2sql_chat"]
        
        # Test connection
        try:
            self.mongo_client.admin.command('ping')
            logger.info("✅ MongoDB connection successful")
            logger.info(f"📍 Using database: custom-app-db, collection: text2sql_chat")
        except Exception as e:
            logger.error(f"❌ MongoDB connection failed: {e}")
            raise
    
    def save_conversation(self, conversation_id: str, user_email: str):
        """Save conversation metadata to text2sql_chat collection"""
        try:
            conversation_doc = {
                "_id": f"conv_{conversation_id}",
                "type": "conversation",
                "conversation_id": conversation_id,
                "user_email": user_email,
                "created_at": datetime.now(),
                "last_updated": datetime.now()
            }
            
            result = self.conversations_collection.update_one(
                {"_id": f"conv_{conversation_id}"},
                {"$set": conversation_doc},
                upsert=True
            )
            
            logger.info(f"💾 Conversation saved to text2sql_chat: {conversation_id}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Error saving conversation: {e}")
            return False
    
    def save_message(self, message_id: str, conversation_id: str, user_email: str, 
                    query: str, sql_query: str = None, success: bool = True, 
                    error: str = None):
        """Save message to text2sql_chat collection"""
        try:
            message_doc = {
                "_id": f"msg_{message_id}",
                "type": "message",
                "message_id": message_id,
                "parent_conversation_id": conversation_id,
                "user_email": user_email,
                "query": query,
                "sql_query": sql_query,
                "success": success,
                "error": error,
                "timestamp": datetime.now()
            }
            
            result = self.messages_collection.insert_one(message_doc)
            logger.info(f"💾 Message saved to text2sql_chat: {message_id}")
            
            # Update conversation last_updated
            self.conversations_collection.update_one(
                {"_id": f"conv_{conversation_id}"},
                {"$set": {"last_updated": datetime.now()}}
            )
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Error saving message: {e}")
            return False
    
    def get_message(self, message_id: str):
        """Get message by message_id from text2sql_chat collection"""
        try:
            message = self.messages_collection.find_one({"_id": f"msg_{message_id}"})
            return message
        except Exception as e:
            logger.error(f"❌ Error getting message: {e}")
            return None
    
    def get_conversation_messages(self, conversation_id: str):
        """Get all messages in a conversation from text2sql_chat collection"""
        try:
            messages = list(self.messages_collection.find(
                {"parent_conversation_id": conversation_id, "type": "message"}
            ).sort("timestamp", 1))
            return messages
        except Exception as e:
            logger.error(f"❌ Error getting conversation messages: {e}")
            return []

# Initialize components
try:
    text2sql_pipeline = Text2SQLPipeline()
    openai_client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
    mongodb_manager = MongoDBManager()
    logger.info("✅ All components initialized successfully")
    
except Exception as e:
    logger.error(f"❌ Component initialization failed: {e}")
    raise

# Store data temporarily
temp_data_store = {}

def generate_insights(query: str, data: List[Dict], sql_query: str) -> str:
    """Generate business insights using GPT-4o"""
    try:
        if not data or not openai_client.api_key:
            return "Insights generation not available."
        
        data_summary = {
            "row_count": len(data),
            "columns": list(data[0].keys()) if data else [],
            "sample_data": data[:3]
        }
        
        prompt = f"""
Analyze this SQL query result and provide 3-4 key business insights:

Query: {query}
SQL: {sql_query}
Data Summary: {json.dumps(data_summary, default=str)}

Provide concise, actionable business insights focusing on trends, patterns, and recommendations.
"""

        response = openai_client.chat.completions.create(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a business analyst providing data insights."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=300
        )
        
        return response.choices[0].message.content.strip()
        
    except Exception as e:
        logger.error(f"❌ Insights generation error: {e}")
        return "Unable to generate insights at this time."

def analyze_data_for_chart(data: List[Dict]) -> Dict[str, Any]:
    """Analyze data and return chart configuration details"""
    try:
        if not data:
            logger.info("⚠️ No data provided for chart analysis")
            return {
                "chart_type": "table",
                "x_axis": None,
                "y_axis": None,
                "title": "No Data Available",
                "data_columns": [],
                "numeric_columns": [],
                "text_columns": [],
                "date_columns": [],
                "total_rows": 0
            }
        
        df = pd.DataFrame(data)
        logger.info(f"🔍 Analyzing data: {len(data)} rows, {len(df.columns)} columns")
        
        # Identify column types
        numeric_cols = df.select_dtypes(include=['number', 'int64', 'float64']).columns.tolist()
        text_cols = df.select_dtypes(include=['object', 'string', 'category']).columns.tolist()
        date_cols = df.select_dtypes(include=['datetime64']).columns.tolist()
        all_cols = df.columns.tolist()
        
        logger.info(f"📊 Column Analysis:")
        logger.info(f"   🔢 Numeric Columns ({len(numeric_cols)}): {numeric_cols}")
        logger.info(f"   📝 Text Columns ({len(text_cols)}): {text_cols}")
        logger.info(f"   📅 Date Columns ({len(date_cols)}): {date_cols}")
        logger.info(f"   📋 All Columns ({len(all_cols)}): {all_cols}")
        
        # Determine best chart type and axes
        chart_config = {
            "data_columns": all_cols,
            "numeric_columns": numeric_cols,
            "text_columns": text_cols,
            "date_columns": date_cols,
            "total_rows": len(data)
        }
        
        # Auto-determine chart type and axes
        if len(date_cols) >= 1 and len(numeric_cols) >= 1:
            # Time series data
            chart_config.update({
                "chart_type": "line",
                "x_axis": date_cols[0],
                "y_axis": numeric_cols[0],
                "title": f"{numeric_cols[0]} Over Time"
            })
            logger.info(f"📈 Chart Decision: TIME SERIES - {date_cols[0]} vs {numeric_cols[0]}")
            
        elif len(text_cols) >= 1 and len(numeric_cols) >= 1:
            # Categorical data
            if len(data) <= 10:
                chart_config.update({
                    "chart_type": "pie",
                    "x_axis": text_cols[0],
                    "y_axis": numeric_cols[0],
                    "title": f"Distribution of {numeric_cols[0]} by {text_cols[0]}"
                })
                logger.info(f"🥧 Chart Decision: PIE CHART ({len(data)} rows) - {text_cols[0]} vs {numeric_cols[0]}")
            else:
                chart_config.update({
                    "chart_type": "bar",
                    "x_axis": text_cols[0],
                    "y_axis": numeric_cols[0],
                    "title": f"{numeric_cols[0]} by {text_cols[0]}"
                })
                logger.info(f"📊 Chart Decision: BAR CHART ({len(data)} rows) - {text_cols[0]} vs {numeric_cols[0]}")
                
        elif len(numeric_cols) >= 2:
            # Two numeric columns - scatter plot
            chart_config.update({
                "chart_type": "scatter",
                "x_axis": numeric_cols[0],
                "y_axis": numeric_cols[1],
                "title": f"{numeric_cols[1]} vs {numeric_cols[0]}"
            })
            logger.info(f"🔍 Chart Decision: SCATTER PLOT - {numeric_cols[0]} vs {numeric_cols[1]}")
        else:
            # Default to table
            chart_config.update({
                "chart_type": "table",
                "x_axis": None,
                "y_axis": None,
                "title": "Data Table"
            })
            logger.info(f"📋 Chart Decision: TABLE (no suitable columns for visualization)")
        
        return chart_config
        
    except Exception as e:
        logger.error(f"❌ Data analysis error: {e}")
        logger.error(f"❌ Data sample that caused error: {data[:2] if data else 'No data'}")
        return {
            "chart_type": "table",
            "x_axis": None,
            "y_axis": None,
            "title": "Data Analysis Error",
            "data_columns": [],
            "numeric_columns": [],
            "text_columns": [],
            "date_columns": [],
            "total_rows": 0
        }

# API 1: /chat - Process query and return SQL + results + insights (unchanged)
@app.post("/chat", response_model=ChatResponse)
async def chat_api(request: ChatRequest):
    """
    Chat API - Process natural language query
    Returns: SQL query, data results, insights
    Saves: Only conversation_id and message_id to MongoDB
    """
    try:
        start_time = datetime.now()
        
        # Generate IDs
        conversation_id = request.conversation_id or str(uuid.uuid4())
        message_id = str(uuid.uuid4())
        
        logger.info(f"🚀 Processing chat: {request.query} for {request.user_email}")
        
        # Process with Text2SQL pipeline
        result = text2sql_pipeline.process_query(request.query, request.user_email)
        
        if result["success"]:
            data = result["final_result"]["data"]
            columns = result["final_result"]["columns"]
            row_count = result["final_result"]["row_count"]
            sql_query = result["sql_query"]
            
            # Generate insights
            insights = generate_insights(request.query, data, sql_query)
            
            # Store data temporarily for charts API (using message_id as key)
            temp_data_store[message_id] = {
                "data": data,
                "columns": columns,
                "timestamp": datetime.now()
            }
            
            # Save to MongoDB (only IDs and metadata)
            conv_saved = mongodb_manager.save_conversation(conversation_id, request.user_email)
            msg_saved = mongodb_manager.save_message(
                message_id=message_id,
                conversation_id=conversation_id,
                user_email=request.user_email,
                query=request.query,
                sql_query=sql_query,
                success=True
            )
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            return ChatResponse(
                success=True,
                conversation_id=conversation_id,
                message_id=message_id,
                sql_query=sql_query,
                data=data,
                row_count=row_count,
                columns=columns,
                insights=insights,
                execution_time=execution_time
            )
        
        else:
            # Handle failure
            error_message = result.get("error", "Query processing failed")
            
            # Save failed query to MongoDB
            conv_saved = mongodb_manager.save_conversation(conversation_id, request.user_email)
            msg_saved = mongodb_manager.save_message(
                message_id=message_id,
                conversation_id=conversation_id,
                user_email=request.user_email,
                query=request.query,
                success=False,
                error=error_message
            )
            
            return ChatResponse(
                success=False,
                conversation_id=conversation_id,
                message_id=message_id,
                error=error_message
            )
            
    except Exception as e:
        logger.error(f"❌ Chat API error: {e}")
        return ChatResponse(
            success=False,
            conversation_id=request.conversation_id or str(uuid.uuid4()),
            message_id=str(uuid.uuid4()),
            error=f"Server error: {str(e)}"
        )

# API 2: /charts - Return chart configuration details only (MODIFIED)
@app.post("/charts", response_model=ChartsResponse)
async def charts_api(request: ChartsRequest):
    """
    Charts API - Generate chart configuration for a message
    Uses: message_id to get data from temporary store
    Returns: Chart configuration details (type, axes, columns, etc.)
    """
    try:
        logger.info(f"📊 Generating chart config for message: {request.message_id}")
        
        # Get data from temporary store
        if request.message_id not in temp_data_store:
            return ChartsResponse(
                success=False,
                error="Data not found. Please run the query first."
            )
        
        stored_data = temp_data_store[request.message_id]
        data = stored_data["data"]
        
        if not data:
            return ChartsResponse(
                success=False,
                error="No data available for visualization"
            )
        
        # Analyze data and get chart configuration
        chart_analysis = analyze_data_for_chart(data)
        
        # Override chart type if specified by user
        if request.chart_type and request.chart_type != "auto":
            chart_analysis["chart_type"] = request.chart_type
            
            # Adjust axes based on requested chart type
            if request.chart_type == "pie" and chart_analysis["text_columns"] and chart_analysis["numeric_columns"]:
                chart_analysis["x_axis"] = chart_analysis["text_columns"][0]
                chart_analysis["y_axis"] = chart_analysis["numeric_columns"][0]
                chart_analysis["title"] = f"Distribution of {chart_analysis['numeric_columns'][0]}"
            elif request.chart_type == "bar" and chart_analysis["text_columns"] and chart_analysis["numeric_columns"]:
                chart_analysis["x_axis"] = chart_analysis["text_columns"][0]
                chart_analysis["y_axis"] = chart_analysis["numeric_columns"][0]
                chart_analysis["title"] = f"{chart_analysis['numeric_columns'][0]} by {chart_analysis['text_columns'][0]}"
            elif request.chart_type == "scatter" and len(chart_analysis["numeric_columns"]) >= 2:
                chart_analysis["x_axis"] = chart_analysis["numeric_columns"][0]
                chart_analysis["y_axis"] = chart_analysis["numeric_columns"][1]
                chart_analysis["title"] = f"{chart_analysis['numeric_columns'][1]} vs {chart_analysis['numeric_columns'][0]}"
        
        # Prepare data sample (first 5 rows for preview)
        data_sample = data[:5] if len(data) > 5 else data
        
        # Create chart configuration
        chart_config = ChartConfig(
            chart_type=chart_analysis["chart_type"],
            x_axis=chart_analysis["x_axis"],
            y_axis=chart_analysis["y_axis"],
            title=chart_analysis["title"],
            data_columns=chart_analysis["data_columns"],
            numeric_columns=chart_analysis["numeric_columns"],
            text_columns=chart_analysis["text_columns"],
            data_sample=data_sample,
            total_rows=chart_analysis["total_rows"]
        )
        
        # Log detailed chart configuration
        logger.info(f"✅ Chart config generated:")
        logger.info(f"   📊 Chart Type: {chart_analysis['chart_type']}")
        logger.info(f"   📈 X-Axis: {chart_analysis['x_axis']}")
        logger.info(f"   📉 Y-Axis: {chart_analysis['y_axis']}")
        logger.info(f"   📋 Title: {chart_analysis['title']}")
        logger.info(f"   🔢 Numeric Columns: {chart_analysis['numeric_columns']}")
        logger.info(f"   📝 Text Columns: {chart_analysis['text_columns']}")
        logger.info(f"   📅 Date Columns: {chart_analysis.get('date_columns', [])}")
        logger.info(f"   📊 Total Rows: {chart_analysis['total_rows']}")
        logger.info(f"   📋 All Columns: {chart_analysis['data_columns']}")
        
        return ChartsResponse(
            success=True,
            chart_config=chart_config
        )
        
    except Exception as e:
        logger.error(f"❌ Charts API error: {e}")
        return ChartsResponse(
            success=False,
            error=f"Chart configuration failed: {str(e)}"
        )

# API 3: Get full data for frontend chart rendering
@app.get("/data/{message_id}")
async def get_chart_data(message_id: str):
    """
    Get full data for chart rendering in frontend
    Returns: Complete dataset for the message_id
    """
    try:
        logger.info(f"📊 Getting chart data for message: {message_id}")
        
        # Get data from temporary store
        if message_id not in temp_data_store:
            raise HTTPException(status_code=404, detail="Data not found. Please run the query first.")
        
        stored_data = temp_data_store[message_id]
        data = stored_data["data"]
        columns = stored_data["columns"]
        
        return {
            "success": True,
            "data": data,
            "columns": columns,
            "row_count": len(data),
            "timestamp": stored_data["timestamp"]
        }
        
    except Exception as e:
        logger.error(f"❌ Get chart data error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get chart data: {str(e)}")

# API 4: Data Persistence endpoints (unchanged)
@app.get("/conversations/{user_email}")
async def get_user_conversations(user_email: str):
    """Get all conversations for a user from text2sql_chat collection"""
    try:
        conversations = list(mongodb_manager.conversations_collection.find(
            {"user_email": user_email, "type": "conversation"},
            {"_id": 0}
        ).sort("last_updated", -1))
        
        return {"success": True, "conversations": conversations}
    except Exception as e:
        logger.error(f"❌ Get conversations error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/conversation/{conversation_id}/messages")
async def get_conversation_messages(conversation_id: str):
    """Get all messages in a conversation"""
    try:
        messages = mongodb_manager.get_conversation_messages(conversation_id)
        
        # Remove _id from response and restore conversation_id field for API response
        for msg in messages:
            msg.pop('_id', None)
            if 'parent_conversation_id' in msg:
                msg['conversation_id'] = msg['parent_conversation_id']
        
        return {"success": True, "messages": messages}
    except Exception as e:
        logger.error(f"❌ Get messages error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/message/{message_id}")
async def get_message(message_id: str):
    """Get specific message details"""
    try:
        message = mongodb_manager.get_message(message_id)
        
        if not message:
            raise HTTPException(status_code=404, detail="Message not found")
        
        message.pop('_id', None)
        return {"success": True, "message": message}
    except Exception as e:
        logger.error(f"❌ Get message error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now(),
        "services": {
            "text2sql_pipeline": "ready",
            "mongodb": "connected",
            "openai": "configured" if os.getenv('OPENAI_API_KEY') else "not configured"
        }
    }

# Cleanup endpoint for temporary data
@app.delete("/cleanup")
async def cleanup_temp_data():
    """Clean up old temporary data (older than 1 hour)"""
    try:
        current_time = datetime.now()
        keys_to_remove = []
        
        for key, value in temp_data_store.items():
            if (current_time - value["timestamp"]).seconds > 3600:  # 1 hour
                keys_to_remove.append(key)
        
        for key in keys_to_remove:
            del temp_data_store[key]
        
        return {"success": True, "cleaned_items": len(keys_to_remove)}
    except Exception as e:
        logger.error(f"❌ Cleanup error: {e}")
        return {"success": False, "error": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)