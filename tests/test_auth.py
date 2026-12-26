import asyncio

import pytest

import server


def call(path, kind="http"):
    seen, sent = [], []

    async def app(scope, receive, send):
        seen.append(scope.get("path"))

    async def send(message):
        sent.append(message)

    mw = server.SecretPathAuthMiddleware(app, "s3cret")
    asyncio.run(mw({"type": kind, "path": path}, None, send))
    return seen, sent


@pytest.mark.parametrize("path, forwarded", [("/mcp/s3cret", "/mcp"), ("/mcp/s3cret/x", "/mcp/x")])
def test_valid_token(path, forwarded):
    assert call(path)[0] == [forwarded]


@pytest.mark.parametrize("path", ["/", "/mcp", "/mcp/wrong", "/mcp/é", "/other/s3cret"])
def test_invalid_token(path):
    seen, sent = call(path)
    assert seen == []
    assert sent[0]["status"] == 401


def test_websocket_is_closed():
    assert call("/mcp/s3cret", "websocket")[0] == []


def test_empty_token_rejected():
    with pytest.raises(ValueError):
        server.SecretPathAuthMiddleware(None, "")
