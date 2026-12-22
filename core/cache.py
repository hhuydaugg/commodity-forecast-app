"""Nhớ kết quả hàm trong một khoảng thời gian."""

import time
from collections import defaultdict
from functools import wraps
from threading import Lock


def ttl_cache(seconds: int, maxsize: int = 32):
    """Như lru_cache nhưng có hạn. Hàm ném lỗi thì không nhớ; hai lượt gọi giống nhau thì lượt sau chờ lượt trước."""
    def wrap(fn):
        store, locks = {}, defaultdict(Lock)

        @wraps(fn)
        def call(*args, **kwargs):
            key = repr((args, sorted(kwargs.items())))
            with locks[key]:
                hit = store.get(key)
                if hit and time.monotonic() - hit[0] < seconds:
                    return hit[1]
                value = fn(*args, **kwargs)
                store[key] = (time.monotonic(), value)
                while len(store) > maxsize:
                    store.pop(next(iter(store)), None)
                return value

        call.clear = store.clear
        return call
    return wrap
