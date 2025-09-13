from fastapi import FastAPI, Request, Form, WebSocket, WebSocketDisconnect, HTTPException
import json
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from pydantic import BaseModel
import os
import json
import time
from datetime import datetime
from typing import Optional

from .job_manager import JobManager, JobStatus
from .websocket_manager import WebSocketManager

# Initialize FastAPI app
app = FastAPI(title="LinkedIn Company Post Scraper & Analyzer")

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Templates with custom filters
templates = Jinja2Templates(directory="templates")

def timestamp_to_datetime(timestamp):
    """Convert timestamp to readable datetime"""
    if not timestamp:
        return 'Unknown'
    try:
        dt = datetime.fromtimestamp(float(timestamp))
        return dt.strftime('%Y-%m-%d %H:%M:%S')
    except:
        return 'Unknown'

# Add custom filter to templates
templates.env.filters['timestamp_to_datetime'] = timestamp_to_datetime

# Global managers
job_manager = JobManager()
websocket_manager = WebSocketManager()
job_manager.set_websocket_manager(websocket_manager)

class JobCreateRequest(BaseModel):
    company_url: str
    posts_count: int = 20
    email: Optional[str] = None
    password: Optional[str] = None
    llm_provider: str = "ollama"  # ollama or api
    ollama_host: Optional[str] = None
    ollama_model: Optional[str] = None
    llama_api_url: Optional[str] = None
    llama_api_key: Optional[str] = None

@app.on_event("startup")
async def startup_event():
    """Start the job worker on app startup"""
    await job_manager.start_worker()

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Home page with job creation form"""
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/api/jobs")
async def create_job(job_request: JobCreateRequest):
    """Create a new scraping job"""
    try:
        # Validate company URL
        if not _is_valid_linkedin_url(job_request.company_url):
            raise HTTPException(status_code=400, detail="Invalid LinkedIn company URL")
        
        # Prepare credentials
        credentials = {}
        if job_request.email and job_request.password:
            credentials["EMAIL"] = job_request.email
            credentials["PASSWORD"] = job_request.password
            
        # LLM configuration
        if job_request.llm_provider == "ollama":
            credentials["OLLAMA_HOST"] = job_request.ollama_host or "http://localhost:11434"
            credentials["OLLAMA_MODEL"] = job_request.ollama_model or "llama3.2"
        else:
            if job_request.llama_api_url:
                credentials["LLAMA_API_URL"] = job_request.llama_api_url
            if job_request.llama_api_key:
                credentials["LLAMA_API_KEY"] = job_request.llama_api_key
        
        # Create job
        job_id = await job_manager.create_job(
            company_url=job_request.company_url,
            posts_count=job_request.posts_count,
            credentials=credentials
        )
        
        return {"job_id": job_id, "status": "created"}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    """Get job information"""
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return job.to_dict()

@app.get("/jobs/{job_id}", response_class=HTMLResponse)
async def job_progress(request: Request, job_id: str):
    """Job progress page"""
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return templates.TemplateResponse("job_progress.html", {
        "request": request,
        "job": job.to_dict()
    })

@app.get("/jobs/{job_id}/results", response_class=HTMLResponse)
async def job_results(request: Request, job_id: str):
    """Job results page"""
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    if job.status != JobStatus.SUCCEEDED:
        raise HTTPException(status_code=400, detail="Job not completed successfully")
    
    # Load results data
    results_data = await _load_job_results(job_id)
    
    return templates.TemplateResponse("job_results.html", {
        "request": request,
        "job": job.to_dict(),
        "results": results_data
    })

@app.get("/api/jobs/{job_id}/download/{file_type}")
async def download_job_file(job_id: str, file_type: str):
    """Download job files"""
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job_dir = f"data/{job_id}"
    
    if file_type == "posts":
        file_path = f"{job_dir}/linkedin_posts.json"
        filename = f"linkedin_posts_{job_id}.json"
    elif file_type == "analysis":
        file_path = f"{job_dir}/linkedin_analysis.txt"
        filename = f"linkedin_analysis_{job_id}.txt"
    else:
        raise HTTPException(status_code=400, detail="Invalid file type")
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    
    return FileResponse(
        file_path,
        filename=filename,
        media_type='application/octet-stream'
    )

@app.websocket("/ws/jobs/{job_id}")
async def websocket_endpoint(websocket: WebSocket, job_id: str):
    """WebSocket endpoint for real-time job progress"""
    await websocket_manager.connect(websocket, job_id)
    
    try:
        # Send initial job status
        job = job_manager.get_job(job_id)
        if job:
            await websocket_manager.send_personal_message({
                "type": "job_status",
                "data": job.to_dict()
            }, websocket)
        
        # Keep connection alive
        while True:
            await websocket.receive_text()
            
    except WebSocketDisconnect:
        websocket_manager.disconnect(websocket, job_id)

@app.websocket("/ws/interactive/{job_id}")
async def interactive_websocket_endpoint(websocket: WebSocket, job_id: str):
    """WebSocket endpoint for interactive browser control"""
    await websocket_manager.connect_interactive(websocket, job_id)
    
    try:
        # Keep connection alive and handle browser control commands
        while True:
            data = await websocket.receive_text()
            
            try:
                command = json.loads(data)
                
                # Find active interactive session for this job
                session = job_manager.get_interactive_session(job_id)
                if session:
                    # Route command to interactive session
                    await session.handle_command(command)
                    await websocket.send_text(json.dumps({
                        'type': 'command_executed',
                        'command': command.get('type', 'unknown')
                    }))
                else:
                    await websocket.send_text(json.dumps({
                        'type': 'no_session',
                        'message': 'No active interactive session found'
                    }))
                    
            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({
                    'type': 'error',
                    'message': 'Invalid JSON command'
                }))
            except Exception as e:
                await websocket.send_text(json.dumps({
                    'type': 'error', 
                    'message': f'Command error: {str(e)}'
                }))
                
    except WebSocketDisconnect:
        websocket_manager.disconnect_interactive(websocket, job_id)

@app.post("/api/preflight")
async def run_preflight_checks():
    """Run preflight checks"""
    try:
        # Import and run existing preflight logic
        from .preflight import run_preflight_checks
        results = await run_preflight_checks()
        return {"success": True, "results": results}
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.delete("/api/jobs/{job_id}")
async def cancel_job(job_id: str):
    """Cancel a running job"""
    try:
        success = await job_manager.cancel_job(job_id)
        if success:
            return {"success": True, "message": "Job cancelled successfully"}
        else:
            return {"success": False, "message": "Job cannot be cancelled"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def _is_valid_linkedin_url(url: str) -> bool:
    """Validate if URL is a LinkedIn company page"""
    linkedin_patterns = [
        'linkedin.com/company/',
        'www.linkedin.com/company/'
    ]
    return any(pattern in url.lower() for pattern in linkedin_patterns)

async def _load_job_results(job_id: str) -> dict:
    """Load and parse job results for display"""
    job_dir = f"data/{job_id}"
    
    # Load posts data
    posts_data = {}
    posts_file = f"{job_dir}/linkedin_posts.json"
    if os.path.exists(posts_file):
        with open(posts_file, 'r', encoding='utf-8') as f:
            posts_data = json.load(f)
    
    # Load analysis
    analysis_text = ""
    analysis_file = f"{job_dir}/linkedin_analysis.txt"
    if os.path.exists(analysis_file):
        with open(analysis_file, 'r', encoding='utf-8') as f:
            analysis_text = f.read()
    
    # Process posts for charts
    posts = posts_data.get('posts', [])
    
    # Calculate engagement metrics
    engagement_data = []
    hashtag_counts = {}
    
    for i, post in enumerate(posts):
        engagement_data.append({
            'post_number': i + 1,
            'likes': post.get('likes', 0),
            'comments': post.get('comments', 0),
            'total': post.get('engagement_total', 0)
        })
        
        # Count hashtags
        for hashtag in post.get('hashtags', []):
            hashtag_counts[hashtag] = hashtag_counts.get(hashtag, 0) + 1
    
    # Top hashtags
    top_hashtags = sorted(hashtag_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    
    return {
        'posts_summary': {
            'total_posts': len(posts),
            'total_likes': sum(p.get('likes', 0) for p in posts),
            'total_comments': sum(p.get('comments', 0) for p in posts),
            'avg_engagement': sum(p.get('engagement_total', 0) for p in posts) / len(posts) if posts else 0
        },
        'engagement_data': engagement_data,
        'top_hashtags': top_hashtags,
        'analysis_text': analysis_text,
        'posts_data': posts_data
    }