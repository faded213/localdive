import asyncio
import json
import os
import unittest
from unittest.mock import patch
import httpx
from PIL import Image
import engine as E
from config import load_settings

def sse(messages,*,end=True):
    raw=''.join('data: '+json.dumps(m)+'\n\n' for m in messages)
    if end:raw+='data: [DONE]\n\n'
    return httpx.Response(200,content=raw.encode())

def choice(content=None,finish=None):
    return {'choices':[{'delta':{} if content is None else {'content':content},'finish_reason':finish}]}

class ParserTests(unittest.TestCase):
    def test_right_click_and_enter(self):
        self.assertEqual(E.parse('{"action":"right_click","x":500,"y":400}')['action'],'right_click')
        self.assertEqual(E.parse('{"action":"click","button":"right","x":500,"y":400}')['action'],'right_click')
        self.assertEqual(E.parse('{"action":"key","text":"Return"}')['text'],'enter')

    def test_invalid_actions_fail_closed(self):
        cases={'{"action":"click","action":"right_click","x":1,"y":1}':'duplicate',
               '{"action":"right_click","button":"left","x":1,"y":1}':'button',
               '{"action":"click","x":1,"y":1001}':'coordinate',
               '{"action":"key","text":"alt+f4"}':'key',
               '{"action":"launch"}':'action_unsupported',
               'prefix {"action":"done"}':'json'}
        for raw,reason in cases.items():
            with self.subTest(reason=reason),self.assertRaises(E.InvalidReply) as exc:
                E.parse(raw)
            self.assertEqual(exc.exception.reason,reason)

    def test_invalidated_revision_cannot_commit(self):
        g=E.Gate()
        old=g.rev
        called=[]
        new=g.interrupt()
        self.assertFalse(g.commit(old,lambda:called.append('old')))
        self.assertTrue(g.commit(new,lambda:called.append('new')))
        self.assertEqual(called,['new'])

class ModelTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_selection(self):
        def handler(req):
            self.assertEqual(req.url.path,'/v1/models')
            return httpx.Response(200,json={'data':[{'id':'alpha'},{'id':'beta'}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            with self.assertRaises(E.ServiceSelectionError):
                await E.discover(c,load_settings({}))
            self.assertEqual(await E.discover(c,load_settings({'LOCALDIVE_MODEL':'beta'})),'beta')
            with self.assertRaises(E.ServiceSelectionError):
                await E.discover(c,load_settings({'LOCALDIVE_MODEL':'missing'}))

    async def test_vision_plan_and_explicit_safe_format_downgrade(self):
        posts=[]
        action='{"action":"right_click","x":500,"y":500}'
        def handler(req):
            self.assertEqual(req.url.host,'127.0.0.1')
            self.assertEqual(req.headers.get('Authorization'),'Bearer fixture-test-value')
            if req.url.path.endswith('/models'):
                return httpx.Response(200,json={'data':[{'id':'fixture-vision'}]})
            self.assertEqual(req.url.path,'/v1/chat/completions')
            payload=json.loads(req.content);posts.append(payload)
            self.assertEqual(payload['model'],'fixture-vision')
            self.assertEqual(payload['reasoning_effort'],'none')
            self.assertTrue(payload['messages'][1]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,'))
            if len(posts)==1:
                return httpx.Response(400,json={'error':{'message':'response_format json_schema unsupported'}})
            if len(posts)==2:
                return httpx.Response(422,json={'error':{'message':'response_format json_object unsupported'}})
            return sse([choice(action[:12]),choice(action[12:]),choice(finish='stop')])
        real=httpx.AsyncClient
        def client(*args,**kw):
            self.assertFalse(kw['trust_env'])
            self.assertFalse(kw['follow_redirects'])
            return real(*args,transport=httpx.MockTransport(handler),**kw)
        env={'LOCALDIVE_MODEL':'fixture-vision','LOCALDIVE_API_KEY':'fixture-test-value','LOCALDIVE_REASONING_EFFORT':'none'}
        with patch.dict(os.environ,env,clear=True),patch.object(E.httpx,'AsyncClient',client):
            ans=await E.plan(Image.new('RGB',(16,16),'white'),['synthetic test'])
        self.assertEqual(ans['action'],'right_click')
        self.assertEqual([p.get('response_format',{}).get('type') for p in posts],['json_schema','json_object',None])

    async def test_incomplete_stream_rejected_without_reissue(self):
        posts=[]
        def handler(req):
            if req.url.path.endswith('/models'):return httpx.Response(200,json={'data':[{'id':'fixture'}]})
            posts.append(1)
            return sse([choice('{"action":"done"}'),choice(finish='stop')],end=False)
        real=httpx.AsyncClient
        with patch.dict(os.environ,{},clear=True),patch.object(E.httpx,'AsyncClient',lambda *a,**kw:real(*a,transport=httpx.MockTransport(handler),**kw)):
            with self.assertRaises(E.InvalidReply) as err:
                await E.plan(Image.new('RGB',(1,1)),['synthetic test'])
        self.assertEqual(err.exception.reason,'truncated')
        self.assertEqual(posts,[1])

    async def test_unrelated_http_error_is_not_retried(self):
        posts=[]
        def handler(req):
            if req.url.path.endswith('/models'):return httpx.Response(200,json={'data':[{'id':'fixture'}]})
            posts.append(1);return httpx.Response(400,json={'error':{'message':'another error'}})
        real=httpx.AsyncClient
        with patch.dict(os.environ,{},clear=True),patch.object(E.httpx,'AsyncClient',lambda *a,**kw:real(*a,transport=httpx.MockTransport(handler),**kw)):
            with self.assertRaises(httpx.HTTPStatusError):await E.plan(Image.new('RGB',(1,1)),['synthetic test'])
        self.assertEqual(posts,[1])
