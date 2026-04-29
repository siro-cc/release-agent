from typing import Any
import uuid

from app.services.audit_store import append_event, create_run, get_run, list_events, update_run
from app.tools.k8s_tools import get_deployment, patch_deployment_image, rollback_deployment_image, wait_for_rollout
from app.tools.release_tools import generate_release_plan


class ReleaseWorkflowError(RuntimeError):
    pass


def create_release_run(
    *,
    namespace: str,
    deployment: str,
    target_image: str,
    requested_by: str,
) -> dict[str, Any]:
    run_id = uuid.uuid4().hex[:12]

    plan = generate_release_plan(
        namespace=namespace,
        deployment=deployment,
        target_image=target_image,
    )

    plan_dict = plan.model_dump()

    status = "planned" if plan.allowed else "blocked"

    previous_image = plan.current_image

    run = create_run(
        run_id=run_id,
        status=status,
        namespace=namespace,
        deployment=deployment,
        target_image=target_image,
        previous_image=previous_image,
        requested_by=requested_by,
        plan=plan_dict,
    )

    append_event(
        run_id=run_id,
        event_type="plan_generated",
        payload=plan_dict,
    )

    approval_phrase = f"APPROVE {run_id}" if plan.allowed else None

    return {
        "run_id": run_id,
        "status": run["status"],
        "allowed": plan.allowed,
        "blocked_reason": plan.blocked_reason,
        "approval_phrase": approval_phrase,
        "plan": plan_dict,
    }


def approve_release_run(
    *,
    run_id: str,
    approval_text: str,
    approved_by: str,
) -> dict[str, Any]:
    run = get_run(run_id)

    if run["status"] != "planned":
        raise ReleaseWorkflowError(
            f"release run status must be planned before approval,current={run['status']}"
        )

    expected = f"APPROVE {run_id}"

    if approval_text.strip() != expected:
        append_event(
            run_id=run_id,
            event_type="approval_rejected",
            payload={
                "approved_by": approved_by,
                "provided": approval_text,
                "expected": expected,
            },
        )

        raise ReleaseWorkflowError(
            f"invalid approval text. Expected exactly: {expected}"
        )

    run = update_run(
        run_id,
        status="approved",
        approved_by=approved_by,
        final_message="release approved, waiting for execution",
    )

    append_event(
        run_id=run_id,
        event_type="approved",
        payload={
            "approved_by": approved_by,
            "approval_text": approval_text,
        },
    )

    return {
        "run_id": run_id,
        "status": run["status"],
        "message": "release run approved",
        "data": {
            "next_step": "execute",
        },
    }


def execute_release_run(
    *,
    run_id: str,
    executed_by: str,
    timeout_seconds: int = 60,
) -> dict[str, Any]:
    run = get_run(run_id)

    if run["status"] != "approved":
        append_event(
            run_id=run_id,
            event_type="execution_blocked",
            payload={
                "reason": "run is not approved",
                "current_status": run["status"],
                "executed_by": executed_by,
            },
        )

        raise ReleaseWorkflowError(
            f"release run must be approved before execution, current={run['status']}"
        )

    namespace = run["namespace"]
    deployment = run["deployment"]
    target_image = run["target_image"]
    previous_image = run["previous_image"]

    current = get_deployment(
        namespace=namespace,
        deployment=deployment,
    )

    append_event(
        run_id=run_id,
        event_type="precheck_started",
        payload={
            "current": current.model_dump(),
        },
    )

    if current.status != "healthy":
        update_run(
            run_id,
            status="blocked",
            final_message="execution blocked because current deployment is not healthy",
        )

        append_event(
            run_id=run_id,
            event_type="precheck_failed",
            payload={
                "reason": "current deployment is not healthy",
                "current": current.model_dump(),
            },
        )

        return {
            "run_id": run_id,
            "status": "blocked",
            "message": "execution blocked because current deployment is not healthy",
            "data": {
                "current": current.model_dump(),
            },
        }

    if previous_image and current.image != previous_image:
        update_run(
            run_id,
            status="blocked",
            final_message="execution blocked because deployment image drifted after planning",
        )

        append_event(
            run_id=run_id,
            event_type="precheck_failed",
            payload={
                "reason": "deployment image drifted after planning",
                "planned_previous_image": previous_image,
                "actual_current_image": current.image,
            },
        )

        return {
            "run_id": run_id,
            "status": "blocked",
            "message": "execution blocked because deployment image drifted after planning",
            "data": {
                "planned_previous_image": previous_image,
                "actual_current_image": current.image,
            },
        }
    update_run(
        run_id,
        status="executing",
        executed_by=executed_by,
        final_message="release execution started",
    )
    append_event(
        run_id=run_id,
        event_type="execution_started",
        payload={
            "executed_by": executed_by,
            "namespace": namespace,
            "deployment": deployment,
            "target_image": target_image,
        },
    )
    patch_result = patch_deployment_image(
        namespace=namespace,
        deployment=deployment,
        target_image=target_image,
    )

    append_event(
        run_id=run_id,
        event_type="image_patched",
        payload=patch_result,
    )

    if not patch_result.get("success"):
        update_run(
            run_id,
            status="failed",
            final_message="deployment image patch failed",
        )

        return {
            "run_id": run_id,
            "status": "failed",
            "message": "deployment image patch failed",
            "data": {
                "patch_result": patch_result,
                "rollback_suggestion": f"Use ROLLBACK {run_id} after checking cluster state",
            },
        }
    
    verify_result = wait_for_rollout(
        namespace=namespace,
        deployment=deployment,
        timeout_seconds=timeout_seconds,
    )
    
    append_event(
        run_id=run_id,
        event_type="verification_finished",
        payload=verify_result,
    )

    if verify_result.get("success"):
        update_run(
            run_id,
            status="succeeded",
            final_message="release succeeded",
        )

        append_event(
            run_id=run_id,
            event_type="release_succeeded",
            payload={
                "target_image": target_image,
            },
        )

        return {
            "run_id": run_id,
            "status": "succeeded",
            "message": "release succeeded",
            "data": {
                "patch_result": patch_result,
                "verify_result": verify_result,
            },
        }

    update_run(
        run_id,
        status="failed",
        final_message="release verification failed",
    )

    append_event(
        run_id=run_id,
        event_type="release_failed",
        payload={
            "verify_result": verify_result,
            "rollback_phrase": f"ROLLBACK {run_id}",
        },
    )

    return {
        "run_id": run_id,
        "status": "failed",
        "message": "release verification failed",
        "data": {
            "patch_result": patch_result,
            "verify_result": verify_result,
            "rollback_suggestion": f"Run rollback with approval text: ROLLBACK {run_id}",
        },
    }


def rollback_release_run(
    *,
    run_id: str,
    approval_text: str,
    rollback_by: str,
    timeout_seconds: int = 60,
) -> dict[str, Any]:
    run = get_run(run_id)

    expected = f"ROLLBACK {run_id}"

    if approval_text.strip() != expected:
        append_event(
            run_id=run_id,
            event_type="rollback_rejected",
            payload={
                "rollback_by": rollback_by,
                "provided": approval_text,
                "expected": expected,
            },
        )

        raise ReleaseWorkflowError(
            f"invalid rollback approval text. Expected exactly: {expected}"
        )

    if run["status"] not in {"failed", "succeeded"}:
        raise ReleaseWorkflowError(
            f"rollback is only allowed after failed or succeeded status, current={run['status']}"
        )

    previous_image = run["previous_image"]

    if not previous_image:
        raise ReleaseWorkflowError("previous image is missing, cannot rollback safely")

    update_run(
        run_id,
        status="rolling_back",
        rollback_by=rollback_by,
        final_message="rollback started",
    )

    append_event(
        run_id=run_id,
        event_type="rollback_started",
        payload={
            "rollback_by": rollback_by,
            "previous_image": previous_image,
        },
    )

    result = rollback_deployment_image(
        namespace=run["namespace"],
        deployment=run["deployment"],
        previous_image=previous_image,
        timeout_seconds=timeout_seconds,
    )

    append_event(
        run_id=run_id,
        event_type="rollback_finished",
        payload=result,
    )

    final_status = "rolled_back" if result.get("success") else "rollback_failed"

    update_run(
        run_id,
        status=final_status,
        final_message=result.get("message"),
    )

    return {
        "run_id": run_id,
        "status": final_status,
        "message": result.get("message", final_status),
        "data": result,
    }


def get_release_run_detail(run_id: str) -> dict[str, Any]:
    run = get_run(run_id)
    events = list_events(run_id)

    return {
        "run": run,
        "events": events,
    }
    
