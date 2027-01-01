"""Phase 5/6 Automated Full-Stack Visual & DOM Layout QA using Playwright + Chromium.

Starts FastAPI (127.0.0.1:8000) and Vite preview (127.0.0.1:4173), verifies:
- 0 browser console errors, 0 uncaught page errors, 0 failed API responses (HTTP >= 400)
- All 4 Segmented Control modes, rapid timeline scrubbing, Fisher sensor K slider,
  map clicks (Wind-Aware Site Audit), Light/Dark theme toggle
- Programmatic DOM bounding-box audit at BOTH 1440x900 and 1280x800:
  zero overlap between TopBar, Right Inspector, and Bottom Timeline;
  zero unintended text clipping (scrollWidth <= clientWidth + 2)
- Saves 6 high-resolution PNG screenshots + qa_report.json into artifacts/qa/
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from playwright.sync_api import ConsoleMessage, Page, Response, sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
QA_DIR = REPO_ROOT / "artifacts" / "qa"
API_URL = "http://127.0.0.1:8000"
WEB_URL = "http://127.0.0.1:4173"


def wait_for_http(url: str, timeout_s: float = 30.0) -> None:
    deadline = time.time() + timeout_s
    last_err = ""
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=2.0)
            if r.status_code < 500:
                return
        except Exception as exc:
            last_err = str(exc)
        time.sleep(0.35)
    raise RuntimeError(f"Service did not become ready at {url}: {last_err}")


def rects_overlap(a: dict[str, float], b: dict[str, float], tol: float = 1.0) -> bool:
    return not (
        a["right"] <= b["left"] + tol
        or b["right"] <= a["left"] + tol
        or a["bottom"] <= b["top"] + tol
        or b["bottom"] <= a["top"] + tol
    )


def audit_dom_layout(page: Page, label: str) -> dict[str, Any]:
    """Programmatically check HUD bounding boxes for zero overlap and zero text clipping."""
    result: dict[str, Any] = page.evaluate(
        """() => {
            const vw = window.innerWidth;
            const vh = window.innerHeight;
            const getRect = (sel) => {
                const el = document.querySelector(sel);
                if (!el) return null;
                const r = el.getBoundingClientRect();
                return {
                    left: Math.round(r.left * 10) / 10,
                    top: Math.round(r.top * 10) / 10,
                    right: Math.round(r.right * 10) / 10,
                    bottom: Math.round(r.bottom * 10) / 10,
                    width: Math.round(r.width * 10) / 10,
                    height: Math.round(r.height * 10) / 10,
                };
            };

            const topBar = getRect('[data-qa="top-bar"]');
            const inspector = getRect('[data-qa="right-inspector"]');
            const timeline = getRect('[data-qa="timeline-pill"]');

            // Check visible buttons, headings, and HUD controls for horizontal clipping
            const clipped = [];
            const candidates = document.querySelectorAll(
                '[data-qa="top-bar"] button, [data-qa="top-bar"] span, [data-qa="timeline-pill"] span, [data-qa="right-inspector"] h2, [data-qa="right-inspector"] button'
            );
            for (const el of candidates) {
                const style = window.getComputedStyle(el);
                if (style.display === 'none' || style.visibility === 'hidden') continue;
                const rect = el.getBoundingClientRect();
                if (rect.width === 0 || rect.height === 0) continue;
                // Intentional ellipsis-truncated long corridor subtitles are allowed; buttons & labels must not clip
                const isTruncateSubtitle = el.classList.contains('truncate') && el.tagName === 'DIV';
                if (!isTruncateSubtitle && el.scrollWidth > el.clientWidth + 2) {
                    clipped.push({
                        tag: el.tagName,
                        text: (el.textContent || '').trim().slice(0, 60),
                        scrollWidth: el.scrollWidth,
                        clientWidth: el.clientWidth,
                    });
                }
            }

            return { viewport: { width: vw, height: vh }, topBar, inspector, timeline, clipped };
        }"""
    )

    vw = float(result["viewport"]["width"])
    vh = float(result["viewport"]["height"])
    rects = {
        k: result[k]
        for k in ("topBar", "inspector", "timeline")
        if result[k] is not None
    }

    overlaps: list[str] = []
    names = list(rects.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if rects_overlap(rects[names[i]], rects[names[j]]):
                overlaps.append(f"{names[i]} overlaps {names[j]}: {rects[names[i]]} vs {rects[names[j]]}")

    out_of_view: list[str] = []
    for name, r in rects.items():
        if r["left"] < -1 or r["top"] < -1 or r["right"] > vw + 1 or r["bottom"] > vh + 1:
            out_of_view.append(f"{name} out of viewport {vw}x{vh}: {r}")

    result["label"] = label
    result["overlaps"] = overlaps
    result["out_of_view"] = out_of_view
    return result


def set_range_input(page: Page, selector: str, value: int) -> None:
    """Trigger React controlled range input change cleanly."""
    page.eval_on_selector(
        selector,
        """(el, val) => {
            const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
            setter.call(el, String(val));
            el.dispatchEvent(new Event('input', { bubbles: true }));
            el.dispatchEvent(new Event('change', { bubbles: true }));
        }""",
        value,
    )


def run_qa() -> int:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    api_proc: subprocess.Popen[bytes] | None = None
    web_proc: subprocess.Popen[bytes] | None = None

    try:
        api_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.api.main:app", "--host", "127.0.0.1", "--port", "8000"],
            cwd=str(REPO_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            preexec_fn=os.setsid,
        )
        web_proc = subprocess.Popen(
            ["npm", "--prefix", "frontend", "run", "preview", "--", "--host", "127.0.0.1", "--port", "4173", "--strictPort"],
            cwd=str(REPO_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            preexec_fn=os.setsid,
        )

        wait_for_http(f"{API_URL}/api/health", timeout_s=30.0)
        wait_for_http(WEB_URL, timeout_s=20.0)

        console_errors: list[str] = []
        page_errors: list[str] = []
        failed_api: list[dict[str, Any]] = []
        external_tile_warns: list[str] = []
        layout_audits: list[dict[str, Any]] = []

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                executable_path="/usr/bin/google-chrome",
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                    "--use-gl=angle",
                    "--use-angle=swiftshader",
                ],
            )
            context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
            page = context.new_page()

            def on_console(msg: ConsoleMessage) -> None:
                if msg.type == "error":
                    text = msg.text
                    # Ignore external CARTO tile network errors only if offline sandbox blocks external CDNs;
                    # still log them separately, while strictly failing any app/API/JS error.
                    if "cartocdn.com" in text:
                        external_tile_warns.append(text)
                    else:
                        console_errors.append(text)

            def on_page_error(err: Exception) -> None:
                page_errors.append(str(err))

            def on_response(resp: Response) -> None:
                if resp.status >= 400:
                    if resp.url.startswith(WEB_URL) or resp.url.startswith(API_URL):
                        failed_api.append({"url": resp.url, "status": resp.status})
                    elif "cartocdn.com" in resp.url:
                        external_tile_warns.append(f"HTTP {resp.status} {resp.url}")

            page.on("console", on_console)
            page.on("pageerror", on_page_error)
            page.on("response", on_response)

            # 1. Load app at 1440x900
            page.goto(WEB_URL, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector('[data-qa="hotspot-1"]', timeout=20000)
            page.wait_for_timeout(2000)

            layout_audits.append(audit_dom_layout(page, "1440x900_inversion_light"))
            page.screenshot(path=str(QA_DIR / "01_inversion_light.png"))

            # 2. Switch to PM2.5 + Wind mode & rapidly scrub timeline
            page.click('[data-qa="mode-pm25"]')
            page.wait_for_timeout(400)
            for h in [6, 18, 32, 48, 22]:
                set_range_input(page, '[data-qa="timeline-slider"]', h)
                page.wait_for_timeout(80)
            page.wait_for_timeout(900)
            layout_audits.append(audit_dom_layout(page, "1440x900_pm25_wind"))
            page.screenshot(path=str(QA_DIR / "02_pm25_wind.png"))

            # 3. Switch to Optimal Sensors mode & adjust slider K = 8
            page.click('[data-qa="mode-sensors"]')
            page.wait_for_selector('[data-qa="sensors-inspector"]', timeout=5000)
            set_range_input(page, '[data-qa="sensor-k-slider"]', 8)
            page.wait_for_timeout(700)
            k_text = page.locator('[data-qa="sensor-k-value"]').inner_text()
            assert "8" in k_text, f"Expected sensor K label to show 8, got {k_text!r}"
            layout_audits.append(audit_dom_layout(page, "1440x900_sensors_k8"))
            page.screenshot(path=str(QA_DIR / "03_sensors.png"))

            # 4. Open Validation Modal
            page.click('[data-qa="mode-validation"]')
            page.wait_for_selector('[data-qa="validation-modal"]', timeout=5000)
            page.wait_for_timeout(900)
            page.screenshot(path=str(QA_DIR / "04_validation_modal.png"))
            page.click('[data-qa="validation-close"]')
            page.wait_for_timeout(400)

            # 5. Click Hanoi map / hotspot -> Wind-Aware Site Audit
            page.click('[data-qa="mode-inversion"]')
            page.wait_for_timeout(400)
            # Click directly on central Hanoi map area (clear of HUDs)
            page.mouse.click(540, 440)
            page.wait_for_selector('[data-qa="site-audit-panel"]', timeout=8000)
            page.wait_for_timeout(700)
            # Click a second Hanoi point to verify clean update
            page.mouse.click(460, 510)
            page.wait_for_timeout(900)
            audit_text = page.locator('[data-qa="site-audit-panel"]').inner_text()
            assert "µg/m³" in audit_text, "Site Audit panel missing modeled PM2.5 reading"
            layout_audits.append(audit_dom_layout(page, "1440x900_site_audit"))
            page.screenshot(path=str(QA_DIR / "05_site_audit.png"))

            # 6. Return to overview, toggle Dark Mode + PM2.5
            page.click('[data-qa="site-audit-back"]')
            page.wait_for_timeout(350)
            page.click('[data-qa="theme-toggle"]')
            page.click('[data-qa="mode-pm25"]')
            page.wait_for_timeout(1600)
            layout_audits.append(audit_dom_layout(page, "1440x900_dark_mode"))
            page.screenshot(path=str(QA_DIR / "06_dark_mode.png"))

            # 7. Full DOM layout & functional pass at 1280x800 (Light Mode)
            page.set_viewport_size({"width": 1280, "height": 800})
            page.click('[data-qa="theme-toggle"]')  # back to light
            page.click('[data-qa="mode-inversion"]')
            page.wait_for_timeout(800)
            layout_audits.append(audit_dom_layout(page, "1280x800_inversion"))

            page.click('[data-qa="mode-sensors"]')
            page.wait_for_timeout(600)
            layout_audits.append(audit_dom_layout(page, "1280x800_sensors"))

            page.click('[data-qa="mode-inversion"]')
            page.wait_for_timeout(300)
            page.mouse.click(440, 400)
            page.wait_for_selector('[data-qa="site-audit-panel"]', timeout=5000)
            page.wait_for_timeout(600)
            layout_audits.append(audit_dom_layout(page, "1280x800_site_audit"))

            browser.close()

        # Summarize assertions
        overlap_failures = [a["overlaps"] for a in layout_audits if a["overlaps"]]
        view_failures = [a["out_of_view"] for a in layout_audits if a["out_of_view"]]
        clip_failures = [{"label": a["label"], "clipped": a["clipped"]} for a in layout_audits if a["clipped"]]

        report = {
            "console_errors": console_errors,
            "page_errors": page_errors,
            "failed_api": failed_api,
            "external_tile_warns_count": len(external_tile_warns),
            "layout_audits": layout_audits,
            "passed": (
                len(console_errors) == 0
                and len(page_errors) == 0
                and len(failed_api) == 0
                and len(overlap_failures) == 0
                and len(view_failures) == 0
                and len(clip_failures) == 0
            ),
        }
        (QA_DIR / "qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

        print(
            f"QA SUMMARY: passed={report['passed']} | console_err={len(console_errors)} "
            f"| page_err={len(page_errors)} | failed_api={len(failed_api)} "
            f"| overlaps={len(overlap_failures)} | out_of_view={len(view_failures)} "
            f"| clipped_views={len(clip_failures)} | ext_tile_warns={len(external_tile_warns)}"
        )
        if not report["passed"]:
            if console_errors:
                print("CONSOLE ERRORS:", console_errors[:5])
            if page_errors:
                print("PAGE ERRORS:", page_errors[:5])
            if failed_api:
                print("FAILED API:", failed_api[:5])
            if overlap_failures:
                print("OVERLAPS:", overlap_failures)
            if view_failures:
                print("OUT OF VIEW:", view_failures)
            if clip_failures:
                print("CLIPPED:", clip_failures[:5])
            return 1
        return 0
    finally:
        for proc in (web_proc, api_proc):
            if proc is not None and proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                    proc.wait(timeout=5)
                except Exception:
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                    except Exception:
                        pass


if __name__ == "__main__":
    raise SystemExit(run_qa())
