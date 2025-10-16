import pandas as pd
import time
from client_example import McMasterScrapingClient

def process_large_batch(file_path, batch_size=100, max_workers=3):
    """
    Process large batches of part numbers from Excel file
    """
    client = McMasterScrapingClient()
    
    # Read part numbers from Excel
    df = pd.read_excel(file_path, header=None)
    part_numbers = df[0].dropna().astype(str).tolist()
    part_numbers = [p for p in part_numbers if p.lower() != 'nan']
    
    print(f"Total part numbers to process: {len(part_numbers)}")
    
    # Process in batches
    results = []
    for i in range(0, len(part_numbers), batch_size):
        batch = part_numbers[i:i + batch_size]
        batch_number = i // batch_size + 1
        total_batches = (len(part_numbers) + batch_size - 1) // batch_size
        
        print(f"Processing batch {batch_number}/{total_batches} ({len(batch)} items)")
        
        # Start batch job
        result = client.start_scraping(
            part_numbers=batch,
            max_workers=max_workers,
            output_filename=f"batch_{batch_number}.xlsx"
        )
        
        job_id = result['job_id']
        print(f"Batch {batch_number} job ID: {job_id}")
        
        # Wait for completion
        final_status = client.wait_for_completion(job_id)
        results.append({
            'batch_number': batch_number,
            'job_id': job_id,
            'status': final_status['status'],
            'processed': final_status['processed_items'],
            'total': final_status['total_items']
        })
        
        # Download results
        if final_status['status'] == 'completed':
            client.download_result(job_id, f"batch_{batch_number}_results.xlsx")
        
        print(f"Batch {batch_number} completed: {final_status['processed_items']}/{final_status['total_items']}")
        
        # Brief pause between batches
        if i + batch_size < len(part_numbers):
            print("Waiting before next batch...")
            time.sleep(5)
    
    # Print summary
    print("\n=== BATCH PROCESSING SUMMARY ===")
    for result in results:
        print(f"Batch {result['batch_number']}: {result['processed']}/{result['total']} - {result['status']}")

if __name__ == "__main__":
    # Example usage
    process_large_batch("part_numbers.xlsx", batch_size=50, max_workers=3)