import os
from operator import setitem

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()


class Settings(BaseModel):
    allowed_namespaces: set[str] = {"dev", "test"}
    denied_namespaces: set[str] = {"prod"}
    dry_run_only: bool = True

    openai_api_key: str | None = os.getenv("OPENAI_API_KEY")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4.1")
    openai_base_url: str | None = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

settings = Settings()

def validate_namespace(namespace: str) -> None:
    if namespace in settings.denied_namespaces:
        raise ValueError(f"namespace '{namespace}' is explicitly denied")

    if namespace not in settings.allowed_namespaces:
        raise ValueError(
            f"namespace '{namespace}' is not allowed. "
            f"Allowed namespaces: {sorted(settings.allowed_namespaces)}"
        )
