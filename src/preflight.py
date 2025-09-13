import os
import sys
import subprocess
import importlib.util
import requests
from typing import Dict, List, Tuple, Any

async def run_preflight_checks() -> Dict[str, Any]:
    """Run comprehensive preflight checks"""
    results = {
        'overall_status': 'pass',
        'checks': [],
        'errors': []
    }
    
    # Check 1: Required Python packages
    package_check = check_required_packages()
    results['checks'].append(package_check)
    if not package_check['status']:
        results['overall_status'] = 'fail'
        results['errors'].extend(package_check['errors'])
    
    # Check 2: Environment file and variables
    env_check = check_environment_variables()
    results['checks'].append(env_check)
    if not env_check['status']:
        results['overall_status'] = 'fail'
        results['errors'].extend(env_check['errors'])
    
    # Check 3: Playwright browsers
    browser_check = await check_playwright_browsers()
    results['checks'].append(browser_check)
    if not browser_check['status']:
        results['overall_status'] = 'fail'
        results['errors'].extend(browser_check['errors'])
    
    # Check 4: LLM services
    llm_check = await check_llm_services()
    results['checks'].append(llm_check)
    if not llm_check['status']:
        results['overall_status'] = 'fail'
        results['errors'].extend(llm_check['errors'])
    
    return results

def check_required_packages() -> Dict[str, Any]:
    """Check if required Python packages are installed"""
    required_packages = [
        'playwright',
        'python-dotenv', 
        'requests',
        'ollama',
        'fastapi',
        'uvicorn',
        'jinja2',
        'websockets'
    ]
    
    missing_packages = []
    
    for package in required_packages:
        try:
            # Handle package name variations
            import_name = package
            if package == 'python-dotenv':
                import_name = 'dotenv'
            elif package == 'playwright':
                import_name = 'playwright'
                
            spec = importlib.util.find_spec(import_name)
            if spec is None:
                missing_packages.append(package)
        except ImportError:
            missing_packages.append(package)
    
    if missing_packages:
        return {
            'name': 'Python Packages',
            'status': False,
            'message': f'Missing packages: {", ".join(missing_packages)}',
            'errors': [f'Install missing packages with: uv add {" ".join(missing_packages)}'],
            'remediation': f'Run: uv add {" ".join(missing_packages)}'
        }
    
    return {
        'name': 'Python Packages',
        'status': True,
        'message': 'All required packages are installed'
    }

def check_environment_variables() -> Dict[str, Any]:
    """Check environment variables"""
    from dotenv import load_dotenv
    
    # Try to load .env file
    env_file_exists = os.path.exists('.env')
    
    if not env_file_exists:
        return {
            'name': 'Environment Setup',
            'status': False,
            'message': 'No .env file found',
            'errors': ['Create .env file with LinkedIn credentials'],
            'remediation': 'Copy .env.template to .env and fill in your credentials'
        }
    
    # Load environment variables
    load_dotenv()
    
    # Check required variables
    required_vars = ['EMAIL', 'PASSWORD']
    missing_vars = []
    template_vars = []
    
    for var in required_vars:
        value = os.getenv(var)
        if not value:
            missing_vars.append(var)
        elif 'example.com' in value or 'your_' in value:
            template_vars.append(var)
    
    errors = []
    if missing_vars:
        errors.append(f'Missing required variables: {", ".join(missing_vars)}')
    if template_vars:
        errors.append(f'Template values detected in: {", ".join(template_vars)}')
    
    if errors:
        return {
            'name': 'Environment Setup',
            'status': False,
            'message': 'Environment configuration issues',
            'errors': errors,
            'remediation': 'Update .env file with your actual LinkedIn credentials'
        }
    
    return {
        'name': 'Environment Setup',
        'status': True,
        'message': 'Environment variables are properly configured'
    }

async def check_playwright_browsers() -> Dict[str, Any]:
    """Check if Playwright browsers are installed"""
    try:
        # Try to launch a browser briefly to test installation
        result = subprocess.run([
            sys.executable, '-c',
            'from playwright.sync_api import sync_playwright; p = sync_playwright().start(); browser = p.chromium.launch(); browser.close(); p.stop()'
        ], capture_output=True, text=True, timeout=10)
        
        if result.returncode == 0:
            return {
                'name': 'Playwright Browsers',
                'status': True,
                'message': 'Playwright browsers are installed and working'
            }
        else:
            return {
                'name': 'Playwright Browsers',
                'status': False,
                'message': 'Playwright browsers not properly installed',
                'errors': ['Browser installation test failed'],
                'remediation': f'Install browsers with: {sys.executable} -m playwright install'
            }
            
    except subprocess.TimeoutExpired:
        return {
            'name': 'Playwright Browsers',
            'status': False,
            'message': 'Browser installation test timed out',
            'errors': ['Browser test timed out - may indicate missing installation'],
            'remediation': f'Install browsers with: {sys.executable} -m playwright install'
        }
    except Exception as e:
        return {
            'name': 'Playwright Browsers',
            'status': False,
            'message': f'Browser check failed: {str(e)}',
            'errors': [str(e)],
            'remediation': f'Install browsers with: {sys.executable} -m playwright install'
        }

async def check_llm_services() -> Dict[str, Any]:
    """Check LLM service availability"""
    from dotenv import load_dotenv
    load_dotenv()
    
    ollama_host = os.getenv('OLLAMA_HOST', 'http://localhost:11434')
    ollama_model = os.getenv('OLLAMA_MODEL', 'llama3.2')
    llama_api_url = os.getenv('LLAMA_API_URL')
    
    services_available = []
    services_errors = []
    
    # Check local Ollama
    try:
        # Check if Ollama server is running
        response = requests.get(f"{ollama_host}/api/tags", timeout=5)
        if response.status_code == 200:
            models = response.json().get('models', [])
            model_names = [model['name'] for model in models]
            
            if any(ollama_model in name for name in model_names):
                services_available.append(f'Local Ollama ({ollama_model})')
            else:
                services_errors.append(f'Model {ollama_model} not found in Ollama. Available: {", ".join(model_names)}')
        else:
            services_errors.append(f'Ollama server responded with status {response.status_code}')
    except requests.RequestException as e:
        services_errors.append(f'Ollama server not reachable at {ollama_host}')
    
    # Check remote API if configured
    if llama_api_url:
        try:
            response = requests.head(llama_api_url, timeout=5)
            if response.status_code < 500:  # Accept any non-server-error response
                services_available.append('Remote Llama API')
            else:
                services_errors.append(f'Remote API responded with status {response.status_code}')
        except requests.RequestException as e:
            services_errors.append(f'Remote API not reachable at {llama_api_url}')
    
    if services_available:
        return {
            'name': 'LLM Services',
            'status': True,
            'message': f'Available services: {", ".join(services_available)}'
        }
    else:
        return {
            'name': 'LLM Services',
            'status': False,
            'message': 'No LLM services available',
            'errors': services_errors,
            'remediation': 'Set up Ollama locally or configure a remote Llama API endpoint'
        }