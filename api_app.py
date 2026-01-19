'''Full Application (both services fasapi + streamlit)'''

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from text_to_query import text_to_sql
from connection import execute_query, close_db_connection
import pandas as pd
from typing import Optional, List, Dict, Any
from contextlib import asynccontextmanager
import uvicorn

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup - warm up services
    from text_to_query import warmup_services
    warmup_services()
    yield
    # Shutdown
    close_db_connection()

app = FastAPI(
    title="Aurora Insurance Data Query API",
    description="Natural language to SQL query API for Aurora PostgreSQL database",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class QueryRequest(BaseModel):
    question: str

class QueryResponse(BaseModel):
    success: bool
    user_query: str
    generated_sql: Optional[str] = None
    results: Optional[List[Dict[str, Any]]] = None
    columns: Optional[List[str]] = None
    row_count: Optional[int] = None
    error_message: Optional[str] = None
    timing: Optional[Dict[str, Any]] = None

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "message": "Aurora Insurance Data Query API",
        "status": "running",
        "version": "1.0.0"
    }

@app.post("/query", response_model=QueryResponse)
async def process_query(request: QueryRequest):
    """
    Process natural language query and return results
    """
    import time
    total_start_time = time.time()
    
    try:
        user_query = request.question.strip()
        
        if not user_query:
            raise HTTPException(status_code=400, detail="Question cannot be empty")
        
        # Step 1: Convert natural language to SQL
        sql_query, llm_timing = text_to_sql(user_query)
        
        # Check if SQL generation failed
        if sql_query.startswith("Error") or sql_query.startswith("I cannot"):
            total_end_time = time.time()
            timing_info = {
                **llm_timing,
                "total_time": round(total_end_time - total_start_time, 2)
            }
            return QueryResponse(
                success=False,
                user_query=user_query,
                error_message=sql_query,
                timing=timing_info
            )
        
        # Step 2: Execute the SQL query
        results, columns, error, db_timing = execute_query(sql_query)
        
        if error:
            total_end_time = time.time()
            timing_info = {
                **llm_timing,
                **db_timing,
                "total_time": round(total_end_time - total_start_time, 2)
            }
            return QueryResponse(
                success=False,
                user_query=user_query,
                generated_sql=sql_query,
                error_message=f"Database error: {error}",
                timing=timing_info
            )
        
        # Step 3: Format results for frontend
        formatted_results = []
        if results:
            for row in results:
                row_dict = {}
                for i, col in enumerate(columns):
                    value = row[i] if i < len(row) else None
                    # Handle None values and format numbers
                    if value is None:
                        row_dict[col] = None
                    elif isinstance(value, (int, float)):
                        row_dict[col] = value
                    else:
                        row_dict[col] = str(value)
                formatted_results.append(row_dict)
        
        total_end_time = time.time()
        timing_info = {
            **llm_timing,
            **db_timing,
            "total_time": round(total_end_time - total_start_time, 2)
        }
        
        return QueryResponse(
            success=True,
            user_query=user_query,
            generated_sql=sql_query,
            results=formatted_results,
            columns=columns,
            row_count=len(results) if results else 0,
            timing=timing_info
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Internal server error: {str(e)}"
        )

@app.get("/sample-questions")
async def get_sample_questions():
    """
    Get sample questions users can ask
    """
    return {
        "sample_questions": [
            "How many insurance records are there in total?",
            "Show me the top 5 states with the most insurance plans",
            "What are the different business years available in the data?",
            "How many records have no quantity limit on service?",
            "Show me records from California in 2023",
            "What are the average limit quantities by state?",
            "How many plans cover essential health benefits?",
            "Show me records with zero copay for in-network tier 1"
        ]
    }



if __name__ == "__main__":
   
    uvicorn.run(app, host="0.0.0.0", port=8000)
