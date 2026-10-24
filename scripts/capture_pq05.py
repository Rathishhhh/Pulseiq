"""Capture and inspect a running local PQ-05 app using installed Edge.

Run after starting Streamlit: python scripts/capture_pq05.py
Requires requirements-dev.txt. Does not provision or alter official data.
"""

import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from playwright.sync_api import sync_playwright, expect


def capture(page,path,width):
    height=page.get_by_test_id('stMain').evaluate('(el)=>el.scrollHeight')+80
    page.set_viewport_size({'width':width,'height':height})
    page.get_by_test_id('stMain').evaluate('(el)=>el.scrollTop=0')
    page.screenshot(path=str(path),full_page=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--url',default='http://127.0.0.1:8501')
    parser.add_argument('--output',type=Path,default=Path('data/logs/pq05')/('demo_capture_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')))
    parser.add_argument('--browser',default=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    results={}
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=args.browser,headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1100},device_scale_factor=1)
        errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(args.url)
        page.get_by_text('Synthetic Demonstration',exact=True).click()
        metrics=page.get_by_test_id('stMetricValue')
        expect(metrics.first).to_have_text('345',timeout=180000)
        charts=page.get_by_test_id('stPlotlyChart')
        expect(charts).to_have_count(6,timeout=30000)
        page.evaluate('document.fonts.ready')
        results['desktop']=dict(metrics=metrics.all_text_contents(),charts=charts.count(),
            overflow=page.evaluate('document.documentElement.scrollWidth>window.innerWidth'),
            font=metrics.first.evaluate('(el)=>getComputedStyle(el).fontFamily'),
            chart_layout=charts.first.bounding_box())
        results['desktop']['card']=metrics.first.evaluate('''(el)=>{
            const card=el.closest('[data-testid="stVerticalBlock"]');
            const style=getComputedStyle(card);
            return {background:style.backgroundColor,border:style.border,radius:style.borderRadius};}''')
        results['desktop']['icons']=page.get_by_test_id('stIconMaterial').evaluate_all(
            '(els)=>els.map(el=>({text:el.innerText,font:getComputedStyle(el).fontFamily}))')
        capture(page,args.output/'workforce_desktop.png',1440)
        # Actual department-filter interaction, followed by a cleared selection.
        selector=page.get_by_test_id('stMultiSelect')
        selector.get_by_role('button',name='Clear all').click()
        expect(metrics).to_have_count(0,timeout=30000)
        results['empty_selection']=page.get_by_text('Select at least one authorized department',exact=False).is_visible()
        page.reload()
        page.get_by_text('Synthetic Demonstration',exact=True).click()
        expect(metrics.first).to_have_text('345',timeout=180000)
        mobile=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1)
        mobile.on('pageerror',lambda error:errors.append(str(error)))
        mobile.goto(args.url)
        mobile.get_by_text('Synthetic Demonstration',exact=True).click()
        expect(mobile.get_by_test_id('stMetricValue').first).to_have_text('345',timeout=180000)
        charts_mobile=mobile.get_by_test_id('stPlotlyChart')
        expect(charts_mobile).to_have_count(6,timeout=30000)
        charts=charts_mobile
        boxes=[charts.nth(i).bounding_box() for i in range(6)]
        results['mobile']=dict(width=390,overflow=mobile.evaluate('document.documentElement.scrollWidth>window.innerWidth'),
            chart_boxes=boxes,stacked=all(boxes[i+1]['y']>boxes[i]['y'] for i in range(5)))
        capture(mobile,args.output/'workforce_mobile.png',390)
        mobile.close()
        page.set_viewport_size({'width':1440,'height':1000})
        page.get_by_text('Cleaned Company Data',exact=True).click()
        # Company mode now has a legitimate internal-review product. It must
        # never retain the synthetic banner or reuse generated business values.
        expect(page.get_by_text('Generated verification data, not company results.',exact=False)).to_have_count(0,timeout=30000)
        results['dataset_separation']=True
        results['browser_errors']=errors
        browser.close()
    (args.output/'browser_checks.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    assert not errors
    assert not results['desktop']['overflow'] and not results['mobile']['overflow']
    assert results['mobile']['stacked'] and results['dataset_separation'] and results['empty_selection']
    print(json.dumps(results,indent=2))


if __name__=='__main__':
    main()
