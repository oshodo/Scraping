import time
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from seleniumbase import SB
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import openpyxl as xl
import pandas as pd
import random
import string
import os
import requests
from openpyxl.drawing.image import Image
import openpyxl.utils
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from queue import Queue
import logging
import tempfile
import shutil
from pathlib import Path

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Global locks and state
excel_lock = threading.Lock()
processed_urls = set()
processed_lock = threading.Lock()

class ExcelManager:
    """Thread-safe Excel manager to prevent file corruption"""
    def __init__(self, filepath):
        self.filepath = filepath
        self.wb = xl.Workbook()
        self.ws = self.wb.active
        self._initialize_headers()
        self.save_count = 0
        self.max_saves_before_backup = 10
        self.backup_created = False
        
    def _initialize_headers(self):
        """Initialize Excel headers"""
        headers = ['Partnumber', 'Type', 'Description', 'Price', 'Availability', 'Specifications']
        for idx, header in enumerate(headers, 1):
            self.ws.cell(row=1, column=idx, value=header)
        self._safe_save()
        
    def save_data(self, url, row_index, datas, headings, type_and_other_details, ordering_details):
        """Thread-safe data saving with periodic backups"""
        with excel_lock:
            part_number = url.strip('/').split('/')[-1]
            
            # Write main data
            self.ws.cell(row=row_index, column=1, value=part_number)
            self.ws.cell(row=row_index, column=2, value=type_and_other_details)
            
            # Write dynamic columns
            for j, data in enumerate(datas, start=3):
                if j-3 < len(headings):
                    self.ws.cell(row=row_index, column=j, value=f"{headings[j-3]} <{data}>")
            
            # Write ordering details
            if len(datas) + 2 < 1048576:  # Excel max columns
                self.ws.cell(row=row_index, column=len(datas)+3, value=ordering_details)
            
            self.save_count += 1
            
            # Save periodically but not too frequently to avoid corruption
            if self.save_count % 3 == 0:  # Save every 3 operations
                self._safe_save()
                
            # Create backup once
            if not self.backup_created and self.save_count >= 5:
                self.create_backup()
                self.backup_created = True
    
    def _safe_save(self):
        """Safe save with error handling"""
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # Save to temporary file first
                temp_path = self.filepath + '.tmp'
                self.wb.save(temp_path)
                
                # Move temporary file to final location
                if os.path.exists(self.filepath):
                    os.replace(temp_path, self.filepath)
                else:
                    shutil.move(temp_path, self.filepath)
                break
                    
            except Exception as e:
                logger.error(f"Error saving Excel file (attempt {attempt+1}): {str(e)}")
                if attempt == max_retries - 1:
                    logger.error("Failed to save Excel file after multiple attempts")
                time.sleep(1)
    
    def create_backup(self):
        """Create backup of the current workbook"""
        try:
            backup_file = self.filepath + '.backup'
            if os.path.exists(self.filepath):
                shutil.copy2(self.filepath, backup_file)
                logger.info("Backup created successfully")
        except Exception as e:
            logger.warning(f"Could not create backup: {str(e)}")
    
    def final_save(self):
        """Final save operation"""
        self._safe_save()
        # Clean up temporary files
        temp_files = [self.filepath + '.tmp']
        for temp_file in temp_files:
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except:
                    pass

def generate_random_data():
    """Generate random user data for form filling"""
    name = ''.join(random.choices(string.ascii_letters, k=8))
    email_domains = ["gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com"]
    email = name.lower() + str(random.randint(100, 999)) + "@" + random.choice(email_domains)
    password = ''.join(random.choices(string.ascii_letters + string.digits + string.punctuation, k=12))
    return name, email, password    

def setup_driver_options():
    """Setup optimized driver options for faster performance"""
    return {
        'uc': True,
        'incognito': True,
        'headless': True,
        'locale_code': "en",
    }

def fill_out_form(sb, url):
    """Fill out the registration form on the website"""
    name, email, password = generate_random_data()
    
    # Optimized form filling with shorter timeouts
    short_wait = WebDriverWait(sb.driver, 2)
    
    form_selectors = [
        '//*[@id="ProdDatProtectionWebPart_MainContentCntnr"]/div/div[2]/div/form/div/button',
        '//*[@id="MastheadLogin"]/div/div[2]/div/form/div/button'
    ]
    
    for selector in form_selectors:
        try:
            create_login_button = short_wait.until(EC.element_to_be_clickable((By.XPATH, selector)))
            create_login_button.click()
            logger.info(f'Create login button found for {url}')
            break
        except Exception:
            continue
    
    time.sleep(1)  # Reduced sleep
    
    logger.info("Now creating login by filling the form")

    # Fill form fields with optimized waiting
    fields = [
        ('//*[@id="Name"]', name),
        ('//*[@id="Email"]', email),
        ('//*[@id="Password"]', password)
    ]
    
    for selector, value in fields:
        try:
            input_box = WebDriverWait(sb.driver, 3).until(EC.element_to_be_clickable((By.XPATH, selector)))
            input_box.clear()
            input_box.send_keys(value)
            time.sleep(0.5)  # Reduced sleep
        except Exception as e:
            logger.warning(f"Could not fill field {selector}: {str(e)}")

    # Checkbox handling
    checkbox_selectors = [
        '//*[@id="MastheadLogin"]/div/div[2]/div/div/div[2]/div[6]/div[2]/input',
        '//*[@id="ProdDatProtectionWebPart_MainContentCntnr"]/div/div[2]/div/div/div[2]/div[6]/div[2]/input'
    ]
    
    for selector in checkbox_selectors:
        try:
            checkbox = short_wait.until(EC.element_to_be_clickable((By.XPATH, selector)))
            checkbox.click()
            break
        except Exception:
            continue
    
    logger.info("Checkbox clicked")

    # Submit form
    submit_selectors = [
        '//*[@id="ProdDatProtectionWebPart_MainContentCntnr"]/div/div[2]/div/div/div[2]/button',
        '//*[@id="MastheadLogin"]/div/div[2]/div/div/div[2]/button'
    ]
    
    for selector in submit_selectors:
        try:
            submit_btn = short_wait.until(EC.element_to_be_clickable((By.XPATH, selector)))
            submit_btn.click()
            break
        except Exception:
            continue
    
    logger.info("Login id created")
    time.sleep(2)  # Wait for login to process

def extract_product_details(sb, wait, url):
    """Optimized product details extraction"""
    partnumber = url.strip('/').split('/')[-1]
    product_id = f'Itm_{partnumber}'
    
    # Use shorter timeout for faster failure
    short_wait = WebDriverWait(sb.driver, 15)
    
    try:
        # Type and Other Details
        type_and_other_details_xpath = f'//*[@id="{product_id}"]/div[1]/div[1]/div[1]'
        type_and_other_details = short_wait.until(
            EC.presence_of_element_located((By.XPATH, type_and_other_details_xpath)))
        
        # Ordering Quantity Details
        order_qty_xpath = f'//*[@id="{product_id}"]/div[1]/div[1]/div[2]/div[2]/div[1]'
        product_detail_with_price_orderquantity_div = short_wait.until(
            EC.presence_of_element_located((By.XPATH, order_qty_xpath)))
        first_child = product_detail_with_price_orderquantity_div.find_element(By.XPATH, './/div[1]')
        ordering_details = first_child.text.strip()

        # Product Details Table - optimized extraction
        product_table_xpath = f'//*[@id="{product_id}"]/div[1]/div[1]/div[2]/div[2]/table'
        product_detail_table = short_wait.until(
            EC.presence_of_element_located((By.XPATH, product_table_xpath)))
        
        # Use JavaScript for faster table parsing
        table_data = sb.driver.execute_script("""
            var table = arguments[0];
            var rows = table.querySelectorAll('tr');
            var result = [];
            var previousHead = '';
            
            for (var i = 0; i < rows.length; i++) {
                var cells = rows[i].querySelectorAll('td');
                if (cells.length < 2) continue;
                
                var head = cells[0].textContent.trim();
                var data = cells[1].textContent.trim();
                
                if (rows[i].className.includes('indented') && previousHead) {
                    head = previousHead + ' ' + head;
                }
                
                if (data) {
                    result.push([head, data]);
                }
                
                if (!rows[i].className.includes('indented')) {
                    previousHead = cells[0].textContent.trim();
                }
            }
            return result;
        """, product_detail_table)
        
        headings = [item[0] for item in table_data]
        datas = [item[1] for item in table_data]

        logger.info(f"Found {len(headings)} details for {url}")

        return headings, datas, ordering_details, type_and_other_details.text, product_detail_with_price_orderquantity_div

    except Exception as e:
        logger.error(f"Error extracting product details from {url}: {str(e)}")
        return None, None, None, None, None

def process_url(url, row_index, excel_manager):
    """Process a single URL with retry logic"""
    
    # Skip if already processed
    with processed_lock:
        if url in processed_urls:
            logger.info(f"Skipping already processed URL: {url}")
            return True
        processed_urls.add(url)
    
    max_retries = 2
    for attempt in range(max_retries):
        try:
            logger.info(f"Processing URL ({attempt+1}/{max_retries}): {url}")
            
            driver_options = setup_driver_options()
            with SB(**driver_options) as sb:
                # Set page load timeout
                sb.driver.set_page_load_timeout(30)
                
                try:
                    sb.driver.get(url)
                except Exception as e:
                    logger.warning(f"Page load timeout for {url}, continuing anyway: {str(e)}")
                
                wait = WebDriverWait(sb.driver, 20)  # Reduced timeout
                
                try:
                    headings, datas, ordering_details, type_and_other_details, _ = extract_product_details(sb, wait, url)
                    if headings and datas:
                        excel_manager.save_data(url, row_index, datas, headings, type_and_other_details, ordering_details)
                        logger.info(f"Successfully processed {url}")
                        return True
                except Exception as e:
                    logger.info(f"Form filling required: {str(e)}")
                    try:
                        fill_out_form(sb, url)
                        time.sleep(2)
                        sb.driver.get(url)
                        headings, datas, ordering_details, type_and_other_details, _ = extract_product_details(sb, wait, url)
                        
                        if headings and datas:
                            excel_manager.save_data(url, row_index, datas, headings, type_and_other_details, ordering_details)
                            logger.info(f"Successfully processed {url} after form fill")
                            return True
                    except Exception as form_error:
                        logger.error(f"Form filling failed for {url}: {str(form_error)}")
                
                logger.warning(f"No data extracted from {url}, attempt {attempt+1}")
                if attempt == max_retries - 1:
                    return False
                time.sleep(1)  # Brief pause before retry
                    
        except Exception as e:
            logger.error(f"Error processing {url} (attempt {attempt+1}): {str(e)}")
            if attempt == max_retries - 1:
                return False
            time.sleep(2)  # Longer pause before retry
    
    return False