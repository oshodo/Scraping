from flask import Flask, request, jsonify, send_file, render_template, send_from_directory
from flask_restful import Api, Resource, reqparse
from flask_cors import CORS
import threading
import time
import os
from pathlib import Path
import tempfile
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
import pandas as pd
import logging
from datetime import datetime
import json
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
scraping_parser.add_argument('email_notification', type=str, required=False, location='json', help='Email for notification')
scraping_parser.add_argument('retry_failed', type=bool, required=False, default=False, location='json', help='Retry previously failed part numbers')

validate_parser = reqparse.RequestParser()
validate_parser.add_argument('part_numbers', type=list, required=True, location='json', help='List of part numbers to validate')

# Global job storage and failed part number tracking
jobs = {}
failed_part_numbers = set()
jobs_lock = threading.Lock()

class ScrapingJob:
    def __init__(self, job_id, part_numbers, max_workers=3, output_filename=None, email_notification=None, retry_failed=False):
        self.job_id = job_id
        self.part_numbers = part_numbers
        self.max_workers = max_workers
        self.output_filename = output_filename or f"scraping_results_{job_id}.xlsx"
        self.email_notification = email_notification
        self.retry_failed = retry_failed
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
        """Run the actual scraping process"""
        try:
            # Create output directory if it doesn't exist
            output_dir = Path("scraping_results")
            output_dir.mkdir(exist_ok=True)
            
            output_path = output_dir / self.output_filename
            
            # Initialize Excel manager
            from scraper import ExcelManager, process_url
            
            excel_manager = ExcelManager(str(output_path))
            
            # If retry_failed is True, combine with previously failed part numbers
            part_numbers_to_process = self.part_numbers.copy()
            if self.retry_failed:
                with jobs_lock:
                    part_numbers_to_process.extend(list(failed_part_numbers))
                    part_numbers_to_process = list(set(part_numbers_to_process))
                    failed_part_numbers.clear()
                
                logger.info(f"Retry mode: Processing {len(part_numbers_to_process)} part numbers")
            
            # Generate URLs
            part_number_links = [f'https://www.mcmaster.com/{pn}/' for pn in part_numbers_to_process]
            
            logger.info(f"Starting scraping job {self.job_id} with {len(part_number_links)} part numbers")
            
            # Process URLs in parallel
            successful_processed = 0
            current_failed = []
            
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                future_to_index = {}
                
                for i, url in enumerate(part_number_links, start=2):
                    future = executor.submit(process_url_with_tracking, url, i, excel_manager, self.job_id)
                    future_to_index[future] = (i, url)
                
                for future in as_completed(future_to_index):
                    row_index, url = future_to_index[future]
                    try:
                        success, part_number = future.result()
                        if success:
                            successful_processed += 1
                            self.successful_processed = successful_processed
                            self.progress = f"{successful_processed}/{len(part_number_links)}"
                            logger.info(f"Job {self.job_id}: {self.progress} completed")
                        else:
                            current_failed.append(part_number)
                            logger.warning(f"Job {self.job_id}: Failed to process {part_number}")
                    except Exception as e:
                        part_number = url.strip('/').split('/')[-1]
                        current_failed.append(part_number)
                        logger.error(f"Exception in processing {url}: {str(e)}")
            
            # Update global failed part numbers
            with jobs_lock:
                failed_part_numbers.update(current_failed)
            
            self.failed_part_numbers = current_failed
            
            # Final save
            excel_manager.final_save()
            
            self.end_time = datetime.now()
            self.status = "completed"
            self.result_file = str(output_path)
            self.progress = f"Completed: {successful_processed}/{len(part_number_links)} (Failed: {len(current_failed)})"
            
            total_time = (self.end_time - self.start_time).total_seconds()
            logger.info(f"Job {self.job_id} completed in {total_time:.2f} seconds. Success: {successful_processed}, Failed: {len(current_failed)}")
            
        except Exception as e:
            self.status = "failed"
            self.error_message = str(e)
            self.progress = f"Failed: {str(e)}"
            self.end_time = datetime.now()
            logger.error(f"Job {self.job_id} failed: {str(e)}")

def process_url_with_tracking(url, row_index, excel_manager, job_id):
    """Wrapper function to track success/failure of URL processing"""
    from scraper import process_url
    part_number = url.strip('/').split('/')[-1]
    success = process_url(url, row_index, excel_manager)
    return success, part_number

def generate_job_id():
    """Generate a unique job ID"""
    return str(uuid.uuid4())

# Web Interface Routes
@app.route('/')
def index():
    """Serve the main web interface"""
    try:
        return render_template('index.html')
    except Exception as e:
        return f"""
        <html>
            <head>
                <title>McMaster Scraper - Error</title>
                <style>
                    body {{ font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }}
                    .error-box {{ background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
                    .error-title {{ color: #d32f2f; font-size: 24px; margin-bottom: 20px; }}
                </style>
            </head>
            <body>
                <div class="error-box">
                    <div class="error-title">Template Loading Error</div>
                    <p><strong>Error:</strong> {str(e)}</p>
                    <p><strong>Current directory:</strong> {os.getcwd()}</p>
                    <p><strong>Templates folder exists:</strong> {os.path.exists('templates')}</p>
                    <p><strong>Files in templates:</strong> {os.listdir('templates') if os.path.exists('templates') else 'N/A'}</p>
                    <p>Please make sure the templates folder exists and contains index.html</p>
                </div>
            </body>
        </html>
        """, 500

@app.route('/dashboard')
def dashboard():
    """Alternative route for dashboard"""
    return render_template('index.html')

# API Routes
class StartScraping(Resource):
    def post(self):
        """Start a new scraping job"""
        try:
            args = scraping_parser.parse_args()
            
            part_numbers = args['part_numbers']
            max_workers = min(args['max_workers'], 10)
            output_filename = args['output_filename']
            email_notification = args['email_notification']
            retry_failed = args['retry_failed']
            
            if not part_numbers and not retry_failed:
                return {"error": "No part numbers provided"}, 400
            
            if part_numbers and len(part_numbers) > 1000:
                return {"error": "Too many part numbers (max 1000)"}, 400
            
            # Generate job ID
            job_id = generate_job_id()
            
            # Create and store job
            job = ScrapingJob(job_id, part_numbers, max_workers, output_filename, email_notification, retry_failed)
            
            with jobs_lock:
                jobs[job_id] = job
            
            # Start the job
            job.start()
            
            return job.to_dict(), 202
            
        except Exception as e:
            logger.error(f"Error starting scraping job: {str(e)}")
            return {"error": f"Internal server error: {str(e)}"}, 500

class JobStatus(Resource):
    def get(self, job_id):
        """Get the status of a scraping job"""
        with jobs_lock:
            job = jobs.get(job_id)
        
        if not job:
            return {"error": "Job not found"}, 404
        
        return job.to_dict()

class JobResult(Resource):
    def get(self, job_id):
        """Download the result file for a completed job"""
        with jobs_lock:
            job = jobs.get(job_id)
        
        if not job:
            return {"error": "Job not found"}, 404
        
        if job.status != "completed":
            return {"error": "Job not completed yet"}, 400
        
        if not job.result_file or not os.path.exists(job.result_file):
            return {"error": "Result file not found"}, 404
        
        try:
            return send_file(
                job.result_file,
                as_attachment=True,
                download_name=os.path.basename(job.result_file),
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
        except Exception as e:
            return {"error": f"Failed to send file: {str(e)}"}, 500

class JobList(Resource):
    def get(self):
        """Get list of all jobs"""
        with jobs_lock:
            job_list = sorted(
                [job for job in jobs.values() if job.start_time], 
                key=lambda x: x.start_time, 
                reverse=True
            )
            job_dicts = [job.to_dict() for job in job_list]
        
        return job_dicts

class FailedPartNumbers(Resource):
    def get(self):
        """Get all failed part numbers across all jobs"""
        with jobs_lock:
            failed_list = list(failed_part_numbers)
        
        return {
            "failed_count": len(failed_list),
            "failed_part_numbers": failed_list
        }

class RetryFailed(Resource):
    def post(self):
        """Retry all failed part numbers"""
        with jobs_lock:
            failed_list = list(failed_part_numbers)
        
        if not failed_list:
            return {"error": "No failed part numbers to retry"}, 400
        
        # Generate job ID
        job_id = generate_job_id()
        output_filename = f"retry_results_{job_id}.xlsx"
        
        # Create and store job
        job = ScrapingJob(job_id, failed_list, 3, output_filename, None, True)
        
        with jobs_lock:
            jobs[job_id] = job
        
        # Start the job
        job.start()
        
        return job.to_dict(), 202

class HealthCheck(Resource):
    def get(self):
        """Health check endpoint"""
        with jobs_lock:
            total_jobs = len(jobs)
            running_jobs = sum(1 for job in jobs.values() if job.status == 'running')
            total_failed = len(failed_part_numbers)
        
        return {
            "status": "healthy", 
            "timestamp": datetime.now().isoformat(),
            "total_jobs": total_jobs,
            "running_jobs": running_jobs,
            "failed_part_numbers_count": total_failed
        }

class ValidatePartNumbers(Resource):
    def post(self):
        """Validate part numbers before starting scraping"""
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

class Stats(Resource):
    def get(self):
        """Get API statistics"""
        with jobs_lock:
            total_jobs = len(jobs)
            completed_jobs = sum(1 for job in jobs.values() if job.status == 'completed')
            failed_jobs = sum(1 for job in jobs.values() if job.status == 'failed')
            running_jobs = sum(1 for job in jobs.values() if job.status == 'running')
            total_items = sum(len(job.part_numbers) for job in jobs.values())
            successful_items = sum(job.successful_processed for job in jobs.values() if job.status == 'completed')
            total_failed = len(failed_part_numbers)
        
        return {
            "total_jobs": total_jobs,
            "completed_jobs": completed_jobs,
            "failed_jobs": failed_jobs,
            "running_jobs": running_jobs,
            "total_items_processed": total_items,
            "successful_items": successful_items,
            "currently_failed_part_numbers": total_failed,
            "success_rate": successful_items / total_items if total_items > 0 else 0
        }

# Add API routes
api.add_resource(StartScraping, '/scraping/start')
api.add_resource(JobStatus, '/scraping/status/<string:job_id>')
api.add_resource(JobResult, '/scraping/result/<string:job_id>')
api.add_resource(JobList, '/scraping/jobs')
api.add_resource(FailedPartNumbers, '/scraping/failed')
api.add_resource(RetryFailed, '/scraping/retry-failed')
api.add_resource(HealthCheck, '/scraping/health')
api.add_resource(ValidatePartNumbers, '/scraping/validate-partnumbers')
api.add_resource(Stats, '/scraping/stats')

# Basic info endpoint
@app.route('/info')
def api_info():
    """Basic API information"""
    return {
        "name": "McMaster Scraping API",
        "version": "2.0.0",
        "description": "Web scraping API for McMaster-Carr product data",
        "web_interface": "Visit / for the web dashboard"
    }

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Endpoint not found"}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({"error": "Internal server error"}), 500

if __name__ == '__main__':
    # Create necessary directories
    Path("scraping_results").mkdir(exist_ok=True)
    Path("templates").mkdir(exist_ok=True)
    
    # Check if template exists
    template_path = Path("templates/index.html")
    if not template_path.exists():
        logger.warning("Template not found at templates/index.html")
        logger.warning("Creating basic template...")
        
        # Create a basic template
        basic_template = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>McMaster Scraper</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 40px; }
                .container { max-width: 800px; margin: 0 auto; }
                .card { background: #f5f5f5; padding: 20px; margin: 20px 0; border-radius: 5px; }
            </style>
        </head>
        <body>
            <div class="container">
                <h1>McMaster Scraping API</h1>
                <p>API is running successfully!</p>
                <div class="card">
                    <h3>Next Steps:</h3>
                    <p>1. Create templates/index.html with your web interface</p>
                    <p>2. Or use the API endpoints directly</p>
                </div>
                <div class="card">
                    <h3>API Endpoints:</h3>
                    <ul>
                        <li>POST /scraping/start - Start scraping job</li>
                        <li>GET /scraping/status/&lt;job_id&gt; - Check job status</li>
                        <li>GET /scraping/result/&lt;job_id&gt; - Download results</li>
                        <li>GET /scraping/jobs - List all jobs</li>
                        <li>GET /scraping/health - Health check</li>
                    </ul>
                </div>
            </div>
        </body>
        </html>
        """
        
        with open('templates/index.html', 'w') as f:
            f.write(basic_template)
        logger.info("Basic template created")
    
    # Run the Flask app
    logger.info("Starting McMaster Scraping API...")
    logger.info("Web interface: http://localhost:5000/")
    logger.info("API docs: http://localhost:5000/info")
    
    app.run(debug=True, host='0.0.0.0', port=5000)