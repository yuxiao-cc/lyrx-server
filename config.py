"""
LyrX Server Configuration
"""

# Server settings
HOST = "0.0.0.0"
PORT = 8000
DEBUG = True

# Cache settings
CACHE_TTL = 86400  # 24 hours in seconds
CACHE_MAX_SIZE = 1000

# Match score threshold for auto-accept
AUTO_MATCH_THRESHOLD = 0.60

# Default source priority
DEFAULT_SOURCE_PRIORITY = ["QQMusic", "Netease", "Kugou", "Lrclib"]

# Request timeout (seconds)
REQUEST_TIMEOUT = 10.0

# User-Agent for requests
USER_AGENT = "LyrX-Server/1.0 (Python)"
