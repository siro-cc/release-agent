from typing import Any, Literal

from pydantic import BaseModel, Field


class DeploymentQuery(BaseModel):
    namespace: str = Field(..., description="命名空间", examples=["test"])
    deployment: str = Field(
        ..., description="deployment名称", examples=["user-service"]
    )


class DeploymentStatus(BaseModel):
    name: str
    namespace: str
    replicas: int
    available_replicas: int
    image: str | None
    status: Literal["healthy", "degraded", "not_found"]


class RolloutStatus(BaseModel):
    deployment: str
    namespace: str
    rollout_status: Literal["success", "progressing", "failed", "not_found"]
    message: str


class ImageTagRequest(BaseModel):
    image: str = Field(..., examples=["nginx:1.26"])


class ImageValidationResult(BaseModel):
    valid: bool
    image: str
    tag: str | None = None
    reason: str


class DiffManifestRequest(BaseModel):
    namespace: str = Field(..., examples=["test"])
    deployment: str = Field(..., examples=["user-service"])
    target_image: str = Field(..., examples=["nginx:1.26"])


class ManifestChange(BaseModel):
    field: str
    current: str | None
    target: str | None


class ManifestDiffResult(BaseModel):
    changed: bool
    changes: list[ManifestChange]


class ReleasePlanRequest(BaseModel):
    namespace: str = Field(..., examples=["test"])
    deployment: str = Field(..., examples=["user-service"])
    target_image: str = Field(..., examples=["nginx:1.26"])


class ReleasePlan(BaseModel):
    release_object: str
    namespace: str
    current_image: str | None
    target_image: str
    allowed: bool
    blocked_reason: str | None = None
    prechecks: list[str]
    risks: list[str]
    steps: list[str]
    rollback_plan: list[str]
    requires_approval: bool
    dry_run_only: bool


class AgentReleaseRequest(BaseModel):
    user_input: str = Field(
        ...,
        examples=[
            "把 user-service 发布到 test，镜像 tag 是 nginx:1.26",
            "帮我检查 user-service 能不能发布到 test，镜像 nginx:latest",
            "把 user-service 发布到 prod，镜像 tag 是 nginx:1.26",
        ],
    )
    debug: bool = False


class ToolCallTrace(BaseModel):
    tool_name: str
    arguments: dict[str, Any]
    output: dict[str, Any]


class AgentReleaseResponse(BaseModel):
    answer: str
    tool_calls: list[ToolCallTrace]


class CreateReleaseRunRequest(BaseModel):
    namespace: str = Field(..., examples=["test"])
    deployment: str = Field(..., examples=["user-service"])
    target_image: str = Field(..., examples=["nginx:1.26"])
    requested_by: str = Field(default="local-user")


class CreateReleaseRunResponse(BaseModel):
    run_id: str
    status: str
    allowed: bool
    blocked_reason: str | None = None
    approval_phrase: str | None = None
    plan: dict[str, Any]


class ApproveReleaseRunRequest(BaseModel):
    approval_text: str = Field(..., examples=["APPROVE abc1234"])
    approved_by: str = Field(default="local-user")


class ExecuteReleaseRunRequest(BaseModel):
    executed_by: str = Field(default="local-user")
    timeout_seconds: int = Field(default=60, ge=10, le=300)


class RollbackReleaseRunRequest(BaseModel):
    approval_text: str = Field(..., examples=["ROLLBACK abc123"])
    rollback_by: str = Field(default="local-user")
    timeout_seconds: int = Field(default=60, ge=10, le=300)


class ReleaseRunResponse(BaseModel):
    run_id: str
    status: str
    message: str
    data: dict[str, Any] = Field(default_factory=dict)
