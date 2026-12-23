"""Retakes the four screenshots in docs/img (used by the README and the project documentation) from a running app.
Usage: python docs/capture_screenshots.py [http://127.0.0.1:8000]      (needs Chrome and `pip install -r requirements-dev.txt`)"""
import pathlib
import re
import sys

from playwright.sync_api import expect, sync_playwright

OUT = pathlib.Path(__file__).parent / 'img'
URL = (sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8000').rstrip('/')
JPEG = {'type': 'jpeg', 'quality': 88}


def explorer(browser, scale=1):
    """The explorer with its start-up example (LAD-predominant pattern) loaded and the 3D scene settled."""
    page = browser.new_page(viewport={'width': 1600, 'height': 900}, device_scale_factor=scale, color_scheme='dark',
                            reduced_motion='reduce')
    page.goto(f'{URL}/app.html')
    expect(page.locator('.hero .value')).to_have_text(re.compile(r'^\d+%$'), timeout=60_000)
    expect(page.locator('#viewer-loading')).to_have_count(0, timeout=60_000)
    page.wait_for_timeout(1500)
    return page


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome')
    page = explorer(browser)
    page.screenshot(path=OUT / 'explorer.jpg', **JPEG)
    page.keyboard.press('2')                     # select the LAD
    page.keyboard.press('f')                     # full-screen 3D
    page.wait_for_timeout(1500)
    page.screenshot(path=OUT / 'focus_lad.jpg', **JPEG)
    page.keyboard.press('f')
    page.get_by_role('button', name='Chest').click()
    page.wait_for_timeout(5000)                  # thorax.glb loads on first use
    page.screenshot(path=OUT / 'chest.jpg', **JPEG)
    page = explorer(browser, scale=2)
    page.locator('#tab-explain').click()
    page.wait_for_timeout(500)
    box = page.locator('.panel-results').bounding_box()
    page.screenshot(path=OUT / 'explain_top.png', clip={'x': box['x'], 'y': box['y'], 'width': 420, 'height': 590})
    browser.close()
print('wrote 4 screenshots to', OUT)
