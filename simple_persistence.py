# simple_persistence.py - Lightweight persistence for conversation and user IDs
import os
from pymongo import MongoClient, IndexModel
from pymongo.errors import PyMongoError, DuplicateKeyError
from datetime import datetime
from typing import Dict, List, Optional
import uuid
import logging

logger = logging.getLogger(__name__)

class SimpleChatPersistence:
    """Lightweight persistence for storing conversation and user IDs only"""
    
    def __init__(self):
        """Initialize MongoDB connection with your Atlas configuration"""
        try:
            # Your MongoDB Atlas configuration
            self.mongo_uri = "mongodb+srv://cs-user:H7FkCNTtq2i9O7s3@meta-cluster.hdvnn.mongodb.net/?authSource=admin"
            self.database_name = "custom-app-db"
            self.collection_name = "text2sql_chat"
            
            # Connect to MongoDB Atlas
            self.client = MongoClient(self.mongo_uri)
            self.db = self.client[self.database_name]
            self.collection = self.db[self.collection_name]
            
            # Test connection
            self.client.admin.command('ping')
            
            # Create indexes for better performance
            self._create_indexes()
            
            logger.info(f"✅ MongoDB Atlas connected: {self.database_name}.{self.collection_name}")
            
        except Exception as e:
            logger.error(f"❌ Failed to connect to MongoDB Atlas: {e}")
            raise
    
    def _create_indexes(self):
        """Create essential indexes"""
        try:
            indexes = [
                IndexModel([("user_email", 1)]),
                # Use sparse index instead of partial index for better compatibility
                IndexModel([("conversation_id", 1)], unique=True, sparse=True),
                IndexModel([("user_email", 1), ("created_at", -1)]),
                IndexModel([("created_at", -1)]),
                # Add compound index for better querying
                IndexModel([("record_type", 1), ("user_email", 1)]),
                # Index for conversation queries
                IndexModel([("record_type", 1), ("conversation_id", 1)])
            ]
            self.collection.create_indexes(indexes)
            logger.info("✅ Database indexes created")
        except Exception as e:
            logger.warning(f"⚠️ Index creation warning: {e}")
            # Try creating indexes one by one to see which ones fail
            try:
                # Create basic indexes that should always work
                self.collection.create_index([("user_email", 1)])
                self.collection.create_index([("record_type", 1), ("user_email", 1)])
                self.collection.create_index([("created_at", -1)])
                logger.info("✅ Basic indexes created successfully")
                
                # Try the conversation_id index separately
                try:
                    self.collection.create_index([("conversation_id", 1)], unique=True, sparse=True)
                    logger.info("✅ Conversation ID index created")
                except Exception as idx_error:
                    logger.warning(f"⚠️ Could not create conversation_id unique index: {idx_error}")
                    # Create non-unique index instead
                    self.collection.create_index([("conversation_id", 1)])
                    logger.info("✅ Non-unique conversation_id index created")
                    
            except Exception as basic_error:
                logger.error(f"❌ Failed to create basic indexes: {basic_error}")
    
    def create_user_session(self, user_email: str) -> Dict:
        """Create or update user session record"""
        try:
            user_id = str(uuid.uuid4())
            now = datetime.utcnow()
            
            # Check if user exists
            existing_user = self.collection.find_one(
                {"user_email": user_email, "record_type": "user"}
            )
            
            if existing_user:
                # Update last active
                self.collection.update_one(
                    {"user_email": user_email, "record_type": "user"},
                    {"$set": {"last_active": now}}
                )
                user_id = existing_user["user_id"]
                logger.info(f"👤 User session updated: {user_email}")
            else:
                # Create new user
                user_doc = {
                    "record_type": "user",
                    "user_id": user_id,
                    "user_email": user_email,
                    "created_at": now,
                    "last_active": now,
                    "total_conversations": 0
                }
                self.collection.insert_one(user_doc)
                logger.info(f"👤 New user created: {user_email}")
            
            return {
                "user_id": user_id,
                "user_email": user_email,
                "status": "active"
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to create user session: {e}")
            raise
    
    def create_conversation(self, user_email: str, query_title: str = None) -> str:
        """Create a new conversation and return conversation_id"""
        try:
            # Generate unique conversation_id - ensure it's never None
            conversation_id = str(uuid.uuid4())
            if not conversation_id or conversation_id == "None":
                raise ValueError("Generated conversation_id is invalid")
                
            now = datetime.utcnow()
            
            # Double-check uniqueness with explicit query
            max_attempts = 5
            for attempt in range(max_attempts):
                existing = self.collection.find_one({
                    "conversation_id": conversation_id,
                    "record_type": "conversation"
                })
                if not existing:
                    break
                    
                # Generate new ID if collision detected
                conversation_id = str(uuid.uuid4())
                if attempt == max_attempts - 1:
                    raise ValueError("Could not generate unique conversation_id")
            
            # Get or create user first
            user_info = self.create_user_session(user_email)
            
            # Create conversation record with explicit validation
            conversation_doc = {
                "record_type": "conversation",
                "conversation_id": conversation_id,  # Guaranteed to be non-null
                "user_id": user_info["user_id"],
                "user_email": user_email,
                "title": query_title or f"Chat {now.strftime('%Y-%m-%d %H:%M')}",
                "created_at": now,
                "last_updated": now,
                "query_count": 0,
                "status": "active"
            }
            
            # Validate document before insertion
            if not conversation_doc.get("conversation_id"):
                raise ValueError("conversation_id is missing from document")
            
            if conversation_doc["conversation_id"] is None:
                raise ValueError("conversation_id cannot be None")
            
            # Insert with explicit error handling
            try:
                result = self.collection.insert_one(conversation_doc)
                if not result.inserted_id:
                    raise ValueError("Document insertion failed")
                    
            except Exception as insert_error:
                if "duplicate key" in str(insert_error).lower():
                    # Try one more time with a new ID
                    conversation_id = str(uuid.uuid4())
                    conversation_doc["conversation_id"] = conversation_id
                    result = self.collection.insert_one(conversation_doc)
                else:
                    raise
            
            # Update user's conversation count
            self.collection.update_one(
                {"user_email": user_email, "record_type": "user"},
                {"$inc": {"total_conversations": 1}}
            )
            
            logger.info(f"💬 Conversation created: {conversation_id} for {user_email}")
            return conversation_id
            
        except Exception as e:
            logger.error(f"❌ Failed to create conversation: {e}")
            raise
    
    def update_conversation(self, conversation_id: str, query_text: str = None) -> bool:
        """Update conversation with new query info"""
        try:
            update_data = {"last_updated": datetime.utcnow()}
            
            if query_text:
                # Update title if it's the first query or if title is generic
                existing = self.collection.find_one({"conversation_id": conversation_id})
                if existing and (existing.get("query_count", 0) == 0 or 
                               "Chat " in existing.get("title", "")):
                    update_data["title"] = query_text[:50] + "..." if len(query_text) > 50 else query_text
            
            result = self.collection.update_one(
                {"conversation_id": conversation_id, "record_type": "conversation"},
                {
                    "$set": update_data,
                    "$inc": {"query_count": 1}
                }
            )
            
            return result.modified_count > 0
            
        except Exception as e:
            logger.error(f"❌ Failed to update conversation: {e}")
            return False
    
    def get_user_conversations(self, user_email: str, limit: int = 20) -> List[Dict]:
        """Get user's conversation list"""
        try:
            conversations = list(
                self.collection.find(
                    {"user_email": user_email, "record_type": "conversation"},
                    {"_id": 0, "record_type": 0}  # Exclude internal fields
                ).sort("last_updated", -1).limit(limit)
            )
            
            return conversations
            
        except Exception as e:
            logger.error(f"❌ Failed to get conversations: {e}")
            return []
    
    def get_conversation_info(self, conversation_id: str) -> Optional[Dict]:
        """Get conversation details"""
        try:
            conversation = self.collection.find_one(
                {"conversation_id": conversation_id, "record_type": "conversation"},
                {"_id": 0, "record_type": 0}
            )
            return conversation
            
        except Exception as e:
            logger.error(f"❌ Failed to get conversation info: {e}")
            return None
    
    def get_user_info(self, user_email: str) -> Optional[Dict]:
        """Get user information"""
        try:
            user = self.collection.find_one(
                {"user_email": user_email, "record_type": "user"},
                {"_id": 0, "record_type": 0}
            )
            return user
            
        except Exception as e:
            logger.error(f"❌ Failed to get user info: {e}")
            return None
    
    def delete_conversation(self, conversation_id: str, user_email: str) -> bool:
        """Delete a conversation (verify ownership)"""
        try:
            result = self.collection.delete_one({
                "conversation_id": conversation_id,
                "user_email": user_email,
                "record_type": "conversation"
            })
            
            if result.deleted_count > 0:
                # Decrement user's conversation count
                self.collection.update_one(
                    {"user_email": user_email, "record_type": "user"},
                    {"$inc": {"total_conversations": -1}}
                )
                logger.info(f"🗑️ Conversation deleted: {conversation_id}")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"❌ Failed to delete conversation: {e}")
            return False
    
    def health_check(self) -> Dict:
        """Check database health"""
        try:
            # Test connection and collection access
            self.collection.find_one({}, {"_id": 1})
            
            # Get some basic stats
            total_users = self.collection.count_documents({"record_type": "user"})
            total_conversations = self.collection.count_documents({"record_type": "conversation"})
            
            return {
                "status": "healthy",
                "connection": "connected",
                "database": self.database_name,
                "collection": self.collection_name,
                "stats": {
                    "total_users": total_users,
                    "total_conversations": total_conversations
                },
                "timestamp": datetime.utcnow()
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.utcnow()
            }
    
    def cleanup_bad_data(self):
        """Clean up any documents with null conversation_ids or other issues"""
        try:
            logger.info("🧹 Cleaning up bad data...")
            
            # Remove documents with null conversation_id
            result1 = self.collection.delete_many({
                "record_type": "conversation",
                "conversation_id": None
            })
            
            # Remove documents with empty string conversation_id
            result2 = self.collection.delete_many({
                "record_type": "conversation", 
                "conversation_id": ""
            })
            
            # Remove any documents that don't have required fields
            result3 = self.collection.delete_many({
                "record_type": "conversation",
                "$or": [
                    {"conversation_id": {"$exists": False}},
                    {"user_email": {"$exists": False}}
                ]
            })
            
            total_removed = result1.deleted_count + result2.deleted_count + result3.deleted_count
            
            if total_removed > 0:
                logger.info(f"🧹 Removed {total_removed} bad documents")
                
                # Recalculate conversation counts for users
                self._recalculate_user_stats()
            else:
                logger.info("✅ No bad data found")
                
        except Exception as e:
            logger.error(f"❌ Error during cleanup: {e}")
    
    def _recalculate_user_stats(self):
        """Recalculate user statistics after cleanup"""
        try:
            users = self.collection.find({"record_type": "user"})
            
            for user in users:
                email = user["user_email"]
                
                # Count actual conversations
                actual_count = self.collection.count_documents({
                    "record_type": "conversation",
                    "user_email": email
                })
                
                # Update user record
                self.collection.update_one(
                    {"user_email": email, "record_type": "user"},
                    {"$set": {"total_conversations": actual_count}}
                )
            
            logger.info("✅ User statistics recalculated")
            
        except Exception as e:
            logger.error(f"❌ Error recalculating user stats: {e}")
    
    def close_connection(self):
        """Close MongoDB connection"""
        try:
            self.client.close()
            logger.info("✅ MongoDB connection closed")
        except Exception as e:
            logger.error(f"❌ Error closing connection: {e}")

# Example usage and testing
if __name__ == "__main__":
    # Test the persistence layer
    try:
        # Initialize
        persistence = SimpleChatPersistence()
        
        # Test health check
        health = persistence.health_check()
        print(f"Health Check: {health}")
        
        # Test user creation
        user_info = persistence.create_user_session("test@example.com")
        print(f"User Info: {user_info}")
        
        # Test conversation creation
        conv_id = persistence.create_conversation("test@example.com", "Test query about sales")
        print(f"Conversation ID: {conv_id}")
        
        # Test conversation update
        success = persistence.update_conversation(conv_id, "What are the total sales this month?")
        print(f"Update Success: {success}")
        
        # Test getting conversations
        conversations = persistence.get_user_conversations("test@example.com")
        print(f"User Conversations: {conversations}")
        
        # Test getting specific conversation
        conv_info = persistence.get_conversation_info(conv_id)
        print(f"Conversation Info: {conv_info}")
        
        # Clean up test data
        persistence.delete_conversation(conv_id, "test@example.com")
        print("Test conversation deleted")
        
        persistence.close_connection()
        print("✅ All tests completed successfully!")
        
    except Exception as e:
        print(f"❌ Test failed: {e}")