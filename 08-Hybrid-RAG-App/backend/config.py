
import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Load environment variables from project .env
load_dotenv(PROJECT_ROOT / ".env")
DATA_DIR = Path(
    os.getenv("DATA_DIR", str(PROJECT_ROOT / "data"))
).resolve()

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB per PDF

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini")
EMBEDDING_MODEL = "text-embedding-3-small"
VECTOR_TOP_K = 5

NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")
