import os

# Where the cloud API lives. In Docker this is the mock-cloud service.
CLOUD_URL = os.environ.get("CLOUD_URL", "http://127.0.0.1:8100")

# Limits that protect the model and the app from a misbehaving tool (the "break it" cases).
TOOL_TIMEOUT_S = float(os.environ.get("TOOL_TIMEOUT_S", "5"))                  # whole call, not per chunk
MAX_RESPONSE_BYTES = int(os.environ.get("MAX_RESPONSE_BYTES", str(256 * 1024)))  # what we read from the cloud
MAX_TOOL_OUTPUT_CHARS = int(os.environ.get("MAX_TOOL_OUTPUT_CHARS", "12000"))    # what we show the model
