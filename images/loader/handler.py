"""First loader. There is no load logic yet, so every message fails."""


def handler(event, context=None):
    raise RuntimeError("the loader is not implemented yet")


if __name__ == "__main__":
    handler({}, None)
