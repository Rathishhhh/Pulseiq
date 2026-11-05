"""Actual authenticated browser acceptance for PQ-14, each theme separately."""
import argparse
import csv
import json
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--url',default='http://127.0.0.1:8534')
    parser.add_argument('--theme',choices=['light','dark'],default='light');args=parser.parse_args()
    assert urlparse(args.url).hostname in ('127.0.0.1','localhost')
    out=Path('docs/evidence/pq14')/args.theme;out.mkdir(parents=True,exist_ok=True)
    checks={};errors=[]
    product=json.loads(Path('data/logs/pq14/product.json').read_text(encoding='utf-8'))

    def ready(page,count=2):
        expect(page.get_by_test_id('stPlotlyChart')).to_have_count(count,timeout=180000)
        page.wait_for_function("()=>document.querySelector('[data-testid=stApp]')?.getAttribute('data-test-script-state')!=='running'",timeout=180000)
        expect(page.get_by_test_id('stException')).to_have_count(0)
        page.wait_for_function("()=>[...document.querySelectorAll('[data-testid=stPlotlyChart]')].every(n=>n.querySelector('.js-plotly-plot')?.data?.length)",timeout=60000)

    def enter(page):
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
        page.goto(args.url,timeout=60000)
        link=page.get_by_role('link',name='AI Signals',exact=True);expect(link).to_be_attached(timeout=60000)
        if page.viewport_size['width']<600:page.get_by_test_id('stExpandSidebarButton').click()
        link.click()
        if page.viewport_size['width']<600 and page.get_by_test_id('stSidebarCollapseButton').is_visible():
            page.get_by_test_id('stSidebarCollapseButton').get_by_role('button').click()
        ready(page)

    def specs(page):
        return page.get_by_test_id('stPlotlyChart').evaluate_all('''ns=>ns.map(n=>{
            const p=n.querySelector('.js-plotly-plot'),b=n.getBoundingClientRect();return {
            traces:p.data.map(t=>({name:t.name,x:Array.from(t.x),y:Array.from(t.y),fill:t.fill,hover:t.hovertemplate})),
            y_range:Array.from(p._fullLayout.yaxis.range),
            clipped:[...n.querySelectorAll('.ytick text,.xtick text')].filter(e=>{let r=e.getBoundingClientRect();return r.width>0&&(r.left<b.left-2||r.right>b.right+2)}).map(e=>e.textContent)}})''')

    def check(page):
        actual=page.get_by_test_id('stMetricValue').all_text_contents()
        assert actual==['405','INR 31,421,239.07'],actual
        body=page.locator('body').inner_text()
        assert body.count('AI-generated, for human review')>=3
        assert '0 comparable known actuals' in body and '12% cannot be judged alone' in body
        assert 'EMP-' not in body and 'PF_NOT_DEDUCTED' not in body and 'Gross Below Expected' not in body
        s=specs(page)
        verification=json.loads(Path('docs/evidence/pq14/verification.json').read_text())
        expected=[float(r['exposure']) for r in verification['anomaly_groups'] if r['exposure'] is not None]
        assert s[0]['traces'][0]['x']==expected
        assert s[1]['traces'][1]['fill']=='tonexty'
        bounds=[float(r['value']) for r in product['actuals'] if r['value'] is not None]
        bounds += [float(r[k]) for r in product['errors'] for k in ('forecast','lower','upper') if r[k] is not None]
        padding=max((max(bounds)-min(bounds))*.15,1)
        expected_range=[min(bounds)-padding,max(bounds)+padding]
        assert all(abs(a-b)<1e-8 for a,b in zip(s[1]['y_range'],expected_range)),s[1]['y_range']
        assert s[1]['traces'][-1]['y']==[float(r['forecast']) for r in product['errors']],s[1]['traces'][-1]['y']
        assert all(t['hover'] for chart in s for t in chart['traces'])
        assert all(not chart['clipped'] for chart in s),s
        assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
        assert not page.get_by_test_id('stMetricValue').evaluate_all('ns=>ns.some(n=>n.scrollWidth>n.clientWidth+2)')
        background=page.get_by_test_id('stApp').evaluate('e=>getComputedStyle(e).backgroundColor')
        assert background==('rgb(14, 17, 23)' if args.theme=='dark' else 'rgb(245, 246, 248)'),background
        contrasts=page.locator('.st-key-pq14_page h3,.st-key-pq14_page [data-testid="stCaptionContainer"] p,.st-key-pq14_page [data-testid="stMetricValue"],.st-key-pq14_page [data-testid="stAlert"] p').evaluate_all('''ns=>ns.map(n=>{
            const rgb=s=>(s.match(/[\\d.]+/g)||[]).map(Number);
            const lum=a=>a.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
            let bg=[255,255,255],opacity=1;
            for(let a=n;a;a=a.parentElement){let s=getComputedStyle(a),b=rgb(s.backgroundColor);opacity*=Number(s.opacity);if(b.length>=3&&(b.length<4||b[3]===1)){bg=b;break;}}
            const fg=rgb(getComputedStyle(n).color).slice(0,3).map((v,i)=>v*opacity+bg[i]*(1-opacity));
            let l=[lum(fg),lum(bg)].sort((a,b)=>b-a);return(l[0]+.05)/(l[1]+.05)})''')
        assert min(contrasts)>=4.5,contrasts
        return dict(kpis=actual,charts=s,overflow=False,background=background,minimum_text_contrast=min(contrasts))

    def capture(page,name):
        old=page.viewport_size
        page.set_viewport_size(dict(width=old['width'],height=page.get_by_test_id('stMain').evaluate('e=>e.scrollHeight')+100))
        page.wait_for_timeout(500);page.get_by_test_id('stMain').evaluate('e=>e.scrollTop=0')
        page.screenshot(path=str(out/name),full_page=True);page.set_viewport_size(old)

    def select(page,label,value):
        box=page.get_by_label(label,exact=True);box.click();box.fill(value)
        page.get_by_role('option',name=value,exact=True).click()
        page.wait_for_timeout(400);ready(page)

    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,channel='chrome')
        page=browser.new_page(viewport=dict(width=1440,height=1000));enter(page)
        checks['desktop']=check(page);capture(page,'ai_signals_desktop.png')
        chart=page.get_by_test_id('stPlotlyChart').first;chart.scroll_into_view_if_needed()
        chart.locator('.barlayer .point path').first.hover(force=True)
        expect(chart.locator('.hoverlayer')).to_contain_text('INR 19,432,986.26')
        checks['hover_verified']=True
        with page.expect_download() as pending:page.get_by_role('button',name='Download forecast error table').click()
        path=out/'forecast_errors_download.csv';pending.value.save_as(str(path))
        with path.open(encoding='utf-8',newline='') as f:download=list(csv.DictReader(f))
        assert len(download)==6 and all(r['Status']=='AWAITING_ACTUAL' and r['Actual']=='' and r['APE %']=='' for r in download)
        checks['export']=dict(rows=len(download),missing_errors_blank=True)
        page.get_by_test_id('stDataFrame').last.screenshot(path=str(out/'forecast_error_table.png'))
        select(page,'Forecast display start','Dec 2026')
        s=specs(page);assert len(s[1]['traces'][-1]['y'])==4
        assert page.get_by_test_id('stMetricValue').all_text_contents()==['405','INR 31,421,239.07']
        checks['forecast_filter']=dict(periods=4,anomalies_unchanged=True)
        select(page,'Forecast display start','Jan 2026')
        select(page,'Forecast metric','Monthly attrition rate')
        expect(page.get_by_text('Monthly attrition rate · Whole company · %',exact=False)).to_be_visible()
        assert specs(page)[1]['traces'][-1]['y']!=checks['desktop']['charts'][1]['traces'][-1]['y']
        checks['metric_filter']=dict(changed_forecast=True)
        capture(page,'ai_signals_attrition_rate.png')
        select(page,'Forecast metric','Month-end headcount')
        select(page,'Forecast scope','Engineering')
        assert specs(page)[1]['traces'][-1]['y']!=checks['desktop']['charts'][1]['traces'][-1]['y']
        checks['department_filter']=dict(scope='Engineering',changed_forecast=True)
        capture(page,'ai_signals_engineering.png')
        # Remove all whole historical blocks using the real multiselect control.
        page.get_by_role('button',name='Clear all').click();page.wait_for_timeout(500);ready(page,1)
        assert page.get_by_test_id('stMetricValue').first.inner_text()=='0'
        expect(page.get_by_text('No historical anomaly categories selected.',exact=False)).to_be_visible()
        checks['empty_categories']=dict(no_empty_chart=True,flagged=0)
        mobile=browser.new_page(viewport=dict(width=390,height=844));enter(mobile)
        checks['mobile']=check(mobile);capture(mobile,'ai_signals_mobile.png')
        assert errors==[],errors
        checks['browser_errors']=errors
        (out/'browser_checks.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
        browser.close()
    print(json.dumps(dict(theme=args.theme,status='PASS',checks=list(checks))))


if __name__=='__main__':main()
