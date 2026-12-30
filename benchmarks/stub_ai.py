"""
Stand-in for the Gemini API with fixed response times.

Real AI response times change from minute to minute, which hides the effect of
our own code. With every model call taking the same time on every run, the only
thing that differs between two versions of Memora is how they use those calls.
"""

import hashlib
import json
import random
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Seconds
EMBEDDING = 0.3
QUERY_ANALYSIS = 1.0
ENTITY_EXTRACTION = 3.0
FIRST_TOKEN = 0.8
OTHER = 1.0


def fake_vector(text: str, size: int) -> list[float]:
    rng = random.Random(hashlib.md5(text.encode()).hexdigest())
    return [rng.gauss(0, 1) for _ in range(size)]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send_json({})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))

        if ":batchEmbedContents" in self.path:
            time.sleep(EMBEDDING)
            return self.send_json({"embeddings": [
                {"values": fake_vector(r["content"]["parts"][0]["text"], r["outputDimensionality"])}
                for r in body["requests"]
            ]})

        if body.get("stream"):
            time.sleep(FIRST_TOKEN)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for word in ["This ", "is ", "a ", "reply."]:
                chunk = {"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "stub",
                         "choices": [{"index": 0, "delta": {"role": "assistant", "content": word},
                                      "finish_reason": None}]}
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return None

        prompt = " ".join(m["content"] for m in body["messages"])
        if "memory retrieval" in prompt:
            time.sleep(QUERY_ANALYSIS)
            text = json.dumps({"search_memory_types": ["semantic", "episodic"], "key_entities": ["Memora"],
                               "sub_queries": [], "requires_multi_hop": False, "temporal_filter": None})
        elif "Read the text and answer" in prompt:
            time.sleep(ENTITY_EXTRACTION)
            text = json.dumps({"entities": [{"text": "Memora", "label": "product"}], "memory_type": "semantic"})
        else:
            time.sleep(OTHER)
            text = "NONE"
        return self.send_json({"id": "1", "object": "chat.completion", "created": 1, "model": "stub",
                               "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                            "finish_reason": "stop"}],
                               "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})


def serve(port: int) -> None:
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
