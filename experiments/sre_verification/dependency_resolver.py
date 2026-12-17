"""Conservative relationships over parsed Kubernetes resource dictionaries."""
def service_selects(service, pod):
    if service.get("kind") != "Service" or pod.get("kind") != "Pod":
        return None
    sm, pm = service.get("metadata", {}), pod.get("metadata", {})
    if not sm.get("namespace") or not pm.get("namespace"):
        return None
    if sm["namespace"] != pm["namespace"]:
        return False
    selector = service.get("spec", {}).get("selector")
    labels = pm.get("labels")
    if not isinstance(selector, dict) or not selector or not isinstance(labels, dict):
        return None
    return all(labels.get(k) == v for k, v in selector.items())

def controlled_by(child, parent):
    cm, pm = child.get("metadata", {}), parent.get("metadata", {})
    if not cm.get("namespace") or not pm.get("namespace") or not pm.get("uid"):
        return None
    if cm["namespace"] != pm["namespace"]:
        return False
    refs = cm.get("ownerReferences")
    if not isinstance(refs, list):
        return None
    controllers = [r for r in refs if r.get("controller") is True]
    if len(controllers) != 1:
        return None
    ref = controllers[0]
    return (ref.get("uid"), ref.get("kind"), ref.get("name")) == (pm["uid"], parent.get("kind"), pm.get("name"))
