import asyncio, hashlib, json, os, uuid
from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI, UploadFile, HTTPException, Header, Request
from fastapi.responses import HTMLResponse, JSONResponse
from jsonschema import validate
DATA=Path(os.getenv('DATA_DIR','local-data/meetings')); DATA.mkdir(parents=True,exist_ok=True)
SCHEMA=json.loads(Path('contracts/analysis-v1.schema.json').read_text())
TRANSCRIPT_SCHEMA=json.loads(Path('contracts/transcript-v1.schema.json').read_text())
lock=asyncio.Lock(); tasks=set()
def save(row):
    target=DATA/(row['meeting_id']+'.json'); tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps(row,ensure_ascii=False),encoding='utf-8'); tmp.replace(target)
def load(mid):
    try: mid=str(uuid.UUID(mid)); return json.loads((DATA/(mid+'.json')).read_text(encoding='utf-8'))
    except (ValueError,FileNotFoundError): raise HTTPException(404,'Встреча не найдена')
def rows(): return [json.loads(p.read_text(encoding='utf-8')) for p in DATA.glob('*.json')]
@asynccontextmanager
async def lifespan(app):
    for row in rows():
        if row['status']=='processing':
            row.update(status='error',error={'code':'interrupted','message':'Обработка прервана перезапуском. Загрузите файл повторно.','correlation_id':row['meeting_id']}); save(row)
    yield
    for task in tasks: task.cancel()
    if tasks: await asyncio.gather(*tasks,return_exceptions=True)
app=FastAPI(title='AI-анализатор встреч',version='1.0.0',lifespan=lifespan)
@app.middleware('http')
async def safe_errors(request:Request,call_next):
    response=await call_next(request); response.headers['X-Content-Type-Options']='nosniff'; return response
@app.get('/healthz')
def health(): return {'status':'ok'}
@app.get('/readyz')
async def ready():
    async with httpx.AsyncClient(timeout=3) as c:
        try:
            for env,default in [('MEDIA_URL','http://localhost:8001'),('SPEECH_URL','http://localhost:8002'),('ANALYSIS_URL','http://localhost:8003')]:
                r=await c.get(os.getenv(env,default)+'/readyz'); r.raise_for_status()
        except httpx.HTTPError: raise HTTPException(503,'Один из сервисов не готов')
    return health()
@app.get('/',response_class=HTMLResponse)
def index(): return Path('app/index.html').read_text(encoding='utf-8')
@app.get('/api/v1/meetings')
def list_meetings():
    return {'items':[{k:r[k] for k in ('meeting_id','filename','created_at','status')} for r in sorted(rows(),key=lambda r:r['created_at'],reverse=True)]}
@app.get('/api/v1/meetings/{mid}')
def get_meeting(mid:str):
    r=load(mid); return {k:v for k,v in r.items() if not k.startswith('_')}
@app.delete('/api/v1/meetings/{mid}',status_code=204)
async def delete_meeting(mid:str):
    async with lock:
        row=load(mid)
        if row['status']=='processing':
            raise HTTPException(409,'Дождитесь завершения обработки перед удалением')
        (DATA/(row['meeting_id']+'.json')).unlink()
    return None
INSTRUCTION='Составь короткий конспект встречи на русском: summary, decisions, tasks, open_questions. Только факты из транскрипта. Различай предложение и принятое решение. Если пунктов нет — пустой массив. Для каждого решения, задачи и вопроса evidence_quote — точная непустая цитата из транскрипта. Неизвестные исполнитель и срок — null. Не додумывай неразборчивую речь.'
async def process_video(path:Path,row:dict):
    try:
        async with httpx.AsyncClient(timeout=180) as c:
            with path.open('rb') as f:
                r=await c.post(os.getenv('MEDIA_URL','http://localhost:8001')+'/api/v1/extract',files={'file':(row['filename'],f)},headers={'X-Correlation-ID':row['meeting_id']})
            check(r); audio=r.content
            r=await c.post(os.getenv('SPEECH_URL','http://localhost:8002')+'/api/v1/transcribe',files={'audio':('audio.wav',audio,'audio/wav')}); check(r)
            transcript=r.json(); validate(transcript,TRANSCRIPT_SCHEMA)
            r=await c.post(os.getenv('ANALYSIS_URL','http://localhost:8003')+'/api/v1/analyze',json={'text':transcript['text'],'instruction':INSTRUCTION,'output_schema':SCHEMA}); check(r)
            analysis=r.json()['result']; validate(analysis,SCHEMA)
            normalize=lambda s:' '.join(s.split())
            for group in ('decisions','tasks','open_questions'):
                for item in analysis[group]:
                    quote=item.get('evidence_quote')
                    if not quote or normalize(quote) not in normalize(transcript['text']): raise HTTPException(422,'Не удалось подтвердить цитаты конспекта')
            row.update(status='ready',transcript=transcript,analysis=analysis,error=None); save(row)
    except Exception as e:
        message=e.detail if isinstance(e,HTTPException) else 'Ошибка обработки. Проверьте доступность сервисов и повторите загрузку.'
        row.update(status='error',error={'code':'processing_failed','message':message,'correlation_id':row['meeting_id']}); save(row)
    finally:
        path.unlink(missing_ok=True)
def check(r):
    if r.status_code!=200:
        try: message=r.json().get('detail','Сервис обработки недоступен')
        except ValueError: message='Сервис обработки недоступен'
        raise HTTPException(r.status_code,message)
@app.post('/api/v1/meetings',status_code=202)
async def upload(file:UploadFile,idempotency_key:str=Header(...,max_length=128)):
    if Path(file.filename or '').suffix.lower() not in ('.webm','.mp4'): raise HTTPException(415,'Загрузите WebM или MP4')
    async with lock:
        mid=str(uuid.uuid4()); path=DATA/(mid+'.upload'); digest=hashlib.sha256(); size=0
        try:
            with path.open('wb') as out:
                while chunk:=await file.read(1024*1024):
                    size+=len(chunk)
                    if size>200*1024*1024: raise HTTPException(413,'Файл больше 200 МБ')
                    digest.update(chunk); out.write(chunk)
            if not size: raise HTTPException(400,'Пустой файл')
            allrows=rows()
            for old in allrows:
                if old.get('_key')==idempotency_key:
                    if old.get('_hash')!=digest.hexdigest(): raise HTTPException(409,'Ключ повтора уже использован для другого файла')
                    return {'meeting_id':old['meeting_id'],'status':old['status']}
            if any(r['status']=='processing' for r in allrows): raise HTTPException(409,'Дождитесь завершения текущей записи')
            filename=(file.filename or 'Видео').replace('\\','/').split('/')[-1][:200]
            row={'meeting_id':mid,'filename':filename,'created_at':datetime.now(timezone.utc).isoformat(),'status':'processing','transcript':None,'analysis':None,'error':None,'_key':idempotency_key,'_hash':digest.hexdigest()}
            save(row); task=asyncio.create_task(process_video(path,row)); tasks.add(task); task.add_done_callback(tasks.discard)
            return {'meeting_id':mid,'status':'processing'}
        finally:
            if not any(t for t in tasks) or not (DATA/(mid+'.json')).exists(): path.unlink(missing_ok=True)
