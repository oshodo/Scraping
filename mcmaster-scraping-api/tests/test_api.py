import pytest
import requests
import time
import os
from api import app

@pytest.fixture
def client():
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

def test_health_check(client):
    """Test health check endpoint"""
    response = client.get('/scraping/health')
    assert response.status_code == 200
    data = response.get_json()
    assert data['status'] == 'healthy'

def test_validate_part_numbers(client):
    """Test part number validation"""
    test_data = {
        "part_numbers": ["12345", "67890", "nan", ""]
    }
    response = client.post('/scraping/validate-partnumbers', json=test_data)
    assert response.status_code == 200
    data = response.get_json()
    assert 'valid_count' in data
    assert 'invalid_count' in data

def test_start_scraping_invalid(client):
    """Test starting scraping with invalid data"""
    # Test empty part numbers
    response = client.post('/scraping/start', json={"part_numbers": []})
    assert response.status_code == 400
    
    # Test too many part numbers
    large_list = ["12345"] * 1001
    response = client.post('/scraping/start', json={"part_numbers": large_list})
    assert response.status_code == 400

def test_job_management(client):
    """Test job management endpoints"""
    # Get jobs list (should be empty in tests)
    response = client.get('/scraping/jobs')
    assert response.status_code == 200
    
    # Test getting non-existent job
    response = client.get('/scraping/status/nonexistent')
    assert response.status_code == 404

def test_stats_endpoint(client):
    """Test stats endpoint"""
    response = client.get('/scraping/stats')
    assert response.status_code == 200
    data = response.get_json()
    assert 'total_jobs' in data
    assert 'success_rate' in data