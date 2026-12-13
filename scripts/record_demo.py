from pathlib import Path
import json, time, subprocess, os
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'local-data'/'demo'; OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(channel="msedge",headless=True)
    context=browser.new_context(viewport={'width':1366,'height':900},record_video_dir=str(OUT),record_video_size={'width':1366,'height':900},locale='ru-RU')
    page=context.new_page(); errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://localhost:8088'); page.wait_for_timeout(2500)
    with page.expect_response(lambda r:'/api/v1/meetings' in r.url and r.request.method=='POST') as accepted:
        page.locator('#file').set_input_files(str(ROOT/'local-data'/'test-videos'/'telemost-02.mp4'))
    response=accepted.value; assert response.status==202
    mid=response.json()['meeting_id']
    deadline=time.monotonic()+150
    while time.monotonic()<deadline:
        row=context.request.get('http://localhost:8088/api/v1/meetings/'+mid).json()
        if row['status']!='processing': break
        page.wait_for_timeout(1500)
    assert row['status']=='ready',row.get('error')
    page.wait_for_timeout(3500); page.locator('#result').scroll_into_view_if_needed()
    page.screenshot(path=str(OUT/'result.png'),full_page=True)
    page.get_by_text('🎙️ Расшифровка',exact=True).click(); page.locator('#result details').last.scroll_into_view_if_needed(); page.wait_for_timeout(4500)
    page.reload(); page.wait_for_timeout(2000)
    page.locator('.meeting').filter(has_text='telemost-02.mp4').first.click(); page.wait_for_timeout(3500)
    page.screenshot(path=str(OUT/'after-refresh.png'),full_page=True)
    assert page.locator('#result').get_by_text('📝 Саммари встречи',exact=True).is_visible()
    assert not errors,errors
    video=page.video; context.close(); path=Path(video.path()); browser.close()
    target=OUT/'homework-demo.webm'; path.replace(target)
    ff=Path(os.environ['LOCALAPPDATA'])/'Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin/ffmpeg.exe'
    subprocess.run([str(ff),'-v','error','-y','-i',str(target),'-c:v','libx264','-preset','fast','-crf','23','-pix_fmt','yuv420p','-movflags','+faststart',str(OUT/'homework-demo.mp4')],check=True)
    (OUT/'demo-check.json').write_text(json.dumps({'upload_status':202,'final_status':row['status'],'refresh_verified':True,'browser_errors':errors},indent=2))
    print('DEMO_SUCCESS',str(OUT/'homework-demo.mp4'))
