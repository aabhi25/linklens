import asyncio
import json
import uuid
import time
from enum import Enum
from typing import Dict, Optional, Callable, Any
from dataclasses import dataclass, asdict
import os
import shutil

class JobStatus(Enum):
    QUEUED = "queued"
    RUNNING = "running" 
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"

@dataclass
class JobInfo:
    id: str
    status: JobStatus
    company_url: str
    posts_count: int
    created_at: float
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    error_message: Optional[str] = None
    progress: Optional[Dict[str, Any]] = None
    results: Optional[Dict[str, Any]] = None
    
    def to_dict(self):
        data = asdict(self)
        data['status'] = self.status.value
        return data

class ProgressReporter:
    def __init__(self, job_id: str, websocket_manager):
        self.job_id = job_id
        self.websocket_manager = websocket_manager
        
    async def emit(self, event_type: str, data: Dict[str, Any]):
        """Emit progress event to WebSocket clients"""
        message = {
            'job_id': self.job_id,
            'type': event_type,
            'data': data,
            'timestamp': time.time()
        }
        await self.websocket_manager.broadcast(self.job_id, message)

class JobManager:
    def __init__(self):
        self.jobs: Dict[str, JobInfo] = {}
        self.job_queue: asyncio.Queue = asyncio.Queue()
        self.current_job: Optional[str] = None
        self.websocket_manager = None
        self._worker_task = None
        self.interactive_sessions: Dict[str, Any] = {}
        
    def set_websocket_manager(self, ws_manager):
        self.websocket_manager = ws_manager
        
    def set_interactive_session(self, job_id: str, session):
        """Register an interactive session for a job"""
        self.interactive_sessions[job_id] = session
        
    def get_interactive_session(self, job_id: str):
        """Get the interactive session for a job"""
        return self.interactive_sessions.get(job_id)
        
    async def start_worker(self):
        """Start the job worker task"""
        if self._worker_task is None:
            self._worker_task = asyncio.create_task(self._worker())
            
    async def _worker(self):
        """Background worker that processes jobs from the queue"""
        while True:
            try:
                job_id = await self.job_queue.get()
                if job_id in self.jobs:
                    await self._execute_job(job_id)
                self.job_queue.task_done()
            except Exception as e:
                print(f"Worker error: {str(e)}")
                
    async def create_job(self, company_url: str, posts_count: int = 20, credentials: Optional[Dict[str, str]] = None) -> str:
        """Create a new scraping job"""
        job_id = str(uuid.uuid4())
        
        # Create job directory for results only
        job_dir = f"data/{job_id}"
        os.makedirs(job_dir, exist_ok=True)
        
        # Store credentials in memory only (never write to disk)
        self.job_credentials = getattr(self, 'job_credentials', {})
        if credentials:
            self.job_credentials[job_id] = credentials
        
        job = JobInfo(
            id=job_id,
            status=JobStatus.QUEUED,
            company_url=company_url,
            posts_count=posts_count,
            created_at=time.time(),
            progress={'step': 'queued', 'message': 'Job created and queued'}
        )
        
        self.jobs[job_id] = job
        await self.job_queue.put(job_id)
        
        return job_id
        
    async def _execute_job(self, job_id: str):
        """Execute a single job"""
        job = self.jobs[job_id]
        self.current_job = job_id
        original_env = {}  # Initialize outside try block
        reporter = None    # Initialize outside try block
        
        try:
            job.status = JobStatus.RUNNING
            job.started_at = time.time()
            
            # Create progress reporter
            if self.websocket_manager:
                reporter = ProgressReporter(job_id, self.websocket_manager)
            
            if reporter:
                await reporter.emit('job_started', {'message': 'Starting LinkedIn scraping job'})
            
            # Import here to avoid circular imports
            from .scraper import LinkedInScraper
            from .analyzer import LinkedInAnalyzer
            
            # Run preflight checks
            if reporter:
                await reporter.emit('preflight_start', {'message': 'Running preflight checks...'})
                
            # Set up environment for this job (in-memory only)
            job_dir = f"data/{job_id}"
            
            # Load job-specific credentials from memory
            job_credentials = getattr(self, 'job_credentials', {}).get(job_id, {})
            
            # Temporarily set environment variables for this job
            for key, value in job_credentials.items():
                original_env[key] = os.environ.get(key)
                os.environ[key] = value
            
            # Step 1: Scrape posts
            if reporter:
                await reporter.emit('scraping_start', {'message': 'Starting LinkedIn scraping...'})
                
            # Pass credentials directly to scraper instead of using environment
            email = job_credentials.get('EMAIL')
            password = job_credentials.get('PASSWORD')
            scraper = LinkedInScraper(
                email=email, 
                password=password, 
                reporter=reporter,
                job_id=job_id,
                websocket_manager=self.websocket_manager,
                job_manager=self
            )
            posts = await scraper.scrape_posts(job.company_url, job.posts_count)
            
            if not posts:
                raise Exception("No posts found. The company page might be empty or private.")
            
            # Save posts to job directory
            posts_file = f"{job_dir}/linkedin_posts.json"
            with open(posts_file, 'w', encoding='utf-8') as f:
                json.dump({
                    'scraped_at': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'total_posts': len(posts),
                    'posts': posts
                }, f, indent=2, ensure_ascii=False)
            
            if reporter:
                await reporter.emit('scraping_complete', {
                    'message': f'Successfully scraped {len(posts)} posts',
                    'posts_count': len(posts)
                })
            
            # Step 2: Analyze posts
            if reporter:
                await reporter.emit('analysis_start', {'message': 'Starting content analysis...'})
                
            analyzer = LinkedInAnalyzer(reporter)
            analysis = await analyzer.analyze_posts(posts)
            
            if not analysis or self._is_analysis_error(analysis):
                raise Exception("Analysis failed. Please check your LLM configuration.")
            
            # Save analysis to job directory
            analysis_file = f"{job_dir}/linkedin_analysis.txt"
            with open(analysis_file, 'w', encoding='utf-8') as f:
                f.write(analysis)
            
            if reporter:
                await reporter.emit('analysis_complete', {'message': 'Content analysis completed'})
            
            # Set job results
            job.results = {
                'posts_count': len(posts),
                'posts_file': posts_file,
                'analysis_file': analysis_file,
                'summary': self._create_job_summary(posts, analysis)
            }
            
            job.status = JobStatus.SUCCEEDED
            job.completed_at = time.time()
            
            if reporter:
                await reporter.emit('job_complete', {
                    'message': 'Job completed successfully',
                    'results': job.results
                })
                
        except Exception as e:
            job.status = JobStatus.FAILED
            job.error_message = str(e)
            job.completed_at = time.time()
            
            if reporter:
                await reporter.emit('job_failed', {
                    'message': f'Job failed: {str(e)}',
                    'error': str(e)
                })
        finally:
            self.current_job = None
            
            # Clean up credentials from memory and restore original environment
            if hasattr(self, 'job_credentials') and job_id in self.job_credentials:
                job_credentials = self.job_credentials[job_id]
                for key in job_credentials.keys():
                    if original_env.get(key) is not None:
                        os.environ[key] = original_env[key]
                    elif key in os.environ:
                        del os.environ[key]
                del self.job_credentials[job_id]
            
            # Clean up interactive session
            if job_id in self.interactive_sessions:
                del self.interactive_sessions[job_id]
            
    def _is_analysis_error(self, analysis: str) -> bool:
        """Check if analysis result is actually an error message"""
        if not analysis or len(analysis.strip()) < 100:
            return True
            
        error_patterns = [
            "no posts",
            "analysis failed",
            "no llm service",
            "please check your llm configuration"
        ]
        
        analysis_lower = analysis.lower()
        if any(pattern in analysis_lower for pattern in error_patterns):
            return True
            
        required_sections = ["top themes", "content formats", "engagement patterns"]
        return not any(section in analysis_lower for section in required_sections)
        
    def _create_job_summary(self, posts: list, analysis: str) -> Dict[str, Any]:
        """Create a summary of job results"""
        total_likes = sum(post.get('likes', 0) for post in posts)
        total_comments = sum(post.get('comments', 0) for post in posts)
        
        return {
            'posts_scraped': len(posts),
            'total_engagement': total_likes + total_comments,
            'avg_likes': total_likes / len(posts) if posts else 0,
            'avg_comments': total_comments / len(posts) if posts else 0,
            'analysis_length': len(analysis),
            'execution_time': (self.jobs[list(self.jobs.keys())[-1]].completed_at or 0) - (self.jobs[list(self.jobs.keys())[-1]].started_at or 0) if self.jobs else 0
        }
        
    def get_job(self, job_id: str) -> Optional[JobInfo]:
        """Get job information"""
        return self.jobs.get(job_id)
        
    def list_jobs(self) -> Dict[str, JobInfo]:
        """List all jobs"""
        return self.jobs
        
    async def cancel_job(self, job_id: str) -> bool:
        """Cancel a job (if it's queued or running)"""
        job = self.jobs.get(job_id)
        if not job:
            return False
            
        if job.status in [JobStatus.QUEUED, JobStatus.RUNNING]:
            job.status = JobStatus.CANCELLED
            job.completed_at = time.time()
            return True
            
        return False
        
    def cleanup_old_jobs(self, max_jobs: int = 50, max_age_hours: int = 24):
        """Clean up old jobs and their files"""
        current_time = time.time()
        jobs_to_remove = []
        
        # Sort jobs by creation time
        sorted_jobs = sorted(self.jobs.items(), key=lambda x: x[1].created_at, reverse=True)
        
        for i, (job_id, job) in enumerate(sorted_jobs):
            should_remove = False
            
            # Remove if too many jobs
            if i >= max_jobs:
                should_remove = True
                
            # Remove if too old
            age_hours = (current_time - job.created_at) / 3600
            if age_hours > max_age_hours:
                should_remove = True
                
            if should_remove:
                jobs_to_remove.append(job_id)
                
        # Remove jobs and their files
        for job_id in jobs_to_remove:
            job_dir = f"data/{job_id}"
            if os.path.exists(job_dir):
                shutil.rmtree(job_dir)
            del self.jobs[job_id]
            
        return len(jobs_to_remove)