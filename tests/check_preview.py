"""Browser regression: untrusted report strings must remain inert text.

Run after installing the package, Playwright and its Chromium browser:
python tests/check_preview.py
Set CHROMIUM_EXECUTABLE for an existing browser installation.
"""
import json
import os
from pathlib import Path
import re
from playwright.sync_api import sync_playwright

import interia_quality

ROOT = Path(interia_quality.__file__).resolve().parent / 'board'
PAYLOAD = '<img src=x onerror="window.injected=true">'
CASES = {
    'ai_preview.html': ('ai_response.json', {'edits': [{'file':PAYLOAD, 'kind':PAYLOAD, 'rationale':PAYLOAD, 'location':{'start_line':PAYLOAD,'end_line':PAYLOAD}, 'old_snippet':PAYLOAD, 'new_snippet':PAYLOAD}]}),
    'quality_report.html': ('quality_report.json', {PAYLOAD: {'ok':False,'issues':[PAYLOAD]}}),
    'bib_galaxy.html': ('bib_galaxy.json', {'cited_but_missing':[PAYLOAD], 'defined_but_not_cited':[PAYLOAD], 'cited_and_defined':[PAYLOAD], 'citations_per_file':{PAYLOAD:[PAYLOAD]}}),
}


def main():
    helper = re.search(r'function escapeHtml\(str\) \{.*?\n\}', (ROOT/'js/board.js').read_text(), re.S).group()
    with sync_playwright() as playwright:
        options = {'headless':True}
        if os.environ.get('CHROMIUM_EXECUTABLE'):
            options['executable_path'] = os.environ['CHROMIUM_EXECUTABLE']
        browser = playwright.chromium.launch(**options)
        for name, (report, data) in CASES.items():
            page = browser.new_page()
            def serve(route):
                url = route.request.url
                if url.endswith(name):
                    route.fulfill(content_type='text/html',body=(ROOT/name).read_text())
                elif url.endswith('board.js'):
                    script = helper + '\nconst BASE_URL="/"; const loadJSON=async name=>(await fetch(name)).json(); window.addEventListener("load", async()=>{document.body.style=""; await main(); window.ready=true;});'
                    route.fulfill(content_type='application/javascript',body=script)
                elif url.endswith(report):
                    route.fulfill(content_type='application/json',body=json.dumps(data))
                else:
                    route.fulfill(status=404,body='')
            page.route('http://test.local/**',serve)
            page.goto('http://test.local/'+name)
            page.wait_for_function('window.ready === true')
            assert page.locator('#content img').count() == 0, name
            assert PAYLOAD in page.locator('#content').inner_text(), name
            assert page.evaluate('window.injected !== true'), name
            page.close()
            print(name + ': untrusted report strings remain text')
        browser.close()


if __name__ == '__main__':
    main()
