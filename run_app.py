#!/usr/bin/env python3
"""
Startup script to run both FastAPI backend and Streamlit frontend
"""
import subprocess
import sys
import time
import threading
import webbrowser
from pathlib import Path
import requests

# Import the FastAPI app for uvicorn compatibility
from api_app import app

def run_fastapi():
    """Run FastAPI server"""
    print("Starting FastAPI backend...")
    subprocess.run([
        sys.executable, "-m", "uvicorn", 
        "api_app:app", 
        "--host", "localhost", 
        "--port", "8000",
        "--reload"
    ])

def run_streamlit():
    """Run Streamlit frontend"""
    print("Starting Streamlit frontend...")
    subprocess.run([
        sys.executable, "-m", "streamlit", 
        "run", "streamlit_app.py",
        "--server.port", "8501",
        "--server.address", "localhost",
        "--server.headless", "true"
    ])

def wait_for_fastapi():
    """Wait for FastAPI to be ready"""
  
    max_attempts = 30
    for attempt in range(max_attempts):
        try:
            response = requests.get("http://localhost:8000/", timeout=2)
            if response.status_code == 200:
                print(" FastAPI is ready!")
                return True
        except:
            pass
        print(f" Waiting for FastAPI... ({attempt + 1}/{max_attempts})")
        time.sleep(1)
    print(" FastAPI failed to start")
    return False

def main():
    """Main function to run both services"""
    print("=" * 60)
    print("Aurora Insurance Data Query Application")
    print("=" * 60)
    print("FastAPI Backend: http://localhost:8000")
    print("Streamlit Frontend: http://localhost:8501")
    print("API Docs: http://localhost:8000/docs")
    print("=" * 60)
    
    # Check if required files exist
    required_files = ["api_app.py", "streamlit_app.py", "text_to_query.py", "connection.py"]
    missing_files = [f for f in required_files if not Path(f).exists()]
    
    if missing_files:
        print(f"Missing required files: {', '.join(missing_files)}")
        return
    
    try:
        # Start FastAPI in a separate thread
        print(" Starting FastAPI backend...")
        fastapi_thread = threading.Thread(target=run_fastapi, daemon=True)
        fastapi_thread.start()
        
        # Wait for FastAPI to be fully ready
        if not wait_for_fastapi():
            print("Failed to start FastAPI. Exiting...")
            return
        
        # Open browser manually (since we disabled auto-open)
        print(" Opening browser...")
        webbrowser.open("http://localhost:8501")
        
        # Start Streamlit (this will block)
        print(" Starting Streamlit frontend...")
        run_streamlit()
        
    except KeyboardInterrupt:
        print("\nShutting down services...")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
