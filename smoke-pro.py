from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route('https://**/*',lambda route:route.abort());page.set_content(Path(__file__).with_name('index.html').read_text())
    page.get_by_role('button',name='UAV analytics').click();assert page.get_by_role('button',name='Run actual model inference').is_disabled()
    page.get_by_role('button',name='Satellite compare').click();assert page.locator('#satelliteMap').count()==1;assert page.locator('#satA').count()==1
    page.get_by_role('button',name='Georeferencing').click()
    for k,v in {'surveySource':'Synthetic unit-test pair, not field validation','estLat':'13','estLon':'80','actualLat':'13','actualLon':'80.0001'}.items():page.locator('#'+k).fill(v)
    page.get_by_role('button',name='Add measured point').click();assert 'Mean target not met' in page.locator('#view').inner_text();assert page.get_by_role('button',name='Download benchmark JSON').is_enabled()
    page.get_by_role('button',name='Mission map').click();assert 'GIS road routing' in page.locator('#view').inner_text();assert not errors,errors
    browser.close()
print('Advanced offline UI smoke test passed (synthetic tests only).')
