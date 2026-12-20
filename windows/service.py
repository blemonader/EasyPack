"""Appended to a generated PyInstaller entry. Bind once, only on loopback."""
import os
import sys
import threading
import secrets


def exit_with_host():
    # The WebView2 parent keeps its private stdin pipe open for our lifetime.
    sys.stdin.buffer.read(1)
    if globals().get("database") is not None:
        database.stop()
    os._exit(0)


threading.Thread(target=exit_with_host, daemon=True).start()
token = os.environ.pop("EASYPACK_SESSION")


def ready(port):
    print("EASYPACK_READY", port, flush=True)


if FRAMEWORK == "fastapi":
    import uvicorn

    async def guarded(scope, receive, send):
        if scope["type"] == "http":
            supplied = dict(scope["headers"]).get(b"x-easypack-session", b"")
            if not secrets.compare_digest(token.encode(), supplied):
                await send({"type": "http.response.start", "status": 403, "headers": []})
                return await send({"type": "http.response.body", "body": b""})
            scope["headers"] = [(k, v) for k, v in scope["headers"] if k != b"x-easypack-session"]
        await app(scope, receive, send)

    class Server(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if self.started:
                ready(self.servers[0].sockets[0].getsockname()[1])

    Server(uvicorn.Config(guarded, host="127.0.0.1", port=0, loop="asyncio",
                          http="h11", ws="none", interface="asgi3", proxy_headers=False,
                          log_level="warning")).run()
else:
    from waitress import create_server

    def guarded(environ, start_response):
        value = environ.pop("HTTP_X_EASYPACK_SESSION", "").encode()
        if not secrets.compare_digest(value, token.encode()):
            start_response("403 Forbidden", [("Content-Length", "0")])
            return [b""]
        return app(environ, start_response)

    server = create_server(guarded, host="127.0.0.1", port=0)
    ready(server.effective_port)
    server.run()
