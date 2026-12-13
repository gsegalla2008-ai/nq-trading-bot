"""Named parameterized unittest cases. Each row has an explicit behavior and oracle."""
def cases(cls, check, rows):
    for name, *args in rows:
        key = "test_"+name
        if hasattr(cls, key):
            raise ValueError(key)
        def run(self, args=args):
            check(self, *args)
        run.__name__ = key
        setattr(cls, key, run)
