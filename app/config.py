from pydantic import BaseModel


class Settings(BaseModel):
    allowed_namespaces: set[str] = {"dev", "test"}
    denied_namespaces: set[str] = {"prod"}
    dry_run_only: bool = True


settings = Settings()


def validate_namespace(namespace: str) -> None:
    if namespace in settings.denied_namespaces:
        raise ValueError(f"namespace '{namespace}' is explicitly denied")

    if namespace not in settings.allowed_namespaces:
        raise ValueError(
            f"namespace '{namespace}' is not allowed. "
            f"Allowed namespaces: {sorted(settings.allowed_namespaces)}"
        )