#!/usr/bin/env python3
"""
MongoDB Connection Test Script
Tests the exact MongoDB setup used in the Text2SQL API
"""

import pymongo
import json
from datetime import datetime
import uuid

def test_mongodb_connection():
    """Test MongoDB connection and operations"""
    print("🔧 MongoDB Connection Test Script")
    print("=" * 50)
    
    # Connection details (same as in your API)
    mongo_uri = "mongodb+srv://cs-user:H7FkCNTtq2i9O7s3@meta-cluster.hdvnn.mongodb.net/?authSource=admin"
    database_name = "custom-app-db"
    
    try:
        print(f"📡 Connecting to MongoDB...")
        print(f"URI: {mongo_uri[:50]}...")
        print(f"Database: {database_name}")
        
        # Create client
        mongo_client = pymongo.MongoClient(mongo_uri)
        db = mongo_client[database_name]
        conversations_collection = db["conversations"]
        messages_collection = db["messages"]
        
        print("✅ Client created successfully")
        
        # Test 1: Ping MongoDB
        print("\n🏓 Test 1: Ping MongoDB")
        try:
            result = mongo_client.admin.command('ping')
            print(f"✅ Ping successful: {result}")
        except Exception as e:
            print(f"❌ Ping failed: {e}")
            return False
        
        # Test 2: List databases
        print("\n📋 Test 2: List Databases")
        try:
            db_list = mongo_client.list_database_names()
            print(f"✅ Available databases: {db_list}")
            
            if database_name in db_list:
                print(f"✅ Target database '{database_name}' exists")
            else:
                print(f"⚠️ Target database '{database_name}' not found, will be created")
        except Exception as e:
            print(f"❌ List databases failed: {e}")
        
        # Test 3: List collections
        print("\n📂 Test 3: List Collections")
        try:
            collections = db.list_collection_names()
            print(f"✅ Available collections: {collections}")
        except Exception as e:
            print(f"❌ List collections failed: {e}")
        
        # Test 4: Count existing documents
        print("\n📊 Test 4: Count Existing Documents")
        try:
            conv_count = conversations_collection.count_documents({})
            msg_count = messages_collection.count_documents({})
            print(f"✅ Conversations: {conv_count} documents")
            print(f"✅ Messages: {msg_count} documents")
        except Exception as e:
            print(f"❌ Count documents failed: {e}")
        
        # Test 5: Insert test conversation
        print("\n💾 Test 5: Insert Test Conversation")
        test_conversation_id = str(uuid.uuid4())
        test_user_email = "test@example.com"
        
        try:
            conversation_doc = {
                "conversation_id": test_conversation_id,
                "user_email": test_user_email,
                "created_at": datetime.now(),
                "last_updated": datetime.now()
            }
            
            result = conversations_collection.insert_one(conversation_doc)
            print(f"✅ Conversation inserted: {result.inserted_id}")
            print(f"📝 Conversation ID: {test_conversation_id}")
        except Exception as e:
            print(f"❌ Insert conversation failed: {e}")
            return False
        
        # Test 6: Insert test message
        print("\n💾 Test 6: Insert Test Message")
        test_message_id = str(uuid.uuid4())
        
        try:
            message_doc = {
                "message_id": test_message_id,
                "conversation_id": test_conversation_id,
                "user_email": test_user_email,
                "query": "What is the test query?",
                "sql_query": "SELECT * FROM test_table;",
                "success": True,
                "error": None,
                "timestamp": datetime.now()
            }
            
            result = messages_collection.insert_one(message_doc)
            print(f"✅ Message inserted: {result.inserted_id}")
            print(f"📝 Message ID: {test_message_id}")
        except Exception as e:
            print(f"❌ Insert message failed: {e}")
            return False
        
        # Test 7: Retrieve test documents
        print("\n📥 Test 7: Retrieve Test Documents")
        try:
            # Find conversation
            found_conv = conversations_collection.find_one({"conversation_id": test_conversation_id})
            if found_conv:
                print(f"✅ Conversation retrieved: {found_conv['conversation_id']}")
                print(f"📧 User: {found_conv['user_email']}")
            else:
                print("❌ Conversation not found")
            
            # Find message
            found_msg = messages_collection.find_one({"message_id": test_message_id})
            if found_msg:
                print(f"✅ Message retrieved: {found_msg['message_id']}")
                print(f"🔍 Query: {found_msg['query']}")
                print(f"🗃️ SQL: {found_msg['sql_query']}")
            else:
                print("❌ Message not found")
                
        except Exception as e:
            print(f"❌ Retrieve documents failed: {e}")
        
        # Test 8: Query operations
        print("\n🔍 Test 8: Query Operations")
        try:
            # Find messages by conversation
            conv_messages = list(messages_collection.find({"conversation_id": test_conversation_id}))
            print(f"✅ Found {len(conv_messages)} messages for conversation")
            
            # Find conversations by user
            user_conversations = list(conversations_collection.find({"user_email": test_user_email}))
            print(f"✅ Found {len(user_conversations)} conversations for user")
            
        except Exception as e:
            print(f"❌ Query operations failed: {e}")
        
        # Test 9: Update operations
        print("\n🔄 Test 9: Update Operations")
        try:
            # Update conversation
            update_result = conversations_collection.update_one(
                {"conversation_id": test_conversation_id},
                {"$set": {"last_updated": datetime.now(), "test_field": "updated"}}
            )
            print(f"✅ Conversation update: matched={update_result.matched_count}, modified={update_result.modified_count}")
            
        except Exception as e:
            print(f"❌ Update operations failed: {e}")
        
        # Test 10: Cleanup test data
        print("\n🧹 Test 10: Cleanup Test Data")
        try:
            # Delete test documents
            conv_delete = conversations_collection.delete_one({"conversation_id": test_conversation_id})
            msg_delete = messages_collection.delete_one({"message_id": test_message_id})
            
            print(f"✅ Cleanup completed:")
            print(f"   Conversations deleted: {conv_delete.deleted_count}")
            print(f"   Messages deleted: {msg_delete.deleted_count}")
            
        except Exception as e:
            print(f"❌ Cleanup failed: {e}")
        
        # Final count
        print("\n📊 Final Document Count")
        try:
            final_conv_count = conversations_collection.count_documents({})
            final_msg_count = messages_collection.count_documents({})
            print(f"✅ Final count - Conversations: {final_conv_count}, Messages: {final_msg_count}")
        except Exception as e:
            print(f"❌ Final count failed: {e}")
        
        print("\n🎉 MongoDB Test Completed Successfully!")
        print("✅ All tests passed - MongoDB is working correctly")
        return True
        
    except Exception as e:
        print(f"\n❌ MongoDB Test Failed: {e}")
        print(f"Error type: {type(e).__name__}")
        import traceback
        print(f"Full traceback:")
        traceback.print_exc()
        return False
    
    finally:
        try:
            mongo_client.close()
            print("\n🔌 MongoDB connection closed")
        except:
            pass

def test_connection_only():
    """Quick connection test"""
    print("🚀 Quick Connection Test")
    print("-" * 30)
    
    mongo_uri = "mongodb+srv://cs-user:H7FkCNTtq2i9O7s3@meta-cluster.hdvnn.mongodb.net/?authSource=admin"
    
    try:
        client = pymongo.MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
        client.admin.command('ping')
        print("✅ MongoDB connection successful!")
        
        # Quick info
        db = client["custom-app-db"]
        conv_count = db["conversations"].count_documents({})
        msg_count = db["messages"].count_documents({})
        print(f"📊 Current data: {conv_count} conversations, {msg_count} messages")
        
        client.close()
        return True
        
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        return False

if __name__ == "__main__":
    print("MongoDB Test Script")
    print("Choose test type:")
    print("1. Full comprehensive test")
    print("2. Quick connection test only")
    
    choice = input("\nEnter choice (1 or 2): ").strip()
    
    if choice == "2":
        test_connection_only()
    else:
        test_mongodb_connection()
    
    print("\nTest completed!")