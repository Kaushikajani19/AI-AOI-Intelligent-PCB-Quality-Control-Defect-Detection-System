"""Run with the isolated audit launcher on port 18533."""
from verify_v3_ui import (sync_playwright, wait_streamlit_idle, click_nav,
                          select_selectbox, AUDIT_ROOT)
import sqlite3

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto("http://127.0.0.1:18533", wait_until="networkidle")
    wait_streamlit_idle(page)
    click_nav(page, "Settings")
    for choice in ("CPU", "Auto"):
        select_selectbox(page, "Requested inference device", choice)
        page.get_by_role("button", name="Save Defaults").click()
        wait_streamlit_idle(page)
        with sqlite3.connect(AUDIT_ROOT / "v3_audit_pcb_aoi.db") as db:
            assert any("device" in row and choice in row for row in db.execute("SELECT * FROM app_settings"))
        print("Saved", choice)
    click_nav(page, "PCB Profiles")
    page.get_by_role("tab", name="Create New Profile").click()
    page.get_by_text("Option B — Manual Configuration", exact=True).click()
    wait_streamlit_idle(page)
    for label, value in [("PCB Name *", "Manual test"), ("Revision / Version *", "R1")]:
        field = page.get_by_label(label, exact=True)
        field.fill(value)
        field.press("Enter")
        wait_streamlit_idle(page)
    approve = page.get_by_role("checkbox", name="Approve this manual")
    assert approve.is_disabled()
    for value in ("5", "7"):
        grid = page.locator('[data-testid="stDataFrame"] .dvn-scroller:visible').first
        grid.scroll_into_view_if_needed()
        grid.dblclick(position={"x": 285, "y": 53 if value=="5" else 88})
        page.wait_for_timeout(400)
        page.keyboard.press("Control+a")
        page.keyboard.type(value, delay=150)
        page.wait_for_timeout(300)
        page.keyboard.press("Enter")
        wait_streamlit_idle(page)
        print(page.locator('[data-testid="stMain"]').inner_text()[-500:])
        total = page.locator(".aoi-kpi").filter(has_text="Expected Total").locator(".aoi-kpi-value")
        assert total.first.inner_text() == ("5" if value == "5" else "12")
        page.screenshot(path=str(AUDIT_ROOT / ("edit"+value+".png")))
        assert approve.is_enabled() and not approve.is_checked()
        approve.evaluate("(el) => el.click()")
        wait_streamlit_idle(page)
        assert approve.is_checked()
        print("Reviewed", value)
    page.get_by_role("button", name="Save Manual Profile").click()
    wait_streamlit_idle(page)
    page.get_by_text("Saved manual profile: Manual test").wait_for()
    print("Saved manual profile")
    browser.close()
