import pandas as pd
import logging
from pathlib import Path

def setup_logging():
    """Setup logging configuration"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('scraping_api.log'),
            logging.StreamHandler()
        ]
    )

def read_part_numbers_from_excel(file_path):
    """Read part numbers from Excel file"""
    try:
        df = pd.read_excel(file_path, header=None)
        part_numbers = df[0].dropna().astype(str).tolist()
        # Filter out 'nan' strings and empty values
        part_numbers = [p.strip() for p in part_numbers if p.strip().lower() != 'nan']
        return part_numbers
    except Exception as e:
        logging.error(f"Error reading Excel file {file_path}: {str(e)}")
        return []

def cleanup_old_files(directory, max_age_hours=24):
    """Clean up old result files"""
    directory = Path(directory)
    if not directory.exists():
        return
    
    current_time = time.time()
    for file_path in directory.glob("*.xlsx"):
        if file_path.stat().st_mtime < current_time - (max_age_hours * 3600):
            try:
                file_path.unlink()
                logging.info(f"Cleaned up old file: {file_path}")
            except Exception as e:
                logging.error(f"Error cleaning up file {file_path}: {str(e)}")