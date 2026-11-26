import os
from pathlib import Path
from dotenv import load_dotenv
import certifi



load_dotenv()

os.environ.setdefault("SSL_CERT_FILE", certifi.where())

BASE_DIR = Path(__file__).resolve().parent

DATA_PATH = BASE_DIR / "data" / "schemes.json"

FAISS_INDEX_PATH = BASE_DIR / "storage" / "faiss_index"

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

OPENAI_MODEL = os.getenv(
    "OPENAI_MODEL",
    "gpt-4.1-mini"
)

EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL",
    "text-embedding-3-small"
)

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150
TOP_K = 5

NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")
# Conversation Memory Configuration
MAX_HISTORY = 5

# Question Rewriting Configuration
REWRITE_MODEL = OPENAI_MODEL
# Guardrail Configuration
MAX_QUESTION_LENGTH = 1000
# --------------------------------------------------
# DeepEval Configuration
# --------------------------------------------------

EVALUATION_MODEL = OPENAI_MODEL

ANSWER_RELEVANCY_THRESHOLD = 0.80

FAITHFULNESS_THRESHOLD = 0.85

CONTEXTUAL_RELEVANCY_THRESHOLD = 0.70

EVALUATION_DATA_PATH = (
    BASE_DIR / "data" / "evaluation_questions.json"
)

EVALUATION_RESULTS_PATH = (
    BASE_DIR / "evaluation_results.json"
)