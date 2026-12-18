import hashlib,json,sys,tempfile,threading,unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from http.server import ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tools'))
from torrent_dataset import encode
from api.torrents import inspect_torrent,strict_bencode
from api.server import make_handler,openapi
from models.selector import features,predict,recommend

def tiny_seed(path_name=b'file.bin'):
    payload=b'abc';info={b'name':b'demo',b'files':[{b'length':3,b'path':[path_name]}],
                           b'piece length':16384,b'pieces':hashlib.sha1(payload).digest()}
    return encode({b'announce':b'http://127.0.0.1:49199/announce',b'info':info})

class SeedTests(unittest.TestCase):
    def test_hash_and_tail_length(self):
        raw=tiny_seed()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'input.torrent';path.write_bytes(raw);meta=inspect_torrent(path)
            self.assertEqual((meta['file_count'],meta['total_bytes'],meta['piece_count']),(1,3,1))
            self.assertEqual(meta['files'][0]['offset'],0)
            self.assertTrue(meta['raw_info_preserved'])
            self.assertTrue(meta['native_http_tracker_supported'])
    def test_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            for name in [b'..',b'../escape',b'C:\\escape',b'a\x00b',b'/root']:
                path=Path(d)/'input.torrent';path.write_bytes(tiny_seed(name))
                with self.assertRaises(ValueError):inspect_torrent(path)
    def test_strict_encoding(self):
        for value in [b'd4:infod1:ai01eee',b'd4:infod1:ai-0eee',b'd4:infod1:ai1e1:ai2eee',
                      b'd4:infod1:bi1e1:ai2eee',b'1:aextra',b'd4:info999:ae']:
            with self.assertRaises(ValueError):strict_bencode(value)

class ModelTests(unittest.TestCase):
    def test_unknown_profile_falls_back(self):
        r=recommend('download','unseen-network')
        self.assertTrue(r['fallback']);self.assertEqual(r['policy'],'epsilon')
    def test_untrained_falls_back(self):
        with tempfile.TemporaryDirectory() as d:self.assertTrue(recommend('download','uniform',d)['fallback'])
    def test_exported_matrix_orientation(self):
        model={'input_mean':[0,0],'input_scale':[1,1],'output_mean':3,'output_scale':2,
               'members':[{'layers':[{'weight':[[1,2],[3,4]],'bias':[0,0]},
                                     {'weight':[[1],[2]],'bias':[0]}]}]}
        self.assertEqual(predict(model,[1,2])[0],57)
    def test_features_use_only_declared_context(self):
        self.assertEqual(len(features(4,4,1,'uniform')),6)
        self.assertEqual(features(4,4,1,'upload'),features(4,4,1,'uniform'))

class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(Path(cls.temp.name)))
        cls.url='http://127.0.0.1:'+str(cls.server.server_port)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.temp.cleanup()
    def call(self,path,data=None,mime='application/json'):
        request=Request(self.url+path,data=data,headers={'Content-Type':mime})
        with urlopen(request,timeout=5) as response:return response.status,json.load(response)
    def test_health(self):self.assertEqual(self.call('/api/health')[1]['status'],'ok')
    def test_upload_and_lookup(self):
        status,meta=self.call('/api/torrents',tiny_seed(),'application/x-bittorrent')
        self.assertEqual(status,201)
        self.assertEqual(self.call('/api/torrents/'+meta['id'])[1]['info_hash'],meta['info_hash'])
        self.assertTrue(any(r['id']==meta['id'] for r in self.call('/api/torrents')[1]))
    def test_bad_upload_does_not_create_seed(self):
        with self.assertRaises(HTTPError) as context:self.call('/api/torrents',b'garbage','application/x-bittorrent')
        self.assertEqual(context.exception.code,400)
    def test_invalid_identifier(self):
        with self.assertRaises(HTTPError) as context:self.call('/api/downloads',b'{"torrent_id":"../file"}')
        self.assertEqual(context.exception.code,400)
    def test_invalid_experiment(self):
        with self.assertRaises(HTTPError) as context:self.call('/api/experiments',b'{"kind":"arbitrary-shell"}')
        self.assertEqual(context.exception.code,400)
    def test_openapi(self):
        schema=self.call('/api/openapi.json')[1]
        self.assertEqual(schema['openapi'],'3.0.3');self.assertIn('/api/torrents',schema['paths'])
    def test_unknown_route(self):
        with self.assertRaises(HTTPError) as context:self.call('/api/not-a-route')
        self.assertEqual(context.exception.code,404)

if __name__=='__main__':unittest.main(verbosity=2)
