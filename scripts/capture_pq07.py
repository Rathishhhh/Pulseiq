"""Authenticated PQ-07 desktop/mobile acceptance using the existing Edge tooling."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8526')
    parser.add_argument('--expected',type=Path,default=Path('data/logs/pq07/independent.json'))
    parser.add_argument('--output',type=Path,default=Path('data/logs/pq07/browser'))
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    assert urlparse(args.url).hostname in ('127.0.0.1','localhost')
    expected=json.loads(args.expected.read_text(encoding='utf-8'))['selections']['default']['product']['totals']
    wanted=[f"{expected['exits']:,}",f"{Decimal(expected['rate']):.4f}%",f"{expected['voluntary']:,}"]
    token=Path('data/remediation/owner_token.txt').read_text().strip()
    checks={};errors=[]
    def ready(page,count=7):
        expect(page.get_by_test_id('stPlotlyChart')).to_have_count(count,timeout=600000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=600000)
    def enter(page):
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(args.url,timeout=60000)
        page.goto(page.get_by_role('link',name='Attrition Analytics',exact=True).get_attribute('href'),timeout=60000)
        field=page.get_by_label('Company access token',exact=True)
        expect(field).to_be_visible(timeout=60000)
        if 'invalid_token_withheld' not in checks:
            field.fill('not-authorized');field.press('Enter')
            expect(page.get_by_text('Company attrition information is unavailable for this request.',exact=True)).to_be_visible(timeout=60000)
            assert page.get_by_test_id('stMetricValue').count()==0
            checks['invalid_token_withheld']=True
        field.fill(token);field.press('Enter');ready(page)
    def specs(page):
        return page.get_by_test_id('stPlotlyChart').evaluate_all('''nodes=>nodes.map(node=>{
            const plot=node.querySelector('.js-plotly-plot');
            const labels=[...node.querySelectorAll('.barlayer text.bartext')].filter(t=>t.textContent.trim()&&t.getBoundingClientRect().width>0);
            const collisions=[];
            for(let i=0;i<labels.length;i++)for(let j=i+1;j<labels.length;j++){
                const a=labels[i].getBoundingClientRect(),b=labels[j].getBoundingClientRect();
                if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>2&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2)collisions.push([labels[i].textContent,labels[j].textContent]);
            }
            return {width:node.getBoundingClientRect().width,collisions,
                traces:plot.data.map(t=>({type:t.type,orientation:t.orientation,x:t.x,y:t.y,hovertemplate:t.hovertemplate,text:t.text,connectgaps:t.connectgaps}))};
        })''')
    def capture(page,name,width):
        page.set_viewport_size(dict(width=width,height=1000 if width>500 else 844));page.wait_for_timeout(800)
        height=page.get_by_test_id('stMain').evaluate('(e)=>e.scrollHeight')+80
        page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(500)
        page.get_by_test_id('stMain').evaluate('(e)=>e.scrollTop=0')
        page.screenshot(path=str(args.output/(name+'.png')),full_page=True,
            mask=[page.get_by_label('Company access token',exact=True)],mask_color='#E7E9ED')
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        print('Desktop company acceptance',flush=True)
        page=browser.new_page(viewport=dict(width=1440,height=1100));enter(page)
        checks['desktop_metrics']=page.get_by_test_id('stMetricValue').all_text_contents();assert checks['desktop_metrics']==wanted
        assert page.get_by_role('heading',name='Predicted, not certain',exact=True).count()==1
        assert page.get_by_text('Historical prediction snapshot: September 30, 2026',exact=False).count()==1
        checks['findings']=page.locator('[data-testid=stMarkdownContainer]').all_text_contents()
        checks['findings']=[v for v in checks['findings'] if v.startswith(('1. ','2. ','3. '))]
        assert len(checks['findings'])==3
        checks['desktop_charts']=specs(page);assert len(checks['desktop_charts'])==7
        checks['historical_risk']=checks['desktop_charts'][6]['traces'][0]
        assert len(checks['historical_risk']['x'])==3
        assert all(not c['collisions'] for c in checks['desktop_charts'])
        assert all(c['traces'] and all(t['hovertemplate'] for t in c['traces']) for c in checks['desktop_charts'])
        assert all(checks['desktop_charts'][i]['traces'][0]['orientation']=='h' for i in (2,3,4))
        checks['desktop_overflow']=page.evaluate('document.documentElement.scrollWidth>innerWidth');assert not checks['desktop_overflow']
        page.get_by_text('Monthly values and availability',exact=True).click()
        expect(page.get_by_test_id('stDataFrame')).to_have_count(1)
        page.get_by_text('Monthly values and availability',exact=True).click()
        capture(page,'attrition_desktop',1440)
        page.screenshot(path=str(args.output/'overview_desktop.png'),clip=dict(x=0,y=0,width=1440,height=1100),
            mask=[page.get_by_label('Company access token',exact=True)],mask_color='#E7E9ED')
        risk_box=page.get_by_role('heading',name='Predicted, not certain',exact=True).bounding_box()
        page.screenshot(path=str(args.output/'prediction_section.png'),clip=dict(x=0,y=max(0,risk_box['y']-30),width=1440,
            height=min(1000,page.viewport_size['height']-max(0,risk_box['y']-30))),
            mask=[page.get_by_label('Company access token',exact=True)],mask_color='#E7E9ED')
        print('Department and date filters',flush=True)
        multi=page.get_by_test_id('stMultiSelect');multi.get_by_role('button',name='Clear all').click()
        expect(page.get_by_test_id('stMetricValue')).to_have_count(0,timeout=60000)
        checks['empty_selection_withheld']=True
        multi.get_by_role('combobox').fill('Engineering');page.get_by_role('option',name='Engineering',exact=True).click()
        multi.get_by_role('combobox').press('Escape')
        expect(page.get_by_test_id('stMetricValue')).to_have_count(3,timeout=600000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=600000)
        checks['engineering_metrics']=page.get_by_test_id('stMetricValue').all_text_contents()
        box=page.get_by_test_id('stSelectbox').nth(0).get_by_role('combobox')
        box.click();box.fill('Jan 2026');page.get_by_role('option',name='Jan 2026',exact=True).click()
        expect(page.get_by_test_id('stMetricValue').nth(0)).to_have_text('16',timeout=600000)
        checks['engineering_2026_metrics']=page.get_by_test_id('stMetricValue').all_text_contents()
        assert checks['engineering_2026_metrics'][0]=='16'
        multi.get_by_role('button',name='Clear all').click()
        expect(page.get_by_test_id('stMetricValue')).to_have_count(0,timeout=60000)
        multi.get_by_role('combobox').fill('Marketing');page.get_by_role('option',name='Marketing',exact=True).click()
        multi.get_by_role('combobox').press('Escape')
        expect(page.get_by_test_id('stMetricValue')).to_have_count(3,timeout=600000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=600000)
        checks['marketing_zero_metrics']=page.get_by_test_id('stMetricValue').all_text_contents()
        assert checks['marketing_zero_metrics']==['0','0.0000%','0']
        zero_chart=page.get_by_test_id('stPlotlyChart').last
        assert zero_chart.evaluate("node=>node.querySelector('.js-plotly-plot').data.every(t=>t.y.every(v=>v===0))")
        print('Mobile company acceptance',flush=True)
        mobile=browser.new_page(viewport=dict(width=390,height=844));enter(mobile)
        checks['mobile_metrics']=mobile.get_by_test_id('stMetricValue').all_text_contents();assert checks['mobile_metrics']==wanted
        checks['mobile_charts']=specs(mobile);assert len(checks['mobile_charts'])==7
        assert all(not c['collisions'] for c in checks['mobile_charts'])
        boxes=[mobile.get_by_test_id('stPlotlyChart').nth(i).bounding_box() for i in range(7)]
        checks['mobile_stacking']=all(boxes[i+1]['y']>boxes[i]['y'] for i in range(6));assert checks['mobile_stacking']
        checks['mobile_overflow']=mobile.evaluate('document.documentElement.scrollWidth>innerWidth');assert not checks['mobile_overflow']
        capture(mobile,'attrition_mobile',390)
        mobile.get_by_test_id('stPlotlyChart').nth(2).screenshot(path=str(args.output/'department_mobile.png'))
        mobile.get_by_test_id('stPlotlyChart').nth(6).screenshot(path=str(args.output/'risk_mobile.png'))
        checks['prediction_heading']=True;checks['browser_errors']=errors;assert not errors
        browser.close()
    (args.output/'checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in checks.items() if not k.endswith('charts')},indent=2),flush=True)


if __name__=='__main__':main()
