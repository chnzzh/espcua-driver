#!/usr/bin/env python3
"""Cross-platform installer & live updater for espcua-driver repo-local/global skills, MCP server, and CLI."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from espcua.harnesses import (  # noqa: E402
    DEFAULT_PROJECT_HARNESSES,
    SKILL_NAME,
    ensure_gitignore_entries,
    parse_harnesses,
    setup_project_harnesses,
    teardown_project_harnesses,
)

MCP_BIN_NAME = "espcua-mcp"
PACKAGE_NAME = "espcua"


def _agent_dirs(home: Path) -> dict[str, Path]:
    return {
        "antigravity": home / ".gemini" / "config" / "skills",
        "claude": home / ".claude" / "skills",
        "codex": home / ".codex" / "skills",
        "dsh": home / ".dsh" / "skills",
        "agents": home / ".agents" / "skills",
    }


def _default_agent_targets(home: Path) -> list[str]:
    targets = ["agents", "antigravity"]
    if (home / ".claude").exists():
        targets.append("claude")
    if (home / ".codex").exists():
        targets.append("codex")
    if (home / ".dsh").exists():
        targets.append("dsh")
    return targets


def _remove_path(path: Path) -> bool:
    if path.is_symlink() or path.is_file():
        path.unlink()
        return True
    if path.is_dir():
        shutil.rmtree(path)
        return True
    return False


def _copy_tree_clean(src: Path, dst: Path) -> None:
    _remove_path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store", "*.egg-info"),
    )


def _make_executable(path: Path) -> None:
    if os.name == "nt" or not path.exists():
        return
    try:
        mode = path.stat().st_mode
        path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except OSError:
        pass


def _install_skill_target(skill_src: Path, pkg_src: Path, dst: Path, link_mode: bool) -> str:
    _remove_path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if link_mode:
        try:
            dst.symlink_to(skill_src.resolve(), target_is_directory=True)
            _make_executable(skill_src / "scripts" / SKILL_NAME)
            _make_executable(skill_src / "scripts" / MCP_BIN_NAME)
            return f"{dst} -> {skill_src.resolve()}"
        except OSError:
            pass

    _copy_tree_clean(skill_src, dst)
    _copy_tree_clean(pkg_src, dst / "scripts" / PACKAGE_NAME)
    _make_executable(dst / "scripts" / SKILL_NAME)
    _make_executable(dst / "scripts" / MCP_BIN_NAME)
    return str(dst)


def _write_project_host_config(
    project_root: Path,
    host: str,
    allow_power_control: bool,
    mcp_include_image: Optional[bool] = None,
) -> list[str]:
    written: list[str] = []
    local_cfg = project_root / ".espcua.local.json"
    payload: dict = {
        "host": (host or "").strip() or "espcua.local",
        "port": 80,
        "timeout": 5.0,
        "allow_power_control": bool(allow_power_control),
    }
    if mcp_include_image is not None:
        payload["mcp_include_image"] = bool(mcp_include_image)
    local_cfg.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    written.append(str(local_cfg))

    example_cfg = project_root / ".espcua.json.example"
    if not example_cfg.exists():
        example_cfg.write_text(
            json.dumps(
                {"host": "espcua.local", "port": 80, "timeout": 5.0, "allow_power_control": False},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        written.append(str(example_cfg))

    if ensure_gitignore_entries(project_root, [".espcua.local.json"]):
        written.append(f"{project_root / '.gitignore'} (+ .espcua.local.json)")
    return written


def _try_tool_install(repo_root: Path, editable: bool) -> Optional[str]:
    for tool in ("uv", "pipx"):
        exe = shutil.which(tool)
        if not exe:
            continue
        cmd = [exe, "tool", "install", "--force"] if tool == "uv" else [exe, "install", "--force"]
        if editable:
            cmd.append("--editable")
        cmd.append(str(repo_root))

        print(f"Trying {tool} install ({'editable' if editable else 'copy'}) from {repo_root} ...")
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        except OSError:
            continue
        if proc.returncode == 0:
            print(f"Installed CLI via {tool}.")
            return tool
        lines = (proc.stderr or proc.stdout or "").strip().splitlines()
        msg = lines[-1] if lines else f"exit code {proc.returncode}"
        print(f"Note: {tool} install skipped ({msg}); using zero-dependency launcher.")
    return None


def _write_standalone_launcher(bin_dir: Path, name: str, import_root: Path, module: str) -> Path:
    py_exec = sys.executable or "python3"
    launcher_posix = bin_dir / name
    launcher_posix.write_text(
        f"#!{py_exec}\n"
        f"import sys\n"
        f"sys.path.insert(0, {str(import_root)!r})\n"
        f"from {module} import main\n"
        f"if __name__ == '__main__':\n"
        f"    raise SystemExit(main())\n",
        encoding="utf-8",
    )
    _make_executable(launcher_posix)
    if os.name == "nt":
        cmd_wrapper = bin_dir / f"{name}.cmd"
        cmd_wrapper.write_text(f'@echo off\r\n"{py_exec}" "{launcher_posix}" %*\r\n', encoding="utf-8")
        return cmd_wrapper
    return launcher_posix


def _install_standalone_cli(repo_root: Path, home: Path, link_mode: bool) -> Path:
    bin_dir = home / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)

    if link_mode:
        import_root = repo_root.resolve()
    else:
        share_dir = home / ".local" / "share" / SKILL_NAME
        share_dir.mkdir(parents=True, exist_ok=True)
        _copy_tree_clean(repo_root / PACKAGE_NAME, share_dir / PACKAGE_NAME)
        import_root = share_dir

    cli_launcher = _write_standalone_launcher(bin_dir, SKILL_NAME, import_root, "espcua.cli")
    mcp_launcher = _write_standalone_launcher(bin_dir, MCP_BIN_NAME, import_root, "espcua.mcp_server")
    mode_desc = f"live-linked -> {import_root}" if link_mode else f"copied -> {import_root}"
    print(f"Installed standalone launchers: {cli_launcher}, {mcp_launcher} ({mode_desc})")
    return cli_launcher


def _uninstall(
    home: Path,
    project_dir: Optional[str],
    targets: list[str],
    harnesses: Optional[list[str]],
    remove_cli: bool = True,
    remove_mcp: bool = False,
    remove_local_config: bool = False,
) -> int:
    all_dirs = _agent_dirs(home)
    removed: list[str] = []

    for name in targets:
        skill_path = all_dirs[name] / SKILL_NAME
        if _remove_path(skill_path):
            removed.append(str(skill_path))

    if project_dir:
        proj_root = Path(project_dir).expanduser().resolve()
        if remove_mcp or harnesses:
            rm_canon = (not harnesses) or any("all" in str(x).lower().split(",") for x in harnesses)
            td = teardown_project_harnesses(
                proj_root,
                harnesses=harnesses,
                remove_canonical_skill=rm_canon,
                remove_local_config=remove_local_config,
            )
            removed.extend(td["removed"])
        else:
            for rel in (".agents", ".claude", ".dsh"):
                proj_skill = proj_root / rel / "skills" / SKILL_NAME
                if _remove_path(proj_skill):
                    removed.append(str(proj_skill))
            if remove_local_config:
                local_cfg = proj_root / ".espcua.local.json"
                if _remove_path(local_cfg):
                    removed.append(str(local_cfg))

    if remove_cli:
        for p in (
            home / ".local" / "bin" / SKILL_NAME,
            home / ".local" / "bin" / f"{SKILL_NAME}.cmd",
            home / ".local" / "bin" / MCP_BIN_NAME,
            home / ".local" / "bin" / f"{MCP_BIN_NAME}.cmd",
            home / ".local" / "share" / SKILL_NAME,
        ):
            if _remove_path(p):
                removed.append(str(p))

        for tool, args in (("uv", ["tool", "uninstall", PACKAGE_NAME]), ("pipx", ["uninstall", PACKAGE_NAME])):
            exe = shutil.which(tool)
            if exe:
                subprocess.run([exe, *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)

    if removed:
        print("Removed:")
        for item in removed:
            print(f"  - {item}")
    else:
        print("Nothing to uninstall.")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Install or update espcua-driver repo-local/global skills, MCP, and CLI.")
    parser.add_argument(
        "--all",
        action="store_true",
        help="Install skill into all global agent directories (antigravity, claude, codex, dsh, agents)",
    )
    parser.add_argument(
        "--agent",
        action="append",
        choices=["antigravity", "claude", "codex", "dsh", "agents"],
        help="Target global agent skill directory (repeatable)",
    )
    parser.add_argument(
        "--project",
        default=None,
        help="Repo-local install into <dir>/.agents/skills/espcua-driver (isolated: zero global writes unless --global-cli/--all/--agent is passed)",
    )
    parser.add_argument(
        "-H",
        "--harnesses",
        action="append",
        default=None,
        help=f"With --project: harnesses to project (agy,claude,codex,dsh,cursor,all; default with --mcp: {','.join(DEFAULT_PROJECT_HARNESSES)})",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="With --project: generate repo-local MCP configs across selected harnesses (AGY plugin, .mcp.json, .codex/config.toml, .dsh/)",
    )
    parser.add_argument(
        "--claude-project",
        action="store_true",
        help="With --project: ensure <dir>/.claude/skills/espcua-driver is mounted",
    )
    parser.add_argument(
        "--host",
        default=None,
        help="With --project: write <dir>/.espcua.local.json targeting this KVM IP/hostname",
    )
    parser.add_argument(
        "--allow-power-control",
        action="store_true",
        help="With --project --host: set allow_power_control=true in generated .espcua.local.json (default false)",
    )
    img_grp = parser.add_mutually_exclusive_group()
    img_grp.add_argument(
        "--inline-image",
        dest="mcp_include_image",
        action="store_true",
        default=None,
        help="With --project: set mcp_include_image=true in .espcua.local.json",
    )
    img_grp.add_argument(
        "--no-inline-image",
        dest="mcp_include_image",
        action="store_false",
        default=None,
        help="With --project: set mcp_include_image=false in .espcua.local.json (for text-only DeepSeek models)",
    )
    parser.add_argument(
        "--gitignore-mounts",
        action="store_true",
        help="With --project: append generated harness MCP/skill mount paths to <dir>/.gitignore",
    )
    parser.add_argument(
        "--remove-local-config",
        action="store_true",
        help="With --project --uninstall: also remove <dir>/.espcua.local.json",
    )
    parser.add_argument(
        "--global-cli",
        action="store_true",
        help="Also install global CLI (espcua-driver + espcua-mcp) when using --project",
    )
    parser.add_argument(
        "--skill-only",
        action="store_true",
        help="Install only the skill directory (skip global CLI installation)",
    )
    parser.add_argument(
        "--standalone-cli",
        action="store_true",
        help="Skip uv/pipx and install zero-dependency launchers directly to ~/.local/bin",
    )
    mode_grp = parser.add_mutually_exclusive_group()
    mode_grp.add_argument(
        "--link",
        action="store_true",
        help="Symlink skills and editable-link CLI to this repo so git pull updates everything immediately",
    )
    mode_grp.add_argument(
        "--copy",
        action="store_true",
        help="Copy self-contained files into destination directories instead of symlinking",
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="Run git pull --ff-only in this repo before refreshing installation",
    )
    parser.add_argument(
        "--uninstall",
        action="store_true",
        help="Remove installed skill directories (and global CLI unless scoped to --project/--agent/--skill-only)",
    )

    args = parser.parse_args(argv)
    home = Path.home()
    repo_root = REPO_ROOT
    is_git = (repo_root / ".git").exists()
    global_link_mode = args.link or (is_git and not args.copy)
    project_link_mode = bool(args.link)

    if (args.mcp or args.claude_project or args.harnesses or args.host is not None or args.mcp_include_image is not None) and not args.project:
        print("Error: --mcp, --harnesses, --claude-project, --host, and --no-inline-image require --project <dir>.", file=sys.stderr)
        return 1

    all_global_names = ["antigravity", "claude", "codex", "dsh", "agents"]
    if args.all:
        targets = list(all_global_names)
    elif args.agent:
        targets = list(dict.fromkeys(args.agent))
    elif args.project:
        targets = []
    elif args.uninstall:
        targets = list(all_global_names)
    else:
        targets = _default_agent_targets(home)

    if args.uninstall:
        project_only = bool(args.project and not args.all and not args.agent and not args.global_cli)
        scoped_only = bool(args.skill_only or args.agent or project_only)
        return _uninstall(
            home,
            args.project,
            targets,
            harnesses=args.harnesses,
            remove_cli=not scoped_only,
            remove_mcp=args.mcp,
            remove_local_config=args.remove_local_config,
        )

    if args.update:
        if not is_git:
            print("Error: --update requires a git clone (.git missing).", file=sys.stderr)
            return 1
        print(f"Pulling latest changes in {repo_root} ...")
        pull = subprocess.run(["git", "-C", str(repo_root), "pull", "--ff-only"], check=False)
        if pull.returncode != 0:
            return pull.returncode

    skill_src = repo_root / "skills" / SKILL_NAME
    pkg_src = repo_root / PACKAGE_NAME
    if not skill_src.is_dir() or not pkg_src.is_dir():
        print(f"Error: expected skills/{SKILL_NAME} and {PACKAGE_NAME}/ under {repo_root}", file=sys.stderr)
        return 1

    project_only_install = bool(args.project and not args.all and not args.agent and not args.global_cli)
    install_global_cli = (not args.skill_only) and (not project_only_install)

    if install_global_cli:
        installed_via = None if args.standalone_cli else _try_tool_install(repo_root, editable=global_link_mode)
        if installed_via is None:
            launcher = _install_standalone_cli(repo_root, home, link_mode=global_link_mode)
            bin_dir_str = str(launcher.parent)
            if bin_dir_str not in os.environ.get("PATH", "").split(os.pathsep):
                print(f'Reminder: add {bin_dir_str} to PATH (e.g. export PATH="{bin_dir_str}:$PATH")')

    all_dirs = _agent_dirs(home)
    installed_skills: list[str] = []

    for name in targets:
        installed_skills.append(_install_skill_target(skill_src, pkg_src, all_dirs[name] / SKILL_NAME, global_link_mode))

    extra_notes: list[str] = []
    if args.project:
        proj_root = Path(args.project).expanduser().resolve()
        proj_dst = proj_root / ".agents" / "skills" / SKILL_NAME
        installed_skills.append(_install_skill_target(skill_src, pkg_src, proj_dst, project_link_mode))

        if args.harnesses or args.mcp or args.claude_project:
            if args.harnesses:
                selected_h = parse_harnesses(args.harnesses)
            elif args.mcp:
                selected_h = list(DEFAULT_PROJECT_HARNESSES)
            else:
                selected_h = ["claude"]
            if args.claude_project and "claude" not in selected_h:
                selected_h.append("claude")

            try:
                proj_res = setup_project_harnesses(
                    proj_root,
                    harnesses=selected_h,
                    enable_mcp=bool(args.mcp),
                    prefer_symlink=(not bool(args.copy)),
                    gitignore_mounts=bool(args.gitignore_mounts),
                )
            except Exception as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            for s_item in proj_res["skills"][1:]:
                installed_skills.append(s_item)
            for m_item in proj_res["mcp_configs"]:
                extra_notes.append(f"MCP config: {m_item}")

        if args.host is not None or args.mcp_include_image is not None:
            for item in _write_project_host_config(
                proj_root,
                args.host or "espcua.local",
                args.allow_power_control,
                mcp_include_image=args.mcp_include_image,
            ):
                extra_notes.append(f"Repo config: {item}")

    print("Installed skills:")
    for item in installed_skills:
        print(f"  - {item}")
    for note in extra_notes:
        print(f"  - {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
