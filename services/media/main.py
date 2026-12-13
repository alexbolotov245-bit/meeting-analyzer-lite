import asyncio, json, tempfile
from pathlib import Path
from fastapi import FastAPI, UploadFile, HTTPException
from fastapi.responses import Response
app=FastAPI(title="MS-001 Media Extractor",version="1.0.0")
@app.get('/healthz')
@app.get('/readyz')
def health(): return {"status":"ok"}
@app.post('/api/v1/extract',responses={200:{"content":{"audio/wav":{}}}})
async def extract(file:UploadFile):
    suffix=Path(file.filename or '').suffix.lower()
    if suffix not in ('.webm','.mp4'): raise HTTPException(415,'Поддерживаются WebM и MP4')
    with tempfile.TemporaryDirectory() as tmp:
        source=Path(tmp)/('input'+suffix); target=Path(tmp)/'audio.wav'
        size=0
        with source.open('wb') as out:
            while chunk:=await file.read(1024*1024):
                size+=len(chunk)
                if size>200*1024*1024: raise HTTPException(413,'Файл больше 200 МБ')
                out.write(chunk)
        try:
            p=await asyncio.create_subprocess_exec('ffprobe','-v','error','-show_format','-show_streams','-of','json',str(source),stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
            stdout,_=await asyncio.wait_for(p.communicate(),30)
            if p.returncode: raise ValueError()
            meta=json.loads(stdout)
            if not any(s['codec_type']=='audio' for s in meta['streams']): raise HTTPException(422,'В видео нет аудиодорожки')
            duration=float(meta['format'].get('duration',0))
            if duration>300.5: raise HTTPException(413,'Максимальная длительность — 5 минут')
            p=await asyncio.create_subprocess_exec('ffmpeg','-nostdin','-v','error','-i',str(source),'-map','0:a:0','-vn','-t','301','-ac','1','-ar','16000','-c:a','pcm_s16le',str(target),stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
            await asyncio.wait_for(p.wait(),60)
            if p.returncode or not target.exists(): raise ValueError()
            return Response(target.read_bytes(),media_type='audio/wav')
        except asyncio.TimeoutError:
            if p.returncode is None: p.kill(); await p.wait()
            raise HTTPException(504,'Превышено время извлечения аудио')
        except (ValueError,KeyError): raise HTTPException(400,'Повреждённый или неподдерживаемый видеофайл')
