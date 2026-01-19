"""
Database connection management for Aurora PostgreSQL.

This module provides a singleton database connection class with connection pooling,
automatic reconnection, and query execution utilities for the Aurora Text-to-SQL system.
"""

import psycopg2
from typing import List, Tuple, Optional, Any


class DatabaseConnection:
    """
    Singleton database connection class to reuse connections efficiently.

    This class implements the singleton pattern to maintain a single database
    connection throughout the application lifecycle, reducing connection overhead
    and improving performance for Aurora PostgreSQL operations.

    Attributes:
        _instance: Singleton instance of the class
        _connection: Active database connection object
    """

    _instance = None
    _connection = None

    def __new__(cls):
        """
        Create singleton instance of DatabaseConnection.

        Returns:
            DatabaseConnection: The singleton instance
        """
        if cls._instance is None:
            cls._instance = super(DatabaseConnection, cls).__new__(cls)
        return cls._instance

    def get_connection(self):
        """
        Get or create database connection with performance optimizations.

        Establishes a connection to Aurora PostgreSQL with optimized settings
        including connection timeouts, application naming for monitoring, and
        autocommit mode for read queries.

        Returns:
            psycopg2.extensions.connection: Active database connection

        Raises:
            Exception: If connection cannot be established
        """
        if self._connection is None or self._connection.closed:
            try:
                self._connection = psycopg2.connect(
                    host="devtestdb.cluster-c81iwk0o8eoc.us-east-1.rds.amazonaws.com",
                    port=5432,
                    user="postgres",
                    password="X6js]045>*|rHzc5YXyPB3NWIf:Z",
                    database="postgres",
                    connect_timeout=10,  # Faster timeout
                    application_name="aurora_query_app"  # For monitoring
                )
                # Set connection to autocommit for read queries
                self._connection.autocommit = True
            except Exception as e:
                print(f"Failed to connect to database: {e}")
                return None
        return self._connection
    
    def close_connection(self):
        """
        Close the database connection and reset the singleton instance.

        Properly closes the active connection and resets the connection
        reference to None, allowing for fresh connections on next access.
        """
        if self._connection and not self._connection.closed:
            self._connection.close()
            self._connection = None

# Global database instance
db = DatabaseConnection()

def execute_query(sql_query: str) -> Tuple[List[Tuple], List[str], Optional[str], dict]:
    """
    Execute any SQL query against the Aurora PostgreSQL database.

    This function handles query execution with proper error handling,
    connection management, and performance timing. It automatically
    reconnects on connection failures and provides detailed error information.

    Args:
        sql_query: Valid SQL query string to execute

    Returns:
        Tuple containing:
        - results: List of tuples representing query results
        - columns: List of column names from the result set
        - error: Error message string if query failed, None otherwise
        - timing_info: Dictionary with execution timing information

    Example:
        >>> results, columns, error, timing = execute_query("SELECT * FROM users LIMIT 10")
        >>> if not error:
        ...     print(f"Found {len(results)} rows with columns: {columns}")
    """
    import time
    start_time = time.time()
    
    try:

        conn = db.get_connection()
        if conn is None:
            end_time = time.time()
            timing_info = {"db_execution_time": round(end_time - start_time, 2)}
            return None, [], "Failed to connect to database", timing_info
        
        cur = conn.cursor()
        cur.execute(sql_query)
        
        # Fetch all results
        results = cur.fetchall()
        
        # Get column names
        column_names = [desc[0] for desc in cur.description] if cur.description else []
        
        cur.close()
        # Don't close connection - reuse it
        
        end_time = time.time()
        timing_info = {"db_execution_time": round(end_time - start_time, 2)}
        return results, column_names, None, timing_info  # results, columns, error, timing
        
    except Exception as e:
        # If connection error, reset connection for next attempt
        if "connection" in str(e).lower():
            db._connection = None
        end_time = time.time()
        timing_info = {"db_execution_time": round(end_time - start_time, 2)}
        return None, [], str(e), timing_info  # results, columns, error, timing

def close_db_connection():
    """
    Close the global database connection instance.

    This function should be called during application shutdown
    to properly clean up database resources and connections.
    """
    db.close_connection()

def test_db_connection() -> Tuple[bool, str]:
    """
    Perform a quick health check for database connection.

    Executes a simple SELECT 1 query to verify database connectivity
    and measure response time.

    Returns:
        Tuple[bool, str]: (is_healthy, status_message)
            - is_healthy: True if connection is working
            - status_message: Descriptive status or error message

    Example:
        >>> healthy, message = test_db_connection()
        >>> print(f"DB Status: {message}")
    """
    try:
        results, columns, error, timing = execute_query("SELECT 1 as health_check")
        if error:
            return False, f"DB Error: {error}"
        return True, f"DB OK ({timing['db_execution_time']}s)"
    except Exception as e:
        return False, f"DB Connection Failed: {str(e)}"

def print_results(results: List[Tuple], columns: List[str], error: Optional[str] = None):
    """
    Pretty print query results to console.

    Formats and displays query results in a human-readable format
    with column headers and proper alignment.

    Args:
        results: List of result tuples from query execution
        columns: List of column names corresponding to results
        error: Optional error message to display instead of results
    """
    if error:
        print(f"Error: {error}")
        return

    if not results:
        print("No data found")
        return

    print(f"Found {len(results)} record(s)")
    if columns:
        print(f"Columns: {', '.join(columns)}")

    print("-" * 50)
    for i, row in enumerate(results, 1):
        print(f"Row {i}: {row}")

def get_sample_data_for_prompt() -> List[dict]:
    """
    Retrieve sample data to understand actual data formats for LLM prompt engineering.

    This function queries a small subset of the InsuranceBenefits table
    to provide context about data types, formats, and relationships
    for the AI model to generate accurate SQL queries.

    Returns:
        List[dict]: Sample records as dictionaries with column names as keys

    Note:
        Used internally by the text_to_query module to build system prompts
    """
    sql = """
    SELECT 
        BusinessYear, StateCode, BenefitName,
        CopayInnTier1, CopayInnTier2, CopayOutofNet,
        CoinsInnTier1, CoinsInnTier2, CoinsOutofNet,
        QuantLimitOnSvc, LimitQty, LimitUnit,
        IsEHB, IsCovered, EHBVarReason
    FROM InsuranceBenefits 
    LIMIT 10;
    """
    
    results, columns, error, _ = execute_query(sql)
    if error or not results:
        return []
    
    # Format as list of dictionaries for easy reading
    sample_records = []
    for row in results:
        record = {}
        for i, col in enumerate(columns):
            record[col] = row[i] if i < len(row) else None
        sample_records.append(record)
    
    return sample_records

# Example usage
if __name__ == "__main__":
    # Test query
    sql = """
    SELECT *
    FROM InsuranceBenefits
    WHERE StateCode = 'OH'
    LIMIT 10;
    """
    
    results, columns, error, _ = execute_query(sql)
    print_results(results, columns, error)
    