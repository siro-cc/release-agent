import time
from typing import Any

from kubernetes import client, config
from kubernetes.client.exceptions import ApiException

from app.config import validate_namespace
from app.schemas import DeploymentStatus, RolloutStatus

_k8s_loaded = False


def load_k8s_config() -> None:
    global _k8s_loaded
    if _k8s_loaded:
        return

    try:
        config.load_kube_config()
    except Exception:
        config.load_incluster_config()

    _k8s_loaded = True


def get_deployment(namespace: str, deployment: str) -> DeploymentStatus:
    validate_namespace(namespace)
    load_k8s_config()

    api = client.AppsV1Api()
    try:
        deploy = api.read_namespaced_deployment(namespace=namespace, name=deployment)
    except ApiException as e:
        if e.status == 404:
            return DeploymentStatus(
                name=deployment,
                namespace=namespace,
                replicas=0,
                available_replicas=0,
                image=None,
                status="not_found",
            )
        raise

    desired = deploy.spec.replicas or 0
    available = deploy.status.available_replicas or 0

    image = None
    if deploy.spec.template.spec.containers:
        image = deploy.spec.template.spec.containers[0].image

    if available >= desired and desired > 0:
        status = "healthy"
    else:
        status = "degraded"

    return DeploymentStatus(
        name=deployment,
        namespace=namespace,
        replicas=desired,
        available_replicas=available,
        image=image,
        status=status,
    )


def get_rollout_status(namespace: str, deployment: str) -> RolloutStatus:
    validate_namespace(namespace)
    load_k8s_config()

    api = client.AppsV1Api()
    try:
        dep = api.read_namespaced_deployment(
            name=deployment,
            namespace=namespace,
        )
    except ApiException as exc:
        if exc.status == 404:
            return RolloutStatus(
                deployment=deployment,
                namespace=namespace,
                rollout_status="not_found",
                message="deployment not found",
            )
        raise

    desired = dep.spec.replicas or 0
    updated = dep.status.updated_replicas or 0
    available = dep.status.available_replicas or 0
    unavailable = dep.status.unavailable_replicas or 0

    if updated >= desired and available >= desired and unavailable == 0:
        return RolloutStatus(
            deployment=deployment,
            namespace=namespace,
            rollout_status="success",
            message="deployment successfully rolled out",
        )
    conditions = dep.status.conditions or []

    for condition in conditions:
        if condition.type == "Progressing" and condition.status == "False":
            return RolloutStatus(
                deployment=deployment,
                namespace=namespace,
                rollout_status="failed",
                message=condition.message or "rollout failed",
            )

    return RolloutStatus(
        deployment=deployment,
        namespace=namespace,
        rollout_status="progressing",
        message=(
            f"rollout progressing: desired={desired}, updated={updated}, available={available}, unavailable={unavailable}"
        ),
    )


def patch_deployment_image(
    namespace: str,
    deployment: str,
    target_image: str,
) -> dict[str, Any]:
    """
    修改deployment的第一个container image.

    安全边界:
    - 只允许 config.py 中 allowlist的namespace
    - 不处理 prod
    - 不做审批判断,审批由 release_workflow 负责
    """

    validate_namespace(namespace)
    load_k8s_config()

    api = client.AppsV1Api()

    dep = api.read_namespaced_deployment(
        name=deployment,
        namespace=namespace,
    )

    containers = dep.spec.template.spec.containers or []

    if not containers:
        return {
            "success": False,
            "message": "deployment has no containers",
        }

    container_name = containers[0].name
    previous_image = containers[0].image

    body = {
        "spec": {
            "template": {
                "spec": {
                    "containers": [
                        {
                            "name": container_name,
                            "image": target_image,
                        }
                    ]
                }
            }
        }
    }

    api.patch_namespaced_deployment(
        name=deployment,
        namespace=namespace,
        body=body,
    )

    return {
        "success": True,
        "message": "deployment image patched",
        "namespace": namespace,
        "deployment": deployment,
        "container": container_name,
        "previous_image": previous_image,
        "target_image": target_image,
    }


def wait_for_rollout(
    namespace: str,
    deployment: str,
    timeout_seconds: int = 60,
    interval_seconds: int = 3,
) -> dict[str, Any]:
    """
    等待deployment rollout 完成
    """
    validate_namespace(namespace)
    deadline = time.time() + timeout_seconds
    last_status: dict[str, Any] | None = None

    while time.time() < deadline:
        status = get_rollout_status(
            namespace=namespace,
            deployment=deployment,
        )

        last_status = status.model_dump()
        if status.rollout_status == "success":
            return {
                "success": True,
                "message": "rollout succeeded",
                "rollout_status": last_status,
            }

        if status.rollout_status in {"failed", "not_found"}:
            return {
                "success": False,
                "message": "rollout failed",
                "rollout_status": last_status,
            }

        time.sleep(interval_seconds)

    return {
        "success": False,
        "message": "rollout verification timed out",
        "rollout_status": last_status,
    }


def rollback_deployment_image(
    namespace: str,
    deployment: str,
    previous_image: str,
    timeout_seconds: int = 60,
) -> dict[str, Any]:
    """
    回滚到发布前记录的previous_image
    这里不用kubectl rollout undo,而是显示patch回previous_image
    这样审计日志里能清楚记录回滚目标
    """
    validate_namespace(namespace)
    patch_result = patch_deployment_image(
        namespace=namespace,
        deployment=deployment,
        target_image=previous_image,
    )

    if not patch_result.get("success"):
        return {
            "success": False,
            "message": "rollback patch failed",
            "patch_result": patch_result,
        }

    verify_result = wait_for_rollout(
        namespace=namespace,
        deployment=deployment,
        timeout_seconds=timeout_seconds,
    )
    return {
        "success": verify_result.get("success", False),
        "message": "rollback completed"
        if verify_result.get("success")
        else "rollback verification failed",
        "patch_result": patch_result,
        "verify_result": verify_result,
    }
