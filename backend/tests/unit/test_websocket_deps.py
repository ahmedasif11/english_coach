"""Runtime WebSocket stack must include a protocol implementation for Uvicorn."""


def test_websockets_package_importable() -> None:
    import websockets  # noqa: F401


def test_uvicorn_has_websocket_implementation() -> None:
    from uvicorn.protocols.websockets.websockets_impl import WebSocketProtocol

    assert WebSocketProtocol is not None