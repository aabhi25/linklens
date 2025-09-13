# LinkedIn Company Post Scraper & Analyzer

## Overview

This is a Python-based tool that scrapes LinkedIn company posts and analyzes them using AI language models to provide content insights and suggestions. The application consists of three main components: a web scraper using Playwright for automated LinkedIn interaction, an analyzer that processes scraped data using either local Ollama or external Llama API services, and a main application that orchestrates the workflow. The tool is designed to help businesses understand their LinkedIn content performance and receive AI-powered recommendations for improvement.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Core Application Structure
- **Main Application (`app.py`)**: Command-line interface that orchestrates the scraping and analysis workflow
- **Web Scraper (`scraper.py`)**: Handles automated LinkedIn login and post extraction using Playwright
- **Content Analyzer (`analyzer.py`)**: Processes scraped data and generates insights using AI language models

### Authentication & Data Access
- Uses environment variables for LinkedIn credentials (email/password)
- Implements automated browser-based authentication through Playwright
- No OAuth integration - relies on standard login flow

### Web Scraping Architecture
- **Playwright Integration**: Headless browser automation for JavaScript-heavy LinkedIn pages
- **Anti-Detection Measures**: Custom user agents and human-like interaction patterns
- **Data Extraction**: Targets specific LinkedIn post elements (text, hashtags, engagement metrics)
- **Error Handling**: Robust timeout and retry mechanisms for network issues

### AI Analysis System
- **Dual LLM Support**: Can use either local Ollama instance or external Llama API
- **Flexible Model Configuration**: Environment-based model selection (defaults to llama3.2)
- **Structured Prompting**: Formatted post data for consistent AI analysis
- **Fallback Mechanisms**: Graceful degradation when AI services are unavailable

### Data Processing Pipeline
- **JSON-based Storage**: Scraped posts stored in structured JSON format
- **Post Formatting**: Raw LinkedIn data transformed for AI consumption
- **Engagement Metrics**: Aggregates likes, comments, and total engagement data
- **Content Summarization**: Truncates long posts while preserving key information

### Error Handling & Validation
- **URL Validation**: Ensures LinkedIn company page format compliance
- **Service Health Checks**: Validates AI service availability before processing
- **Graceful Failures**: Continues operation even if individual components fail
- **User Feedback**: Clear error messages and progress indicators

## External Dependencies

### Web Automation
- **Playwright**: Browser automation framework for LinkedIn interaction
- **Chromium**: Underlying browser engine for web scraping

### AI/ML Services
- **Ollama**: Local LLM hosting (primary option)
- **Llama API**: External AI service (backup option)
- **Requests**: HTTP client for API communications

### Configuration & Environment
- **python-dotenv**: Environment variable management for sensitive credentials
- **JSON**: Built-in data serialization for post storage

### System Requirements
- Python 3.7+ runtime environment
- LinkedIn account credentials for authentication
- Either local Ollama installation or external Llama API access
- Sufficient system resources for browser automation