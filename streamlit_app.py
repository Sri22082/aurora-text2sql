import streamlit as st
import requests
import pandas as pd
from datetime import datetime
import json

# Page config
st.set_page_config(
    page_title="Aurora Insurance Data Query",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded"
)

# API Configuration
API_BASE_URL = "http://localhost:8000"

def call_api(endpoint, method="GET", data=None, retries=3):
    """Call the FastAPI backend with retry mechanism"""
    import time
    
    for attempt in range(retries):
        try:
            url = f"{API_BASE_URL}{endpoint}"
            if method == "POST":
                response = requests.post(url, json=data, timeout=60)  # Increased timeout
            else:
                response = requests.get(url, timeout=60)  # Increased timeout
            
            if response.status_code == 200:
                return response.json(), None
            else:
                return None, f"API Error: {response.status_code} - {response.text}"
        except requests.exceptions.ConnectionError:
            if attempt < retries - 1:
                time.sleep(2)  # Wait 2 seconds before retry
                continue
            return None, "Cannot connect to API. Make sure the FastAPI server is running on http://localhost:8000"
        except requests.exceptions.Timeout:
            return None, "Request timed out. The query might be too complex."
        except Exception as e:
            return None, f"Error: {str(e)}"

def display_results(response_data):
    """Display query results in a beautiful format"""
    if not response_data.get("success"):
        st.error(f"{response_data.get('error_message', 'Unknown error')}")
        # Show timing even for errors
        if response_data.get("timing"):
            st.info(f"⏱️ Processing time: {response_data['timing'].get('total_time', 'N/A')}s")
        return
    
    # Show timing info prominently
    timing = response_data.get("timing", {})
    if timing:
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("LLM Time", f"{timing.get('llm_processing_time', 'N/A')}s")
        with col2:
            st.metric(" DB Time", f"{timing.get('db_execution_time', 'N/A')}s") 
        with col3:
            st.metric(" Total Time", f"{timing.get('total_time', 'N/A')}s")
        with col4:
            st.metric(" Attempts", f"{timing.get('attempts', 'N/A')}")
    
    # Show query info
    with st.expander("Query Details", expanded=False):
        st.write("**Your Question:**")
        st.info(response_data["user_query"])
        st.write("**Generated SQL:**")
        st.code(response_data["generated_sql"], language="sql")
    
    # Show results
    results = response_data.get("results", [])
    row_count = response_data.get("row_count", 0)
    
    if row_count == 0:
        st.warning("No data found matching your criteria")
        return
    
    st.success(f"Found {row_count:,} record(s)")
    
    # Convert to DataFrame for better display
    df = pd.DataFrame(results)
    
    # Display based on result type
    if len(df.columns) == 1 and len(df) == 1:
        # Single value result (like COUNT)
        value = df.iloc[0, 0]
        col_name = df.columns[0]
        
        if "count" in col_name.lower():
            st.metric("Total Count", f"{value:,}")
        else:
            st.metric("Result", value)
    else:
        # Multiple rows/columns - show as table and charts
        
        # Data table
        st.subheader("Data Table")
        st.dataframe(df, use_container_width=True)
        
        # Download option
        csv = df.to_csv(index=False)
        st.download_button(
            label=" Download CSV",
            data=csv,
            file_name=f"query_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv"
        )
        
        

def main():
    # Header
    st.title("🏥 Aurora Insurance Data Query")
    st.markdown("Ask questions about your insurance data in natural language!")
    
    # Sidebar
    with st.sidebar:
        st.header("Welcome!")
        
        # API Status
        health_data, health_error = call_api("/")
        if health_error:
            st.error("API Offline")
            st.error(health_error)
        else:
            st.success("✅ API Online")
            #st.json(health_data)
        
        st.divider()
        
        # Sample questions
        st.header("💡 Sample Questions")
        sample_data, sample_error = call_api("/sample-questions")
        
        if sample_data and not sample_error:
            for i, question in enumerate(sample_data["sample_questions"]):
                if st.button(f"{question}", key=f"sample_{i}"):
                    st.session_state.user_question = question
        
        st.divider()
        
        # Instructions
        st.header("📖 How to Use")
        st.markdown("""
        1. **Type your question** in natural language
        2. **Click 'Run Query'** or press Enter
        3. **View results** in table and chart format
        4. **Download data** as CSV if needed
        
            """)
    
    # Main content
    col1, col2 = st.columns([3, 1])
    
    with col1:
        # Initialize session state
        if "user_question" not in st.session_state:
            st.session_state.user_question = ""
        
        # Query input
        user_question = st.text_input(
            "What would you like to know about the insurance data?",
            value=st.session_state.user_question,
            placeholder="e.g., How many insurance plans are available in California?",
            key="question_input"
        )
    
    with col2:
        run_query = st.button("Run Query", type="primary", use_container_width=True)
    
    # Process query
    if run_query and user_question.strip():
        with st.spinner("🔍 Processing your question..."):
            # Call API
            response_data, error = call_api("/query", method="POST", data={"question": user_question})
            
            if error:
                st.error(f"❌ {error}")
            else:
                display_results(response_data)
    
    elif run_query and not user_question.strip():
        st.warning("⚠️ Please enter a question first!")
    
    # Footer
    st.divider()
    st.markdown("""
    <div style='text-align: center; color: #666;'>
        <p> Secure •  Fast •  Accurate</p>
        <p>Powered by AWS & Aurora PostgreSQL</p>
    </div>
    """, unsafe_allow_html=True)

if __name__ == "__main__":
    main()
