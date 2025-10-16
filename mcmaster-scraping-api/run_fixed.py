from api import app
import os

if __name__ == '__main__':
    print("🚀 Starting server on port 8000...")
    print("🌐 Open: http://localhost:8000")
    print("📁 Current directory:", os.getcwd())
    print("📄 Template exists:", os.path.exists('templates/index.html'))
    
    app.run(debug=True, host='0.0.0.0', port=8000, use_reloader=False)