import requests
import json
import time

def scrape_my_list():
    # Load your part numbers from JSON file
    with open('my_part_numbers.json', 'r') as f:
        data = json.load(f)
    
    part_numbers = data['part_numbers']
    
    print(f"Scraping {len(part_numbers)} part numbers...")
    
    # Start the job
    response = requests.post(
        "http://localhost:5000/scraping/start",
        json={
            "part_numbers": part_numbers,
            "max_workers": 15,
            "output_filename": "my_products.xlsx"
        }
    )
    
    if response.status_code == 202:
        job_data = response.json()
        job_id = job_data['job_id']
        print(f"Job started: {job_id}")
        
        # Wait for completion
        while True:
            response = requests.get(f"http://localhost:5000/scraping/status/{job_id}")
            status = response.json()
            
            print(f"Progress: {status['progress']}")
            
            if status['status'] == 'completed':
                # Download results
                response = requests.get(f"http://localhost:5000/scraping/result/{job_id}")
                with open('final_results.xlsx', 'wb') as f:
                    f.write(response.content)
                print("✅ Done! Check final_results.xlsx")
                break
            elif status['status'] in ['failed', 'stopped']:
                print(f"❌ Job failed: {status.get('error_message')}")
                break
                
            time.sleep(5)
    else:
        print("Failed to start job")

if __name__ == "__main__":
    scrape_my_list()