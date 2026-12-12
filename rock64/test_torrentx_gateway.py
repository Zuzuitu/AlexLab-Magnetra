"""Offline contract tests. No real source or credentials."""
import io
import json
import unittest
import http.client
import threading
from urllib.error import HTTPError
from email.message import Message
from urllib.parse import urlsplit, parse_qs

import magnetra_gateway as hub
from torrentx_gateway import TorrentXBackend

SECRET = "x" * 64
HUB = "h" * 64
QUERY = "Ubuntu 24.04"

class Response(io.BytesIO):
    status = 200
    def __init__(self, payload):
        super().__init__(json.dumps(payload).encode())
        self.headers = {"content-type": "application/json"}

class Opener:
    def __init__(self, error=None):
        self.calls = []
        self.error = error
    def open(self, request, timeout):
        self.calls.append(request)
        if self.error:
            raise self.error
        return Response({"engine":"TorrentX","source":"btdig","query":QUERY,
                         "status":"ok","count":1,"results":[{"fixture":True}]})

class Tests(unittest.TestCase):
    def test_fixed_loopback_and_single_call(self):
        opener = Opener()
        backend = TorrentXBackend(SECRET, opener)
        status, body, retry = backend.fetch(QUERY)
        self.assertEqual(status, 200)
        self.assertIsNone(retry)
        self.assertEqual(len(opener.calls),1)
        request = opener.calls[0]
        self.assertEqual(urlsplit(request.full_url).netloc,"127.0.0.1:9696")
        self.assertEqual(parse_qs(urlsplit(request.full_url).query),{"q":[QUERY]})
        self.assertEqual(request.get_header("Authorization"),"Bearer "+SECRET)
    def test_rate_limit_preserves_scope(self):
        headers = Message()
        headers["Retry-After"] = "120"
        for error in ("LOCAL_COOLDOWN", "SOURCE_RATE_LIMIT"):
            exc = HTTPError("http://127.0.0.1:9696/api/search",429,"limited",headers,
                            io.BytesIO(json.dumps({"error":error}).encode()))
            opener = Opener(exc)
            status, body, retry = TorrentXBackend(SECRET,opener).fetch(QUERY)
            self.assertEqual((status,json.loads(body),retry),(429,{"error":error},"120"))
            self.assertEqual(len(opener.calls),1)
    def test_gateway_auth_and_opt_in(self):
        opener=Opener()
        backend=TorrentXBackend(SECRET,opener)
        for enabled in (False,True):
            server=hub.LimitedHTTPServer(("127.0.0.1",0),hub.handler_class(HUB,None,torrentx=backend if enabled else None))
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                def get(path, auth=True):
                    c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)
                    try:
                        c.request("GET",path,headers={"Authorization":"Bearer "+HUB} if auth else {})
                        r=c.getresponse()
                        r.read()
                        return r.status
                    finally:
                        c.close()
                path="/v1/torrentx/search?q=Ubuntu+24.04"
                self.assertEqual(get(path,False),401)
                self.assertEqual(get(path),200 if enabled else 503)
                self.assertEqual(get(path+"&q=other"),400 if enabled else 503)
                self.assertEqual(get(path+"&url=https://other.invalid"),400 if enabled else 503)
                self.assertEqual(get("/v1/torrentx/proxy?url=https://other.invalid"),404)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)
        self.assertEqual(len(opener.calls),1)
