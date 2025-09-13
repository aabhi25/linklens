import json
import os
from typing import List, Dict, Optional
import requests
from dotenv import load_dotenv
import ollama

load_dotenv()

class LinkedInAnalyzer:
    def __init__(self, reporter=None):
        self.ollama_host = os.getenv('OLLAMA_HOST', 'http://localhost:11434')
        self.ollama_model = os.getenv('OLLAMA_MODEL', 'llama3.2')
        self.llama_api_url = os.getenv('LLAMA_API_URL')
        self.llama_api_key = os.getenv('LLAMA_API_KEY')
        self.reporter = reporter
        
    def load_posts_from_json(self, filename: str = 'linkedin_posts.json') -> List[Dict]:
        """Load scraped posts from JSON file"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get('posts', [])
        except FileNotFoundError:
            print(f"✗ File {filename} not found")
            return []
        except json.JSONDecodeError:
            print(f"✗ Invalid JSON in {filename}")
            return []
            
    def format_posts_for_analysis(self, posts: List[Dict]) -> str:
        """Format posts data for LLM analysis"""
        formatted_posts = []
        
        for i, post in enumerate(posts, 1):
            post_summary = f"""
Post {i}:
Text: {post.get('text', 'N/A')[:500]}...
Hashtags: {', '.join(post.get('hashtags', []))}
Engagement: {post.get('likes', 0)} likes, {post.get('comments', 0)} comments
Total Engagement: {post.get('engagement_total', 0)}
---"""
            formatted_posts.append(post_summary)
            
        return '\n'.join(formatted_posts)
        
    def create_analysis_prompt(self, posts_data: str) -> str:
        """Create prompt for LLM analysis"""
        return f"""
Analyze the following LinkedIn company posts and provide insights:

{posts_data}

Please provide a comprehensive analysis in the following format:

1. TOP THEMES (3-5 main topics/themes):
- List the most common themes and topics

2. CONTENT FORMATS (analyze post structures):
- What types of content perform best (questions, lists, stories, etc.)
- Common post structures and formats

3. ENGAGEMENT PATTERNS:
- What drives higher engagement (likes + comments)?
- Optimal post length and style
- Most effective hashtag strategies

4. CONTENT SUGGESTIONS (5 new post ideas):
For each suggestion, provide:
- Post concept/topic
- Sample caption (2-3 sentences)
- Suggested hashtags (3-5 relevant ones)
- Why this would likely perform well

Focus on actionable insights that can help create similar high-performing content.
"""

    def query_ollama(self, prompt: str) -> Optional[str]:
        """Query local Ollama installation"""
        try:
            response = ollama.chat(
                model=self.ollama_model,
                messages=[{
                    'role': 'user',
                    'content': prompt
                }]
            )
            return response['message']['content']
        except Exception as e:
            print(f"✗ Ollama query failed: {str(e)}")
            return None
            
    def query_llama_api(self, prompt: str) -> Optional[str]:
        """Query remote Llama API"""
        if not self.llama_api_url:
            return None
            
        try:
            headers = {
                'Content-Type': 'application/json'
            }
            
            if self.llama_api_key:
                headers['Authorization'] = f'Bearer {self.llama_api_key}'
                
            payload = {
                'prompt': prompt,
                'max_tokens': 2000,
                'temperature': 0.7
            }
            
            response = requests.post(
                self.llama_api_url,
                headers=headers,
                json=payload,
                timeout=60
            )
            
            if response.status_code == 200:
                return response.json().get('choices', [{}])[0].get('text', '')
            else:
                print(f"✗ API request failed: {response.status_code}")
                return None
                
        except Exception as e:
            print(f"✗ API query failed: {str(e)}")
            return None
            
    async def get_llm_response(self, prompt: str) -> Optional[str]:
        """Get response from available LLM (try Ollama first, then API)"""
        if self.reporter:
            await self.reporter.emit('analysis_llm_start', {'message': 'Starting LLM analysis...'})
        print("🤖 Analyzing posts with Llama GPT...")
        
        # Try Ollama first
        if self.reporter:
            await self.reporter.emit('analysis_ollama_try', {'message': 'Trying local Ollama...'})
            
        response = self.query_ollama(prompt)
        if response:
            if self.reporter:
                await self.reporter.emit('analysis_ollama_success', {'message': 'Analysis completed using local Ollama'})
            print("✓ Analysis completed using local Ollama")
            return response
            
        # Fallback to API
        if self.reporter:
            await self.reporter.emit('analysis_api_try', {'message': 'Trying remote API...'})
            
        response = self.query_llama_api(prompt)
        if response:
            if self.reporter:
                await self.reporter.emit('analysis_api_success', {'message': 'Analysis completed using remote API'})
            print("✓ Analysis completed using remote API")
            return response
            
        if self.reporter:
            await self.reporter.emit('analysis_failed', {'message': 'No LLM service available'})
        print("✗ No LLM service available. Please set up Ollama or configure API endpoint.")
        return None
        
    async def analyze_posts(self, posts: List[Dict]) -> Optional[str]:
        """Main analysis function"""
        if not posts:
            return "No posts to analyze."
            
        if self.reporter:
            await self.reporter.emit('analysis_start', {
                'message': f'Starting analysis of {len(posts)} posts...',
                'posts_count': len(posts)
            })
        print(f"📊 Analyzing {len(posts)} LinkedIn posts...")
        
        # Format posts for analysis
        if self.reporter:
            await self.reporter.emit('analysis_format', {'message': 'Formatting posts for analysis...'})
        posts_data = self.format_posts_for_analysis(posts)
        
        # Create analysis prompt
        prompt = self.create_analysis_prompt(posts_data)
        
        # Get LLM response
        analysis = await self.get_llm_response(prompt)
        
        if analysis and self.reporter:
            await self.reporter.emit('analysis_complete', {
                'message': 'Analysis completed successfully',
                'analysis_length': len(analysis)
            })
        
        return analysis
        
    def save_analysis(self, analysis: str, filename: str = 'linkedin_analysis.txt'):
        """Save analysis to file"""
        if analysis:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(analysis)
            print(f"✓ Analysis saved to {filename}")
            
    def run_analysis(self, json_filename: str = 'linkedin_posts.json') -> Optional[str]:
        """Complete analysis workflow"""
        # Load posts
        posts = self.load_posts_from_json(json_filename)
        
        if not posts:
            return "No posts found to analyze."
            
        # Analyze posts
        analysis = self.analyze_posts(posts)
        
        if analysis:
            # Save analysis
            self.save_analysis(analysis)
            return analysis
        else:
            return "Analysis failed. Please check your LLM configuration."