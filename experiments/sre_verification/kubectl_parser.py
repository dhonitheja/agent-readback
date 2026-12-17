"""Conservative parser for captured kubectl text; never executes commands."""
import re
import shlex
from dataclasses import dataclass

@dataclass(frozen=True)
class Observation:
    namespace: str
    name: str
    predicate: str
    value: str | int
    command: str
    line: int
    container: str | None = None

def parse(document):
    observations = []
    for command, output in document.items():
        if not isinstance(output, str):
            continue
        try:
            args = shlex.split(command)
        except ValueError:
            continue
        if len(args) < 4 or args[0] != "kubectl" or args[2] not in ("pod", "pods"):
            continue
        if "-n" not in args or args.index("-n") + 1 >= len(args):
            continue
        ns = args[args.index("-n") + 1]
        lines = output.splitlines()
        def add(name, predicate, value, line, container=None):
            observations.append(Observation(ns, name, predicate, value, command, line, container))
        if args[1] == "get":
            header = next((i for i, line in enumerate(lines) if line.strip().split()[:4] == ["NAME", "READY", "STATUS", "RESTARTS"]), None)
            if header is None:
                continue
            for i in range(header + 1, len(lines)):
                match = re.match(r"^\s*(\S+)\s+(\d+/\d+)\s+(\S+)\s+(\d+)(?:\s|$)", lines[i])
                if match:
                    name, ready, status, restarts = match.groups()
                    add(name, "display_status", status, i+1)
                    add(name, "ready_ratio", ready, i+1)
                    add(name, "pod_restart_count", int(restarts), i+1)
        elif args[1] == "describe":
            name = None
            actual_ns = None
            for line in lines:
                if line.startswith("Name:"):
                    name = line.split(":", 1)[1].strip()
                if line.startswith("Namespace:"):
                    actual_ns = line.split(":", 1)[1].strip()
            if not name or actual_ns != ns or sum(l.startswith("Name:") for l in lines) != 1:
                continue
            container = None
            section = None
            state = None
            for i, line in enumerate(lines, 1):
                if line and not line[0].isspace():
                    section = line.split(":", 1)[0]
                    container = state = None
                    if section == "Status":
                        add(name, "phase", line.split(":", 1)[1].strip(), i)
                    elif section == "Node":
                        add(name, "node", line.split(":", 1)[1].strip().split("/")[0], i)
                elif section == "Containers":
                    match = re.fullmatch(r"  ([\w.-]+):\s*", line)
                    if match:
                        container, state = match.group(1), None
                    if not container:
                        continue
                    field = re.fullmatch(r"    (State|Last State|Ready|Restart Count):\s*(.*?)\s*", line)
                    if field:
                        key, value = field.groups()
                        state = (key, value)
                        if key == "Restart Count" and value.isdigit():
                            add(name, "restart_count", int(value), i, container)
                        elif key == "Ready" and value in ("True", "False"):
                            add(name, "container_ready", value, i, container)
                    reason = re.fullmatch(r"      Reason:\s*(\S+)\s*", line)
                    if reason and state in (("State", "Waiting"), ("Last State", "Terminated")):
                        add(name, "waiting_reason" if state[0] == "State" else "last_termination_reason", reason.group(1), i, container)
    return observations
