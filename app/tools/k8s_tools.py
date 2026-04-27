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
