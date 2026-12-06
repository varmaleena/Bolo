from gateway.limits import client_address


def scope(forwarded=None, peer='169.254.1.1'):
    headers=[(b'x-forwarded-for',forwarded.encode())] if forwarded else []
    return {'client':(peer,1234),'headers':headers}


def test_local_server_ignores_forwarded_headers(monkeypatch):
    monkeypatch.delenv('K_SERVICE',raising=False)
    assert client_address(scope('8.8.8.8'))=='169.254.1.1'


def test_cloud_run_uses_rightmost_public_forwarded_address(monkeypatch):
    monkeypatch.setenv('K_SERVICE','bolo')
    # A client can prepend a spoofed value; the proxy appends the real address on the right.
    assert client_address(scope('1.1.1.1, 8.8.8.8'))=='8.8.8.8'
    assert client_address(scope('8.8.8.8, 10.0.0.5, not-an-ip'))=='8.8.8.8'
    assert client_address(scope('10.0.0.5'))=='169.254.1.1'
    assert client_address(scope())=='169.254.1.1'
