from flask import Flask, jsonify

app = Flask(__name__)

@app.route('/')
def home():
    return '<h1>McMaster Scraper is Working!</h1><p>Go to <a href="/health">/health</a> for API check</p>'

@app.route('/health')
def health():
    return jsonify({"status": "healthy", "message": "Server is running!"})

if __name__ == '__main__':
    print("🚀 Starting simple test server on port 5001...")
    print("📝 Open: http://172.16.13.203:5001/")
    app.run(debug=True, host='0.0.0.0', port=5001)