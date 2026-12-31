"""
V3.1.1 live Playwright verification runner.
Runs against an isolated disposable SQLite workspace on loopback port 18535.
Saves screenshots and results.json into D:\\PCB\\PCB_AOI\\docs\\v3_1_1_screenshots\\.
"""
import csv
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

import openpyxl
from PIL import Image
from playwright.sync_api import sync_playwright
from pypdf import PdfReader

APP_ROOT = Path(r"D:\PCB\PCB_AOI")
SHOTS_DIR = APP_ROOT / "docs" / "v3_1_1_screenshots"
SHOTS_DIR.mkdir(parents=True, exist_ok=True)
PORT = 18535
URL = f"http://127.0.0.1:{PORT}"
ARDUINO_IMG = Path(r"D:\PCB\New folder\Arduino-uno.jpg")
DEEPPCB_IMG = Path(r"D:\PCB\Dataset\archive (1)\DeepPCB\images\val\00041028.jpg")

RESULTS = {"checks": [], "screenshots": [], "viewports": {}}


def log_check(name: str, ok: bool, detail: str = ""):
    RESULTS["checks"].append({"name": name, "ok": ok, "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""), flush=True)


def wait_idle(page, timeout_ms: int = 35000):
    time.sleep(0.55)
    try:
        page.wait_for_function(
            """() => {
                const s = document.querySelector('[data-testid="stStatusWidget"]');
                if (!s) return true;
                return !(s.innerText || '').toLowerCase().includes('running');
            }""",
            timeout=timeout_ms,
        )
    except Exception:
        pass
    time.sleep(0.4)


def click_nav(page, label: str):
    btn = page.locator('[data-testid="stSidebar"]').get_by_role("button", name=label, exact=True)
    btn.wait_for(state="visible", timeout=15000)
    btn.click()
    wait_idle(page)


def select_selectbox(page, label_text: str, option_substr: str):
    sb = page.locator(f'[data-testid="stSelectbox"]:has-text("{label_text}")').first
    sb.scroll_into_view_if_needed()
    time.sleep(0.15)
    sb.get_by_role("combobox").click()
    time.sleep(0.25)
    opt = page.get_by_role("option").filter(has_text=option_substr).first
    opt.wait_for(state="visible", timeout=8000)
    opt.click()
    wait_idle(page)


def capture_full_page(page, filename: str):
    out_path = SHOTS_DIR / filename
    wait_idle(page)
    info = page.evaluate(
        """() => {
            const m = document.querySelector('[data-testid="stMain"]');
            const el = m || document.documentElement;
            return {sh: el.scrollHeight, ch: el.clientHeight};
        }"""
    )
    sh, ch = info["sh"], max(1, info["ch"])
    if sh <= ch + 20:
        page.evaluate("() => { const m = document.querySelector('[data-testid=\"stMain\"]'); if (m) m.scrollTop = 0; }")
        time.sleep(0.2)
        page.screenshot(path=str(out_path))
        RESULTS["screenshots"].append({"file": filename, "height": ch, "stitched": False})
        return

    page.evaluate("() => { const m = document.querySelector('[data-testid=\"stMain\"]'); if (m) m.scrollTop = 0; }")
    time.sleep(0.25)
    vp = page.viewport_size
    vw, vh = vp["width"], vp["height"]
    main_box = page.locator('[data-testid="stMain"]').bounding_box() or {"x": 0}
    sx = int(round(main_box["x"]))

    slices, pos, max_s = [], 0, max(0, sh - ch)
    while True:
        page.evaluate(f"() => {{ const m = document.querySelector('[data-testid=\"stMain\"]'); if (m) m.scrollTop = {pos}; }}")
        time.sleep(0.25)
        slices.append((pos, Image.open(io.BytesIO(page.screenshot())).convert("RGB")))
        if pos >= max_s or len(slices) >= 8:
            break
        pos = min(max_s, pos + ch)

    total_h = slices[-1][0] + vh
    canvas = Image.new("RGB", (vw, total_h), (245, 247, 251))
    canvas.paste(slices[0][1], (0, 0))
    prev_end = vh
    for s_pos, im in slices[1:]:
        overlap = max(0, prev_end - s_pos)
        if overlap < vh:
            canvas.paste(im.crop((sx, overlap, vw, vh)), (sx, s_pos + overlap))
            sb_strip = slices[0][1].crop((0, vh - 40, sx, vh))
            y_fill = prev_end
            while y_fill < s_pos + vh:
                fh = min(40, s_pos + vh - y_fill)
                canvas.paste(sb_strip.crop((0, 0, sx, fh)), (0, y_fill))
                y_fill += fh
        prev_end = max(prev_end, s_pos + vh)
    canvas = canvas.crop((0, 0, vw, min(total_h, max(vh, sh + 40))))
    canvas.save(out_path, format="PNG")
    page.evaluate("() => { const m = document.querySelector('[data-testid=\"stMain\"]'); if (m) m.scrollTop = 0; }")
    RESULTS["screenshots"].append({"file": filename, "height": canvas.height, "stitched": True, "slices": len(slices)})


def seed_profiles_and_status_rows(audit_root: Path):
    """Seed 3 controlled minimum profiles into isolated DB ONLY."""
    sys.path.insert(0, str(APP_ROOT))
    import src.database.database_manager as dm
    import src.database.profile_repository as pr

    db = dm.DatabaseManager(db_path=audit_root / "v3_audit_pcb_aoi.db")
    repo = pr.ProfileRepository(db, reference_images_dir=audit_root / "reference_images")
    base = {
        "battery": 0, "button": 0, "buzzer": 0, "capacitor": 15, "clock": 1,
        "connector": 7, "diode": 0, "display": 0, "fuse": 0, "heatsink": 0,
        "ic": 9, "inductor": 0, "led": 2, "pads": 0, "pins": 0,
        "potentiometer": 0, "relay": 0, "resistor": 10, "switch": 1,
        "transducer": 0, "transformer": 0, "transistor": 0,
    }
    def comps(ov=None):
        ov = ov or {}
        return [{"class_name": k, "expected_qty": ov.get(k, v), "is_included": True, "notes": "V3.1.1 controlled" if k in ov else ""} for k, v in base.items()]

    for name, ov in [
        ("Arduino Uno R3 — Minimum Met", None),
        ("Arduino Uno R3 — Missing Check", {"resistor": 12}),
        ("Arduino Uno R3 — Lower Minimum", {"capacitor": 13}),
    ]:
        repo.create_profile(
            name=name, model="ATmega328P Dev Board", revision="Rev 1",
            description="Isolated V3.1.1 verification profile",
            reference_method="manual", defect_model_name="DeepPCB",
            components=comps(ov), approved=True, approved_by="V311_QA",
        )


def seed_extra_dashboard_verdicts(audit_root: Path):
    """Add synthetic ERROR and DETECTION ONLY rows in isolated DB so all 6 verdicts are checked for clipping."""
    sys.path.insert(0, str(APP_ROOT))
    import src.database.database_manager as dm
    import src.database.inspection_repository as ir

    db = dm.DatabaseManager(db_path=audit_root / "v3_audit_pcb_aoi.db")
    repo = ir.InspectionRepository(db, images_dir=audit_root / "inspection_images")
    for iid, status, mode in [
        ("INS-V311-ERR-001", "ERROR", "component_only"),
        ("INS-V311-DET-001", "DETECTION ONLY", "component_only"),
    ]:
        repo.save_inspection({
            "inspection_id": iid, "run_fingerprint": f"fp-{iid}",
            "profile_name": "Demo Status Check" if status == "ERROR" else "",
            "profile_revision": "Rev 1" if status == "ERROR" else "",
            "operator_name": "V311_QA", "inspection_mode": mode,
            "overall_status": status, "component_status": status, "circuit_status": "NOT_RUN",
            "verdict_reason": f"Isolated table-clipping test for {status}",
            "expected_total": None, "detected_total": 0 if status == "ERROR" else 45,
            "missing_total": None, "defect_count": None,
        })


def verify_downloads(page, audit_root: Path, missing: bool = False):
    with sqlite3.connect(audit_root / "v3_audit_pcb_aoi.db") as conn:
        conn.row_factory = sqlite3.Row
        q = "SELECT * FROM inspections WHERE missing_total=2" if missing else "SELECT * FROM inspections WHERE inspection_mode='combined'"
        record = dict(conn.execute(q).fetchone())
        iid = record["inspection_id"]
        db_rows = {
            r["class_name"]: (r["expected_qty"], r["detected_qty"], r["missing_qty"], r["item_status"])
            for r in conn.execute("SELECT * FROM inspection_component_results WHERE inspection_id=?", (iid,))
        }
    if missing:
        select_selectbox(page, "Select Inspection Record", iid)
    page.get_by_text(f"{iid} · Verification policy", exact=False).wait_for()

    formats = [("Excel", "xlsx")] if missing else [("Excel", "xlsx"), ("JSON", "json"), ("CSV", "csv"), ("PDF", "pdf")]
    for label, ext in formats:
        page.get_by_role("button", name=f"Generate {label}").click()
        pat = re.compile(rf"Download {label}\s*\(\d+(\.\d+)? KB\)")
        btn = page.get_by_role("button", name=pat).or_(page.get_by_role("link", name=pat)).first
        btn.wait_for(state="visible")
        with page.expect_download() as ev:
            btn.click()
        dl = ev.value
        assert dl.suggested_filename == f"{iid}.{ext}"
        dest = audit_root / dl.suggested_filename
        dl.save_as(dest)
        assert dest.is_file() and dest.stat().st_size > 0
        if ext == "xlsx":
            wb = openpyxl.load_workbook(dest, data_only=True)
            assert wb.sheetnames == ["Summary", "Inventory Comparison", "Detected Components", "Circuit Defects"]
            ws_i = wb["Inventory Comparison"]
            got_rows = {ws_i.cell(r, 1).value: (ws_i.cell(r, 2).value, ws_i.cell(r, 3).value, ws_i.cell(r, 5).value, ws_i.cell(r, 8).value) for r in range(2, ws_i.max_row + 1)}
            assert got_rows == db_rows
            assert got_rows["battery"][3] == "NO MINIMUM"
            assert got_rows["resistor"][3] == ("MISSING" if missing else "REQUIREMENT MET")
            assert not any("extra" in str(h).lower() for sh in wb for h in next(sh.values))
            if missing:
                assert dest.stat().st_size != RESULTS["combined_xlsx_size"]
            else:
                RESULTS["combined_xlsx_size"] = dest.stat().st_size
            wb.close()
        elif ext == "json":
            payload = json.loads(dest.read_text("utf8"))
            assert "extra_" not in json.dumps(payload).lower()
            js_rows = {r["class_name"]: (r["expected_qty"], r["detected_qty"], r["missing_qty"], r["item_status"]) for r in payload["inventory_comparison"]}
            assert js_rows == db_rows
            assert js_rows["battery"][3] == "NO MINIMUM"
        elif ext == "csv":
            with dest.open(encoding="utf8", newline="") as f:
                rows = [r for r in csv.reader(f) if r]
            assert not any("extra" in str(r).lower() for r in rows)
            assert any(len(r) >= 7 and r[0] == "INVENTORY" and r[1] == "battery" and r[6] == "NO MINIMUM" for r in rows)
        else:
            pdf = PdfReader(dest)
            txt = "".join("".join((p.extract_text() or "").split()) for p in pdf.pages)
            assert "extra" not in txt.lower()
            assert iid in txt and "V3.1minimumquantities" in txt and "NOMINIMUM" in txt
        log_check("second_excel_size" if missing else f"download_{ext}", True, f"{dest.name}, {dest.stat().st_size} bytes")
        wait_idle(page)


def check_dashboard_table_no_clipping(page, vp_key: str):
    check = page.evaluate(
        """() => {
            const wrap = document.querySelector('.aoi-table-wrap');
            const tbl = document.querySelector('.aoi-table');
            if (!wrap || !tbl) return {ok: false, reason: 'table missing'};
            const wrapOk = wrap.scrollWidth <= wrap.clientWidth + 2;
            const badges = [...tbl.querySelectorAll('.aoi-badge')];
            const badBadges = badges
                .filter(b => b.scrollWidth > b.clientWidth + 2 || b.getBoundingClientRect().right > wrap.getBoundingClientRect().right + 2)
                .map(b => b.innerText);
            const texts = badges.map(b => b.innerText.trim());
            return {ok: wrapOk && badBadges.length === 0, wrapSw: wrap.scrollWidth, wrapCw: wrap.clientWidth, badBadges, texts};
        }"""
    )
    required = {"PASS", "FAIL", "REVIEW REQUIRED", "ERROR", "INCOMPLETE", "DETECTION ONLY"}
    has_all = required.issubset(set(check.get("texts", [])))
    ok = bool(check.get("ok")) and has_all
    log_check(f"dashboard_table_no_clip:{vp_key}", ok, f"wrap={check.get('wrapSw')}/{check.get('wrapCw')} bad={check.get('badBadges')} all6={has_all}")


def run_suite(audit_root: Path):
    seed_profiles_and_status_rows(audit_root)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
        page.set_default_timeout(30000)

        page.goto(URL, wait_until="networkidle")
        wait_idle(page, 45000)

        # Version 3.1.1 check in sidebar using robust element-based wait
        ver_el = page.locator('[data-testid="stSidebar"] .aoi-sidebar-footer').get_by_text("Version 3.1.1", exact=True)
        ver_el.wait_for(state="visible", timeout=20000)
        log_check("sidebar_version_3_1_1", ver_el.is_visible(), "Version 3.1.1 visible in sidebar")
        log_check("sidebar_no_radio_circles", page.locator('[data-testid="stSidebar"] input[type="radio"]').count() == 0)
        log_check("sidebar_no_duplicate_nav", page.locator('[data-testid="stSidebarNav"]').count() == 0)

        # Empty Reports
        click_nav(page, "Reports")
        page.get_by_text("No Saved Inspections to Export").wait_for()
        log_check("empty_reports", True)

        # New Inspection initial + reject empty inspection
        click_nav(page, "New Inspection")
        log_check("no_exception:new_inspection", page.locator('[data-testid="stException"]').count() == 0)
        capture_full_page(page, "05_new_inspection.png")
        page.get_by_role("button", name="Run Inspection").click()
        page.get_by_text("Please upload at least one image before running Combined Inspection.").wait_for()
        log_check("reject_empty_inspection", True)

        # Minimum Met (real Component_best.pt -> PASS + NO MINIMUM visible!)
        select_selectbox(page, "PCB Profile", "Minimum Met")
        select_selectbox(page, "Inspection Mode", "Component Inspection Only")
        page.locator('[data-testid="stFileUploader"] input[type="file"]').first.set_input_files(str(ARDUINO_IMG))
        wait_idle(page)
        page.get_by_role("button", name="Run Inspection").click()
        wait_idle(page, 60000)
        page.locator(".aoi-verdict-title:has-text('PASS')").wait_for(state="visible", timeout=30000)
        log_check("workflow_minimum_met_pass", True)

        # Verify NO MINIMUM filter works in UI (DEF-01!)
        select_selectbox(page, "Filter inventory results", "No Minimum")
        wait_idle(page)
        capture_full_page(page, "06_no_minimum_filter.png")
        log_check("def01_no_minimum_filter_ui", page.locator('[data-testid="stDataFrame"]').count() == 1)
        select_selectbox(page, "Filter inventory results", "All")

        # Enlarge Image dialog
        enlarge = page.get_by_role("button", name="Enlarge Image").first
        enlarge.scroll_into_view_if_needed()
        enlarge.click()
        wait_idle(page)
        log_check("enlarge_image_dialog", page.get_by_role("dialog").is_visible())
        if page.get_by_role("dialog").is_visible():
            page.keyboard.press("Escape")
            wait_idle(page)

        # Missing Check + stale result invalidation
        select_selectbox(page, "PCB Profile", "Missing Check")
        log_check("stale_result_cleared_on_profile", page.locator(".aoi-verdict-title:has-text('READY')").is_visible())
        page.get_by_role("button", name="Run Inspection").click()
        wait_idle(page, 60000)
        page.locator(".aoi-verdict-title:has-text('REVIEW REQUIRED')").wait_for(state="visible", timeout=30000)
        log_check("workflow_missing_review", True)
        capture_full_page(page, "07_missing_components.png")

        # Above minimum (Lower Minimum: capacitor min 13, detected 15 -> PASS)
        select_selectbox(page, "PCB Profile", "Lower Minimum")
        page.get_by_role("button", name="Run Inspection").click()
        wait_idle(page, 60000)
        page.locator(".aoi-verdict-title:has-text('PASS')").wait_for(state="visible", timeout=30000)
        log_check("workflow_above_minimum_pass", True)
        capture_full_page(page, "08_above_minimum.png")

        # Circuit Only (real DeepPCB -> FAIL)
        select_selectbox(page, "Inspection Mode", "Circuit Defect Inspection Only")
        page.locator('[data-testid="stFileUploader"] input[type="file"]').first.set_input_files(str(DEEPPCB_IMG))
        wait_idle(page)
        page.get_by_role("button", name="Run Inspection").click()
        wait_idle(page, 60000)
        page.locator(".aoi-verdict-title:has-text('FAIL')").wait_for(state="visible", timeout=30000)
        log_check("workflow_circuit_fail", True)
        capture_full_page(page, "09_circuit_defects.png")

        # Combined unconfirmed -> INCOMPLETE + correspondence reset test
        select_selectbox(page, "PCB Profile", "Minimum Met")
        select_selectbox(page, "Inspection Mode", "Combined Inspection")
        ups = page.locator('[data-testid="stFileUploader"] input[type="file"]')
        ups.nth(0).set_input_files(str(ARDUINO_IMG))
        time.sleep(0.35)
        ups.nth(1).set_input_files(str(DEEPPCB_IMG))
        wait_idle(page)
        page.get_by_role("button", name="Run Inspection").click()
        wait_idle(page, 60000)
        log_check("workflow_combined_unconfirmed_incomplete", page.locator(".aoi-verdict-title:has-text('INCOMPLETE')").is_visible())

        corr = page.get_by_role("checkbox", name="I confirm that CH-01")
        for idx, img in [(0, DEEPPCB_IMG), (1, ARDUINO_IMG)]:
            corr.evaluate("(el) => el.click()")
            wait_idle(page)
            assert corr.is_checked()
            ups.nth(idx).set_input_files(str(img))
            wait_idle(page)
            assert not corr.is_checked()
        log_check("correspondence_reset_both_channels", True)

        # PCB Profiles (saved + manual + golden detect + re-detect invalidates approval + save)
        click_nav(page, "PCB Profiles")
        log_check("no_exception:pcb_profiles", page.locator('[data-testid="stException"]').count() == 0)
        capture_full_page(page, "02_saved_profiles.png")
        page.get_by_role("tab", name="Create New Profile").click()
        wait_idle(page)
        page.get_by_text("Option B — Manual Configuration", exact=True).click()
        wait_idle(page)
        capture_full_page(page, "03_manual_registration.png")
        page.get_by_text("Option A — Golden Reference Image", exact=True).click()
        wait_idle(page)
        page.locator('[data-testid="stFileUploader"] input[type="file"]').first.set_input_files(str(ARDUINO_IMG))
        wait_idle(page)
        page.get_by_role("button", name="Detect Reference Components").click()
        wait_idle(page, 60000)
        page.get_by_text("Review & Correct Expected Quantities").wait_for(state="visible", timeout=30000)
        log_check("golden_detect_populated", True)
        capture_full_page(page, "04_golden_registration.png")

        page.get_by_label("PCB Name *", exact=True).fill("V311 Golden")
        page.get_by_label("Revision / Version *", exact=True).fill("R1")
        page.get_by_label("Revision / Version *", exact=True).press("Enter")
        wait_idle(page)
        rev_chk = page.get_by_role("checkbox", name="I have reviewed")
        rev_chk.evaluate("(el) => el.click()")
        wait_idle(page)
        assert rev_chk.is_checked()
        page.get_by_role("button", name="Detect Reference Components").click()
        wait_idle(page, 60000)
        assert not rev_chk.is_checked()
        log_check("golden_redetect_resets_approval", True)
        rev_chk.evaluate("(el) => el.click()")
        wait_idle(page)
        page.get_by_role("button", name="Approve & Save Golden Profile").click()
        page.get_by_text("Approved profile saved:", exact=False).first.wait_for()
        log_check("golden_save_ok", True)

        # Reports & real downloads (4 formats + 2nd Excel size)
        click_nav(page, "Reports")
        log_check("no_exception:reports", page.locator('[data-testid="stException"]').count() == 0)
        verify_downloads(page, audit_root, missing=False)
        capture_full_page(page, "12_reports.png")
        verify_downloads(page, audit_root, missing=True)

        # Seed synthetic ERROR & DETECTION ONLY rows for Dashboard table clipping verification (isolated DB only!)
        seed_extra_dashboard_verdicts(audit_root)

        # Dashboard reconciliation (7/7!) + untruncated badges
        click_nav(page, "Dashboard")
        log_check("no_exception:dashboard", page.locator('[data-testid="stException"]').count() == 0)
        log_check("dashboard_reconciled_7_of_7", "7 / 7" in page.locator('[data-testid="stMain"]').inner_text())
        capture_full_page(page, "01_dashboard.png")

        # History & filter check + Analytics & both filters + Settings
        click_nav(page, "Inspection History")
        log_check("no_exception:inspection_history", page.locator('[data-testid="stException"]').count() == 0)
        capture_full_page(page, "10_inspection_history.png")
        page.get_by_role("textbox", name="Search", exact=True).fill("no-such-inspection-311")
        page.get_by_role("textbox", name="Search", exact=True).press("Enter")
        page.get_by_text("No inspections matched the selected filters.").wait_for()
        log_check("history_filter", True)

        click_nav(page, "Analytics")
        log_check("no_exception:analytics", page.locator('[data-testid="stException"]').count() == 0)
        capture_full_page(page, "11_analytics.png")
        select_selectbox(page, "Inspection Mode", "Combined Inspection")
        comb_ok = page.locator(".aoi-kpi-value").first.inner_text() == "1"
        select_selectbox(page, "Inspection Mode", "All Modes")
        select_selectbox(page, "PCB Profile", "Lower Minimum")
        prof_ok = page.locator(".aoi-kpi-value").first.inner_text() == "2"
        select_selectbox(page, "PCB Profile", "ALL")
        log_check("analytics_filters", comb_ok and prof_ok, f"mode_ok={comb_ok}, profile_ok={prof_ok}")

        click_nav(page, "Settings")
        log_check("no_exception:settings", page.locator('[data-testid="stException"]').count() == 0)
        s_txt = page.locator('[data-testid="stMain"]').inner_text()
        log_check("settings_version_3_1_1", "3.1.1" in s_txt)
        log_check("settings_runtime_devices", "Last inference by model" in s_txt and "cuda:0" in s_txt)
        capture_full_page(page, "13_settings.png")

        # All 21 page/viewport checks + layout overlap checks + DEF-04 Dashboard table clipping at all 3 sizes!
        pages = ["Dashboard", "PCB Profiles", "New Inspection", "Inspection History", "Analytics", "Reports", "Settings"]
        for vw, vh in [(1366, 768), (1440, 900), (1920, 1080)]:
            page.set_viewport_size({"width": vw, "height": vh})
            vp_key = f"{vw}x{vh}"
            RESULTS["viewports"][vp_key] = {}
            for pg in pages:
                click_nav(page, pg)
                body_l = page.locator('[data-testid="stMain"]').inner_text().lower()
                no_extra = ("suspected extra" not in body_l) and ("extra component" not in body_l)
                no_exc = page.locator('[data-testid="stException"]').count() == 0
                ov = page.evaluate("""() => {
                    const m = document.querySelector('[data-testid="stMain"]');
                    return {sw: m ? m.scrollWidth : 0, cw: m ? m.clientWidth : 0, dsw: document.documentElement.scrollWidth, dcw: document.documentElement.clientWidth};
                }""")
                no_ov = (ov["sw"] <= ov["cw"] + 4) and (ov["dsw"] <= ov["dcw"] + 4)
                layout = page.evaluate("""() => {
                    const nodes = [...document.querySelectorAll('.aoi-section-title,.aoi-verdict-title,.aoi-kpi-value,section[data-testid=stSidebar] button')].filter(e => e.offsetHeight);
                    const boxes = nodes.map(e=>e.getBoundingClientRect());
                    return nodes.every(e=>e.scrollWidth <= e.clientWidth+3 && e.scrollHeight <= e.clientHeight+3)
                        && boxes.every((a,i)=>boxes.slice(i+1).every(b=>a.bottom<=b.top+2 || b.bottom<=a.top+2 || a.right<=b.left+2 || b.right<=a.left+2));
                }""")
                log_check(f"layout:{vp_key}:{pg}", layout)
                log_check(f"viewport:{vp_key}:{pg}", no_extra and no_exc and no_ov, f"sw={ov['sw']}/{ov['cw']} extra_ok={no_extra}")
                if pg == "Dashboard":
                    check_dashboard_table_no_clipping(page, vp_key)
                    capture_full_page(page, f"{vp_key}_Dashboard.png")
                RESULTS["viewports"][vp_key][pg] = {"no_exception": no_exc, "no_overflow": no_ov, "no_extra": no_extra, "layout": layout}

        browser.close()

    (SHOTS_DIR / "results.json").write_text(json.dumps(RESULTS, indent=2), encoding="utf-8")
    fails = [c for c in RESULTS["checks"] if not c["ok"]]
    print(f"\nV3.1.1 BROWSER SUMMARY: {len(RESULTS['checks']) - len(fails)}/{len(RESULTS['checks'])} passed, {len(fails)} failed.", flush=True)
    if fails:
        for f in fails:
            print("  FAILED:", f, flush=True)
        sys.exit(1)


def main():
    tmp_parent = Path(r"D:\PCB\_v311_tmp")
    tmp_parent.mkdir(parents=True, exist_ok=True)
    audit_root = Path(tempfile.mkdtemp(dir=tmp_parent, prefix="ui-")).resolve()
    env = dict(os.environ, PYTHONUTF8="1", AOI_AUDIT=str(audit_root), PYTHONPATH=f"{APP_ROOT};{APP_ROOT / '.v31' / 'pdf'}")
    server_cmd = [
        sys.executable, "-m", "streamlit", "run",
        str(APP_ROOT / "docs" / "audit_artifacts" / "run_v3_audit_app.py"),
        "--server.headless=true", "--server.address=127.0.0.1",
        f"--server.port={PORT}", "--server.fileWatcherType=none",
    ]
    with (audit_root / "server.log").open("w", encoding="utf-8") as slog:
        proc = subprocess.Popen(server_cmd, env=env, stdout=slog, stderr=subprocess.STDOUT)
        try:
            for _ in range(60):
                time.sleep(0.5)
                if proc.poll() is not None:
                    raise RuntimeError(f"Streamlit failed; check {audit_root / 'server.log'}")
                try:
                    with urlopen(f"{URL}/_stcore/health", timeout=1) as r:
                        if r.status == 200:
                            break
                except OSError:
                    continue
            else:
                raise TimeoutError("Streamlit health timeout")
            run_suite(audit_root)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
            import shutil
            shutil.rmtree(audit_root, ignore_errors=True)
            if tmp_parent.exists() and not any(tmp_parent.iterdir()):
                tmp_parent.rmdir()


if __name__ == "__main__":
    main()
