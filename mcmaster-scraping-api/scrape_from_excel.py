import pandas as pd
import requests
import time
import sys

class ExcelToScraper:
    def __init__(self, base_url="http://localhost:5000"):
        self.base_url = base_url
        self.scraper = McMasterScraper(base_url)
    
    def scrape_from_excel(self, excel_file, sheet_name=0, column=0, output_file="results.xlsx", max_workers=3):
        """
        Read part numbers from Excel and scrape them
        
        Args:
            excel_file: Path to Excel file
            sheet_name: Sheet name or index (default: first sheet)
            column: Column index containing part numbers (default: first column)
            output_file: Output Excel file name
            max_workers: Number of parallel workers
        """
        
        try:
            # Read Excel file
            df = pd.read_excel(excel_file, sheet_name=sheet_name, header=None)
            part_numbers = df[column].dropna().astype(str).tolist()
            
            # Filter out invalid values
            part_numbers = [p.strip() for p in part_numbers if p.strip().lower() != 'nan']
            
            print(f"Found {len(part_numbers)} part numbers in Excel file")
            
            if not part_numbers:
                print("No valid part numbers found!")
                return None
            
            # Start scraping
            return self.scraper.scrape_partnumbers(part_numbers, output_file, max_workers)
            
        except Exception as e:
            print(f"Error reading Excel file: {e}")
            return None

# Add the McMasterScraper class here
class McMasterScraper:
    def __init__(self, base_url="http://localhost:5000"):
        self.base_url = base_url
    
    def scrape_partnumbers(self, part_numbers, output_file="results.xlsx", max_workers=3):
        # ... (same implementation as above)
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

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scrape_from_excel.py <excel_file> [output_file] [max_workers]")
        print("Example: python scrape_from_excel.py partnumbers.xlsx results.xlsx 3")
        sys.exit(1)
    
    excel_file = sys.argv[1]
    output_file = sys.argv[2] if len(sys.argv) > 2 else "scraping_results.xlsx"
    max_workers = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    
    scraper = ExcelToScraper()
    result = scraper.scrape_from_excel(excel_file, output_file=output_file, max_workers=max_workers)
    
    if result:
        print(f"Success! Results saved to: {result}")
    else:
        print("Scraping failed!")
        sys.exit(1)