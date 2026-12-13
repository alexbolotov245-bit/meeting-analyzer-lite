import os, base64, httpx, wave, io
from fastapi import FastAPI, UploadFile, HTTPException
app=FastAPI(title="MS-002 Speech to Text",version="1.0.0")
@app.get('/healthz')
def health(): return {"status":"ok"}
@app.get('/readyz')
def ready():
    if not os.getenv('OPENROUTER_API_KEY'): raise HTTPException(503,'Не настроен ключ OpenRouter')
    return health()
@app.post('/api/v1/transcribe')
async def transcribe(audio:UploadFile):
    ready(); data=await audio.read(12*1024*1024+1)
    if len(data)>12*1024*1024: raise HTTPException(413,'Аудио слишком большое')
    try:
        with wave.open(io.BytesIO(data)) as w:
            if w.getframerate()!=16000 or w.getnchannels()!=1 or w.getsampwidth()!=2: raise ValueError()
    except Exception: raise HTTPException(422,'Ожидается WAV PCM16 16 кГц моно')
    model='openai/whisper-large-v3-turbo'
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            r=await client.post('https://openrouter.ai/api/v1/audio/transcriptions',headers={'Authorization':'Bearer '+os.environ['OPENROUTER_API_KEY']},json={'model':model,'input_audio':{'data':base64.b64encode(data).decode(),'format':'wav'},'language':'ru'})
        if r.status_code!=200: raise HTTPException(503,'OpenRouter отклонил распознавание; проверьте ключ и баланс')
        text=r.json().get('text')
        if not isinstance(text,str) or not text.strip(): raise HTTPException(422,'Речь не распознана')
        return {'schema_version':'1.0','text':text.strip(),'language':'ru','model':model}
    except httpx.TimeoutException: raise HTTPException(504,'Истекло время распознавания')
    except httpx.RequestError: raise HTTPException(503,'Нет связи с OpenRouter')
