"""Verify the local executive dashboard and a request requiring authentication."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect

QUESTIONS=[
    'How many employees do we currently have?',
    'How has our workforce changed over time?',
    'Which departments have the largest workforce?',
    'How is our workforce distributed across location tiers?',
    'How is our workforce distributed by work mode?',
]


def rendered(page):
    page.get_by_text('Selected period:',exact=False).wait_for(timeout=240000)
    page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'")
    charts=page.get_by_test_id('stPlotlyChart')
    for i in range(charts.count()):
        expect(charts.nth(i).locator('svg.main-svg').first).to_be_visible(timeout=60000)


def capture(page,path,width):
    height=page.get_by_test_id('stMain').evaluate('(el)=>el.scrollHeight')+80
    page.set_viewport_size({'width':width,'height':height})
    page.get_by_test_id('stMain').evaluate('(el)=>el.scrollTop=0')
    page.screenshot(path=str(path),full_page=True,
        mask=[page.get_by_label('Company access token',exact=True)],mask_color='#D9DEE5')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8501')
    parser.add_argument('--output',type=Path,default=Path('docs/screenshots/pq05_final_20261023'))
    args=parser.parse_args()
    if urlparse(args.url).hostname not in {'localhost','127.0.0.1','::1'}:
        raise ValueError('Verification is restricted to loopback')
    args.output.mkdir(parents=True,exist_ok=True)
    checks={}; errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        def open_page(width,height,**kwargs):
            page=browser.new_page(viewport=dict(width=width,height=height),**kwargs)
            page.on('pageerror',lambda exc:errors.append(str(exc)))
            page.goto(args.url)
            return page
        page=open_page(1440,1100)
        metrics=page.get_by_test_id('stMetricValue')
        expect(metrics.first).to_have_text('441',timeout=240000)
        expect(page.get_by_test_id('stPlotlyChart')).to_have_count(6,timeout=60000)
        rendered(page)
        checks['desktop_metrics']=metrics.all_text_contents()
        assert checks['desktop_metrics']==['441','+43','+10.8%','80','37','2.16']
        checks['hiring_exit_ratio']=page.get_by_test_id('stMetric').filter(has_text='Hiring-to-Exit Ratio').get_by_test_id('stMetricValue').inner_text()
        assert checks['hiring_exit_ratio']=='2.16'
        expect(page.get_by_text('For every employee who exited, approximately 2.16 employees were hired.',exact=False)).to_be_visible()
        checks['automatic_local_access']=page.get_by_label('Company access token',exact=True).count()==0
        checks['five_questions']=all(page.get_by_role('heading',name=q,exact=True).count()==1 for q in QUESTIONS)
        checks['charts']=page.get_by_test_id('stPlotlyChart').count()
        assert checks['charts']==6
        main_text=page.get_by_test_id('stMain').inner_text()
        checks['no_technical_banners']=all(s not in main_text for s in ['1 PASS / 13 FAIL','full-check','quarantine','BLOCK'])
        checks['insights_below_charts']=page.locator('[class*="st-key-company_chart_"]').evaluate_all('''els=>els.every(el=>{
            let chart=el.querySelector('[data-testid=stPlotlyChart]'), insight=el.querySelector('.takeaway');
            return insight && (!chart || insight.getBoundingClientRect().top>=chart.getBoundingClientRect().bottom);
        })''')
        checks['desktop_overflow']=page.evaluate('document.documentElement.scrollWidth>innerWidth')
        capture(page,args.output/'workforce_desktop.png',1440)
        page.locator('[class*="st-key-hiring_exit_ratio"]').screenshot(path=str(args.output/'hiring_to_exit_ratio.png'))
        through=page.get_by_test_id('stSelectbox').nth(1).get_by_role('combobox')
        through.click(); through.fill('Aug 2026')
        page.get_by_role('option',name='Aug 2026',exact=True).click()
        expect(metrics.first).to_have_text('427',timeout=240000)
        rendered(page)
        checks['august_headcount']=metrics.first.inner_text()
        checks['august_ratio']=metrics.nth(5).inner_text()
        capture(page,args.output/'workforce_date_filtered.png',1440)
        through.click(); through.fill('Sep 2026')
        page.get_by_role('option',name='Sep 2026',exact=True).click()
        expect(metrics.first).to_have_text('441',timeout=240000)
        rendered(page)
        multi=page.get_by_test_id('stMultiSelect')
        multi.get_by_role('button',name='Clear all').click()
        expect(metrics).to_have_count(0,timeout=30000)
        multi.get_by_role('combobox').fill('Engineering')
        page.get_by_role('option',name='Engineering',exact=True).click()
        expect(metrics.first).to_have_text('167',timeout=240000)
        rendered(page)
        checks['engineering_headcount']=metrics.first.inner_text()
        checks['engineering_ratio']=metrics.nth(5).inner_text()
        multi.get_by_role('combobox').press('Escape')
        page.get_by_role('heading',name='Workforce & headcount',exact=True).click()
        capture(page,args.output/'workforce_department_filtered.png',1440)
        mobile=open_page(390,844)
        expect(mobile.get_by_test_id('stMetricValue').first).to_have_text('441',timeout=240000)
        expect(mobile.get_by_test_id('stPlotlyChart')).to_have_count(6,timeout=60000)
        rendered(mobile)
        charts=mobile.get_by_test_id('stPlotlyChart')
        boxes=[charts.nth(i).bounding_box() for i in range(charts.count())]
        checks['mobile_stacked']=all(boxes[i+1]['y']>boxes[i]['y'] for i in range(len(boxes)-1))
        checks['mobile_overflow']=mobile.evaluate('document.documentElement.scrollWidth>innerWidth')
        capture(mobile,args.output/'workforce_mobile.png',390)
        # A proxy-marked request must authenticate despite reaching loopback.
        restricted=open_page(1200,900,extra_http_headers={'X-Forwarded-For':'203.0.113.20'})
        field=restricted.get_by_label('Company access token',exact=True)
        expect(field).to_be_visible(timeout=60000)
        expect(restricted.get_by_test_id('stMetricValue')).to_have_count(0)
        field.fill('not-authorized'); field.press('Enter')
        expect(restricted.get_by_text('Company information is unavailable',exact=False)).to_be_visible(timeout=30000)
        expect(restricted.get_by_test_id('stMetricValue')).to_have_count(0)
        checks['proxy_requires_authentication']=True
        checks['browser_errors']=errors
        browser.close()
    assert checks['automatic_local_access'] and checks['five_questions'] and checks['no_technical_banners']
    assert checks['insights_below_charts'] and checks['mobile_stacked']
    assert not checks['desktop_overflow'] and not checks['mobile_overflow'] and not errors
    (args.output/'browser_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
    print(json.dumps(checks,indent=2))


if __name__=='__main__':
    main()
