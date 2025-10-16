#!/usr/bin/env python3
"""
Run script for the McMaster Scraping API with Web Interface
"""

import os
import sys
from api import app

if __name__ == '__main__':
    debug = os.environ.get('DEBUG', 'False').lower() == 'true'
    host = os.environ.get('HOST', '0.0.0.0')
    port = int(os.environ.get('PORT', 5000))
    
    print(f"🚀 Starting McMaster Scraping API with Web Interface")
    print(f"📍 Address: http://{host}:{port}")
    print(f"🔧 Debug mode: {debug}")
    print("\n📋 Available interfaces:")
    print("   🌐 Web Interface: http://localhost:5000/")
    print("   🔌 API Endpoints: http://localhost:5000/scraping/...")
    print("\n📁 Web Features:")
    print("   • Upload JSON files")
    print("   • Manual part number input") 
    print("   • Real-time progress tracking")
    print("   • Download results")
    print("   • Retry failed parts")
    print("\n⏹️  Press Ctrl+C to stop the server")
    
    # Create templates directory if it doesn't exist
    os.makedirs('templates', exist_ok=True)
    
    app.run(debug=debug, host=host, port=port)