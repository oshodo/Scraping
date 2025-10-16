import requests
import time
import json

def simple_test():
    """Simple test to scrape a few part numbers"""
    
    # Your part numbers to scrape
    part_numbers = ["92949A050", "92949A052", "92949A054"]
    
    print("=== McMaster Scraping Test ===")
    print(f"Testing with part numbers: {part_numbers}")
    
    # Step 1: Validate part numbers
    print("\n1. Validating part numbers...")
    response = requests.post(
        "http://localhost:5000/scraping/validate-partnumbers",
        json={"part_numbers": part_numbers}
    )
    
    if response.status_code == 200:
        validation = response.json()
        print(f"   Valid: {validation['valid_count']}, Invalid: {validation['invalid_count']}")
        valid_numbers = validation['valid_part_numbers']
    else:
        print("   Validation failed!")
        return
    
    if not valid_numbers:
        print("   No valid part numbers to process!")
        return
    
    # Step 2: Start scraping job
    print("\n2. Starting scraping job...")
    response = requests.post(
        "http://localhost:5000/scraping/start",
        json={
            "part_numbers": valid_numbers,
            "max_workers": 2,
            "output_filename": "test_results.xlsx"
        }
    )
    
    if response.status_code == 202:
        job_data = response.json()
        job_id = job_data['job_id']
        print(f"   Job ID: {job_id}")
        print(f"   Status: {job_data['status']}")
    else:
        print("   Failed to start job!")
        return
    
    # Step 3: Monitor progress
    print("\n3. Monitoring progress...")
    while True:
        response = requests.get(f"http://localhost:5000/scraping/status/{job_id}")
        status_data = response.json()
        
        print(f"   Progress: {status_data['progress']} - Status: {status_data['status']}")
        
        if status_data['status'] in ['completed', 'failed', 'stopped']:
            break
            
        time.sleep(3)  # Wait 3 seconds between checks
    
    # Step 4: Download results if completed
    if status_data['status'] == 'completed':
        print("\n4. Downloading results...")
        response = requests.get(f"http://localhost:5000/scraping/result/{job_id}")
        
        with open("my_scraped_data.xlsx", 'wb') as f:
            f.write(response.content)
        
        print("   ✅ SUCCESS! Results saved to: my_scraped_data.xlsx")
        print("\nYou can now open 'my_scraped_data.xlsx' in Excel!")
    else:
        print(f"\n   ❌ FAILED: {status_data.get('error_message', 'Unknown error')}")

if __name__ == "__main__":
    simple_test()