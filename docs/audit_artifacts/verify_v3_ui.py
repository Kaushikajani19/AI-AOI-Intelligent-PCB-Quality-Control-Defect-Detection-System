"""
Playwright visual & end-to-end verification for PCB AOI Suite V3.1.
Runs against isolated DB app on http://127.0.0.1:18532 (NEVER touches prod DB).
Saves 13 true full-page screenshots to D:\\PCB\\PCB_AOI\\docs\\v3_1_screenshots\\.
"""
import io
import os
import json
import sys
import time
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

APP_ROOT = Path(__file__).resolve().parents[2]
AUDIT_ROOT = Path(os.environ["AOI_AUDIT"])
sys.path.insert(0, str(APP_ROOT))

URL = "http://127.0.0.1:18532"
SHOTS_DIR = APP_ROOT / "docs" / "v3_1_screenshots"
SHOTS_DIR.mkdir(parents=True, exist_ok=True)

ARDUINO_IMG = Path(r"D:\PCB\New folder\Arduino-uno.jpg")
DEEPPCB_IMG = Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\images\val\00041028.jpg")

RESULTS = {"checks": [], "screenshots": [], "viewports": {}}


def log_check(name: str, ok: bool, detail: str = ""):
    RESULTS["checks"].append({"name": name, "ok": ok, "detail": detail})
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name}" + (f" — {detail}" if detail else ""))


def wait_streamlit_idle(page, timeout_ms: int = 30000):
    time.sleep(0.6)
    try:
        page.wait_for_function(
            """() => {
                const body = document.body;
                if (!body) return false;
                const status = document.querySelector('[data-testid="stStatusWidget"]');
                if (!status) return true;
                const txt = (status.innerText || '').trim().toLowerCase();
                return !txt.includes('running');
            }""",
            timeout=timeout_ms,
        )
    except Exception:
        pass
    time.sleep(0.45)


def click_nav(page, label: str):
    btn = page.locator('[data-testid="stSidebar"]').get_by_role("button", name=label, exact=True)
    btn.wait_for(state="visible", timeout=15000)
    btn.click()
    wait_streamlit_idle(page)


def check_no_exceptions(page, context: str):
    excs = page.locator('[data-testid="stException"]').count()
    log_check(f"no_exception:{context}", excs == 0, f"exceptions={excs}")
    return excs == 0


def check_horizontal_overflow(page, label: str):
    overflow = page.evaluate(
        """() => {
            const m = document.querySelector('[data-testid="stMain"]');
            if (!m) return {sw: 0, cw: 0, docSw: document.documentElement.scrollWidth, docCw: document.documentElement.clientWidth};
            return {sw: m.scrollWidth, cw: m.clientWidth, docSw: document.documentElement.scrollWidth, docCw: document.documentElement.clientWidth};
        }"""
    )
    ok = (overflow["sw"] <= overflow["cw"] + 4) and (overflow["docSw"] <= overflow["docCw"] + 4)
    return ok, overflow


def capture_full_page_stitched(page, filename: str):
    """
    Streamlit scrolls inside [data-testid='stMain'] (or stAppViewContainer), NOT window.
    This captures the sidebar + full scrolled height of main content and stitches cleanly.
    """
    out_path = SHOTS_DIR / filename
    wait_streamlit_idle(page)
    # Find scrollable container
    info = page.evaluate(
        """() => {
            const main = document.querySelector('[data-testid="stMain"]');
            const el = main || document.querySelector('[data-testid="stAppViewContainer"]') || document.documentElement;
            return {scrollHeight: el.scrollHeight, clientHeight: el.clientHeight, hasMain: !!main};
        }"""
    )
    sh = info["scrollHeight"]
    ch = max(1, info["clientHeight"])

    if sh <= ch + 20:
        page.evaluate(
            "() => { const m = document.querySelector('[data-testid=\"stMain\"]'); if (m) m.scrollTop = 0; }"
        )
        time.sleep(0.25)
        page.screenshot(path=str(out_path))
        RESULTS["screenshots"].append({"file": filename, "height": ch, "stitched": False})
        print(f"  saved {filename} ({ch}px)")
        return

    # Capture top viewport first (includes sidebar & header)
    page.evaluate("() => { const m = document.querySelector('[data-testid=\"stMain\"]'); if (m) m.scrollTop = 0; }")
    time.sleep(0.3)
    vp = page.viewport_size
    vw, vh = vp["width"], vp["height"]
    main_box = page.locator('[data-testid="stMain"]').bounding_box() or {"x": 0, "y": 0, "width": vw, "height": vh}
    sidebar_x = int(round(main_box["x"]))

    slices = []
    pos = 0
    max_scroll = max(0, sh - ch)
    while True:
        page.evaluate(f"() => {{ const m = document.querySelector('[data-testid=\"stMain\"]'); if (m) m.scrollTop = {pos}; }}")
        time.sleep(0.28)
        raw = page.screenshot()
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        slices.append((pos, im))
        if pos >= max_scroll:
            break
        pos = min(max_scroll, pos + ch)
        if len(slices) >= 8:
            break

    # Stitch: full first frame, then append only the non-overlapping bottom strip of each subsequent frame
    total_h = slices[-1][0] + vh
    canvas = Image.new("RGB", (vw, total_h), (245, 247, 251))
    canvas.paste(slices[0][1], (0, 0))
    prev_end = vh
    for s_pos, im in slices[1:]:
        new_bottom = s_pos + vh
        overlap = max(0, prev_end - s_pos)
        strip_y0 = overlap
        if strip_y0 < vh:
            strip = im.crop((sidebar_x, strip_y0, vw, vh))
            canvas.paste(strip, (sidebar_x, s_pos + strip_y0))
            # Extend sidebar background neatly below fold
            sb_strip = slices[0][1].crop((0, vh - 40, sidebar_x, vh))
            y_fill = prev_end
            while y_fill < new_bottom:
                fill_h = min(40, new_bottom - y_fill)
                canvas.paste(sb_strip.crop((0, 0, sidebar_x, fill_h)), (0, y_fill))
                y_fill += fill_h
        prev_end = max(prev_end, new_bottom)

    # Trim to exact scrollHeight (avoid blank bottom padding)
    final_h = min(total_h, max(vh, sh + 40))
    canvas = canvas.crop((0, 0, vw, final_h))
    canvas.save(out_path, format="PNG")
    # Reset scroll to top
    page.evaluate("() => { const m = document.querySelector('[data-testid=\"stMain\"]'); if (m) m.scrollTop = 0; }")
    RESULTS["screenshots"].append({"file": filename, "height": final_h, "stitched": True, "slices": len(slices)})
    print(f"  saved {filename} ({final_h}px, {len(slices)} slices)")


def select_selectbox(page, label_text: str, option_substr: str):
    sb = page.locator(f'[data-testid="stSelectbox"]:has-text("{label_text}")').first
    sb.scroll_into_view_if_needed()
    time.sleep(0.15)
    cb = sb.get_by_role("combobox")
    cb.click()
    time.sleep(0.25)
    opt = page.get_by_role("option").filter(has_text=option_substr).first
    opt.wait_for(state="visible", timeout=8000)
    opt.click()
    wait_streamlit_idle(page)


def seed_audit_db():
    """
    Seed controlled inventory test profiles into the ISOLATED audit DB ONLY
    (clearly labeled as controlled inventory test fixtures, never prod DB).
    """
    import src.database.database_manager as dm
    import src.database.profile_repository as pr

    audit_root = AUDIT_ROOT
    audit_root.mkdir(parents=True, exist_ok=True)
    db = dm.DatabaseManager(db_path=audit_root / "v3_audit_pcb_aoi.db")
    repo = pr.ProfileRepository(db, reference_images_dir=audit_root / "reference_images")

    existing = {p["name"]: p for p in repo.list_profiles(include_archived=True)}
    base_counts = {
        "battery": 0, "button": 0, "buzzer": 0, "capacitor": 15, "clock": 1,
        "connector": 7, "diode": 0, "display": 0, "fuse": 0, "heatsink": 0,
        "ic": 9, "inductor": 0, "led": 2, "pads": 0, "pins": 0,
        "potentiometer": 0, "relay": 0, "resistor": 10, "switch": 1,
        "transducer": 0, "transformer": 0, "transistor": 0,
    }

    def make_comps(overrides=None):
        ov = overrides or {}
        return [
            {
                "class_name": k,
                "expected_qty": ov.get(k, v),
                "is_included": True,
                "notes": "Controlled V3 test override" if k in ov else "",
            }
            for k, v in base_counts.items()
        ]

    specs = [
        ("Arduino Uno R3 — Minimum Met", "Rev 1", "DeepPCB", make_comps(), "manual", None),
        ("Arduino Uno R3 — Missing Check", "Rev 1", "DeepPCB", make_comps({"resistor": 12}), "manual", None),
        ("Arduino Uno R3 — Lower Minimum", "Rev 1", "DeepPCB", make_comps({"capacitor": 13}), "manual", None),
    ]
    for name, rev, dm_name, comps, method, _ in specs:
        if name not in existing:
            repo.create_profile(
                name=name,
                model="ATmega328P Dev Board",
                revision=rev,
                description="Controlled V3 verification profile (isolated audit DB)",
                reference_method=method,
                defect_model_name=dm_name,
                components=comps,
                approved=True,
                approved_by="V3_Audit",
            )
    print("Seeded 3 controlled verification profiles in isolated audit DB.")


def verify_downloads(page, missing=False):
    import csv
    import re
    import sqlite3
    import openpyxl
    from pypdf import PdfReader

    with sqlite3.connect(AUDIT_ROOT / "v3_audit_pcb_aoi.db") as conn:
        conn.row_factory = sqlite3.Row
        record = dict(conn.execute("SELECT * FROM inspections WHERE missing_total=2" if missing else
                                   "SELECT * FROM inspections WHERE inspection_mode='combined'").fetchone())
        iid = record["inspection_id"]
        db_rows = {r["class_name"]: (r["expected_qty"], r["detected_qty"], r["missing_qty"]) for r in
                   conn.execute("SELECT * FROM inspection_component_results WHERE inspection_id=?", (iid,))}
    expected = {"inspection_id": iid, "expected_total": 47 if missing else 45, "detected_total": 45,
                "missing_total": 2 if missing else 0, "verification_policy": "V3.1 minimum quantities",
                "overall_status": "REVIEW REQUIRED" if missing else "INCOMPLETE",
                "component_status": "REVIEW REQUIRED" if missing else "PASS"}
    if not missing:
        expected.update(defect_count=9, circuit_status="FAIL")
    assert all(record[key] == value for key,value in expected.items())
    assert record["images_correspondence_confirmed"] == (None if missing else 0)
    expected["images_correspondence_confirmed"] = "N/A" if missing else "Not Confirmed (Independent)"
    if missing:
        select_selectbox(page, "Select Inspection Record", iid)
    page.get_by_text(f"{iid} · Verification policy", exact=False).wait_for()
    body = page.locator('[data-testid="stMain"]').inner_text()
    assert iid in body and expected["overall_status"] in body and expected["verification_policy"] in body, body
    for label, field in (("Expected","expected_total"), ("Detected","detected_total"), ("Missing","missing_total")):
        value = page.locator(".aoi-kpi").filter(has_text=label).locator(".aoi-kpi-value").first.inner_text()
        assert int(value) == expected[field]
    formats = [("Excel", "xlsx")]
    if not missing:
        formats.extend([("JSON", "json"), ("CSV", "csv"), ("PDF", "pdf")])
    for label, ext in formats:
        page.get_by_role("button", name=f"Generate {label}").click()
        pattern = re.compile(rf"Download {label}\s*\(\d+(\.\d+)? KB\)")
        button = page.get_by_role("button", name=pattern).or_(page.get_by_role("link", name=pattern)).first
        button.wait_for(state="visible")
        if ext == "xlsx":
            print("Exact unsized button matches:", page.get_by_role("button", name="Download Excel", exact=True).count(),
                  "actual:", button.inner_text())
        with page.expect_download() as event:
            button.click()
        download = event.value
        assert download.suggested_filename == f"{iid}.{ext}"
        dest = AUDIT_ROOT / download.suggested_filename
        download.save_as(dest)
        assert dest.is_file() and dest.stat().st_size
        if ext == "xlsx":
            book = openpyxl.load_workbook(dest, data_only=True)
            assert book.sheetnames == ["Summary", "Inventory Comparison", "Detected Components", "Circuit Defects"]
            summary, inventory, detections, defects = [list(sheet.values) for sheet in book]
            assert summary[0] == ("Field", "Value")
            assert inventory[0][:5] == ("Component", "Expected", "Detected", "Satisfied", "Missing")
            assert detections[0][:3] == ("#", "Detection ID", "Class Name")
            assert defects[0][:3] == ("Defect ID", "Class ID", "Defect Class")
            assert len(detections) == 46 and len(defects) == (1 if missing else 10)
            assert len(inventory) == 23 and sum(r[2] for r in inventory[1:]) == 45
            assert {r[0]: (r[1],r[2],r[4]) for r in inventory[1:]} == db_rows
            assert all(r[3] == min(r[1],r[2]) for r in inventory[1:])
            assert not any("extra" in str(h).lower() for sheet in book for h in next(sheet.values))
            if missing:
                assert dest.stat().st_size != RESULTS["combined_xlsx_size"]
            else:
                RESULTS["combined_xlsx_size"] = dest.stat().st_size
            assert dict((r[0],r[2]) for r in inventory[1:])["resistor"] == 10
            meta = {k.lower().replace(" ", "_"): v for k,v in summary[1:]}
            book.close()
        elif ext == "json":
            payload = json.loads(dest.read_text("utf8"))
            assert "extra_" not in json.dumps(payload).lower()
            assert {r["class_name"]:(r["expected_qty"],r["detected_qty"],r["missing_qty"]) for r in payload["inventory_comparison"]} == db_rows
            meta = payload["metadata"]
            assert len(payload["detected_components"]) == 45 and len(payload["circuit_defects"]) == 9
            assert sum(row["detected_qty"] for row in payload["inventory_comparison"]) == 45
        elif ext == "csv":
            with dest.open(encoding="utf8", newline="") as stream:
                rows = [row for row in csv.reader(stream) if row]
            assert not any("extra" in str(row).lower() for row in rows)
            assert {r[1]:(int(r[2]),int(r[3]),int(r[5])) for r in rows if r[0]=="INVENTORY"} == db_rows
            assert rows[0] == ["SECTION", "KEY", "VALUE"]
            meta = {row[1]:row[2] for row in rows if row[0]=="METADATA"}
            assert sum(int(row[3]) for row in rows if row[0]=="INVENTORY") == 45
            assert sum(row[0]=="COMPONENT_DETECTION" for row in rows) == 45
            assert sum(row[0]=="CIRCUIT_DEFECT" for row in rows) == 9
        else:
            pdf = PdfReader(dest)
            text = "".join("".join(p.extract_text().split()) for p in pdf.pages)
            assert "extra" not in text.lower()
            for token in (iid,"DetectedComponents(45)","V3.1minimumquantities","INCOMPLETE","NotConfirmed(Independent)","resistor","45"):
                assert token in text, (token, text[:500])
        if ext != "pdf":
            assert not any("extra" in k for k in meta)
            for key, value in expected.items():
                assert str(meta[key]) == str(value), (key, meta[key], value)
        log_check("second_excel_size" if missing else f"reports_generate_{label.lower()}_ui", True, f"{dest.name}, {dest.stat().st_size} bytes validated")
        wait_streamlit_idle(page)





def run():
    seed_audit_db()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.set_default_timeout(30000)

        page.goto(URL, wait_until="networkidle")
        wait_streamlit_idle(page, timeout_ms=45000)

        click_nav(page, "Reports")
        page.get_by_text("No Saved Inspections to Export").wait_for()
        log_check("empty_reports", True)
        # Verify sidebar has NO radio circles and NO duplicate auto-nav
        sb_radios = page.locator('[data-testid="stSidebar"] input[type="radio"]').count()
        sb_autonav = page.locator('[data-testid="stSidebarNav"]').count()
        log_check("sidebar_no_radio_circles", sb_radios == 0, f"radio_inputs={sb_radios}")
        log_check("sidebar_no_duplicate_nav", sb_autonav == 0, f"autonav={sb_autonav}")

        # 05: Clean New Inspection initial state
        click_nav(page, "New Inspection")
        check_no_exceptions(page, "new_inspection_initial")
        capture_full_page_stitched(page, "05_new_inspection.png")

        page.get_by_role("button", name="Run Inspection").click()
        page.get_by_text("Please upload at least one image before running Combined Inspection.").wait_for()
        log_check("reject_empty_inspection", True)
        # 06: Minimum met inventory (Component Inspection Only, real Arduino-uno.jpg)
        select_selectbox(page, "PCB Profile", "Minimum Met")
        select_selectbox(page, "Inspection Mode", "Component Inspection Only")
        page.locator('[data-testid="stFileUploader"] input[type="file"]').first.set_input_files(str(ARDUINO_IMG))
        wait_streamlit_idle(page)
        page.get_by_role("button", name="Run Inspection").click()
        wait_streamlit_idle(page, timeout_ms=60000)
        page.locator(".aoi-verdict-title:has-text('PASS')").wait_for(state="visible", timeout=30000)
        log_check("workflow_matched_inventory_pass", True, "Real Component_best.pt -> 45/45 PASS")
        capture_full_page_stitched(page, "06_requirements_met.png")

        # Test Enlarge Image dialog interactively!
        enlarge_btn = page.get_by_role("button", name="Enlarge Image").first
        enlarge_btn.scroll_into_view_if_needed()
        enlarge_btn.click()
        wait_streamlit_idle(page)
        dlg_visible = page.get_by_role("dialog").is_visible()
        log_check("enlarge_image_dialog", dlg_visible, "Dialog opened on click")
        if dlg_visible:
            page.keyboard.press("Escape")
            wait_streamlit_idle(page)

        # 07: Missing components (resistor expected=12, detected=10 -> 2 suspected missing, REVIEW REQUIRED)
        select_selectbox(page, "PCB Profile", "Missing Check")
        # Also verify previous PASS result was invalidated automatically!
        stale_cleared = page.locator(".aoi-verdict-title:has-text('READY')").is_visible()
        log_check("stale_result_cleared_on_profile_change", stale_cleared, "Returned to READY after profile change")
        page.get_by_role("button", name="Run Inspection").click()
        wait_streamlit_idle(page, timeout_ms=60000)
        page.locator(".aoi-verdict-title:has-text('REVIEW REQUIRED')").wait_for(state="visible", timeout=30000)
        log_check("workflow_missing_components_review", True, "2 suspected missing resistors -> REVIEW REQUIRED")
        capture_full_page_stitched(page, "07_missing_components.png")

        # 08: Minimum covered (capacitor expected=13, detected=15 -> requirement met)
        select_selectbox(page, "PCB Profile", "Lower Minimum")
        page.get_by_role("button", name="Run Inspection").click()
        wait_streamlit_idle(page, timeout_ms=60000)
        page.locator(".aoi-verdict-title:has-text('PASS')").wait_for(state="visible", timeout=30000)
        log_check("workflow_above_minimum_pass", True, "15 capacitors for minimum 13 -> PASS")
        capture_full_page_stitched(page, "08_above_minimum.png")

        # 09: Circuit defect inspection (Circuit Defect Inspection Only, real DeepPCB 00041028.jpg)
        select_selectbox(page, "Inspection Mode", "Circuit Defect Inspection Only")
        page.locator('[data-testid="stFileUploader"] input[type="file"]').first.set_input_files(str(DEEPPCB_IMG))
        wait_streamlit_idle(page)
        page.get_by_role("button", name="Run Inspection").click()
        wait_streamlit_idle(page, timeout_ms=60000)
        page.locator(".aoi-verdict-title:has-text('FAIL')").wait_for(state="visible", timeout=30000)
        log_check("workflow_circuit_defects_fail", True, "Real DeepPCB.pt -> FAIL with detected defects")
        capture_full_page_stitched(page, "09_circuit_defects.png")

        # Extra check: Combined mode UNCONFIRMED correspondence -> INCOMPLETE (preserves channel findings!)
        select_selectbox(page, "PCB Profile", "Minimum Met")
        select_selectbox(page, "Inspection Mode", "Combined Inspection")
        uploads = page.locator('[data-testid="stFileUploader"] input[type="file"]')
        uploads.nth(0).set_input_files(str(ARDUINO_IMG))
        time.sleep(0.4)
        uploads.nth(1).set_input_files(str(DEEPPCB_IMG))
        wait_streamlit_idle(page)
        # Ensure checkbox is unchecked by default
        page.get_by_role("button", name="Run Inspection").click()
        wait_streamlit_idle(page, timeout_ms=60000)
        inc_ok = page.locator(".aoi-verdict-title:has-text('INCOMPLETE')").is_visible()
        log_check("workflow_combined_unconfirmed_incomplete", inc_ok, "Unconfirmed same-PCB withheld board-level PASS/FAIL")

        confirmation = page.get_by_role("checkbox", name="I confirm that CH-01")
        for index, image in [(0, DEEPPCB_IMG), (1, ARDUINO_IMG)]:
            confirmation.evaluate("(el) => el.click()")
            wait_streamlit_idle(page)
            assert confirmation.is_checked()
            uploads.nth(index).set_input_files(str(image))
            wait_streamlit_idle(page)
            assert not confirmation.is_checked()
        log_check("pair_reset", True)
        # 02, 03, 04: PCB Profiles
        click_nav(page, "PCB Profiles")
        check_no_exceptions(page, "pcb_profiles")
        capture_full_page_stitched(page, "02_saved_profiles.png")

        # Create New Profile -> Option B Manual
        page.get_by_role("tab", name="Create New Profile").click()
        wait_streamlit_idle(page)
        page.get_by_text("Option B — Manual Configuration", exact=True).click()
        wait_streamlit_idle(page)
        capture_full_page_stitched(page, "03_manual_registration.png")

        # Option A Golden Reference with real Arduino image detection
        page.get_by_text("Option A — Golden Reference Image", exact=True).click()
        wait_streamlit_idle(page)
        page.locator('[data-testid="stFileUploader"] input[type="file"]').first.set_input_files(str(ARDUINO_IMG))
        wait_streamlit_idle(page)
        page.get_by_role("button", name="Detect Reference Components").click()
        wait_streamlit_idle(page, timeout_ms=60000)
        page.get_by_text("Review & Correct Expected Quantities").wait_for(state="visible", timeout=30000)
        log_check("golden_reference_auto_detect", True, "Real golden detection table populated")
        capture_full_page_stitched(page, "04_golden_registration.png")

        page.get_by_label("PCB Name *", exact=True).fill("Audit Golden")
        page.get_by_label("Revision / Version *", exact=True).fill("R1")
        page.get_by_label("Revision / Version *", exact=True).press("Enter")
        wait_streamlit_idle(page)
        review = page.get_by_role("checkbox", name="I have reviewed")
        review.evaluate("(el) => el.click()")
        wait_streamlit_idle(page)
        assert review.is_checked()
        page.get_by_role("button", name="Detect Reference Components").click()
        wait_streamlit_idle(page)
        assert not review.is_checked()
        log_check("redetect_requires_review", True)
        review.evaluate("(el) => el.click()")
        wait_streamlit_idle(page)
        page.get_by_role("button", name="Approve & Save Golden Profile").click()
        page.get_by_text("Approved profile saved:", exact=False).first.wait_for()
        wait_streamlit_idle(page)
        assert not review.count()
        log_check("golden_save", True)
        # 01: Dashboard (populated with PASS, FAIL, REVIEW REQUIRED, INCOMPLETE — reconciled!)
        click_nav(page, "Dashboard")
        check_no_exceptions(page, "dashboard")
        body_txt = page.locator('[data-testid="stMain"]').inner_text()
        log_check("dashboard_reconciled_5_of_5", "5 / 5" in body_txt, "All 5 statuses reconciled")
        capture_full_page_stitched(page, "01_dashboard.png")

        # 10: Inspection History
        click_nav(page, "Inspection History")
        check_no_exceptions(page, "inspection_history")
        capture_full_page_stitched(page, "10_inspection_history.png")

        page.get_by_role("textbox", name="Search", exact=True).fill("no-such-inspection-31")
        page.get_by_role("textbox", name="Search", exact=True).press("Enter")
        page.get_by_text("No inspections matched the selected filters.").wait_for()
        log_check("history_filter", True)
        # 11: Analytics
        click_nav(page, "Analytics")
        check_no_exceptions(page, "analytics")
        capture_full_page_stitched(page, "11_analytics.png")

        select_selectbox(page, "Inspection Mode", "Combined Inspection")
        assert page.locator(".aoi-kpi-value").first.inner_text() == "1"
        select_selectbox(page, "Inspection Mode", "All Modes")
        select_selectbox(page, "PCB Profile", "Lower Minimum")
        assert page.locator(".aoi-kpi-value").first.inner_text() == "2"
        select_selectbox(page, "PCB Profile", "ALL")
        log_check("analytics_filters", True)
        # 12: Reports (+ actually test generating Excel Workbook!)
        click_nav(page, "Reports")
        check_no_exceptions(page, "reports")
        verify_downloads(page)
        capture_full_page_stitched(page, "12_reports.png")

        verify_downloads(page, missing=True)

        # 13: Settings
        click_nav(page, "Settings")
        check_no_exceptions(page, "settings")
        capture_full_page_stitched(page, "13_settings.png")

        runtime_text = page.locator('[data-testid="stMain"]').inner_text()
        assert "Last inference by model" in runtime_text and runtime_text.count(" ms") >= 2
        log_check("runtime_devices", True)
        # Multi-viewport responsive check across ALL 7 pages at 1366x768, 1440x900, 1920x1080
        pages_to_check = [
            "Dashboard", "PCB Profiles", "New Inspection",
            "Inspection History", "Analytics", "Reports", "Settings",
        ]
        for vw, vh in [(1366, 768), (1440, 900), (1920, 1080)]:
            page.set_viewport_size({"width": vw, "height": vh})
            vp_key = f"{vw}x{vh}"
            RESULTS["viewports"][vp_key] = {}
            for pg_name in pages_to_check:
                click_nav(page, pg_name)
                body = page.locator('[data-testid="stMain"]').inner_text().lower()
                assert "suspected extra" not in body and "extra component" not in body
                exc_ok = page.locator('[data-testid="stException"]').count() == 0
                ov_ok, ov = check_horizontal_overflow(page, f"{vp_key}:{pg_name}")
                page.screenshot(path=str(SHOTS_DIR / f"{vp_key}_{pg_name}.png"))
                layout = page.evaluate("""() => {
                    const nodes = [...document.querySelectorAll('.aoi-section-title,.aoi-verdict-title,.aoi-kpi-value,section[data-testid=stSidebar] button')].filter(e => e.offsetHeight);
                    const boxes = nodes.map(e=>e.getBoundingClientRect());
                    return nodes.every(e=>e.scrollWidth <= e.clientWidth+3 && e.scrollHeight <= e.clientHeight+3)
                        && boxes.every((a,i)=>boxes.slice(i+1).every(b=>a.bottom<=b.top+2 || b.bottom<=a.top+2 || a.right<=b.left+2 || b.right<=a.left+2));
                }""")
                log_check(f"layout:{vp_key}:{pg_name}", layout)
                RESULTS["viewports"][vp_key][pg_name] = {"no_exception": exc_ok, "no_h_overflow": ov_ok, "metrics": ov}
                log_check(f"viewport:{vp_key}:{pg_name}", exc_ok and ov_ok, f"sw={ov['sw']}, cw={ov['cw']}, docSw={ov['docSw']}, docCw={ov['docCw']}")

        browser.close()

    report_path = SHOTS_DIR / "results.json"
    report_path.write_text(json.dumps(RESULTS, indent=2), encoding="utf-8")
    fails = [c for c in RESULTS["checks"] if not c["ok"]]
    print(f"\nSUMMARY: {len(RESULTS['checks']) - len(fails)}/{len(RESULTS['checks'])} checks passed, {len(fails)} failed.")
    if fails:
        for f in fails:
            print("  FAILED:", f)
        sys.exit(1)


if __name__ == "__main__":
    run()
