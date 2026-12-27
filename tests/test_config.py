import os
import subprocess
import sys
import unittest
from pathlib import Path
from config import ConfigError,load_settings

class ConfigTests(unittest.TestCase):
    def test_default(self):
        c=load_settings({})
        self.assertEqual(c.base_url,'http://127.0.0.1:8080/v1')
        self.assertFalse(c.remote)
        self.assertEqual(c.headers(),{})

    def test_loopback_variants(self):
        for url in ('http://localhost:8000/v1/','http://[::1]:8000/v1'):
            with self.subTest(url=url):
                self.assertFalse(load_settings({'LOCALDIVE_BASE_URL':url}).remote)

    def test_remote_rejected_by_default(self):
        with self.assertRaises(ConfigError):
            load_settings({'LOCALDIVE_BASE_URL':'https://provider.example/v1'})

    def test_remote_http_rejected_even_with_opt_in(self):
        with self.assertRaises(ConfigError):
            load_settings({'LOCALDIVE_ALLOW_REMOTE':'1','LOCALDIVE_BASE_URL':'http://provider.example/v1'})

    def test_remote_https_explicit_opt_in(self):
        c=load_settings({'LOCALDIVE_ALLOW_REMOTE':'1','LOCALDIVE_BASE_URL':'https://provider.example/v1','LOCALDIVE_MODEL':'fixture'})
        self.assertTrue(c.remote)
        self.assertEqual(c.model,'fixture')

    def test_invalid_urls_no_secret_in_errors(self):
        for url in ('ftp://localhost/v1','http://fixture:fixture@localhost/v1',
                    'http://127.0.0.1/v1?key=fixture','http://localhost/v1#private','http://localhost:0/v1'):
            with self.subTest(url=url),self.assertRaises(ConfigError) as ctx:
                load_settings({'LOCALDIVE_BASE_URL':url})
            self.assertNotIn(url,str(ctx.exception))

    def test_api_key_never_in_repr(self):
        value='fixture-test-value'
        c=load_settings({'LOCALDIVE_API_KEY':value})
        self.assertEqual(c.headers()['Authorization'],'Bearer '+value)
        self.assertNotIn(value,repr(c))

    def test_entrypoint_configuration_only(self):
        root=Path(__file__).resolve().parents[1]
        env={k:v for k,v in os.environ.items() if not k.startswith('LOCALDIVE_')}
        result=subprocess.run([sys.executable,'-B',str(root/'localdive.py'),'--check'],
                              cwd=root,env=env,capture_output=True,text=True,encoding='utf8',timeout=5)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('配置有效',result.stdout)
        env['LOCALDIVE_BASE_URL']='https://provider.example/v1'
        bad=subprocess.run([sys.executable,'-B',str(root/'localdive.py'),'--check'],
                           cwd=root,env=env,capture_output=True,text=True,encoding='utf8',timeout=5)
        self.assertEqual(bad.returncode,2)
        self.assertNotIn(env['LOCALDIVE_BASE_URL'],bad.stderr)
