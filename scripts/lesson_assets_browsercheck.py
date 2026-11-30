# /// script
# requires-python = ">=3.11,<3.15"
# dependencies = ["playwright>=1.55,<2"]
# ///
"""Exercise actual lesson DOM, assets and controls against a running Atlas Vite server."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

MOUNT = """async (id) => {
  if (window.disposeLesson) window.disposeLesson();
  const module = await import('/src/lessons/index.js');
  window.disposeLesson=module.mountLesson(document.querySelector('main'),id);
}"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Vite origin, e.g. http://127.0.0.1:4198")
    parser.add_argument("--channel", help="Installed Playwright channel, e.g. chrome or msedge")
    parser.add_argument("--result", type=Path, help="Optional path for the structured smoke result")
    parser.add_argument("--isolated", action="store_true", help="Mount the production component in a controlled host without the atlas shell")
    parser.add_argument("--screenshots", type=Path, help="Optional directory for evidence, diagram, and mobile lesson examples")
    args = parser.parse_args()
    result = []
    with sync_playwright() as browser_api:
        browser = browser_api.chromium.launch(channel=args.channel, headless=True)
        for width, height in [(1100, 760), (390, 844)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            # The transient harness supplies only a host node. All production
            # JS, stylesheets, images, source data and interactions come from Vite.
            if args.isolated:
                page.route("**/__lessoncheck", lambda route: route.fulfill(content_type="text/html",
                           body='<meta name="viewport" content="width=device-width"><main style="max-width:620px"></main>'))
                page.goto(args.url.rstrip("/") + "/__lessoncheck")
            else:
                page.goto(args.url.rstrip("/") + "/#/lessons")
            if args.isolated:
                ids = page.evaluate("async()=> (await import('/src/lessons/index.js')).LESSONS.map(x=>x.id)")
            else:
                catalog = page.locator('.lesson-group a[href^="#/lesson/"]')
                catalog.first.wait_for()
                ids = catalog.evaluate_all("links=>links.map(a=>a.getAttribute('href').split('/').at(-1))")
                if len(ids)!=24 or len(set(ids))!=24:
                    raise ValueError(f"The published library exposed {len(set(ids))} distinct lesson links")
            for key in ids:
                if args.isolated:
                    page.evaluate(MOUNT, key)
                else:
                    page.locator('a[href="#/lesson/'+key+'"]').first.click()
                view = page.locator(".lesson")
                view.locator(".lesson-heading").wait_for()
                if key == "stroop":
                    view.get_by_role("button", name="Start 12 trials").click()
                    for _ in range(12):
                        page.wait_for_timeout(40)
                        view.locator(".lesson-actions button").first.click()
                    view.get_by_role("button", name="Run a new session").wait_for()
                else:
                    view.locator(".lesson-reading strong").wait_for(timeout=12000)
                    for selects in view.locator("select").all():
                        selects.select_option(index=selects.locator("option").count()-1)
                    for slider in view.locator("input[type=range]").all():
                        slider.focus()
                        slider.press("End")
                    if key == "forecast":
                        view.get_by_role("button", name="Reveal the archived outcome").click()
                        assert "Brier" in view.locator(".lesson-reading").inner_text()
                    if key == "reward":
                        view.get_by_text("Compare the mouse recordings", exact=True).click()
                        page.wait_for_function("document.querySelector('.lesson-record img').naturalWidth > 0")
                view.get_by_text("How it works", exact=True).click()
                page.wait_for_function("document.querySelector('.lesson-citations a')?.href.includes('oldid=')")
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), f"{key} overflow at {width}"
                assert not errors, (key, errors)
                result.append({"id":key, "width":width, "status":"pass","entry":"component" if args.isolated else "atlas library"})
                if args.screenshots and key in ("ligo","induction","euler"):
                    args.screenshots.mkdir(parents=True,exist_ok=True)
                    view.screenshot(path=args.screenshots/f"{key}-{width}.png")
                if not args.isolated:
                    page.get_by_role("link",name="All lessons",exact=True).click()
            page.close()
        browser.close()
    print(json.dumps({"checks":len(result), "results":result}))
    if args.result:
        args.result.parent.mkdir(parents=True, exist_ok=True)
        args.result.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()
