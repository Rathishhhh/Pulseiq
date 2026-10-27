"""Local-only real browser acceptance; company denial and signed synthetic mode."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse, urljoin

from playwright.sync_api import sync_playwright, expect


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8516')
    parser.add_argument('--output',type=Path,default=Path('data/logs/pq06/browser'))
    parser.add_argument('--company-scoped',action='store_true',help='Verify corrected authenticated company review as well as synthetic mode')
    args=parser.parse_args()
    if urlparse(args.url).hostname not in {'localhost','127.0.0.1','::1'}:
        raise ValueError('Browser verification requires loopback')
    args.output.mkdir(parents=True,exist_ok=True)
    checks={};errors=[]
    def ready(page):
        expect(page.get_by_test_id('stPlotlyChart')).to_have_count(8,timeout=240000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=240000)
    def screenshot(page,name,width):
        height=page.get_by_test_id('stMain').evaluate('(el)=>el.scrollHeight')+80
        page.set_viewport_size(dict(width=width,height=height))
        page.get_by_test_id('stMain').evaluate('(el)=>el.scrollTop=0')
        page.screenshot(path=str(args.output/name),full_page=True,
            mask=[page.get_by_label('Company access token',exact=True)])
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        page=browser.new_page(viewport=dict(width=1440,height=1100))
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(args.url)
        navigation=page.get_by_role('link',name='Attendance & leave trends')
        page_url=urljoin(args.url,navigation.get_attribute('href'))
        navigation.click()
        expect(page.get_by_role('heading',name='Attendance & leave trends',exact=True)).to_be_visible(timeout=60000)
        expect(page.get_by_test_id('stMetricValue')).to_have_count(0)
        field=page.get_by_label('Company access token',exact=True)
        expect(field).to_be_visible(timeout=60000)
        field.fill('not-authorized');field.press('Enter')
        expect(page.get_by_text('Attendance information is unavailable for this request.',exact=False)).to_be_visible(timeout=60000)
        checks['invalid_token_withheld']=page.get_by_test_id('stMetricValue').count()==0
        token=Path('data/remediation/owner_token.txt').read_text().strip()
        field.fill(token);field.press('Enter')
        if args.company_scoped:
            ready(page)
            expect(page.get_by_text('Overall company gate: BLOCK',exact=False)).to_be_visible(timeout=60000)
            checks['company_scoped_gate_visible']=True
            checks['company_metrics']=page.get_by_test_id('stMetricValue').all_text_contents()
            assert checks['company_metrics'][0]!='Unavailable'
            checks['company_findings']=page.get_by_text('percentage points versus',exact=False).all_text_contents()
            assert len(checks['company_findings'])==3
            checks['company_desktop_overflow']=page.evaluate('document.documentElement.scrollWidth>innerWidth')
            assert not checks['company_desktop_overflow']
            screenshot(page,'company_desktop.png',1440)
            company_mobile=browser.new_page(viewport=dict(width=390,height=844))
            company_mobile.on('pageerror',lambda e:errors.append(str(e)))
            company_mobile.goto(page_url)
            company_field=company_mobile.get_by_label('Company access token',exact=True)
            company_field.fill(token);company_field.press('Enter');ready(company_mobile)
            checks['company_mobile_metrics']=company_mobile.get_by_test_id('stMetricValue').all_text_contents()
            boxes=[company_mobile.get_by_test_id('stPlotlyChart').nth(i).bounding_box() for i in range(8)]
            checks['company_mobile_stacked']=all(boxes[i+1]['y']>boxes[i]['y'] for i in range(7))
            checks['company_mobile_overflow']=company_mobile.evaluate('document.documentElement.scrollWidth>innerWidth')
            assert checks['company_mobile_stacked'] and not checks['company_mobile_overflow']
            screenshot(company_mobile,'company_mobile.png',390)
            multi=page.get_by_test_id('stMultiSelect')
            multi.get_by_role('button',name='Clear all').click()
            expect(page.get_by_test_id('stMetricValue')).to_have_count(0,timeout=60000)
            multi.get_by_role('combobox').fill('Engineering')
            page.get_by_role('option',name='Engineering',exact=True).click()
            multi.get_by_role('combobox').press('Escape');ready(page)
            checks['company_department_metrics']=page.get_by_test_id('stMetricValue').all_text_contents()
            assert checks['company_department_metrics']!=checks['company_metrics']
            through=page.get_by_test_id('stSelectbox').nth(1).get_by_role('combobox')
            through.click();through.fill('Aug 2026');page.get_by_role('option',name='Aug 2026',exact=True).click()
            expect(page.get_by_text('Selected period: Jan 2026 – Aug 2026',exact=False)).to_be_visible(timeout=60000)
            ready(page)
            checks['company_filtered_findings']=page.get_by_text('percentage points versus',exact=False).all_text_contents()
            assert checks['company_filtered_findings']!=checks['company_findings']
            screenshot(page,'company_filtered.png',1440)
        else:
            expect(page.get_by_text('Company reporting verification is older than 24 hours.',exact=False)).to_be_visible(timeout=60000)
            checks['stale_company_withheld']=page.get_by_test_id('stMetricValue').count()==0 and page.get_by_test_id('stPlotlyChart').count()==0
            screenshot(page,'company_blocked.png',1440)
        # Dataset switches preserve compatible filter keys. Use a new session
        # so synthetic default checks start from their documented defaults.
        page=browser.new_page(viewport=dict(width=1440,height=1100))
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(page_url)
        page.get_by_text('Synthetic Demonstration',exact=True).click()
        ready(page)
        metrics=page.get_by_test_id('stMetricValue')
        checks['default_metrics']=metrics.all_text_contents()
        assert len(checks['default_metrics'])==5 and 'Unavailable' not in checks['default_metrics']
        checks['synthetic_label']=page.get_by_text('SYNTHETIC DEMONSTRATION | Generated controlled data',exact=False).count()==1
        checks['three_findings']=page.get_by_text('percentage points versus',exact=False).count()==3
        checks['regional_limitation']=page.get_by_text('Regional holiday applicability is not available',exact=False).count()==1
        checks['calendar_table']=page.get_by_role('heading',name='Monthly calendar context',exact=True).count()==1
        checks['holiday_markers']=page.get_by_test_id('stPlotlyChart').first.locator('.legendtext',has_text='Company-calendar holiday').count()==1
        checks['calendar_strip_separate']=page.get_by_test_id('stPlotlyChart').first.locator('.js-plotly-plot').evaluate('''el=>{
            const a=el._fullLayout.yaxis, c=el._fullLayout.yaxis2;
            return !!c && c.domain[1] < a.domain[0] && el.data[1].yaxis==='y2';
        }''')
        assert checks['calendar_strip_separate'], 'Calendar markers must not share the attendance value axis'
        checks['long_weekend_label']=page.get_by_text('Source-supported long weekends:',exact=False).count()==1
        checks['desktop_overflow']=page.evaluate('document.documentElement.scrollWidth>innerWidth')
        screenshot(page,'attendance_desktop.png',1440)
        page.get_by_test_id('stPlotlyChart').first.screenshot(path=str(args.output/'calendar_strip.png'))
        page.locator('[class*="st-key-pq06_kpi_overtime_hours"]').screenshot(path=str(args.output/'overtime_kpi.png'))
        multi=page.get_by_test_id('stMultiSelect')
        multi.get_by_role('button',name='Clear all').click()
        expect(page.get_by_test_id('stMetricValue')).to_have_count(0,timeout=60000)
        multi.get_by_role('combobox').fill('Engineering')
        page.get_by_role('option',name='Engineering',exact=True).click()
        multi.get_by_role('combobox').press('Escape')
        expect(metrics.nth(4)).not_to_have_text(checks['default_metrics'][4],timeout=60000)
        ready(page)
        checks['department_metrics']=metrics.all_text_contents()
        assert checks['department_metrics']!=checks['default_metrics']
        through=page.get_by_test_id('stSelectbox').nth(1).get_by_role('combobox')
        through.click();through.fill('Aug 2026')
        page.get_by_role('option',name='Aug 2026',exact=True).click()
        expect(page.get_by_text('Selected period: Jan 2026 – Aug 2026',exact=False)).to_be_visible(timeout=60000)
        expect(metrics.nth(4)).not_to_have_text(checks['department_metrics'][4],timeout=60000)
        ready(page)
        checks['date_metrics']=metrics.all_text_contents()
        assert checks['date_metrics']!=checks['department_metrics']
        screenshot(page,'attendance_filtered.png',1440)
        # Return to the full period, then test the insufficient-history state.
        through.click();through.fill('Sep 2026')
        page.get_by_role('option',name='Sep 2026',exact=True).click()
        expect(page.get_by_text('Selected period: Jan 2026 – Sep 2026',exact=False)).to_be_visible(timeout=60000)
        ready(page)
        start=page.get_by_test_id('stSelectbox').nth(0).get_by_role('combobox')
        start.click();start.fill('Sep 2026')
        page.get_by_role('option',name='Sep 2026',exact=True).click()
        expect(page.get_by_text('0 comparable findings',exact=False)).to_be_visible(timeout=60000)
        ready(page)
        checks['insufficient_history']=page.get_by_text('0 comparable findings',exact=False).count()==1
        # A new mobile session uses the same signed cached resource, not a UI fixture.
        mobile=browser.new_page(viewport=dict(width=390,height=844))
        mobile.on('pageerror',lambda e:errors.append(str(e)))
        mobile.goto(page_url)
        mobile.get_by_text('Synthetic Demonstration',exact=True).click();ready(mobile)
        boxes=[mobile.get_by_test_id('stPlotlyChart').nth(i).bounding_box() for i in range(8)]
        checks['mobile_stacked']=all(boxes[i+1]['y']>boxes[i]['y'] for i in range(7))
        checks['mobile_overflow']=mobile.evaluate('document.documentElement.scrollWidth>innerWidth')
        checks['mobile_metrics']=mobile.get_by_test_id('stMetricValue').all_text_contents()
        screenshot(mobile,'attendance_mobile.png',390)
        page.get_by_role('link',name='Data & definitions').click()
        expect(page.get_by_role('heading',name='Attendance & leave methodology',exact=True)).to_be_visible(timeout=60000)
        expect(page.get_by_text('Regional holiday applicability is not available',exact=False)).to_be_visible(timeout=60000)
        checks['central_methodology']=True
        screenshot(page,'methodology.png',1440)
        checks['browser_errors']=errors
        browser.close()
    assert all(checks[k] for k in ['invalid_token_withheld','synthetic_label','three_findings',
        'regional_limitation','calendar_table','holiday_markers','long_weekend_label','insufficient_history','mobile_stacked','central_methodology'])
    assert not checks['desktop_overflow'] and not checks['mobile_overflow'] and not errors
    (args.output/'browser_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
    print(json.dumps(checks,indent=2))


if __name__=='__main__':
    main()
