import os
import time
import pandas as pd
from openpyxl import load_workbook
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import threading
import logging
from pathlib import Path

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Global locks and state
excel_lock = threading.Lock()
processed_urls = set()
processed_lock = threading.Lock()

class MisumiExcelManager:
    """Thread-safe Excel manager for Misumi data"""
    def __init__(self, filepath):
        self.filepath = filepath
        self.wb = load_workbook(filepath) if os.path.exists(filepath) else pd.ExcelWriter(filepath, engine='openpyxl').book
        self.ws = self.wb.active
        self._initialize_headers()
        self.save_count = 0
        
    def _initialize_headers(self):
        """Initialize Excel headers if new file"""
        if self.ws.max_row == 1 and self.ws.max_column == 1:
            headers = ["Partnumber", "Table Data", "Time Taken (s)"]
            for idx, header in enumerate(headers, 1):
                self.ws.cell(row=1, column=idx, value=header)
            self._safe_save()
        
    def save_data(self, part_number, table_data, duration=None):
        """Thread-safe data saving"""
        with excel_lock:
            row_index = self.ws.max_row + 1
            
            # Write main data
            self.ws.cell(row=row_index, column=1, value=part_number)
            self.ws.cell(row=row_index, column=2, value="\n".join(table_data) if table_data else "")
            self.ws.cell(row=row_index, column=3, value=round(duration, 2) if duration else "")
            
            # Write individual attributes
            for i, item in enumerate(table_data or [], start=4):
                self.ws.cell(row=row_index, column=i, value=item)
            
            self.save_count += 1
            
            # Save periodically
            if self.save_count % 3 == 0:
                self._safe_save()
    
    def _safe_save(self):
        """Safe save with error handling"""
        max_retries = 3
        for attempt in range(max_retries):
            try:
                self.wb.save(self.filepath)
                break
            except Exception as e:
                logger.error(f"Error saving Excel file (attempt {attempt+1}): {str(e)}")
                if attempt == max_retries - 1:
                    logger.error("Failed to save Excel file after multiple attempts")
                time.sleep(1)
    
    def final_save(self):
        """Final save operation"""
        self._safe_save()

def setup_driver_options():
    """Setup optimized driver options for Misumi"""
    chrome_options = Options()
    chrome_options.page_load_strategy = 'eager'
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    
    # Disable unnecessary resources
    prefs = {
        "profile.managed_default_content_settings.images": 2,
        "profile.managed_default_content_settings.stylesheets": 2,
        "profile.managed_default_content_settings.fonts": 2
    }
    chrome_options.add_experimental_option("prefs", prefs)
    
    return chrome_options

def parse_spec_table(table_element):
    """
    Parses a table with rows containing multiple <th><td> pairs per row.
    Returns a list like: ["Thread Size <10>", "Length(mm) <100>", ...]
    """
    try:
        rows = table_element.find_elements(By.TAG_NAME, "tr")
        parsed = []

        for row in rows:
            cells = row.find_elements(By.XPATH, "./th|./td")
            # Expecting alternating pattern: th, td, th, td...
            for i in range(0, len(cells), 2):
                try:
                    key = cells[i].text.strip()
                    value = cells[i + 1].text.strip()
                    if key and value:
                        parsed.append(f"{key} <{value}>")
                except IndexError:
                    # Skip if a <td> is missing
                    continue

        return parsed
    except Exception as e:
        logger.error(f"Error parsing table: {str(e)}")
        return []

def search_and_extract_misumi(part_number, driver, wait):
    """Extract product data from Misumi website"""
    try:
        logger.info(f"Searching for part number: {part_number}")
        driver.get("https://us.misumi-ec.com/")
        
        # Wait for search box and search
        search_box = wait.until(EC.presence_of_element_located((By.ID, "keyword_input")))
        search_box.clear()
        search_box.send_keys(part_number)
        driver.find_element(By.ID, "keyword_go").click()

        # Wait for product detail
        product_detail_div = wait.until(EC.presence_of_element_located(
            (By.CSS_SELECTOR, "div[data-detail='productDetail']")
        ))

        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", product_detail_div)

        # Wait for table
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "table.m-listTable.m-listTable--adaptive")))

        # Click "Show More" if available
        try:
            show_more_button = driver.find_element(By.CSS_SELECTOR, "a.m-btn--viewmore[data-detail='moreInfo']")
            if show_more_button.is_displayed():
                logger.info("Clicking 'Show More' button")
                show_more_button.click()
                time.sleep(1)
        except Exception:
            logger.info("No 'Show More' button found")

        # Get and parse the spec table
        spec_table = product_detail_div.find_element(By.CSS_SELECTOR, "table.m-listTable.m-listTable--adaptive")
        parsed_data = parse_spec_table(spec_table)
        
        logger.info(f"Extracted {len(parsed_data)} attributes for {part_number}")
        return parsed_data

    except Exception as e:
        logger.error(f"Error processing '{part_number}': {str(e)}")
        return None

def process_misumi_part(part_number, row_index, excel_manager):
    """Process a single Misumi part number with retry logic"""
    
    # Skip if already processed
    with processed_lock:
        if part_number in processed_urls:
            logger.info(f"Skipping already processed part: {part_number}")
            return True
        processed_urls.add(part_number)
    
    max_retries = 2
    for attempt in range(max_retries):
        try:
            logger.info(f"Processing part {part_number} (attempt {attempt+1}/{max_retries})")
            
            driver_options = setup_driver_options()
            driver = webdriver.Chrome(options=driver_options)
            wait = WebDriverWait(driver, 20)
            
            try:
                start_time = time.time()
                data = search_and_extract_misumi(part_number, driver, wait)
                end_time = time.time()
                duration = end_time - start_time
                
                if data:
                    excel_manager.save_data(part_number, data, duration)
                    logger.info(f"Successfully processed {part_number}")
                    driver.quit()
                    return True
                else:
                    logger.warning(f"No data extracted from {part_number}, attempt {attempt+1}")
                    
            except Exception as e:
                logger.error(f"Error in processing {part_number}: {str(e)}")
            finally:
                driver.quit()
                
            if attempt < max_retries - 1:
                time.sleep(2)  # Brief pause before retry
                    
        except Exception as e:
            logger.error(f"Error processing {part_number} (attempt {attempt+1}): {str(e)}")
            if attempt < max_retries - 1:
                time.sleep(2)
    
    return False