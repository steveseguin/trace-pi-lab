"""Opt-in Pi skill loading. Mount just one reviewed file, outside the project."""

from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "pi" / "skills" / "service-contracts" / "SKILL.md"
MOUNT = "/review-skills/service-contracts/SKILL.md"


def body():
    return SKILL.read_text().split("---", 2)[-1].strip()


def with_skill(command):
    cmd = command.copy()
    node = cmd.index("/usr/bin/node")
    cmd[node:node] = ["--ro-bind", str(SKILL), MOUNT]
    cmd[-1:-1] = ["--skill", MOUNT]
    return cmd
