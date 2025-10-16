import requests
import json
import time

class McMasterScraper:
    def __init__(self, base_url="http://localhost:5000"):
        self.base_url = base_url
    
    def scrape_partnumbers(self, part_numbers, output_file="results.xlsx", max_workers=3):
        """
        Scrape multiple part numbers and save to Excel
        
        Args:
            part_numbers: List of part number strings
            output_file: Name for the output Excel file
            max_workers: Number of parallel workers (1-5 recommended)
        """
        
        # Step 1: Validate part numbers
        print("Validating part numbers...")
        validation_url = f"{self.base_url}/scraping/validate-partnumbers"
        validation_response = requests.post(validation_url, json={
            "part_numbers": part_numbers
        })
        
        if validation_response.status_code != 200:
            print("Validation failed!")
            return None
        
        validation_data = validation_response.json()
        valid_part_numbers = validation_data["valid_part_numbers"]
        
        print(f"Valid part numbers: {len(valid_part_numbers)}")
        print(f"Invalid part numbers: {len(validation_data['invalid_part_numbers'])}")
        
        if not valid_part_numbers:
            print("No valid part numbers to process!")
            return None
        
        # Step 2: Start scraping job
        print("Starting scraping job...")
        start_url = f"{self.base_url}/scraping/start"
        start_response = requests.post(start_url, json={
            "part_numbers": valid_part_numbers,
            "max_workers": max_workers,
            "output_filename": output_file
        })
        
        if start_response.status_code != 202:
            print("Failed to start scraping job!")
            return None
        
        job_data = start_response.json()
        job_id = job_data["job_id"]
        print(f"Job started with ID: {job_id}")
        
        # Step 3: Monitor progress
        status_url = f"{self.base_url}/scraping/status/{job_id}"
        while True:
            status_response = requests.get(status_url)
            status_data = status_response.json()
            
            print(f"Progress: {status_data['progress']} - Status: {status_data['status']}")
            
            if status_data['status'] in ['completed', 'failed', 'stopped']:
                break
                
            time.sleep(5)  # Check every 5 seconds
        
        # Step 4: Download results if completed
        if status_data['status'] == 'completed':
            print("Downloading results...")
            result_url = f"{self.base_url}/scraping/result/{job_id}"
            result_response = requests.get(result_url)
            
            with open(output_file, 'wb') as f:
                f.write(result_response.content)
            
            print(f"Results saved to: {output_file}")
            return output_file
        else:
            print(f"Job failed: {status_data.get('error_message', 'Unknown error')}")
            return None

# Usage example
if __name__ == "__main__":
    scraper = McMasterScraper()
    
    # Your list of part numbers
    part_numbers = [
        "12345", "67890", "54321", "98765", "45678",
        "13579", "24680", "11223", "44556", "77889"
    ]
    
    # Start scraping
    result_file = scraper.scrape_partnumbers(
        part_numbers=part_numbers,
        output_file="my_part_data.xlsx",
        max_workers=3
    )
    
    if result_file:
        print(f"Scraping completed successfully! File: {result_file}")
    else:
        print("Scraping failed!")