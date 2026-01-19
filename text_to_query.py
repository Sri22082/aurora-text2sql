"""
Text-to-SQL Conversion Module for Aurora Insurance Data Query System.

This module provides AI-powered natural language to SQL conversion using AWS Bedrock
and Anthropic's Claude 3.5 Sonnet model. It handles query processing, error handling,
performance monitoring, and result formatting for insurance benefits data.

Key Features:
- Claude 3.5 Sonnet integration for accurate SQL generation
- Robust error handling with retry mechanisms
- Performance timing and monitoring
- Connection pooling for database operations
- Beautiful result formatting with tabulate

Environment Variables Required:
- AWS_ACCESS_KEY_ID: AWS access key
- AWS_SECRET_ACCESS_KEY: AWS secret key
- AWS_DEFAULT_REGION: AWS region (default: us-east-1)
"""

import boto3
import json
import os
import time
from typing import Tuple, Dict, Any, List, Optional
from dotenv import load_dotenv
from botocore.exceptions import ClientError
from connection import execute_query, get_sample_data_for_prompt
from tabulate import tabulate

# Load environment variables from .env file
load_dotenv()

# Global Bedrock client (initialized once)
_bedrock_client = None
_cached_system_prompt = None

def get_bedrock_client() -> Optional[boto3.client]:
    """
    Get or create AWS Bedrock client using singleton pattern.

    Creates a configured Bedrock runtime client for Claude 3.5 Sonnet
    with optimized timeouts and retry settings for reliable AI queries.

    Returns:
        boto3.client: Configured Bedrock client, or None if initialization fails

    Note:
        Client is cached globally to avoid recreation overhead
    """
    global _bedrock_client
    if _bedrock_client is None:
        try:
            _bedrock_client = boto3.client(
                'bedrock-runtime',
                region_name=os.getenv('AWS_DEFAULT_REGION', 'us-east-1'),
                aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
                aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'),
                config=boto3.session.Config(
                    read_timeout=30,
                    connect_timeout=10,
                    retries={'max_attempts': 2}
                )
            )
            print("✅ Bedrock client initialized")
        except Exception as e:
            print(f"❌ Bedrock client failed: {e}")
            return None
    return _bedrock_client

def get_cached_system_prompt():
    """Get or create cached system prompt"""
    global _cached_system_prompt
    if _cached_system_prompt is None:
        _cached_system_prompt = """You are an expert data assistant that converts natural language questions into SQL queries for an Amazon Aurora PostgreSQL database.
 
The database contains one table named InsuranceBenefits with the following schema:
 
- BusinessYear (INT)
- StateCode (VARCHAR)
- IssuerId (INT)
- SourceName (VARCHAR)
- ImportDate (TIMESTAMP)
- StandardComponentId (VARCHAR)
- PlanId (VARCHAR)
- BenefitName (VARCHAR)
- CopayInnTier1 (VARCHAR)
- CopayInnTier2 (VARCHAR)
- CopayOutofNet (VARCHAR)
- CoinsInnTier1 (VARCHAR)
- CoinsInnTier2 (VARCHAR)
- CoinsOutofNet (VARCHAR)
- IsEHB (VARCHAR)
- IsCovered (VARCHAR)
- QuantLimitOnSvc (VARCHAR)
- LimitQty (DECIMAL)
- LimitUnit (VARCHAR)
- Exclusions (TEXT)
- Explanation (TEXT)
- EHBVarReason (VARCHAR)
- IsExclFromInnMOOP (VARCHAR)
- IsExclFromOonMOOP (VARCHAR)
 
### CRITICAL INSTRUCTIONS:
1. **ONLY OUTPUT SQL CODE** - No explanations, no markdown, no natural language
2. **NO PREFIXES** like "Here's the SQL:" or "To find records..."
3. **NO SUFFIXES** like "This query will..." or explanations
4. Use **valid PostgreSQL syntax**
5. **ADD LIMIT 100** to SELECT * queries for performance (unless user asks for specific count)
6. If the user asks for information that cannot be answered with the given schema, respond with:
   `I cannot answer this question with the available data.`
7. When aggregating numeric fields, use `COUNT`, `AVG`, `SUM`, etc. only where meaningful.

### RESPONSE FORMAT:
Your response must be ONLY the SQL query, nothing else. Example:
SELECT * FROM InsuranceBenefits WHERE StateCode = 'CA' LIMIT 100;

### SAMPLE DATA FORMATS:
- BusinessYear: 2020, 2021, 2022, 2023
- StateCode: 'CA', 'NY', 'TX', 'FL'  
- Exclusions: NULL, '', 'Not Applicable', 'N/A'
- CopayInnTier1: '$0.00', '$25.00', 'No Charge'
- IsEHB: 'Yes', 'No'
- IsCovered: 'Yes', 'No', 'Not Covered'

### HANDLING USER EXPRESSIONS:
**For "zero", "no cost", "free":** Look for '$0.00', 'No Charge', 'Not Applicable'
**For "empty", "null", "missing":** Look for NULL, '', 'N/A', 'Not Available'
**For "yes", "covered":** Look for 'Yes', 'Covered', 'Available'
**For "no", "not covered":** Look for 'No', 'Not Covered', 'Excluded'"""
        print("✅ System prompt cached")
    return _cached_system_prompt

def check_aws_credentials():
    """Check if AWS credentials are properly configured"""
    required_vars = ['AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_DEFAULT_REGION']
    missing = [var for var in required_vars if not os.getenv(var)]
    if missing:
        return False, f"Missing AWS credentials: {missing}"
    return True, "AWS credentials OK"

def warmup_services():
    """Warm up both LLM and database connections in parallel"""
    import threading
    import time
    
    print("🔥 Warming up services in parallel...")
    start_time = time.time()
    
    # Results storage
    results = {}
    
    def warmup_bedrock():
        """Warm up Bedrock client in separate thread"""
        try:
            bedrock = get_bedrock_client()
            results['bedrock'] = bedrock is not None
            if bedrock:
                print("✅ Bedrock client ready")
        except Exception as e:
            results['bedrock'] = False
            print(f"❌ Bedrock failed: {e}")
    
    def warmup_database():
        """Warm up database connection in separate thread"""
        try:
            from connection import test_db_connection
            db_ok, db_msg = test_db_connection()
            results['database'] = db_ok
            print(f"{'✅' if db_ok else '❌'} {db_msg}")
        except Exception as e:
            results['database'] = False
            print(f"❌ Database failed: {e}")
    
    def warmup_prompt():
        """Cache system prompt (fast, but good to track)"""
        try:
            prompt = get_cached_system_prompt()
            results['prompt'] = True
            print("✅ System prompt cached")
        except Exception as e:
            results['prompt'] = False
            print(f"❌ Prompt caching failed: {e}")
    
    # Start all warmup tasks in parallel
    threads = [
        threading.Thread(target=warmup_bedrock, name="Bedrock"),
        threading.Thread(target=warmup_database, name="Database"), 
        threading.Thread(target=warmup_prompt, name="Prompt")
    ]
    
    for thread in threads:
        thread.start()
    
    # Wait for all to complete
    for thread in threads:
        thread.join(timeout=30)  # 30s timeout per thread
    
    end_time = time.time()
    total_time = round(end_time - start_time, 2)
    
    # Check results
    success_count = sum(results.values())
    total_count = len(results)
    
    if success_count == total_count:
        print(f"🚀 All services ready in {total_time}s!")
    else:
        print(f"⚠️ {success_count}/{total_count} services ready in {total_time}s")
    
    return results

def text_to_sql(user_query):
    """
    Convert natural language query to SQL using AWS Bedrock Claude 3.5 Sonnet
    Returns tuple: (sql_query, timing_info)
    """
    start_time = time.time()
    
    # Get cached Bedrock client
    bedrock = get_bedrock_client()
    if bedrock is None:
        end_time = time.time()
        timing_info = {"llm_processing_time": round(end_time - start_time, 2), "attempts": 1}
        return "AWS Bedrock client initialization failed", timing_info
    
    # Use cached system prompt
    system_prompt = get_cached_system_prompt()

    # Prepare the request for Claude 3.5 Sonnet (optimized for speed)
    request_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 200,  # Reduced for faster response
        "temperature": 0,   # Deterministic for faster processing
        "system": system_prompt,
        "messages": [
            {
                "role": "user",
                "content": user_query
            }
        ]
    }
    
    # Retry logic with exponential backoff
    max_retries = 3
    base_delay = 1
    
    for attempt in range(max_retries):
        try:
            # Call Bedrock
            response = bedrock.invoke_model(
                modelId="anthropic.claude-3-5-sonnet-20240620-v1:0",
                body=json.dumps(request_body)
            )
            
            # Parse response
            response_body = json.loads(response['body'].read())
            sql_query = response_body['content'][0]['text'].strip()
            
            # Clean up the response (remove markdown formatting if present)
            if sql_query.startswith('```sql'):
                sql_query = sql_query.replace('```sql', '').replace('```', '').strip()
            elif sql_query.startswith('```'):
                sql_query = sql_query.replace('```', '').strip()
            
            # Additional cleaning - extract only the SQL part if there's explanatory text
            lines = sql_query.split('\n')
            sql_lines = []
            for line in lines:
                line = line.strip()
                # Skip explanatory lines and only keep SQL
                if (line.upper().startswith(('SELECT', 'INSERT', 'UPDATE', 'DELETE', 'WITH', 'CREATE', 'DROP', 'ALTER')) or
                    line.upper().startswith(('FROM', 'WHERE', 'ORDER BY', 'GROUP BY', 'HAVING', 'LIMIT', 'UNION', 'JOIN')) or
                    line.endswith(';') or
                    (sql_lines and not line.startswith(('To ', 'This ', 'The ', 'Here', 'We ')))):
                    sql_lines.append(line)
            
            if sql_lines:
                sql_query = '\n'.join(sql_lines).strip()
            
            end_time = time.time()
            timing_info = {
                "llm_processing_time": round(end_time - start_time, 2),
                "attempts": attempt + 1
            }
            return sql_query, timing_info
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            
            if error_code == 'ThrottlingException':
                if attempt < max_retries - 1:
                    delay = base_delay * (2 ** attempt)  # Exponential backoff
                    print(f"Rate limited. Retrying in {delay} seconds... (Attempt {attempt + 1}/{max_retries})")
                    time.sleep(delay)
                    continue
                else:
                    end_time = time.time()
                    timing_info = {"llm_processing_time": round(end_time - start_time, 2), "attempts": max_retries}
                    return "I cannot answer this question with the available data.", timing_info
            else:
                end_time = time.time()
                timing_info = {"llm_processing_time": round(end_time - start_time, 2), "attempts": attempt + 1}
                return f"Error generating SQL: {str(e)}", timing_info
                
        except Exception as e:
            end_time = time.time()
            timing_info = {"llm_processing_time": round(end_time - start_time, 2), "attempts": attempt + 1}
            return f"Error generating SQL: {str(e)}", timing_info
    
    end_time = time.time()
    timing_info = {"llm_processing_time": round(end_time - start_time, 2), "attempts": max_retries}
    return "I cannot answer this question with the available data.", timing_info

def display_results_beautifully(results, columns, query_info=None):
    """
    Display query results in a beautiful, user-friendly format
    """
    print("=" * 80)
    if query_info:
        print(f"QUERY RESULTS")
        print(f"User Query: {query_info.get('user_query', 'N/A')}")
        print(f"Generated SQL: {query_info.get('sql_query', 'N/A')}")
    print("=" * 80)
    
    if not results:
        print("No data found matching your criteria")
        return
    
    # Format results for tabular display
    if len(results) == 1 and len(results[0]) == 1:
        # Single value result (like COUNT)
        value = results[0][0]
        if columns and columns[0].lower() == 'count':
            print(f"Total Count: {value:,}")
        else:
            print(f"Result: {value}")
    else:
        # Multiple rows/columns - use table format
        print(f"Found {len(results):,} record(s)")
        print()
        
        # Create table with headers
        table_data = []
        for row in results:
            # Format each cell for better display
            formatted_row = []
            for cell in row:
                if cell is None:
                    formatted_row.append("NULL")
                elif isinstance(cell, (int, float)):
                    formatted_row.append(f"{cell:,}" if isinstance(cell, int) else f"{cell:.2f}")
                else:
                    formatted_row.append(str(cell))
            table_data.append(formatted_row)
        
        # Display as beautiful table
        print(tabulate(
            table_data, 
            headers=columns if columns else [f"Col_{i+1}" for i in range(len(results[0]))],
            tablefmt="grid",
            numalign="right",
            stralign="left"
        ))
    
    print("=" * 80)

def natural_language_to_results(user_query):
    """
    Complete pipeline: Natural language -> SQL -> Beautiful results
    """
    print(f"Processing your query: '{user_query}'")
    print("Generating SQL...")
    
    # Step 1: Convert natural language to SQL
    sql_query = text_to_sql(user_query)
    
    # Check if it's an error message
    if sql_query.startswith("Error") or sql_query.startswith("I cannot"):
        print(f"{sql_query}")
        return
    
    print("SQL generated successfully!")
    print("Executing query...")
    
    # Step 2: Execute the SQL query
    results, columns, error, _ = execute_query(sql_query)
    
    # Step 3: Display beautiful results
    if error:
        print(f"Database Error: {error}")
    else:
        print("Query executed successfully!")
        query_info = {
            'user_query': user_query,
            'sql_query': sql_query
        }
        display_results_beautifully(results, columns, query_info)

# Example usage
if __name__ == "__main__":
    # Test the complete beautiful pipeline
    user_input = "show me the records having QuantLimitOnSvc as no"
    natural_language_to_results(user_input)