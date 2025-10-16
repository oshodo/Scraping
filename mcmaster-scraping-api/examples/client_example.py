import requests
import time
import json

class McMasterScrapingClient:
    def __init__(self, base_url="http://localhost:5000"):
        self.base_url = base_url
    
    def start_scraping(self, part_numbers, max_workers=3, output_filename=None, email_notification=None):
        """Start a scraping job"""
        payload = {
            "part_numbers": part_numbers,
            "max_workers": max_workers
        }
        if output_filename:
            payload["output_filename"] = output_filename
        if email_notification:
            payload["email_notification"] = email_notification
        
        response = requests.post(f"{self.base_url}/scraping/start", json=payload)
        return response.json()
    
    def get_status(self, job_id):
        """Get job status"""
        response = requests.get(f"{self.base_url}/scraping/status/{job_id}")
        return response.json()
    
    def wait_for_completion(self, job_id, poll_interval=5, timeout=3600):
        """Wait for job completion with timeout"""
        start_time = time.time()
        while time.time() - start_time < timeout:
            status = self.get_status(job_id)
            if status['status'] in ['completed', 'failed', 'stopped']:
                return status
            print(f"Progress: {status['progress']} - Status: {status['status']}")
            time.sleep(poll_interval)
        
        raise TimeoutError(f"Job {job_id} did not complete within {timeout} seconds")
    
    def download_result(self, job_id, output_path):
        """Download result file"""
        response = requests.get(f"{self.base_url}/scraping/result/{job_id}")
        with open(output_path, 'wb') as f:
            f.write(response.content)
        return output_path
    
    def validate_part_numbers(self, part_numbers):
        """Validate part numbers before scraping"""
        response = requests.post(f"{self.base_url}/scraping/validate-partnumbers", 
                               json={"part_numbers": part_numbers})
        return response.json()
    
    def get_stats(self):
        """Get API statistics"""
        response = requests.get(f"{self.base_url}/scraping/stats")
        return response.json()
    
    def list_jobs(self):
        """List all jobs"""
        response = requests.get(f"{self.base_url}/scraping/jobs")
        return response.json()

# Usage example
if __name__ == "__main__":
    client = McMasterScrapingClient()
    
    # Example part numbers
    part_numbers = ["12345", "67890", "54321", "98765"]
    
    # Validate part numbers first
    validation = client.validate_part_numbers(part_numbers)
    print("Validation result:", json.dumps(validation, indent=2))
    
    # Start scraping with valid part numbers
    valid_part_numbers = validation['valid_part_numbers']
    if valid_part_numbers:
        result = client.start_scraping(
            part_numbers=valid_part_numbers,
            max_workers=3,
            output_filename="my_scraping_results.xlsx",
            email_notification="user@example.com"
        )
        
        job_id = result['job_id']
        print(f"Started job: {job_id}")
        
        # Wait for completion
        final_status = client.wait_for_completion(job_id)
        print(f"Job completed with status: {final_status['status']}")
        
        # Download results if completed
        if final_status['status'] == 'completed':
            client.download_result(job_id, "downloaded_results.xlsx")
            print("Results downloaded successfully")
    else:
        print("No valid part numbers to process")