import streamlit as st
import requests
import json
import pandas as pd
from datetime import datetime

# Page config
st.set_page_config(
    page_title="Text2SQL Chat",
    page_icon="💬",
    layout="wide"
)

# API config
API_BASE_URL = "http://localhost:8000"

# Custom CSS
st.markdown("""
<style>
    .main-container {
        max-width: 1200px;
        margin: 0 auto;
    }
    
    .chat-message {
        background: #f8f9fa;
        border-radius: 10px;
        padding: 1rem;
        margin: 1rem 0;
        border-left: 4px solid #007bff;
    }
    
    .previous-message {
        background: #e3f2fd;
        border-left: 4px solid #2196f3;
    }
    
    .current-message {
        background: #e8f5e8;
        border-left: 4px solid #4caf50;
    }
    
    .sql-block {
        background: #2d3748;
        color: #e2e8f0;
        padding: 1rem;
        border-radius: 5px;
        font-family: 'Courier New', monospace;
        margin: 1rem 0;
        white-space: pre-wrap;
        overflow-x: auto;
    }
    
    .insights-box {
        background: #e3f2fd;
        border-radius: 8px;
        padding: 1rem;
        margin: 1rem 0;
        border-left: 4px solid #2196f3;
    }
    
    .error-box {
        background: #ffebee;
        color: #c62828;
        border-radius: 8px;
        padding: 1rem;
        margin: 1rem 0;
        border-left: 4px solid #f44336;
    }
    
    .success-box {
        background: #e8f5e8;
        color: #2e7d32;
        border-radius: 8px;
        padding: 1rem;
        margin: 1rem 0;
        border-left: 4px solid #4caf50;
    }
    
    .warning-box {
        background: #fff3e0;
        color: #f57c00;
        border-radius: 8px;
        padding: 1rem;
        margin: 1rem 0;
        border-left: 4px solid #ff9800;
    }
    
    .info-box {
        background: #e1f5fe;
        color: #0277bd;
        border-radius: 8px;
        padding: 1rem;
        margin: 1rem 0;
        border-left: 4px solid #03a9f4;
    }
    
    .sidebar-content {
        background: #f5f5f5;
        padding: 1rem;
        border-radius: 10px;
        margin-bottom: 1rem;
    }
    
    .login-container {
        max-width: 600px;
        margin: 2rem auto;
        padding: 2rem;
        background: white;
        border-radius: 15px;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
    }
    
    .welcome-header {
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 2rem;
        border-radius: 15px;
        text-align: center;
        margin-bottom: 2rem;
    }
    
    .metric-container {
        background: white;
        padding: 1rem;
        border-radius: 8px;
        margin: 0.5rem 0;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    
    .stButton>button {
        border-radius: 8px;
        border: none;
        padding: 0.5rem 1rem;
        font-weight: 500;
        transition: all 0.3s ease;
    }
    
    .stButton>button:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 8px rgba(0,0,0,0.2);
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if 'user_email' not in st.session_state:
    st.session_state.user_email = ""
if 'conversation_history' not in st.session_state:
    st.session_state.conversation_history = []
if 'email_verified' not in st.session_state:
    st.session_state.email_verified = False
if 'current_conversation_id' not in st.session_state:
    st.session_state.current_conversation_id = None
if 'history_loaded' not in st.session_state:
    st.session_state.history_loaded = False

def make_api_request(endpoint: str, data: dict, method: str = "POST"):
    """Make API request with comprehensive error handling"""
    try:
        url = f"{API_BASE_URL}/{endpoint}"
        
        if method == "POST":
            response = requests.post(url, json=data, timeout=60)
        else:
            response = requests.get(url, timeout=30)
        
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        st.error("⏰ Request timed out. Please try again.")
        return None
    except requests.exceptions.ConnectionError:
        st.error("🔌 Cannot connect to API server. Make sure it's running on localhost:8000")
        return None
    except requests.exceptions.HTTPError as e:
        st.error(f"🌐 HTTP Error: {e.response.status_code} - {e.response.text}")
        return None
    except Exception as e:
        st.error(f"❌ API Error: {str(e)}")
        return None

def verify_email(email: str) -> bool:
    """Simple email verification"""
    return "@" in email and "." in email and len(email) > 5

def load_conversation_history(user_email: str):
    """Load user's full conversation history from MongoDB automatically"""
    try:
        # Get all conversations for the user
        response = make_api_request(f"conversations/{user_email}", {}, method="GET")
        
        if response and response.get('success'):
            conversations = response.get('conversations', [])
            
            if not conversations:
                return []
            
            # Load messages from all conversations
            all_conversation_history = []
            
            for conv in conversations:
                conv_id = conv['conversation_id']
                
                # Get messages for this conversation
                messages_response = make_api_request(f"conversation/{conv_id}/messages", {}, method="GET")
                
                if messages_response and messages_response.get('success'):
                    messages = messages_response.get('messages', [])
                    
                    for msg in messages:
                        # Convert to the format expected by display_chat_response
                        conversation_item = {
                            "original_query": msg.get('query', 'Unknown query'),
                            "conversation_id": msg.get('conversation_id', conv_id),
                            "message_id": msg.get('message_id', ''),
                            "success": msg.get('success', False),
                            "sql_query": msg.get('sql_query'),
                            "data": msg.get('data', []),  # Now available from MongoDB
                            "columns": msg.get('columns', []),  # Now available from MongoDB
                            "row_count": msg.get('row_count', 0),
                            "total_rows_available": msg.get('total_rows_available', 0),
                            "insights": msg.get('insights', ''),  # Now available from MongoDB
                            "execution_time": msg.get('execution_time', 0),
                            "error": msg.get('error'),
                            "timestamp": msg.get('timestamp', ''),
                            "loaded_from_db": True  # Flag to show this was loaded from DB
                        }
                        
                        all_conversation_history.append(conversation_item)
            
            # Sort by timestamp (newest first)
            all_conversation_history.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
            
            return all_conversation_history
            
    except Exception as e:
        st.error(f"❌ Error loading conversation history: {str(e)}")
        return []

def display_chat_response(response_data: dict, index: int):
    """Display chat response with support for loaded conversations"""
    
    # Determine message type styling
    message_class = "previous-message" if response_data.get('loaded_from_db') else "current-message"
    
    with st.container():
        # Message container with appropriate styling
        if response_data['success']:
            # Success response
            if response_data.get('loaded_from_db'):
                st.markdown(f'<div class="info-box">📚 Previous conversation loaded from history</div>', unsafe_allow_html=True)
            else:
                st.markdown(f'<div class="success-box">✅ Query executed successfully!</div>', unsafe_allow_html=True)
            
            # SQL Query
            if response_data.get('sql_query'):
                st.markdown("### 🔍 Generated SQL Query")
                st.markdown(f'<div class="sql-block">{response_data["sql_query"]}</div>', unsafe_allow_html=True)
            
            # Data Table
            if response_data.get('data') and len(response_data['data']) > 0:
                st.markdown("### 📊 Query Results")
                df = pd.DataFrame(response_data['data'])
                st.dataframe(df, use_container_width=True, height=300)
                
                # Show data info
                row_count = response_data.get('row_count', len(response_data['data']))
                total_available = response_data.get('total_rows_available', row_count)
                
                if total_available > row_count:
                    st.info(f"📈 Showing {row_count} rows (limited for storage). Total available: {total_available} rows")
                else:
                    st.info(f"📈 {row_count} rows returned")
                    
            elif response_data.get('loaded_from_db') and not response_data.get('data'):
                st.markdown(f'<div class="warning-box">📊 No data was returned for this previous query</div>', unsafe_allow_html=True)
            
            # Insights
            if response_data.get('insights') and response_data['insights'].strip():
                st.markdown("### 💡 Business Insights")
                st.markdown(f'<div class="insights-box">{response_data["insights"]}</div>', unsafe_allow_html=True)
            elif response_data.get('loaded_from_db'):
                st.markdown(f'<div class="info-box">💡 No insights were generated for this previous query</div>', unsafe_allow_html=True)
            
            # Add to Dashboard button - now works for both current and previous queries with data
            if response_data.get('data') and len(response_data['data']) > 0:
                col1, col2, col3 = st.columns([1, 2, 1])
                with col2:
                    button_text = "📊 Add to Dashboard" if not response_data.get('loaded_from_db') else "📊 View Dashboard"
                    if st.button(button_text, key=f"dash_{index}", use_container_width=True):
                        generate_dashboard(response_data['message_id'])
            elif response_data.get('loaded_from_db'):
                st.markdown(f'<div class="info-box">📊 No data available for dashboard visualization</div>', unsafe_allow_html=True)
        
        else:
            # Error response
            st.markdown(f'<div class="error-box">❌ Error: {response_data.get("error", "Unknown error occurred")}</div>', unsafe_allow_html=True)
        
        # Metadata footer
        conversation_id = response_data.get('conversation_id', 'N/A')
        message_id = response_data.get('message_id', 'N/A')
        execution_time = response_data.get('execution_time', 0)
        timestamp = response_data.get('timestamp', '')
        
        if response_data.get('loaded_from_db'):
            # Format timestamp for display
            if timestamp:
                try:
                    if isinstance(timestamp, str):
                        display_time = timestamp[:19].replace('T', ' ')
                    else:
                        display_time = str(timestamp)[:19]
                except:
                    display_time = 'Unknown time'
            else:
                display_time = 'Unknown time'
            
            st.caption(f"🕒 {display_time} | 💬 Conversation: {conversation_id[:8]}... | 📨 Message: {message_id[:8]}...")
        else:
            st.caption(f"⏱️ Execution: {execution_time:.2f}s | 💬 Conversation: {conversation_id[:8]}... | 📨 Message: {message_id[:8]}...")
        
        st.markdown("---")

def generate_dashboard(message_id: str):
    """Generate dashboard chart using message_id"""
    with st.spinner("🎨 Generating dashboard visualization..."):
        # Call /charts API with message_id
        charts_request = {
            "conversation_id": st.session_state.current_conversation_id,
            "message_id": message_id,
            "chart_type": "auto"
        }
        
        response = make_api_request("charts", charts_request)
        
        if response and response.get('success'):
            st.success("📊 Dashboard generated successfully!")
            chart_html = response.get('chart_html')
            if chart_html:
                st.components.v1.html(chart_html, height=600)
            st.info(f"📈 Chart Type: {response.get('chart_type', 'auto').title()}")
        else:
            error_msg = response.get('error', 'Failed to generate dashboard') if response else 'API request failed'
            st.error(f"❌ Dashboard generation failed: {error_msg}")

def show_login_screen():
    """Display the login screen"""
    st.markdown('<div class="welcome-header"><h1>🔐 Text2SQL Login</h1><p>Enter your email to access your personalized chat interface</p></div>', unsafe_allow_html=True)
    
    with st.container():
        col1, col2, col3 = st.columns([1, 2, 1])
        
        with col2:
            st.markdown('<div class="login-container">', unsafe_allow_html=True)
            
            with st.form("login_form"):
                st.markdown("### 📧 Email Authentication")
                email_input = st.text_input(
                    "Email Address",
                    placeholder="Enter your email address (e.g., user@company.com)",
                    help="Your email is used to save and retrieve your conversation history"
                )
                
                col_a, col_b = st.columns(2)
                with col_a:
                    login_button = st.form_submit_button("🚀 Login", use_container_width=True, type="primary")
                with col_b:
                    if st.form_submit_button("🧹 Clear", use_container_width=True):
                        st.rerun()
                
                if login_button:
                    if email_input and verify_email(email_input):
                        st.session_state.user_email = email_input
                        st.session_state.email_verified = True
                        st.session_state.history_loaded = False
                        
                        # Auto-load conversation history
                        with st.spinner("🔄 Loading your conversation history..."):
                            conversation_history = load_conversation_history(email_input)
                            st.session_state.conversation_history = conversation_history
                            st.session_state.history_loaded = True
                        
                        if conversation_history:
                            st.success(f"Welcome back, {email_input}! 📚 Loaded {len(conversation_history)} previous messages.")
                        else:
                            st.success(f"Welcome, {email_input}! 🎉 Ready to start your first conversation.")
                        
                        st.rerun()
                    else:
                        st.error("❌ Please enter a valid email address")
            
            st.markdown('</div>', unsafe_allow_html=True)
            
            # Demo section
            st.markdown("### 🎯 Quick Demo Access")
            st.info("💡 No registration required - use any email address for testing!")
            
            demo_emails = [
                "demo@company.com",
                "analyst@business.com", 
                "manager@enterprise.com"
            ]
            
            cols = st.columns(3)
            for i, email in enumerate(demo_emails):
                with cols[i]:
                    if st.button(f"📧 {email}", key=f"demo_{i}", use_container_width=True):
                        st.session_state.user_email = email
                        st.session_state.email_verified = True
                        st.session_state.history_loaded = False
                        
                        # Auto-load conversation history for demo user
                        with st.spinner("🔄 Loading conversation history..."):
                            conversation_history = load_conversation_history(email)
                            st.session_state.conversation_history = conversation_history
                            st.session_state.history_loaded = True
                        
                        if conversation_history:
                            st.success(f"Welcome back! 📚 Loaded {len(conversation_history)} previous messages.")
                        else:
                            st.success(f"Welcome, {email}! 🎉")
                        
                        st.rerun()

def show_main_interface():
    """Display the main chat interface"""
    # Header
    st.markdown('<div class="welcome-header"><h1>💬 Text2SQL Chat Interface</h1><p>Ask questions about your data in natural language</p></div>', unsafe_allow_html=True)
    
    # Sidebar
    with st.sidebar:
        st.markdown('<div class="sidebar-content">', unsafe_allow_html=True)
        
        # User info
        st.markdown("### 👤 User Information")
        st.success(f"📧 {st.session_state.user_email}")
        
        # Action buttons
        st.markdown("### 🎛️ Actions")
        
        if st.button("🚪 Logout", use_container_width=True):
            # Clear all session state
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.success("👋 Logged out successfully!")
            st.rerun()
        
        if st.button("🆕 New Conversation", use_container_width=True):
            st.session_state.current_conversation_id = None
            st.success("🎯 New conversation started!")
        
        if st.button("🧹 Clear Session History", use_container_width=True):
            st.session_state.conversation_history = []
            st.session_state.current_conversation_id = None
            st.success("🗑️ Session history cleared!")
        
        if st.button("🔄 Refresh History", use_container_width=True):
            with st.spinner("🔄 Refreshing conversation history..."):
                conversation_history = load_conversation_history(st.session_state.user_email)
                st.session_state.conversation_history = conversation_history
            st.success(f"✅ Refreshed! Loaded {len(conversation_history)} messages.")
        
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Statistics
        if st.session_state.conversation_history:
            st.markdown('<div class="sidebar-content">', unsafe_allow_html=True)
            st.markdown("### 📊 Statistics")
            
            # Calculate stats
            total_conversations = len(set(conv.get('conversation_id', '') for conv in st.session_state.conversation_history))
            total_messages = len(st.session_state.conversation_history)
            current_session = [conv for conv in st.session_state.conversation_history if not conv.get('loaded_from_db')]
            loaded_from_db = [conv for conv in st.session_state.conversation_history if conv.get('loaded_from_db')]
            successful = sum(1 for conv in st.session_state.conversation_history if conv.get('success', False))
            
            # Display metrics
            col1, col2 = st.columns(2)
            with col1:
                st.metric("💬 Conversations", total_conversations)
                st.metric("📝 Total Messages", total_messages)
            with col2:
                st.metric("🆕 Current Session", len(current_session))
                st.metric("📚 From History", len(loaded_from_db))
            
            st.metric("✅ Successful Queries", successful)
            
            # Success rate
            if total_messages > 0:
                success_rate = (successful / total_messages) * 100
                st.metric("📈 Success Rate", f"{success_rate:.1f}%")
            
            st.markdown('</div>', unsafe_allow_html=True)
        
        # API Health
        st.markdown('<div class="sidebar-content">', unsafe_allow_html=True)
        st.markdown("### 🏥 System Health")
        
        if st.button("🔍 Check API Status", use_container_width=True):
            health_response = make_api_request("health", {}, method="GET")
            if health_response:
                st.success("🟢 API is healthy!")
                services = health_response.get('services', {})
                for service, status in services.items():
                    status_icon = "✅" if status in ["ready", "connected", "configured"] else "⚠️"
                    st.text(f"{status_icon} {service}: {status}")
            else:
                st.error("🔴 API is not responding")
        
        st.markdown('</div>', unsafe_allow_html=True)
    
    # Main content area
    st.markdown("## 💭 Ask Your Question")
    
    # Query input section
    col1, col2 = st.columns([5, 1])
    
    with col1:
        user_query = st.text_area(
            "Enter your question about the data:",
            placeholder="Examples:\n• What is the product-wise sales YTD?\n• Show Month wise Sales for 2024\n• Who are the top ten customers with highest overdue amounts?\n• Compare October 2024 vs October 2023 sales",
            height=120,
            help="Ask questions in natural language - the AI will convert them to SQL queries"
        )
    
    with col2:
        st.markdown("<br><br>", unsafe_allow_html=True)
        send_button = st.button("🚀 Send Query", type="primary", use_container_width=True)
        
        if st.button("🗑️ Clear", use_container_width=True):
            st.rerun()
    
    # Process query
    if send_button and user_query.strip():
        with st.spinner("🤖 Processing your query... This may take a few moments."):
            # Call /chat API
            chat_request = {
                "query": user_query.strip(),
                "user_email": st.session_state.user_email,
                "conversation_id": st.session_state.current_conversation_id
            }
            
            response = make_api_request("chat", chat_request)
            
            if response:
                # Update current conversation ID
                st.session_state.current_conversation_id = response.get('conversation_id')
                
                # Add query to response for display
                response['original_query'] = user_query.strip()
                response['timestamp'] = datetime.now()
                
                # Add to history (at the beginning for newest first)
                st.session_state.conversation_history.insert(0, response)
                st.rerun()
    
    # Display conversation history
    if st.session_state.conversation_history:
        st.markdown("## 💬 Conversation History")
        
        # History info
        current_session_count = len([conv for conv in st.session_state.conversation_history if not conv.get('loaded_from_db')])
        history_count = len([conv for conv in st.session_state.conversation_history if conv.get('loaded_from_db')])
        
        if history_count > 0:
            st.info(f"📜 Showing {len(st.session_state.conversation_history)} messages total: {current_session_count} from current session, {history_count} from previous sessions")
        else:
            st.info(f"📜 Showing {current_session_count} messages from current session")
        
        # Display messages
        for index, conversation in enumerate(st.session_state.conversation_history):
            # Show question header
            if conversation.get('loaded_from_db'):
                st.markdown(f"### 🕒 Previous Question:")
                st.markdown(f"**{conversation.get('original_query', 'Unknown query')}**")
            else:
                st.markdown(f"### 🆕 Current Question:")
                st.markdown(f"**{conversation.get('original_query', 'Unknown query')}**")
            
            # Show response
            display_chat_response(conversation, index)
    
    else:
        # Welcome message for new users
        st.markdown("## 👋 Welcome to Text2SQL Chat!")
        
        if st.session_state.history_loaded:
            st.info("🎉 You're all set! Start by asking a question about your data.")
        else:
            st.info("🔄 Loading your conversation history...")
        
        # Example queries
        with st.expander("💡 Example Questions", expanded=True):
            st.markdown("""
            **Sales Analysis:**
            - What is the product-wise sales YTD?
            - Show Month wise Sales for 2024
            - Compare October 2024 vs October 2023 sales
            
            **Customer Insights:**
            - Who are the top ten customers with highest overdue amounts?
            - What is the branch-wise total collection as of today?
            
            **Inventory & Operations:**
            - What is REF BMR rotation for December 2024?
            - Show product performance by region
            
            **Financial Reports:**
            - Monthly revenue trends for current year
            - Outstanding payments by customer segment
            """)
        
        # Architecture info
        with st.expander("🏗️ System Architecture"):
            st.markdown("""
            **How it works:**
            - 🗣️ **Chat API**: Converts natural language to SQL, executes queries, generates insights
            - 📊 **Charts API**: Creates visualizations from query results  
            - 💾 **Persistence**: All conversations saved to MongoDB with conversation_id and message_id
            - 🔄 **Auto-reload**: Previous conversations automatically loaded on login
            
            **Features:**
            - ✅ Persistent conversation history across sessions
            - ✅ Real-time SQL query generation and execution
            - ✅ AI-powered business insights
            - ✅ Interactive data visualizations
            - ✅ Multi-user support with email-based authentication
            """)

def main():
    """Main application entry point"""
    
    # Show appropriate interface based on authentication status
    if not st.session_state.email_verified:
        show_login_screen()
    else:
        show_main_interface()

if __name__ == "__main__":
    main()