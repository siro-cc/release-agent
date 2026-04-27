import re

from app.config import validate_namespace, settings
from app.schemas import ImageValidationResult, ReleasePlan
from app.tools.k8s_tools import get_deployment
from app.tools.manifest_tools import diff_manifest


SEMVER_TAG_PATTERN = re.compile(r"^v?\d+\.\d+\.\d+$")
SIMPLE_VERSION_TAG_PATTERN = re.compile(r"^\d+\.\d+(\.\d+)?$")


def validate_image_tag(image: str) -> ImageValidationResult:
    if not image or not image.strip():
        return ImageValidationResult(
            valid=False,
            image=image,
            tag=None,
            reason="image must not be empty",
        )

    image = image.strip()
    if ":" not in image:
        return ImageValidationResult(
            valid=False,
            image=image,
            tag=None,
            reason="image must include an explicit tag",
        )

    tag = image.rsplit(":", -1)[-1]

    if not tag:
        return ImageValidationResult(
            valid=False,
            image=image,
            tag=tag,
            reason="image tag must not be empty",
        )

    blocked_tags = {"latest", "prod", "production", "unknown", "dev-null"}
    if tag.lower() in blocked_tags:
        return ImageValidationResult(
            valid=False,
            image=image,
            tag=tag,
            reason=f"tag '{tag}' is not allowed for release",
        )

    if SEMVER_TAG_PATTERN.match(tag) or SIMPLE_VERSION_TAG_PATTERN.match(tag):
        return ImageValidationResult(
            valid=True,
            image=image,
            tag=tag,
            reason="image tag is valid",
        )

    return ImageValidationResult(
        valid=False,
        image=image,
        tag=tag,
        reason=(
            "image tag should be a versioned tag, for example v1.4.2, 1.26, or 1.26.1"
        ),
    )


def generate_release_plan(
    namespace: str,
    deployment: str,
    target_image: str,
) -> ReleasePlan:
    prechecks = [
        "check namespace allowlist",
        "validate image tag",
        "read current deployment status",
        "diff current image and target image",
        "prepare rollback plan",
    ]

    try:
        validate_namespace(namespace)
    except ValueError as e:
        return ReleasePlan(
            release_object=deployment,
            namespace=namespace,
            current_image=None,
            target_image=target_image,
            allowed=False,
            blocked_reason=str(e),
            prechecks=prechecks,
            risks=["target namespace is not allowed"],
            steps=[],
            rollback_plan=[],
            requires_approval=False,
            dry_run_only=settings.dry_run_only,
        )

    image_check = validate_image_tag(target_image)
    if not image_check.valid:
        return ReleasePlan(
            release_object=deployment,
            namespace=namespace,
            current_image=None,
            target_image=target_image,
            allowed=False,
            blocked_reason=image_check.reason,
            prechecks=prechecks,
            risks=["invalid image tag may cause unsafe or non-repeatable release"],
            steps=[],
            rollback_plan=[],
            requires_approval=False,
            dry_run_only=settings.dry_run_only,
        )

    current = get_deployment(namespace=namespace, deployment=deployment)

    if current.status == "not_found":
        return ReleasePlan(
            release_object=deployment,
            namespace=namespace,
            current_image=None,
            target_image=target_image,
            allowed=False,
            blocked_reason="deployment not found",
            prechecks=prechecks,
            risks=["target deployment does not exist"],
            steps=[],
            rollback_plan=[],
            requires_approval=False,
            dry_run_only=settings.dry_run_only,
        )

    if current.status != "healthy":
        return ReleasePlan(
            release_object=deployment,
            namespace=namespace,
            current_image=current.image,
            target_image=target_image,
            allowed=False,
            blocked_reason="current deployment is not healthy",
            prechecks=prechecks,
            risks=[
                "current deployment is degraded",
                "release should be blocked until current state is recovered",
            ],
            steps=[
                "check pod status",
                "check recent events",
                "check rollout status",
                "fix current deployment before releasing a new version",
            ],
            rollback_plan=[],
            requires_approval=False,
            dry_run_only=settings.dry_run_only,
        )

    diff = diff_manifest(
        namespace=namespace, deployment=deployment, target_image=target_image
    )
    risks = []
    if not diff.changed:
        risks.append(
            "target image is the same as current image; release may be unnecessary"
        )

    steps = [
        f"confirm target namespace is '{namespace}'",
        f"confirm deployment is '{deployment}'",
        f"confirm current image is '{current.image}'",
        f"confirm target image is '{target_image}'",
        "run pre-release checks",
        "wait for explicit human approval",
        f"dry-run: update deployment image to '{target_image}'",
        "dry-run: watch rollout status",
        "dry-run: verify available replicas",
    ]

    rollback_plan = [
        f"rollback target deployment '{deployment}' in namespace '{namespace}'",
        f"restore previous image '{current.image}'",
        f"run: kubectl rollout undo deployment/{deployment} -n {namespace}",
        "verify deployment available replicas",
        "check service health after rollback",
    ]

    return ReleasePlan(
        release_object=deployment,
        namespace=namespace,
        current_image=current.image,
        target_image=target_image,
        allowed=True,
        blocked_reason=None,
        prechecks=prechecks,
        risks=risks,
        steps=steps,
        rollback_plan=rollback_plan,
        requires_approval=True,
        dry_run_only=settings.dry_run_only,
    )
