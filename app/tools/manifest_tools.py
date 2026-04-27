from app.schemas import ManifestChange, ManifestDiffResult
from app.tools.k8s_tools import get_deployment


def diff_manifest(
    namespace: str,
    deployment: str,
    target_image: str,
) -> ManifestDiffResult:
    current = get_deployment(namespace=namespace, deployment=deployment)
    if current.status == "not_found":
        return ManifestDiffResult(
            changed=True,
            changes=[
                ManifestDiffResult(
                    field="deployment",
                    current=None,
                    target=deployment,
                )
            ],
        )

    changes: list[ManifestChange] = []
    if current.image != target_image:
        changes.append(
            ManifestChange(
                field="image",
                current=current.image,
                target=target_image,
            )
        )

    return ManifestDiffResult(
        changed=len(changes) > 0,
        changes=changes,
    )
