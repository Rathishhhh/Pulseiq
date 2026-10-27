"""Real authenticated company acceptance, data labels and both requested scopes."""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8526')
    parser.add_argument('--output',type=Path,default=Path('data/logs/pq06_final/visual'))
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    from urllib.parse import urlparse
    assert urlparse(args.url).hostname in ('127.0.0.1','localhost')
    token=Path('data/remediation/owner_token.txt').read_text().strip()
    errors=[];checks={};periods={}
    def ready(page):
        try:
            expect(page.get_by_test_id('stPlotlyChart')).to_have_count(8,timeout=60000)
        except AssertionError:
            print('Attendance render diagnostics:',page.get_by_test_id('stMain').inner_text()[:3000],flush=True)
            raise
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=240000)
    def enter(page):
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(args.url,timeout=60000)
        href=page.get_by_role('link',name='Attendance & leave trends').get_attribute('href')
        page.goto(href,timeout=60000)
        rerun=page.get_by_role('button',name='Rerun',exact=True)
        if rerun.count():rerun.click()
        field=page.get_by_label('Company access token',exact=True)
        expect(field).to_be_visible(timeout=60000)
        if 'invalid_token_withheld' not in checks:
            field.fill('not-authorized');field.press('Enter')
            expect(page.get_by_text('Attendance information is unavailable for this request.',exact=False)).to_be_visible(timeout=60000)
            assert page.get_by_test_id('stMetricValue').count()==0
            checks['invalid_token_withheld']=True
        field.fill(token);field.press('Enter')
        ready(page)
        periods[page]=['Jan 2026','Sep 2026']
    def specs(page):
        return page.get_by_test_id('stPlotlyChart').evaluate_all('''nodes=>nodes.map(node=>{
            const el=node.querySelector('.js-plotly-plot');
            const labels=[...node.querySelectorAll('.scatterlayer .textpoint text,.barlayer text.bartext')]
                .filter(x=>x.textContent.trim()&&x.getBoundingClientRect().width>0)
                .map(x=>({text:x.textContent,box:x.getBoundingClientRect().toJSON()}));
            const collisions=[];
            for(let i=0;i<labels.length;i++)for(let j=i+1;j<labels.length;j++){
                const a=labels[i].box,b=labels[j].box;
                if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>2&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2)
                    collisions.push([labels[i].text,labels[j].text]);
            }
            return {width:node.getBoundingClientRect().width,plot_width:el._fullLayout.width,
                y_tickformat:el._fullLayout.yaxis.tickformat,
                traces:el.data.map(t=>({type:t.type,name:t.name,orientation:t.orientation,x:t.x,y:t.y,text:t.text,connectgaps:t.connectgaps})),
                visible_labels:labels.map(x=>x.text),collisions};
        })''')
    def capture(page,name,width):
        page.set_viewport_size(dict(width=width,height=1100 if width>500 else 844))
        page.wait_for_timeout(800)
        height=page.get_by_test_id('stMain').evaluate('(e)=>e.scrollHeight')+80
        page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(500)
        page.get_by_test_id('stMain').evaluate('(e)=>e.scrollTop=0')
        page.screenshot(path=str(args.output/(name+'.png')),full_page=True,
            mask=[page.get_by_label('Company access token',exact=True)])
    def department(page,name):
        multi=page.get_by_test_id('stMultiSelect')
        multi.get_by_role('button',name='Clear all').click()
        expect(page.get_by_test_id('stMetricValue')).to_have_count(0,timeout=60000)
        multi.get_by_role('combobox').fill(name)
        page.get_by_role('option',name=name,exact=True).click()
        multi.get_by_role('combobox').press('Escape');ready(page)
    def month(page,index,value):
        box=page.get_by_test_id('stSelectbox').nth(index).get_by_role('combobox')
        box.click();box.fill(value);page.get_by_role('option',name=value,exact=True).click()
        periods[page][index]=value
        expect(page.get_by_text(f'Selected period: {periods[page][0]} – {periods[page][1]}',exact=False)).to_be_visible(timeout=60000)
        ready(page)
    with sync_playwright() as p:
        print('Launching Edge',flush=True)
        browser=p.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        print('Opening authenticated desktop',flush=True)
        page=browser.new_page(viewport=dict(width=1440,height=1100));enter(page)
        expected=['93.9104%','4,918','7.1404%']
        checks['desktop_metrics']=page.get_by_test_id('stMetricValue').all_text_contents()
        assert checks['desktop_metrics'][:3]==expected
        assert checks['desktop_metrics'][3]!='Unavailable' and checks['desktop_metrics'][4]=='3,855'
        checks['desktop_metric_labels']=page.get_by_test_id('stMetricLabel').all_text_contents()
        assert 'Sep 2026' in checks['desktop_metric_labels'][2]
        assert 'Recorded overtime' in checks['desktop_metric_labels'][3]
        assert any(name in checks['desktop_metric_labels'][3] for name in
            ['Engineering','Product & Design','Data & AI','Sales','Marketing','Customer Support',
             'Human Resources','Finance & Accounts','Operations & IT','Other departments'])
        assert page.get_by_text('not the selected-period company total.',exact=False).count()==1
        assert page.get_by_text('not a total for the selected period or company.',exact=False).count()==1
        checks['global_gate_separate']=page.get_by_text(
            'PQ-06 attendance & leave source checks passed',exact=False).count()==1 and page.get_by_text(
            'Separately, the overall company-quality gate remains BLOCK — 13 PASS / 0 FAIL / 1 NOT_EVALUATED',
            exact=False).count()==1
        assert checks['global_gate_separate']
        checks['desktop_charts']=specs(page)
        assert len(checks['desktop_charts'])==8
        assert all(c['visible_labels'] for c in checks['desktop_charts'])
        assert all(not c['collisions'] for c in checks['desktop_charts'])
        assert checks['desktop_charts'][4]['traces'][0]['orientation']=='h'
        checks['late_rate_axis']=checks['desktop_charts'][3]['y_tickformat']
        checks['late_rate_trace_names']=[t['name'] for t in checks['desktop_charts'][3]['traces']]
        checks['late_rate_gaps']=checks['desktop_charts'][3]['traces'][0]['y']
        assert checks['late_rate_axis']=='.2%'
        assert checks['late_rate_trace_names']==['Late-arrival rate','Privacy restricted','Source / calculation unavailable']
        assert checks['desktop_charts'][3]['traces'][0]['connectgaps'] is False
        assert any(v is None for v in checks['late_rate_gaps'])
        checks['three_insights']=page.get_by_text('percentage points versus',exact=False).count()==3
        assert checks['three_insights']
        checks['holiday_calendar']=page.get_by_role('heading',name='Monthly calendar context',exact=True).count()==1
        assert checks['holiday_calendar']
        checks['safe_overtime_observations']=any(any(v is not None for v in t.get('y',[])) for t in checks['desktop_charts'][5]['traces'])
        assert checks['safe_overtime_observations']
        checks['desktop_overflow']=page.evaluate('document.documentElement.scrollWidth>innerWidth')
        assert not checks['desktop_overflow']
        capture(page,'company_desktop',1440)
        print('Checking Customer Support April 2025',flush=True)
        department(page,'Customer Support');month(page,0,'Apr 2025');month(page,1,'Apr 2025')
        expect(page.get_by_test_id('stMetricValue').nth(0)).to_have_text('95.2012%',timeout=60000)
        checks['support_metrics']=page.get_by_test_id('stMetricValue').all_text_contents()
        assert checks['support_metrics'][:4]==['95.2012%','51','5.5375%','239.0']
        checks['support_charts']=specs(page)
        capture(page,'support_april_2025',1440)
        print('Checking Engineering January-August 2026',flush=True)
        department(page,'Engineering');month(page,1,'Aug 2026');month(page,0,'Jan 2026')
        expect(page.get_by_test_id('stMetricValue').nth(4)).to_have_text('1,131',timeout=60000)
        checks['engineering_january_august_metrics']=page.get_by_test_id('stMetricValue').all_text_contents()
        capture(page,'engineering_january_august_2026',1440)
        print('Checking phone layout',flush=True)
        mobile=browser.new_page(viewport=dict(width=390,height=844));enter(mobile)
        checks['mobile_metrics']=mobile.get_by_test_id('stMetricValue').all_text_contents()
        assert checks['mobile_metrics'][:3]==expected
        assert checks['mobile_metrics'][3]!='Unavailable' and checks['mobile_metrics'][4]=='3,855'
        checks['mobile_charts']=specs(mobile)
        capture(mobile,'company_mobile',390)
        (args.output/'checks_partial.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
        assert all(c['visible_labels'] for c in checks['mobile_charts'])
        assert all(not c['collisions'] for c in checks['mobile_charts'])
        boxes=[mobile.get_by_test_id('stPlotlyChart').nth(i).bounding_box() for i in range(8)]
        checks['mobile_stacking']=all(boxes[i+1]['y']>boxes[i]['y'] for i in range(7))
        checks['mobile_overflow']=mobile.evaluate('document.documentElement.scrollWidth>innerWidth')
        metric_boxes=mobile.get_by_test_id('stMetric').evaluate_all('(nodes)=>nodes.map(n=>n.getBoundingClientRect().toJSON())')
        checks['mobile_kpi_two_column_grid']=(
            len(metric_boxes)==5 and metric_boxes[0]['x']==metric_boxes[2]['x']
            and metric_boxes[1]['x']==metric_boxes[3]['x']
            and metric_boxes[0]['x']!=metric_boxes[1]['x'])
        assert checks['mobile_stacking'] and not checks['mobile_overflow'] and checks['mobile_kpi_two_column_grid']
        capture(mobile,'company_mobile',390)
        mobile.get_by_test_id('stPlotlyChart').nth(4).screenshot(path=str(args.output/'department_late_mobile.png'))
        mobile.get_by_test_id('stPlotlyChart').nth(5).screenshot(path=str(args.output/'overtime_mobile.png'))
        print('Checking long date selection on phone',flush=True)
        month(mobile,0,'Apr 2025')
        checks['long_period_charts']=specs(mobile)
        (args.output/'checks_partial.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
        assert all(c['visible_labels'] and not c['collisions'] for c in checks['long_period_charts'])
        checks['long_period_metrics']=mobile.get_by_test_id('stMetricValue').all_text_contents()
        capture(mobile,'all_18_months_mobile',390)
        checks['browser_errors']=errors
        assert not errors
        browser.close()
    (args.output/'checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in checks.items() if not k.endswith('charts')},indent=2),flush=True)


if __name__=='__main__':main()
