"""Parse only explicit YAML captures; never execute captured commands."""
import shlex

def parse_yaml_captures(document):
    import yaml
    for command, output in document.items():
        if not isinstance(output, str) or len(output) > 262_144:
            continue
        try:
            args = shlex.split(command)
        except ValueError:
            continue
        if args[:2] != ["kubectl", "get"]:
            continue
        if not ("-o=yaml" in args or "--output=yaml" in args or
                any(args[i] in ("-o", "--output") and args[i+1] == "yaml" for i in range(len(args)-1))):
            continue
        # Conservative preflight: reject pathological flow nesting before PyYAML.
        depth = 0
        excessive = False
        for char in output:
            if char in "[{":
                depth += 1
                if depth > 64:
                    excessive = True
                    break
            elif char in "]}":
                depth = max(0, depth - 1)
        if excessive or any(len(line)-len(line.lstrip(" ")) > 128 for line in output.splitlines()):
            continue
        # Reject aliases to avoid recursive/expanded resource graphs.
        try:
            if any(isinstance(t, (yaml.tokens.AliasToken, yaml.tokens.AnchorToken)) for t in yaml.scan(output)):
                continue
            depth = 0
            for event in yaml.parse(output):
                if isinstance(event, (yaml.events.SequenceStartEvent, yaml.events.MappingStartEvent)):
                    depth += 1
                    if depth > 64: break
                elif isinstance(event, (yaml.events.SequenceEndEvent, yaml.events.MappingEndEvent)):
                    depth -= 1
            if depth > 64: continue
            parsed = yaml.safe_load(output)
        except (yaml.YAMLError, RecursionError):
            continue
        if not isinstance(parsed, dict):
            continue
        items = parsed.get("items") if str(parsed.get("kind", "")).endswith("List") else [parsed]
        if not isinstance(items, list):
            continue
        for i, item in enumerate(items):
            if isinstance(item, dict) and isinstance(item.get("metadata"), dict) and item.get("kind") and item["metadata"].get("name"):
                yield {"command": command, "item": i, "resource": item}
