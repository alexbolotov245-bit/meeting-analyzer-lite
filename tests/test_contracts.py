import json
from pathlib import Path
from fastapi.testclient import TestClient
from jsonschema import validate
from services.media.main import app as media
from services.analysis.main import app as analysis
from services.speech.main import app as speech

def test_media_rejects_wrong_type():
    r=TestClient(media).post('/api/v1/extract',files={'file':('x.txt',b'bad')})
    assert r.status_code==415

def test_media_rejects_corrupt_video():
    r=TestClient(media).post('/api/v1/extract',files={'file':('x.webm',b'bad')})
    assert r.status_code==400

def test_speech_rejects_invalid_wav(monkeypatch):
    monkeypatch.setenv('OPENROUTER_API_KEY','test')
    r=TestClient(speech).post('/api/v1/transcribe',files={'audio':('x.wav',b'bad')})
    assert r.status_code==422

def test_analysis_rejects_remote_reference(monkeypatch):
    monkeypatch.setenv('OPENROUTER_API_KEY','test')
    r=TestClient(analysis).post('/api/v1/analyze',json={'text':'text','instruction':'analyze','output_schema':{'$ref':'https://example.com/schema'}})
    assert r.status_code==422

def test_transcript_contract():
    validate({'schema_version':'1.0','text':'РџСЂРѕРІРµСЂРєР°','language':'ru','model':'test'},json.loads(Path('contracts/transcript-v1.schema.json').read_text()))

def test_analysis_contract():
    validate({'summary':'РџСЂРѕРІРµСЂРєР°','decisions':[],'tasks':[],'open_questions':[]},json.loads(Path('contracts/analysis-v1.schema.json').read_text()))


def test_history_survives_restart_and_recovers_interrupted(tmp_path,monkeypatch):
    from app import main
    monkeypatch.setattr(main,'DATA',tmp_path)
    mid='00000000-0000-0000-0000-000000000001'
    main.save({'meeting_id':mid,'filename':'test.webm','created_at':'2026-12-13T00:00:00Z','status':'processing','transcript':None,'analysis':None,'error':None})
    with TestClient(main.app) as client:
        result=client.get('/api/v1/meetings/'+mid).json()
        assert result['status']=='error'
        assert result['error']['code']=='interrupted'
        assert len(client.get('/api/v1/meetings').json()['items'])==1
    with TestClient(main.app) as client:
        assert client.get('/api/v1/meetings/'+mid).json()['status']=='error'

def test_traversal_is_not_a_meeting(tmp_path,monkeypatch):
    from app import main
    monkeypatch.setattr(main,'DATA',tmp_path)
    with TestClient(main.app) as client:
        assert client.get('/api/v1/meetings/not-a-uuid').status_code==404


def test_analysis_handles_null_content(monkeypatch):
    import services.analysis.main as module
    monkeypatch.setenv('OPENROUTER_API_KEY','test')
    class Response:
        status_code=200
        def json(self): return {'choices':[{'message':{'content':None},'finish_reason':'stop'}]}
    class FakeClient:
        def __init__(self,**kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
        async def post(self,*args,**kwargs): return Response()
    monkeypatch.setattr(module.httpx,'AsyncClient',FakeClient)
    r=TestClient(module.app).post('/api/v1/analyze',json={'text':'Тест','instruction':'Анализ','output_schema':{'type':'object'}})
    assert r.status_code==422
    assert 'пустой' in r.json()['detail']


def test_delete_removes_completed_meeting(tmp_path,monkeypatch):
    from app import main
    monkeypatch.setattr(main,'DATA',tmp_path)
    mid='00000000-0000-0000-0000-000000000002'
    with TestClient(main.app) as client:
        main.save({'meeting_id':mid,'filename':'test.mp4','created_at':'2026-12-13','status':'ready','transcript':{'text':'private'},'analysis':{},'error':None})
        assert client.delete('/api/v1/meetings/'+mid).status_code==204
        assert not (tmp_path/(mid+'.json')).exists()
        assert client.get('/api/v1/meetings/'+mid).status_code==404
        assert client.get('/api/v1/meetings').json()['items']==[]

def test_delete_refuses_active_processing(tmp_path,monkeypatch):
    from app import main
    monkeypatch.setattr(main,'DATA',tmp_path)
    mid='00000000-0000-0000-0000-000000000003'
    with TestClient(main.app) as client:
        main.save({'meeting_id':mid,'status':'processing'})
        assert client.delete('/api/v1/meetings/'+mid).status_code==409
        assert (tmp_path/(mid+'.json')).exists()
