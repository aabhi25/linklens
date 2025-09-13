import asyncio
import json
import time
import random
from playwright.async_api import async_playwright
from typing import List, Dict
import os
from dotenv import load_dotenv

load_dotenv()

class LinkedInScraper:
    def __init__(self, email=None, password=None, reporter=None, job_id=None, websocket_manager=None, job_manager=None):
        # Use provided credentials or fall back to environment
        self.email = email or os.getenv('EMAIL')
        self.password = password or os.getenv('PASSWORD')
        self.page = None
        self.browser = None
        self.context = None
        self.reporter = reporter
        self.job_id = job_id
        self.websocket_manager = websocket_manager
        self.job_manager = job_manager
        self.interactive_session = None
        
    def get_random_user_agent(self):
        """Get a random user agent to reduce bot detection"""
        user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15'
        ]
        return random.choice(user_agents)
        
    async def start_browser(self):
        """Initialize browser and create context"""
        if self.reporter:
            await self.reporter.emit('browser_start', {'message': 'Starting browser...'})
            
        playwright = await async_playwright().start()
        self.browser = await playwright.chromium.launch(headless=True)
        self.context = await self.browser.new_context(
            user_agent=self.get_random_user_agent(),
            viewport={'width': 1920, 'height': 1080}
        )
        self.page = await self.context.new_page()
        
        if self.reporter:
            await self.reporter.emit('browser_ready', {'message': 'Browser started successfully'})
        
    async def check_login_status(self):
        """Check current page and determine login status"""
        if not self.page:
            return 'error', 'Browser page not initialized'
            
        current_url = self.page.url
        
        # Check for common LinkedIn redirect scenarios
        if '/feed' in current_url:
            return 'success', 'Successfully logged in'
        elif '/challenge' in current_url:
            return 'challenge', 'LinkedIn security challenge detected - additional verification required'
        elif '/two-step-verification' in current_url or '/2fa' in current_url:
            return 'two_factor', 'Two-factor authentication required'
        elif '/checkpoint' in current_url:
            return 'checkpoint', 'LinkedIn checkpoint verification required'
        elif '/captcha' in current_url:
            return 'captcha', 'CAPTCHA verification required'
        elif '/login' in current_url:
            # Check for error messages on login page
            error_selectors = [
                '.alert--error',
                '.form__label--error',
                '[data-js-module="guest-tracking"] .alert'
            ]
            for selector in error_selectors:
                try:
                    if self.page:
                        error_element = await self.page.query_selector(selector)
                        if error_element:
                            error_text = await error_element.inner_text()
                            return 'credentials_error', f'Login error: {error_text}'
                except:
                    pass
            return 'credentials_error', 'Invalid email or password'
        else:
            return 'unknown', f'Unexpected redirect to: {current_url}'
    
    async def login(self):
        """Login to LinkedIn with improved error handling"""
        if not self.page:
            raise Exception("Browser not initialized")
            
        if not self.email or not self.password:
            raise Exception("Email and password must be provided for LinkedIn authentication")
            
        max_retries = 2
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                if retry_count > 0:
                    if self.reporter:
                        await self.reporter.emit('login_retry', {'message': f'Retrying login (attempt {retry_count + 1}/{max_retries})...'})
                
                if self.reporter:
                    await self.reporter.emit('login_start', {'message': 'Navigating to LinkedIn login page...'})
                    
                # Navigate to login page
                await self.page.goto('https://www.linkedin.com/login', wait_until='networkidle')
                await self.page.wait_for_selector('#username', timeout=10000)
                
                if self.reporter:
                    await self.reporter.emit('login_credentials', {'message': 'Entering credentials...'})
                
                # Add human-like delays
                await asyncio.sleep(random.uniform(1, 2))
                
                # Enter credentials with typing simulation
                await self.page.fill('#username', self.email)
                await asyncio.sleep(random.uniform(0.5, 1))
                await self.page.fill('#password', self.password)
                await asyncio.sleep(random.uniform(0.5, 1))
                
                # Click login
                await self.page.click('button[type="submit"]')
                
                if self.reporter:
                    await self.reporter.emit('login_waiting', {'message': 'Waiting for login to complete...'})
                
                # Wait for page to change (but don't assume specific URL)
                try:
                    await self.page.wait_for_url(lambda url: '/login' not in url, timeout=30000)
                except:
                    # If URL doesn't change, wait a bit and check status anyway
                    await asyncio.sleep(3)
                
                # Check login status
                status, message = await self.check_login_status()
                
                if status == 'success':
                    if self.reporter:
                        await self.reporter.emit('login_success', {'message': message})
                    print(f"✓ {message}")
                    return
                elif status in ['challenge', 'two_factor', 'checkpoint', 'captcha']:
                    # Start interactive session for manual intervention
                    if self.websocket_manager and self.job_id:
                        result = await self._handle_manual_intervention(status, message)
                        if result == 'resumed':
                            # Check login status again after manual intervention
                            final_status, final_message = await self.check_login_status()
                            if final_status == 'success':
                                if self.reporter:
                                    await self.reporter.emit('login_success', {'message': final_message})
                                print(f"✓ {final_message}")
                                return
                            else:
                                raise Exception(f"Manual intervention completed but login still failed: {final_message}")
                        else:
                            raise Exception(f"Manual intervention {result}: {message}")
                    else:
                        # Fallback to original error message
                        detailed_message = f"{message}. Please try one of these solutions:\n" + \
                                         "1. Complete verification manually in your browser\n" + \
                                         "2. Try with a different LinkedIn account\n" + \
                                         "3. Disable 2FA temporarily for this account"
                        raise Exception(detailed_message)
                elif status == 'credentials_error':
                    if retry_count < max_retries - 1:
                        retry_count += 1
                        await asyncio.sleep(random.uniform(2, 4))
                        continue
                    else:
                        raise Exception(f"{message}. Please verify your email and password are correct.")
                else:
                    raise Exception(f"{message}")
                    
            except Exception as e:
                if retry_count < max_retries - 1:
                    retry_count += 1
                    if self.reporter:
                        await self.reporter.emit('login_error', {'message': f'Login attempt failed: {str(e)}. Retrying...'})
                    await asyncio.sleep(random.uniform(3, 5))
                    continue
                else:
                    print(f"✗ Login failed after {max_retries} attempts: {str(e)}")
                    raise
            
    async def navigate_to_company(self, company_url: str):
        """Navigate to company page"""
        if not self.page:
            raise Exception("Browser not initialized")
            
        try:
            if self.reporter:
                await self.reporter.emit('navigation_start', {'message': f'Navigating to company page: {company_url}'})
                
            await self.page.goto(company_url)
            await self.page.wait_for_selector('[data-view-name="company-updates"]', timeout=10000)
            
            if self.reporter:
                await self.reporter.emit('navigation_success', {'message': 'Successfully navigated to company page'})
            print(f"✓ Successfully navigated to company page")
            
        except Exception as e:
            print(f"✗ Failed to navigate to company page: {str(e)}")
            raise
            
    async def scroll_and_load_posts(self, target_posts=20):
        """Scroll to load more posts"""
        posts_loaded = 0
        scroll_attempts = 0
        max_scrolls = 10
        
        if not self.page:
            raise Exception("Browser not initialized")
            
        while posts_loaded < target_posts and scroll_attempts < max_scrolls:
            # Scroll down
            await self.page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
            await asyncio.sleep(2)
            
            # Count current posts
            posts = await self.page.query_selector_all('[data-view-name="company-update"]')
            posts_loaded = len(posts)
            scroll_attempts += 1
            
            if self.reporter:
                await self.reporter.emit('scroll_progress', {
                    'message': f'Loaded {posts_loaded} posts (attempt {scroll_attempts}/{max_scrolls})',
                    'posts_loaded': posts_loaded,
                    'scroll_attempt': scroll_attempts,
                    'max_scrolls': max_scrolls
                })
            print(f"Loaded {posts_loaded} posts (attempt {scroll_attempts})")
            
        return posts_loaded
        
    async def extract_post_data(self, post_element):
        """Extract data from a single post"""
        try:
            # Extract post text
            text_element = await post_element.query_selector('.feed-shared-update-v2__description-wrapper')
            post_text = ""
            if text_element:
                post_text = await text_element.inner_text()
                
            # Extract hashtags from the text
            hashtags = []
            if post_text:
                words = post_text.split()
                hashtags = [word for word in words if word.startswith('#')]
                
            # Extract likes count
            likes = 0
            like_element = await post_element.query_selector('[aria-label*="reactions"]')
            if like_element:
                like_text = await like_element.get_attribute('aria-label')
                if like_text:
                    # Extract number from text like "10 reactions"
                    import re
                    numbers = re.findall(r'\d+', like_text.replace(',', ''))
                    if numbers:
                        likes = int(numbers[0])
                        
            # Extract comments count
            comments = 0
            comment_element = await post_element.query_selector('[aria-label*="comments"]')
            if comment_element:
                comment_text = await comment_element.get_attribute('aria-label')
                if comment_text:
                    import re
                    numbers = re.findall(r'\d+', comment_text.replace(',', ''))
                    if numbers:
                        comments = int(numbers[0])
                        
            return {
                'text': post_text.strip(),
                'hashtags': hashtags,
                'likes': likes,
                'comments': comments,
                'engagement_total': likes + comments
            }
            
        except Exception as e:
            print(f"Warning: Failed to extract post data: {str(e)}")
            return None
            
    async def scrape_posts(self, company_url: str, max_posts: int = 20) -> List[Dict]:
        """Main scraping function"""
        posts_data = []
        
        try:
            await self.start_browser()
            await self.login()
            await self.navigate_to_company(company_url)
            
            # Load posts by scrolling
            await self.scroll_and_load_posts(max_posts)
            
            # Get all post elements
            if not self.page:
                raise Exception("Browser not initialized")
            post_elements = await self.page.query_selector_all('[data-view-name="company-update"]')
            
            print(f"Found {len(post_elements)} posts, extracting data...")
            
            # Extract data from each post
            for i, post_element in enumerate(post_elements[:max_posts]):
                post_data = await self.extract_post_data(post_element)
                if post_data and post_data['text']:  # Only include posts with text
                    posts_data.append(post_data)
                    
                    if self.reporter:
                        await self.reporter.emit('post_extracted', {
                            'message': f'Extracted post {len(posts_data)}/{min(len(post_elements), max_posts)}',
                            'post_number': len(posts_data),
                            'total_posts': min(len(post_elements), max_posts),
                            'preview': post_data['text'][:100] + '...' if len(post_data['text']) > 100 else post_data['text']
                        })
                    print(f"Extracted post {len(posts_data)}: {post_data['text'][:100]}...")
                    
            if self.reporter:
                await self.reporter.emit('extraction_complete', {
                    'message': f'Successfully extracted {len(posts_data)} posts',
                    'total_posts': len(posts_data)
                })
            print(f"✓ Successfully extracted {len(posts_data)} posts")
            
        except Exception as e:
            print(f"✗ Scraping failed: {str(e)}")
            raise
        finally:
            await self.close()
            
        return posts_data
        
    async def _handle_manual_intervention(self, status: str, message: str) -> str:
        """Handle manual intervention via interactive session"""
        from .interactive_session import InteractiveSession
        
        if not self.page or not self.websocket_manager or not self.job_id:
            return 'error'
            
        try:
            self.interactive_session = InteractiveSession(
                self.page, 
                self.job_id, 
                self.websocket_manager,
                self.reporter
            )
            
            # Register session with JobManager for command routing
            if self.job_manager and self.job_id:
                self.job_manager.set_interactive_session(self.job_id, self.interactive_session)
            
            # Start interactive session and wait for completion
            result = await self.interactive_session.start_session(message)
            return result or 'error'
            
        except Exception as e:
            if self.reporter:
                await self.reporter.emit('interactive_error', {
                    'message': f'Interactive session error: {str(e)}'
                })
            return 'error'
        finally:
            if self.interactive_session:
                await self.interactive_session.stop_session('completed')
                self.interactive_session = None
    
    async def close(self):
        """Close browser"""
        if self.interactive_session:
            await self.interactive_session.stop_session('browser_closing')
        if self.browser:
            await self.browser.close()
            
    def save_to_json(self, posts_data: List[Dict], filename: str = 'linkedin_posts.json'):
        """Save posts data to JSON file"""
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump({
                'scraped_at': time.strftime('%Y-%m-%d %H:%M:%S'),
                'total_posts': len(posts_data),
                'posts': posts_data
            }, f, indent=2, ensure_ascii=False)
        print(f"✓ Saved {len(posts_data)} posts to {filename}")