import os
import secrets
from dotenv import load_dotenv

load_dotenv()
MODE = os.getenv("LLM_MODE", "mock")
if MODE not in {"live", "mock"}:
    raise ValueError("LLM_MODE must be mock or live")
os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "FALSE"
if MODE == "live":
    if not os.getenv("GEMINI_MODEL"):
        os.environ["GEMINI_MODEL"] = "gemini-3.8-flash"
    if not os.getenv("GEMINI_EMBEDDING_MODEL"):
        os.environ["GEMINI_EMBEDDING_MODEL"] = "gemini-embedding-2"
os.environ["ANONYMIZED_TELEMETRY"] = "FALSE"
EXPORT_METRICS = os.getenv("LANGSMITH_TRACING", "false").lower() == "true"
# Never trace raw state, document text or tool arguments automatically.
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["LANGSMITH_TRACING"] = "false"
STORE = os.getenv("CHROMA_PERSIST_DIRECTORY", "./data/chroma")
DATABASE = os.getenv("DATABASE_URL", "sqlite:///./data/fintrust.db")
CHECKPOINT = os.getenv("CHECKPOINT_PATH", "./data/graph.db")
SECRET = os.getenv("JWT_SECRET_KEY") or secrets.token_urlsafe(48)
MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
if len(SECRET) < 32 or not 1 <= MINUTES <= 1440:
    raise ValueError("Invalid signing configuration")
