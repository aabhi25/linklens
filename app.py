#!/usr/bin/env python3
"""
LinkedIn Company Post Scraper and Analyzer

Usage: python app.py <linkedin_company_url>

This tool scrapes LinkedIn company posts and analyzes them using Llama GPT
to provide content insights and suggestions.
"""

import argparse
import asyncio
import sys
import os
import subprocess
import importlib.util
from pathlib import Path
# Imports moved to after preflight checks to prevent ModuleNotFoundError
from dotenv import load_dotenv

def print_banner():
    """Print application banner"""
    print("=" * 60)
    print("🔍 LinkedIn Company Post Scraper & Analyzer")
    print("   Powered by Playwright + Llama GPT")
    print("=" * 60)

def validate_linkedin_url(url: str) -> bool:
    """Validate if URL is a LinkedIn company page"""
    linkedin_patterns = [
        'linkedin.com/company/',
        'www.linkedin.com/company/'
    ]
    return any(pattern in url.lower() for pattern in linkedin_patterns)

def is_analysis_error(analysis: str) -> bool:
    """Check if analysis result is an error message rather than actual analysis"""
    if not analysis or not isinstance(analysis, str):
        return True
    
    # Known error message patterns from analyzer.py
    error_patterns = [
        "No posts found to analyze",
        "No posts to analyze", 
        "Analysis failed",
        "No LLM service available"
    ]
    
    # Check if the analysis starts with any known error patterns
    analysis_lower = analysis.lower().strip()
    for pattern in error_patterns:
        if analysis_lower.startswith(pattern.lower()):
            return True
    
    # Additional validation: real analysis should contain structured content
    # Look for expected analysis sections
    expected_sections = [
        "top themes",
        "content formats", 
        "engagement patterns",
        "content suggestions"
    ]
    
    # If analysis is very short (less than 100 chars), likely an error
    if len(analysis.strip()) < 100:
        return True
    
    # If analysis doesn't contain any expected sections, likely an error
    has_expected_content = any(section in analysis_lower for section in expected_sections)
    if not has_expected_content:
        return True
        
    return False

def check_package_installed(package_name: str) -> bool:
    """Check if a Python package is installed"""
    spec = importlib.util.find_spec(package_name)
    return spec is not None

def check_dependencies():
    """Check if all required dependencies are installed"""
    required_packages = {
        'playwright': 'playwright',
        'dotenv': 'python-dotenv', 
        'requests': 'requests',
        'ollama': 'ollama'
    }
    
    missing_packages = []
    for import_name, package_name in required_packages.items():
        if not check_package_installed(import_name):
            missing_packages.append(package_name)
    
    if missing_packages:
        print("✗ Missing required Python packages:")
        for package in missing_packages:
            print(f"  - {package}")
        print("\nInstall missing packages with:")
        print(f"pip install {' '.join(missing_packages)}")
        return False
    
    return True

def check_playwright_browsers():
    """Check if Playwright browsers are installed"""
    try:
        # Check if chromium browser is available
        browser_check = subprocess.run(
            [sys.executable, '-c', 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); p.chromium.launch(); p.stop()'],
            capture_output=True,
            text=True,
            check=False
        )
        
        if browser_check.returncode != 0:
            print("✗ Playwright browsers not installed")
            print("\nInstall Playwright browsers with:")
            print(f"{sys.executable} -m playwright install")
            return False
        
        return True
    except Exception:
        print("✗ Could not verify Playwright browser installation")
        print("\nInstall Playwright browsers with:")
        print(f"{sys.executable} -m playwright install")
        return False

def check_env_file():
    """Check if .env file exists and guide user through setup"""
    env_file = Path('.env')
    template_file = Path('.env.template')
    
    if not env_file.exists():
        print("✗ No .env file found!")
        if template_file.exists():
            print("\nSetup your environment:")
            print(f"1. Copy template: cp {template_file} {env_file}")
            print(f"2. Edit {env_file} with your LinkedIn credentials")
            print("3. Run the tool again")
        else:
            print("\nCreate a .env file with:")
            print("EMAIL=your_linkedin_email@example.com")
            print("PASSWORD=your_linkedin_password")
        return False
    
    return True

def check_environment():
    """Check if required environment variables are set"""
    # Load environment variables from .env file
    load_dotenv()
    
    required_vars = ['EMAIL', 'PASSWORD']
    missing_vars = []
    
    for var in required_vars:
        value = os.getenv(var)
        if not value or value.strip() == '' or 'example.com' in value:
            missing_vars.append(var)
    
    if missing_vars:
        print("✗ Missing or invalid environment variables:")
        for var in missing_vars:
            print(f"  - {var}")
        print("\nUpdate your .env file with valid LinkedIn credentials:")
        print("EMAIL=your_actual_email@domain.com")
        print("PASSWORD=your_actual_password")
        return False
    
    return True

def check_llm_service():
    """Check if at least one LLM service is available"""
    load_dotenv()
    
    # Check Ollama availability
    ollama_available = False
    try:
        import ollama
        # Try to connect to Ollama and list models
        ollama_host = os.getenv('OLLAMA_HOST', 'http://localhost:11434')
        ollama_model = os.getenv('OLLAMA_MODEL', 'llama3.2')
        
        # Simple test to see if Ollama is running and model is available
        response = ollama.list()
        model_names = [model.get('name', '') for model in response.get('models', [])]
        
        # Check if the configured model is available
        if any(ollama_model in name for name in model_names):
            ollama_available = True
        else:
            print(f"✗ Ollama model '{ollama_model}' not found")
            if model_names:
                print(f"  Available models: {', '.join(model_names[:3])}{'...' if len(model_names) > 3 else ''}")
            else:
                print("  No models found in Ollama")
    except Exception as e:
        print(f"✗ Ollama connection failed: {str(e)}")
    
    # Check API configuration
    api_available = False
    llama_api_url = os.getenv('LLAMA_API_URL')
    if llama_api_url and llama_api_url.strip():
        # Don't test the actual API call in preflight to avoid quota usage
        api_available = True
        print("✓ Remote API configured")
    
    if ollama_available:
        print("✓ Ollama service available")
        return True
    elif api_available:
        print("✓ Remote API endpoint configured")  
        return True
    else:
        print("✗ No LLM service available")
        print("\nTo fix this, either:")
        print("1. Install and start Ollama:")
        print("   - Install: https://ollama.ai/")
        print("   - Pull model: ollama pull llama3.2")
        print("   - Ensure Ollama is running")
        print("2. Or configure remote API in .env:")
        print("   LLAMA_API_URL=your_api_endpoint")
        print("   LLAMA_API_KEY=your_api_key (optional)")
        return False

def run_preflight_checks():
    """Run all preflight checks before starting the main application"""
    print("🔍 Running preflight checks...\n")
    
    checks = [
        ("Dependencies", check_dependencies),
        ("Environment file", check_env_file),
        ("Environment variables", check_environment),
        ("Playwright browsers", check_playwright_browsers),
        ("LLM service", check_llm_service)
    ]
    
    for check_name, check_func in checks:
        print(f"Checking {check_name.lower()}...", end=" ")
        if check_func():
            print("✓")
        else:
            print("✗")
            print(f"\n❌ {check_name} check failed. Please resolve the issues above and try again.")
            return False
    
    print("\n✅ All preflight checks passed!\n")
    return True

async def main():
    """Main application function"""
    print_banner()
    
    # Parse command line arguments
    parser = argparse.ArgumentParser(
        description='Scrape and analyze LinkedIn company posts',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python app.py https://www.linkedin.com/company/microsoft/
  python app.py https://linkedin.com/company/openai/
        """
    )
    parser.add_argument(
        'company_url',
        help='LinkedIn company page URL to scrape'
    )
    parser.add_argument(
        '--posts',
        type=int,
        default=20,
        help='Number of posts to scrape (default: 20)'
    )
    parser.add_argument(
        '--output',
        default='linkedin_posts.json',
        help='Output JSON filename (default: linkedin_posts.json)'
    )
    
    args = parser.parse_args()
    
    # Run preflight checks
    if not run_preflight_checks():
        sys.exit(1)
    
    # Validate LinkedIn URL
    if not validate_linkedin_url(args.company_url):
        print("✗ Invalid LinkedIn company URL")
        print("Please provide a URL like: https://www.linkedin.com/company/companyname/")
        sys.exit(1)
    
    print(f"🎯 Target: {args.company_url}")
    print(f"📊 Posts to scrape: {args.posts}")
    print(f"💾 Output file: {args.output}")
    print()
    
    try:
        # Import modules after preflight checks to avoid ModuleNotFoundError
        from scraper import LinkedInScraper
        from analyzer import LinkedInAnalyzer
        
        # Step 1: Scrape posts
        print("🕷️  STEP 1: Scraping LinkedIn posts...")
        scraper = LinkedInScraper()
        posts = await scraper.scrape_posts(args.company_url, args.posts)
        
        if not posts:
            print("✗ No posts found. The company page might be empty or private.")
            sys.exit(1)
        
        scraper.save_to_json(posts, args.output)
        print(f"✓ Successfully scraped {len(posts)} posts")
        print()
        
        # Step 2: Analyze posts
        print("🤖 STEP 2: Analyzing posts with Llama GPT...")
        analyzer = LinkedInAnalyzer()
        analysis = analyzer.run_analysis(args.output)
        
        # Check for analysis failures - validate that we got actual analysis content
        if not analysis or is_analysis_error(analysis):
            print("✗ Analysis failed or no posts to analyze")
            if analysis:
                print(f"Error: {analysis}")
            sys.exit(1)
        
        print()
        print("=" * 60)
        print("📋 ANALYSIS RESULTS")
        print("=" * 60)
        print(analysis)
        print()
        print("=" * 60)
        print(f"✅ Analysis complete! Results saved to linkedin_analysis.txt")
        print(f"📁 Posts data saved to {args.output}")
        
    except KeyboardInterrupt:
        print("\n⚠️  Process interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Error: {str(e)}")
        print("\nTroubleshooting tips:")
        print("1. Check your LinkedIn credentials in .env file")
        print("2. Ensure the company URL is correct and public")
        print("3. Make sure Ollama is running (if using local setup)")
        print("4. Check your internet connection")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())