"""Inspect shared setup and optionally probe the local native Codex client."""

import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import time
import tomllib
from uuid import uuid4

import productharness as ph
from ph_learning import canonical, publish, remote_git, verify_remote
from ph_shared import COMMANDS, read_json


def writable(directory):
    probe = Path(directory) / f".ph-doctor-{uuid4().hex}"
    descriptor = os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.close(descriptor)
    finally:
        probe.unlink()
    return "write probe passed"


def native_skills(executable, target, env):
    messages = queue.Queue()
    with subprocess.Popen([executable, "app-server", "--stdio"], cwd=target, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, encoding="utf-8") as process:
        def read_stdout():
            for line in process.stdout:
                try:
                    messages.put(json.loads(line))
                except ValueError:
                    continue
            messages.put(None)

        def send(value):
            process.stdin.write(json.dumps(value) + "\n")
            process.stdin.flush()

        def request(number, method, params):
            send({"id": number, "method": method, "params": params})
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                try:
                    message = messages.get(timeout=max(0, deadline - time.monotonic()))
                except queue.Empty:
                    break
                ph.require(message is not None, f"Codex app-server exited during {method}")
                if message.get("id") == number:
                    ph.require("error" not in message, f"Codex app-server refused {method}")
                    return message["result"]
            raise ph.HarnessError(f"Codex app-server timed out during {method}")

        reader = threading.Thread(target=read_stdout, daemon=True)
        reader.start()
        try:
            request(1, "initialize", {"clientInfo": {"name": "productharness-doctor",
                                                    "version": "1.0.0"}})
            send({"method": "initialized"})
            result = request(2, "skills/list", {"cwds": [str(target)], "forceReload": True})
        finally:
            process.terminate()
            process.wait(timeout=5)
            reader.join(timeout=5)
    return result["data"][0]["skills"]


def client_checks(shared, target):
    executable = shutil.which("codex")
    ph.require(executable, "Codex executable is unavailable on PATH")
    env = {**os.environ, "CODEX_HOME": str(shared.codex), "HOME": str(shared.home),
           "USERPROFILE": str(shared.home)}
    skills = native_skills(executable, target, env)
    checks = {}
    root, prefix, _ = shared.skill_location()
    for command in COMMANDS:
        name = f"ph-{command}"
        matches = [item for item in skills if item["name"] == name and item.get("enabled", True)]
        expected = (root / prefix / name / "SKILL.md").resolve()
        checks[name] = ("discovered" if len(matches) == 1 and Path(matches[0]["path"]).resolve() == expected
                        else f"expected one enabled native entry from {expected}, found {len(matches)}")
    return checks


def instruction_probe(shared, target):
    executable = shutil.which("codex")
    ph.require(executable, "Codex executable is unavailable on PATH")
    env = {**os.environ, "CODEX_HOME": str(shared.codex), "HOME": str(shared.home),
           "USERPROFILE": str(shared.home)}
    result = subprocess.run([executable, "debug", "prompt-input"], cwd=target, env=env,
                            capture_output=True, timeout=25)
    ph.require(result.returncode == 0, "This client could not run the local prompt-input probe")
    data = json.loads(result.stdout)
    prompt = json.dumps(data, ensure_ascii=False).encode()
    native = read_json(shared.root, "native.json")
    agents = [Path(name).stem for name in native["files"] if Path(name).suffix == ".toml"]
    return {"global_instructions": "discovered" if b"## ProductHarness shared mode" in prompt else "missing",
            "custom_agents": {name: "discovered" if name.encode() in prompt else "missing or unavailable"
                              for name in agents}}


def doctor(shared, args):
    report = {}

    def check(name, action):
        try:
            report[name] = action()
        except (ph.HarnessError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
            report[name] = f"Unavailable: {exc}"

    def static_native():
        receipt = read_json(shared.root, "native.json")
        effective = "AGENTS.override.md" if (ph.read_target(shared.codex, "AGENTS.override.md") or b"").strip() else "AGENTS.md"
        instructions = ph.read_target(shared.codex, effective)
        ph.require(receipt["global"] == effective and instructions and
                   ph.content_hash("AGENTS.md", instructions) == receipt["instructions"],
                   f"Effective instructions changed at {shared.codex / effective}")
        agents = []
        for name, baseline in receipt["files"].items():
            path = Path(name)
            data = path.read_bytes()
            ph.require(ph.digest(data) == baseline, f"Native entry differs from baseline: {path}")
            if path.suffix == ".toml":
                agents.append(tomllib.loads(data.decode())["name"])
        return {"global_instructions": str(shared.codex / effective), "agents_installed": agents}

    def git_check():
        source = canonical(shared)
        for identity in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
            ph.git(source, "var", identity)
        git_dir = Path(os.fsdecode(ph.git(source, "rev-parse", "--absolute-git-dir").strip()))
        writable(git_dir)
        return "Git identity and metadata write probe passed. Commit hooks and signing run during a real commit."

    def auth_status():
        gh = shutil.which("gh")
        if not gh:
            return "gh unavailable. Git can use its configured credential helper."
        ok = subprocess.run([gh, "auth", "status", "--hostname", "github.com"],
                            capture_output=True, timeout=15).returncode == 0
        return "gh authenticated" if ok else "gh did not report an authenticated GitHub account"

    def remote_status():
        source = canonical(shared)
        verify_remote(source, shared.config()["upstream"])
        remote_git(source, "ls-remote", "--exit-code", "origin", "HEAD")
        return "Configured origin is reachable. A public read does not verify write authorization."

    target = Path(args.target).resolve() if args.target else Path.cwd()
    check("installation", lambda: shared.status(args.target))
    check("canonical_checkout", lambda: str(canonical(shared)))
    check("shared_release_access", lambda: writable(shared.root / "releases"))
    check("git_commit_capability", git_check)
    check("native_files", static_native)
    if args.client:
        check("codex_skill_discovery", lambda: client_checks(shared, target))
        check("codex_instructions_and_agents", lambda: instruction_probe(shared, target))
    else:
        report["codex_discovery"] = "Run with --client to probe the installed Codex executable."
    if args.remote or args.publish_check:
        check("github_authentication", auth_status)
        check("remote_read", remote_status)
    if args.publish_check:
        check("publication_dry_run", lambda: publish(shared, args.publish_check, dry_run=True))
    print(json.dumps(report, indent=2))
