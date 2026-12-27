from threading import local

import requests


_worker = local()


def get(url, **kwargs):
    # Each worker reuses its own connections without sharing a mutable Session.
    if not hasattr(_worker, "session"):
        _worker.session = requests.Session()
    return _worker.session.get(url, **kwargs)
