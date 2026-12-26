class StreamingResponse:
    def __init__(self, content, media_type: str = "", headers: dict | None = None) -> None:
        self.content, self.media_type, self.headers = content, media_type, headers or {}
