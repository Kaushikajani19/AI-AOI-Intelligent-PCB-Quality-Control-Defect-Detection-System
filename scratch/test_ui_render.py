import time
from pathlib import Path

def capture_updated_layout():
    from selenium import webdriver
    from selenium.webdriver.edge.options import Options as EdgeOptions
    artifacts_dir = Path(r"C:\Users\kaushik ajani\.gemini\antigravity\brain\61fa869f-a86d-4b96-a564-b120d3c14c97")
    layout_shot = artifacts_dir / "ui_test_updated_layout.png"

    edge_options = EdgeOptions()
    edge_options.add_argument("--headless")
    edge_options.add_argument("--window-size=1920,1080")
    driver = webdriver.Edge(options=edge_options)
    
    try:
        driver.get("http://localhost:8502")
        time.sleep(5)
        
        driver.save_screenshot(str(layout_shot))
        print(f"Saved layout screenshot to {layout_shot}")
    finally:
        driver.quit()

if __name__ == "__main__":
    capture_updated_layout()
