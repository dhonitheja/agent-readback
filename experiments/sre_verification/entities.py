"""Resolve exact resource identities; never guess namespace or container."""
def resolve(resources, claim):
    matches = []
    for resource in resources:
        obj = resource.obj
        meta = obj["metadata"]
        if (obj["kind"] == claim.kind and meta.get("namespace") == claim.namespace
                and meta.get("name") == claim.name
                and (claim.uid is None or meta.get("uid") == claim.uid)):
            matches.append(resource)
    return matches[0] if len(matches) == 1 else None
