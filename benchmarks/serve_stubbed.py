"""Start the Memora API from the current directory, with Gemini replaced by the stub."""

import sys

import uvicorn

sys.path.insert(0, ".")

try:
    import backend.core.llm as llm

    llm.GEMINI_BASE_URL = "http://127.0.0.1:8098"
except ImportError:
    pass  # The first version of Memora had no Gemini support

uvicorn.run("backend.main:app", host="127.0.0.1", port=int(sys.argv[1]), log_level="warning", access_log=False)
