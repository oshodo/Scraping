from flask import Flask, request, jsonify, send_file
from flask_restful import Api, Resource, reqparse
from flask_cors import CORS
import threading
import time
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import pandas as pd
import logging
from datetime import datetime
import uuid

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

api = Api(app)

# Request parsers
scraping_parser = reqparse.RequestParser()
scraping_parser.add_argument('part_numbers', type=list, required=True, location='json', help='List of part numbers to scrape')
scraping_parser.add_argument('max_workers', type=int, required=False, default=3, location='json', help='Maximum parallel workers')
scraping_parser.add_argument('output_filename', type=str, required=False, location='json', help='Output filename')

validate_parser = reqparse.RequestParser()
validate_parser.add_argument('part_numbers', type=list, required=True, location='json', help='List of part numbers to validate')

# Global job storage (simplified for demo)
misumi_jobs = {}
misumi_failed_parts = set()
jobs_lock = threading.Lock()

class MisumiScrapingJob:
    def __init__(self, job_id, part_numbers, max_workers=3, output_filename=None):
        self.job_id = job_id
        self.part_numbers = part_numbers
        self.max_workers = max_workers
        self.output_filename = output_filename or f"misumi_results_{job_id}.xlsx"
        self.status = "pending"
        self.progress = "0/0"
        self.successful_processed = 0
        self.failed_part_numbers = []
        self.start_time = None
        self.end_time = None
        self.result_file = None
        self.error_message = None
        self.thread = None
    
    def to_dict(self):
        return {
            'job_id': self.job_id,
            'status': self.status,
            'progress': self.progress,
            'result_file': self.result_file,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'total_items': len(self.part_numbers),
            'processed_items': self.successful_processed,
            'failed_items': len(self.failed_part_numbers),
            'failed_part_numbers': self.failed_part_numbers,
            'error_message': self.error_message
        }
    
    def start(self):
        """Start the scraping job in a separate thread"""
        self.status = "running"
        self.start_time = datetime.now()
        self.thread = threading.Thread(target=self._run_scraping)
        self.thread.daemon = True
        self.thread.start()
    
    def _run_scraping(self):
        """Run the actual scraping process (simulated for demo)"""
        try:
            # Create output directory if it doesn't exist
            output_dir = Path("misumi_results")
            output_dir.mkdir(exist_ok=True)
            
            output_path = output_dir / self.output_filename
            
            # Simulate processing
            successful_processed = 0
            current_failed = []
            
            for i, part_number in enumerate(self.part_numbers, 1):
                time.sleep(1)  # Simulate processing time
                
                # Simulate success/failure (80% success rate for demo)
                if i % 5 != 0:  # 80% success
                    successful_processed += 1
                    logger.info(f"Successfully processed {part_number}")
                else:
                    current_failed.append(part_number)
                    logger.warning(f"Failed to process {part_number}")
                
                self.successful_processed = successful_processed
                self.progress = f"{successful_processed}/{len(self.part_numbers)}"
            
            # Create a sample Excel file
            sample_data = []
            for part_number in self.part_numbers:
                if part_number not in current_failed:
                    sample_data.append({
                        'Partnumber': part_number,
                        'Thread Size': 'M10',
                        'Length': '100mm',
                        'Material': 'Steel',
                        'Price': '$15.99'
                    })
            
            if sample_data:
                df = pd.DataFrame(sample_data)
                df.to_excel(output_path, index=False)
            
            # Update global failed part numbers
            with jobs_lock:
                misumi_failed_parts.update(current_failed)
            
            self.failed_part_numbers = current_failed
            self.end_time = datetime.now()
            self.status = "completed"
            self.result_file = str(output_path)
            self.progress = f"Completed: {successful_processed}/{len(self.part_numbers)} (Failed: {len(current_failed)})"
            
            total_time = (self.end_time - self.start_time).total_seconds()
            logger.info(f"Misumi job {self.job_id} completed in {total_time:.2f} seconds")
            
        except Exception as e:
            self.status = "failed"
            self.error_message = str(e)
            self.progress = f"Failed: {str(e)}"
            self.end_time = datetime.now()
            logger.error(f"Misumi job {self.job_id} failed: {str(e)}")

def generate_job_id():
    """Generate a unique job ID"""
    return str(uuid.uuid4())

# Web Interface Route
@app.route('/misumi')
def misumi_interface():
    """Serve the Misumi web interface"""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>G-Born • Misumi Data Extraction</title>
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
        <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css">
        <style>
            * { margin: 0; padding: 0; box-sizing: border-box; }
            :root {
                --primary: #2563eb;
                --primary-dark: #1d4ed8;
                --background: #f8fafc;
                --surface: #ffffff;
                --text-primary: #1e293b;
                --text-secondary: #64748b;
                --border: #e2e8f0;
                --success: #10b981;
                --error: #ef4444;
                --radius: 8px;
            }
            body { 
                font-family: 'Inter', sans-serif; 
                background: var(--background); 
                color: var(--text-primary); 
                line-height: 1.6; 
            }
            .container { max-width: 1000px; margin: 0 auto; padding: 40px 20px; }
            .header { text-align: center; margin-bottom: 40px; }
            .main-title { 
                font-size: 2.5rem; 
                font-weight: 700; 
                margin-bottom: 10px;
                background: linear-gradient(135deg, var(--primary), #7c3aed);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
            }
            .subtitle { font-size: 1.125rem; color: var(--text-secondary); margin-bottom: 30px; }
            .card { 
                background: var(--surface); 
                border: 1px solid var(--border); 
                border-radius: var(--radius); 
                padding: 30px; 
                margin-bottom: 30px;
                box-shadow: 0 1px 3px rgba(0,0,0,0.1);
            }
            .btn {
                background: var(--primary);
                color: white;
                border: none;
                padding: 12px 24px;
                border-radius: var(--radius);
                cursor: pointer;
                font-size: 1rem;
                font-weight: 500;
                transition: all 0.2s;
                display: inline-flex;
                align-items: center;
                gap: 8px;
            }
            .btn:hover { background: var(--primary-dark); transform: translateY(-1px); }
            .btn:disabled { opacity: 0.6; cursor: not-allowed; transform: none; }
            .btn-success { background: var(--success); }
            .btn-success:hover { background: #0da271; }
            .form-group { margin-bottom: 20px; }
            .form-label { display: block; margin-bottom: 8px; font-weight: 500; color: var(--text-primary); }
            .form-input, .form-textarea, .form-select {
                width: 100%;
                padding: 12px;
                border: 1px solid var(--border);
                border-radius: var(--radius);
                font-size: 1rem;
                font-family: inherit;
            }
            .form-textarea { min-height: 120px; resize: vertical; }
            .form-input:focus, .form-textarea:focus, .form-select:focus {
                outline: none;
                border-color: var(--primary);
                box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1);
            }
            .progress-bar {
                width: 100%;
                height: 8px;
                background: var(--border);
                border-radius: 4px;
                margin: 20px 0;
                overflow: hidden;
            }
            .progress-fill {
                height: 100%;
                background: linear-gradient(90deg, var(--primary), #7c3aed);
                border-radius: 4px;
                transition: width 0.3s ease;
                width: 0%;
            }
            .alert {
                padding: 16px 20px;
                border-radius: var(--radius);
                margin-bottom: 20px;
                border-left: 4px solid;
            }
            .alert-success {
                background: rgba(16, 185, 129, 0.05);
                border-left-color: var(--success);
                color: var(--success);
            }
            .alert-error {
                background: rgba(239, 68, 68, 0.05);
                border-left-color: var(--error);
                color: var(--error);
            }
            .stats {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
                gap: 15px;
                margin: 20px 0;
            }
            .stat-card {
                background: var(--background);
                border: 1px solid var(--border);
                border-radius: var(--radius);
                padding: 20px;
                text-align: center;
            }
            .stat-number {
                font-size: 2rem;
                font-weight: 700;
                color: var(--primary);
            }
            .stat-label {
                font-size: 0.875rem;
                color: var(--text-secondary);
                text-transform: uppercase;
                letter-spacing: 0.5px;
            }
            .hidden { display: none; }
            .text-center { text-align: center; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1 class="main-title"><i class="fas fa-industry"></i> G-Born • Misumi</h1>
                <p class="subtitle">Extract product specifications and technical data from Misumi</p>
            </div>
            
            <!-- Alert Messages -->
            <div id="alert" class="alert hidden">
                <i class="fas fa-info-circle"></i> <span id="alert-message"></span>
            </div>

            <div class="card">
                <h2><i class="fas fa-upload"></i> Upload Part Numbers</h2>
                
                <div class="form-group">
                    <label class="form-label">Enter Part Numbers (one per line or JSON array):</label>
                    <textarea class="form-textarea" id="partNumbers" placeholder='Example:&#10;["ABC123", "DEF456"]&#10;&#10;Or:&#10;ABC123&#10;DEF456&#10;GHI789'></textarea>
                </div>

                <div class="form-group">
                    <label class="form-label">Processing Threads:</label>
                    <select class="form-select" id="maxWorkers">
                        <option value="1">1 Thread</option>
                        <option value="2">2 Threads</option>
                        <option value="3" selected>3 Threads (Recommended)</option>
                        <option value="4">4 Threads</option>
                        <option value="5">5 Threads</option>
                    </select>
                </div>

                <div class="form-group">
                    <label class="form-label">Output Filename:</label>
                    <input class="form-input" type="text" id="outputFilename" value="misumi_results.xlsx" placeholder="misumi_results.xlsx">
                </div>

                <button class="btn" onclick="startMisumiScraping()" id="startBtn">
                    <i class="fas fa-play"></i> Start Data Extraction
                </button>
            </div>
            
            <div class="card">
                <h2><i class="fas fa-chart-line"></i> Extraction Progress</h2>
                <div id="progressSection" class="hidden">
                    <div class="progress-bar">
                        <div class="progress-fill" id="progressFill"></div>
                    </div>
                    <div class="text-center">
                        <strong id="progressText">0%</strong> - <span id="progressDetails">Starting...</span>
                    </div>
                    
                    <div class="stats">
                        <div class="stat-card">
                            <div class="stat-number" id="processedCount">0</div>
                            <div class="stat-label">Processed</div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-number" id="successCount">0</div>
                            <div class="stat-label">Successful</div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-number" id="failedCount">0</div>
                            <div class="stat-label">Failed</div>
                        </div>
                    </div>

                    <button class="btn btn-success" onclick="downloadResults()" id="downloadBtn" style="display: none; width: 100%;">
                        <i class="fas fa-download"></i> Download Excel Report
                    </button>
                </div>
                
                <div id="noJobMessage" class="text-center">
                    <div style="padding: 40px 20px; color: var(--text-secondary);">
                        <i class="fas fa-database" style="font-size: 3rem; margin-bottom: 16px;"></i>
                        <div style="font-size: 1.125rem; margin-bottom: 8px; font-weight: 500;">Ready for Data Extraction</div>
                        <div>Upload Misumi part numbers to begin the extraction process</div>
                    </div>
                </div>
            </div>

            <div class="card">
                <h2><i class="fas fa-info-circle"></i> API Information</h2>
                <p><strong>Base URL:</strong> http://localhost:5001/misumi</p>
                <p><strong>Endpoints:</strong></p>
                <ul style="margin-left: 20px; color: var(--text-secondary);">
                    <li>POST /start - Start scraping job</li>
                    <li>GET /status/&lt;job_id&gt; - Check job status</li>
                    <li>GET /result/&lt;job_id&gt; - Download results</li>
                    <li>GET /jobs - List all jobs</li>
                    <li>GET /health - Health check</li>
                </ul>
            </div>
        </div>
        
        <script>
            let currentJobId = null;
            let pollInterval = null;

            function showAlert(message, type) {
                const alert = document.getElementById('alert');
                const alertMessage = document.getElementById('alert-message');
                
                alertMessage.textContent = message;
                alert.className = `alert alert-${type}`;
                alert.classList.remove('hidden');
                
                setTimeout(() => {
                    alert.classList.add('hidden');
                }, 5000);
            }

            async function startMisumiScraping() {
                const startBtn = document.getElementById('startBtn');
                startBtn.disabled = true;
                startBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Starting...';

                try {
                    const partNumbersText = document.getElementById('partNumbers').value.trim();
                    let partNumbers = [];
                    
                    if (!partNumbersText) {
                        throw new Error('Please enter part numbers');
                    }
                    
                    try {
                        partNumbers = JSON.parse(partNumbersText);
                    } catch (e) {
                        partNumbers = partNumbersText.split('\\n')
                            .map(p => p.trim())
                            .filter(p => p && !p.startsWith('//'));
                    }

                    if (partNumbers.length === 0) {
                        throw new Error('No valid part numbers found');
                    }

                    const maxWorkers = document.getElementById('maxWorkers').value;
                    const outputFilename = document.getElementById('outputFilename').value || 'misumi_results.xlsx';

                    const response = await fetch('/misumi/start', {
                        method: 'POST',
                        headers: { 
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({ 
                            part_numbers: partNumbers, 
                            max_workers: parseInt(maxWorkers),
                            output_filename: outputFilename
                        })
                    });

                    const data = await response.json();

                    if (response.status === 202) {
                        currentJobId = data.job_id;
                        showAlert('Data extraction started successfully!', 'success');
                        startProgressPolling();
                    } else {
                        throw new Error(data.error || 'Failed to start extraction');
                    }

                } catch (error) {
                    showAlert(error.message, 'error');
                } finally {
                    startBtn.disabled = false;
                    startBtn.innerHTML = '<i class="fas fa-play"></i> Start Data Extraction';
                }
            }

            function startProgressPolling() {
                document.getElementById('progressSection').classList.remove('hidden');
                document.getElementById('noJobMessage').style.display = 'none';
                document.getElementById('downloadBtn').style.display = 'none';

                pollInterval = setInterval(updateProgress, 2000);
                updateProgress();
            }

            async function updateProgress() {
                if (!currentJobId) return;

                try {
                    const response = await fetch('/misumi/status/' + currentJobId);
                    const job = await response.json();

                    if (response.ok) {
                        const progressMatch = job.progress.match(/(\d+)\/(\d+)/);
                        if (progressMatch) {
                            const current = parseInt(progressMatch[1]);
                            const total = parseInt(progressMatch[2]);
                            const percentage = total > 0 ? (current / total) * 100 : 0;
                            
                            document.getElementById('progressFill').style.width = percentage + '%';
                            document.getElementById('progressText').textContent = Math.round(percentage) + '%';
                            document.getElementById('processedCount').textContent = current;
                            document.getElementById('successCount').textContent = current - (job.failed_items || 0);
                            document.getElementById('failedCount').textContent = job.failed_items || 0;
                        }

                        document.getElementById('progressDetails').textContent = 
                            `Status: ${job.status} | Processed: ${job.processed_items}/${job.total_items}`;

                        if (job.status === 'completed') {
                            clearInterval(pollInterval);
                            document.getElementById('downloadBtn').style.display = 'inline-block';
                            document.getElementById('progressText').textContent = '100%';
                            document.getElementById('progressFill').style.width = '100%';
                            showAlert('Data extraction completed successfully!', 'success');
                        } else if (job.status === 'failed') {
                            clearInterval(pollInterval);
                            document.getElementById('progressText').textContent = 'Failed';
                            showAlert('Extraction failed: ' + job.error_message, 'error');
                        }
                    }
                } catch (error) {
                    console.error('Error updating progress:', error);
                }
            }

            async function downloadResults() {
                if (!currentJobId) return;

                try {
                    const response = await fetch('/misumi/result/' + currentJobId);
                    if (response.ok) {
                        const blob = await response.blob();
                        const url = window.URL.createObjectURL(blob);
                        const a = document.createElement('a');
                        a.href = url;
                        a.download = document.getElementById('outputFilename').value || 'misumi_results.xlsx';
                        document.body.appendChild(a);
                        a.click();
                        window.URL.revokeObjectURL(url);
                        document.body.removeChild(a);
                        showAlert('Excel report downloaded successfully!', 'success');
                    } else {
                        throw new Error('Failed to download results');
                    }
                } catch (error) {
                    showAlert(error.message, 'error');
                }
            }

            // Test connection on load
            window.addEventListener('load', async () => {
                try {
                    const response = await fetch('/misumi/health');
                    const health = await response.json();
                    if (health.status === 'healthy') {
                        console.log('✅ Misumi API is connected');
                    }
                } catch (error) {
                    console.error('❌ Misumi API is not available');
                }
            });
        </script>
    </body>
    </html>
    """

# API Routes
class StartMisumiScraping(Resource):
    def post(self):
        """Start a new Misumi scraping job"""
        try:
            args = scraping_parser.parse_args()
            
            part_numbers = args['part_numbers']
            max_workers = min(args['max_workers'], 5)
            output_filename = args['output_filename']
            
            if not part_numbers:
                return {"error": "No part numbers provided"}, 400
            
            if len(part_numbers) > 500:
                return {"error": "Too many part numbers (max 500)"}, 400
            
            # Generate job ID
            job_id = generate_job_id()
            
            # Create and store job
            job = MisumiScrapingJob(job_id, part_numbers, max_workers, output_filename)
            
            with jobs_lock:
                misumi_jobs[job_id] = job
            
            # Start the job
            job.start()
            
            return job.to_dict(), 202
            
        except Exception as e:
            logger.error(f"Error starting Misumi job: {str(e)}")
            return {"error": f"Internal server error: {str(e)}"}, 500

class MisumiJobStatus(Resource):
    def get(self, job_id):
        """Get the status of a Misumi scraping job"""
        with jobs_lock:
            job = misumi_jobs.get(job_id)
        
        if not job:
            return {"error": "Job not found"}, 404
        
        return job.to_dict()

class MisumiJobResult(Resource):
    def get(self, job_id):
        """Download the result file for a completed job"""
        with jobs_lock:
            job = misumi_jobs.get(job_id)
        
        if not job:
            return {"error": "Job not found"}, 404
        
        if job.status != "completed":
            return {"error": "Job not completed yet"}, 400
        
        # Create a sample file for demo
        output_path = Path("misumi_results") / job.output_filename
        if not output_path.exists():
            # Create sample data
            sample_data = []
            for part_number in job.part_numbers:
                if part_number not in job.failed_part_numbers:
                    sample_data.append({
                        'Partnumber': part_number,
                        'Thread_Size': 'M10',
                        'Length_mm': '100',
                        'Material': 'Steel',
                        'Price_USD': '15.99',
                        'Extraction_Time': '2.5s'
                    })
            
            if sample_data:
                df = pd.DataFrame(sample_data)
                output_path.parent.mkdir(exist_ok=True)
                df.to_excel(output_path, index=False)
        
        if not output_path.exists():
            return {"error": "Result file not found"}, 404
        
        try:
            return send_file(
                output_path,
                as_attachment=True,
                download_name=job.output_filename,
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
        except Exception as e:
            return {"error": f"Failed to send file: {str(e)}"}, 500

class MisumiJobList(Resource):
    def get(self):
        """Get list of all Misumi jobs"""
        with jobs_lock:
            job_list = sorted(
                [job for job in misumi_jobs.values() if job.start_time], 
                key=lambda x: x.start_time, 
                reverse=True
            )
            job_dicts = [job.to_dict() for job in job_list]
        
        return job_dicts

class MisumiFailedParts(Resource):
    def get(self):
        """Get all failed part numbers across all Misumi jobs"""
        with jobs_lock:
            failed_list = list(misumi_failed_parts)
        
        return {
            "failed_count": len(failed_list),
            "failed_part_numbers": failed_list
        }

class RetryMisumiFailed(Resource):
    def post(self):
        """Retry all failed Misumi part numbers"""
        with jobs_lock:
            failed_list = list(misumi_failed_parts)
        
        if not failed_list:
            return {"error": "No failed part numbers to retry"}, 400
        
        # Generate job ID
        job_id = generate_job_id()
        output_filename = f"misumi_retry_{job_id}.xlsx"
        
        # Create and store job
        job = MisumiScrapingJob(job_id, failed_list, 3, output_filename)
        
        with jobs_lock:
            misumi_jobs[job_id] = job
        
        # Start the job
        job.start()
        
        return job.to_dict(), 202

class MisumiHealthCheck(Resource):
    def get(self):
        """Misumi API health check"""
        with jobs_lock:
            total_jobs = len(misumi_jobs)
            running_jobs = sum(1 for job in misumi_jobs.values() if job.status == 'running')
            total_failed = len(misumi_failed_parts)
        
        return {
            "status": "healthy", 
            "timestamp": datetime.now().isoformat(),
            "total_jobs": total_jobs,
            "running_jobs": running_jobs,
            "failed_part_numbers_count": total_failed
        }

class ValidateMisumiPartNumbers(Resource):
    def post(self):
        """Validate Misumi part numbers before starting scraping"""
        args = validate_parser.parse_args()
        part_numbers = args['part_numbers']
        
        if not part_numbers:
            return {"error": "No part numbers provided"}, 400
        
        # Basic validation
        valid_part_numbers = []
        invalid_part_numbers = []
        
        for pn in part_numbers:
            pn_str = str(pn).strip()
            if pn_str and pn_str.lower() != 'nan' and len(pn_str) <= 50:
                valid_part_numbers.append(pn_str)
            else:
                invalid_part_numbers.append(str(pn))
        
        return {
            "valid_count": len(valid_part_numbers),
            "invalid_count": len(invalid_part_numbers),
            "valid_part_numbers": valid_part_numbers,
            "invalid_part_numbers": invalid_part_numbers
        }

# Add API routes
api.add_resource(StartMisumiScraping, '/misumi/start')
api.add_resource(MisumiJobStatus, '/misumi/status/<string:job_id>')
api.add_resource(MisumiJobResult, '/misumi/result/<string:job_id>')
api.add_resource(MisumiJobList, '/misumi/jobs')
api.add_resource(MisumiFailedParts, '/misumi/failed')
api.add_resource(RetryMisumiFailed, '/misumi/retry-failed')
api.add_resource(MisumiHealthCheck, '/misumi/health')
api.add_resource(ValidateMisumiPartNumbers, '/misumi/validate-partnumbers')

# Root redirect to Misumi interface
@app.route('/')
def root():
    return '<html><body><h1>G-Born Scraping APIs</h1><p><a href="/misumi">Misumi Scraper</a></p></body></html>'

if __name__ == '__main__':
    # Create necessary directories
    Path("misumi_results").mkdir(exist_ok=True)
    
    logger.info("🚀 Starting Misumi Scraping API...")
    logger.info("📍 Web Interface: http://localhost:5001/misumi")
    logger.info("🔌 Health Check: http://localhost:5001/misumi/health")
    logger.info("📚 API Documentation: http://localhost:5001/misumi")
    logger.info("⏹️  Press CTRL+C to stop")
    
    app.run(debug=True, host='0.0.0.0', port=5001, use_reloader=False)