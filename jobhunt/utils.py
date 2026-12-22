import html
import re
from datetime import datetime, timezone
from typing import Optional


def html_to_text(s: str) -> str:
    """Job boards often send HTML (sometimes HTML-escaped twice). Turn it into plain text."""
    if not s:
        return ""
    s = html.unescape(html.unescape(s))
    s = re.sub(r"(?i)<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", s)
    s = re.sub(r"(?i)<\s*li[^>]*>", "\n- ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[ \t\xa0]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    return s.strip()


def parse_date(v) -> Optional[datetime]:
    """Accepts ISO strings or epoch milliseconds. Returns a UTC datetime or None."""
    if v in (None, ""):
        return None
    try:
        if isinstance(v, (int, float)):
            return datetime.fromtimestamp(v / 1000, tz=timezone.utc)
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError, OSError):
        return None


def iso(v) -> Optional[str]:
    d = parse_date(v)
    return d.isoformat(timespec="seconds") if d else None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def norm(s: str) -> str:
    """Lowercase and drop spaces, dots and dashes, so 'Node.js' == 'nodejs'."""
    return re.sub(r"[\s.\-_/]+", "", (s or "").lower())


def contains_term(text: str, term: str) -> bool:
    """Whole-word-ish, case-insensitive match that also handles 'C++', 'Node.js', 'CI/CD'."""
    t = term.strip().lower()
    if not t:
        return False
    pat = r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])"
    if re.search(pat, (text or "").lower()):
        return True
    # 'Node.js' vs 'nodejs', 'Next JS' vs 'Next.js': compare normalised runs of 1-3 whole words
    nt = norm(t)
    if len(nt) < 4:
        return False
    words = re.findall(r"[a-z0-9+#.]+", (text or "").lower())
    return any(norm("".join(words[i:i + n])) == nt for n in (1, 2, 3) for i in range(len(words) - n + 1))


def slug(s: str, n=40) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", s or "").strip("-")
    return s[:n] or "job"


# A job keyword counts as "supported" by your resume if the resume has the keyword or one of these equivalents.
ALIASES = {
    "ci/cd": ["github actions", "jenkins", "ci pipeline", "gitlab ci"],
    "unit testing": ["unit tests", "unit test", "pytest", "jest", "junit"],
    "testing": ["unit tests", "pytest", "jest"],
    "rest": ["rest apis", "rest api", "restful"],
    "rest apis": ["rest api", "restful", "fastapi endpoints", "rest"],
    "genai": ["generative ai", "llm", "llms", "rag"],
    "generative ai": ["genai", "llm", "llms", "rag"],
    "llm": ["llms", "large language model"],
    "vector database": ["pgvector", "vector db", "vector search", "faiss", "qdrant", "pinecone", "chroma"],
    "ai agents": ["multi-agent", "langgraph", "agentic"],
    "nodejs": ["node.js", "node"],
    "postgres": ["postgresql"],
    "postgresql": ["postgres"],
    "js": ["javascript"],
}


def supported_by(text: str, term: str) -> bool:
    if contains_term(text, term):
        return True
    return any(contains_term(text, a) for a in ALIASES.get(term.strip().lower(), []))


# Well-known tech skills. Used to read job postings without AI, and by the truth guard to spot invented skills.
TECH_TERMS = [
    "Python", "Java", "JavaScript", "TypeScript", "C++", "C#", "Go", "Golang", "Rust", "Kotlin", "Swift", "SQL", "NoSQL",
    "HTML", "CSS", "React", "React Native", "Next.js", "Angular", "Vue", "Node.js", "Express", "Django", "Flask",
    "FastAPI", "Spring Boot", ".NET", "ASP.NET", "GraphQL", "REST", "REST APIs", "gRPC", "Microservices",
    "PostgreSQL", "MySQL", "MongoDB", "Redis", "SQLite", "Elasticsearch", "Kafka", "RabbitMQ", "Docker", "Kubernetes",
    "AWS", "Azure", "GCP", "Google Cloud", "Lambda", "Terraform", "CI/CD", "GitHub Actions", "Jenkins", "Git", "Linux",
    "Machine Learning", "Deep Learning", "NLP", "Computer Vision", "PyTorch", "TensorFlow", "scikit-learn", "Pandas",
    "NumPy", "LLM", "LLMs", "Generative AI", "GenAI", "RAG", "LangChain", "LangGraph", "Vector Database", "Embeddings",
    "Prompt Engineering", "Fine-tuning", "Hugging Face", "OpenAI", "Gemini", "AI Agents", "MCP", "Tailwind",
    "Redux", "Jest", "Pytest", "Unit Testing", "System Design", "Data Structures", "Algorithms", "OOP", "Agile",
    "Power BI", "Tableau", "Excel", "Spark", "Airflow", "ETL", "Data Pipelines", "Figma", "Firebase", "Supabase",
]

# These are also ordinary English words ("go", "express"), so the truth guard only counts them with this exact spelling.
EVERYDAY_WORDS = {"Go", "Rust", "Swift", "REST", "React", "Angular", "Express", "Flask", "Lambda", "Excel", "Spark",
                  "Agile", "Jest", "Gemini", "Tableau"}
