import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from ostermill.providers import ResponsesProvider, CodexProvider, ProviderError

class Response:
    def __init__(self,value):self.value=value
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def read(self):return json.dumps(self.value).encode()

class ProviderTests(unittest.TestCase):
    @patch.dict('os.environ',{'OPENAI_API_KEY':'test-only-not-a-real-key'})
    def test_responses_request_and_parse(self):
        value={'status':'completed','model':'test-model','id':'response-test','usage':{'input_tokens':12},
               'output':[{'type':'message','content':[{'type':'output_text','text':'{"action":"hold"}'}]}]}
        with patch('ostermill.providers.request.urlopen',return_value=Response(value)) as call:
            result,meta=ResponsesProvider('test-model').infer({'retrieved_records':[]})
        req=call.call_args.args[0];body=json.loads(req.data)
        self.assertEqual(req.full_url,'https://api.openai.com/v1/responses')
        self.assertFalse(body['store']);self.assertEqual(body['text']['format']['type'],'json_schema')
        self.assertTrue(body['text']['format']['strict']);self.assertEqual(body['max_output_tokens'],1400)
        self.assertEqual(result['action'],'hold');self.assertEqual(meta['reported_model'],'test-model')
        self.assertEqual(meta['usage']['input_tokens'],12)
    @patch.dict('os.environ',{'OPENAI_API_KEY':'test-only-not-a-real-key'})
    def test_incomplete_and_refusal_fail(self):
        for response in [{'status':'incomplete'}, {'status':'completed','output':[{'type':'message','content':[{'type':'refusal','refusal':'no'}]}]}]:
            with patch('ostermill.providers.request.urlopen',return_value=Response(response)):
                with self.assertRaises(ProviderError):ResponsesProvider('test-model').infer({})
    @patch.dict('os.environ',{},clear=True)
    def test_missing_api_key_fails_before_request(self):
        with self.assertRaises(ProviderError):ResponsesProvider('test-model')
    def test_codex_no_tool_execution_and_usage(self):
        def child(args,**kw):
            if args[1]=='--version':return subprocess.CompletedProcess(args,0,'codex-cli test','')
            self.assertIn('--ignore-user-config',args);self.assertIn('--ephemeral',args)
            self.assertEqual(args[args.index('--sandbox')+1],'read-only')
            self.assertIn('shell_tool',args);self.assertIn('apps',args);self.assertIn('hooks',args)
            self.assertNotIn('expected_action',kw['input'])
            Path(args[args.index('--output-last-message')+1]).write_text('{"action":"hold"}')
            return subprocess.CompletedProcess(args,0,json.dumps({'type':'turn.completed','usage':{'input_tokens':2}}),'')
        with patch('ostermill.providers.shutil.which',return_value='/mock/codex'),patch('ostermill.providers.subprocess.run',side_effect=child):
            result,meta=CodexProvider('test-model').infer({'retrieved_records':[]})
        self.assertEqual(result['action'],'hold');self.assertEqual(meta['usage']['input_tokens'],2)
    def test_codex_unexpected_tool_is_not_accepted(self):
        def child(args,**kw):
            if args[1]=='--version':return subprocess.CompletedProcess(args,0,'codex-cli test','')
            event={'type':'item.completed','item':{'type':'command_execution','command':'anything'}}
            return subprocess.CompletedProcess(args,0,json.dumps(event),'')
        with patch('ostermill.providers.shutil.which',return_value='/mock/codex'),patch('ostermill.providers.subprocess.run',side_effect=child):
            with self.assertRaises(ProviderError):CodexProvider('test-model').infer({})
    def test_timeout_does_not_retry(self):
        def child(args,**kw):
            if args[1]=='--version':return subprocess.CompletedProcess(args,0,'codex-cli test','')
            raise subprocess.TimeoutExpired(args,85)
        with patch('ostermill.providers.shutil.which',return_value='/mock/codex'),patch('ostermill.providers.subprocess.run',side_effect=child) as calls:
            with self.assertRaises(ProviderError):CodexProvider('test-model').infer({})
            self.assertEqual(calls.call_count,2) # one version query, one inference

if __name__=='__main__':unittest.main()
