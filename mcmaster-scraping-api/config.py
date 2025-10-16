import os

class Config:
    """Configuration settings for the application"""
    
    # Flask settings
    DEBUG = os.environ.get('DEBUG', 'False').lower() == 'true'
    HOST = os.environ.get('HOST', '0.0.0.0')
    PORT = int(os.environ.get('PORT', 5000))
    
    # Scraping settings
    MAX_WORKERS = int(os.environ.get('MAX_WORKERS', 5))
    MAX_PART_NUMBERS = int(os.environ.get('MAX_PART_NUMBERS', 1000))
    REQUEST_TIMEOUT = int(os.environ.get('REQUEST_TIMEOUT', 30))
    
    # File settings
    UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER', 'scraping_results')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size
    
    # Security settings
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
    
    # API settings
    API_RATE_LIMIT = os.environ.get('API_RATE_LIMIT', '100 per hour')
    
    # Logging settings
    LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')