#!/usr/bin/env python3
"""Install the weekly automation for this vault, on Linux (systemd user timer), macOS (launchd) or Windows (Task Scheduler).

Usage:
    python3 install.py <vault>                stage 1 only (sync + PDF->Markdown); run stage 2 yourself
    python3 install.py <vault> claude|codex   stage 1, then stage 2 with that agent automatically
    add --print to only show what would be installed

Every system runs on Sundays at 03:00 and catches up a missed Sunday: systemd with Persistent=true, launchd and
Task Scheduler by also starting weekly_run.py at login, which does nothing if this week's sync already succeeded.
"""
import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
LABEL = "ilias-sync.weekly"
TASK = "ILIAS weekly sync"


def systemd_units(vault: Path, agent: str | None, python: str) -> dict[str, str]:
    skills = os.path.relpath(HERE.parents[1], vault).replace(os.sep, "/")
    onevent = ("OnSuccess=ilias-weekly-integrate.service\nOnFailure=ilias-weekly-integrate.service"
               if agent else "")
    out = {}
    names = ["ilias-weekly-sync.service", "ilias-weekly-sync.timer"] + (["ilias-weekly-integrate.service"] if agent else [])
    for name in names:
        lines = []
        for line in (HERE / "systemd" / name).read_text(encoding="utf-8").splitlines():
            if line == "@ONEVENT@":
                if onevent:
                    lines.append(onevent)
                continue
            lines.append(line.replace("@VAULT@", str(vault)).replace("@PYTHON@", python)
                         .replace("@SKILLS@", skills).replace("@AGENT@", agent or ""))
        out[name] = "\n".join(lines) + "\n"
    return out


def weekly_args(vault: Path, agent: str | None, python: str) -> list[str]:
    return [python, str(HERE / "weekly_run.py"), str(vault), "--log"] + (["--agent", agent] if agent else [])


def launchd_plist(vault: Path, agent: str | None, python: str) -> str:
    args = "".join(f"\n    <string>{escape(a)}</string>" for a in weekly_args(vault, agent, python))
    path = os.environ.get("PATH", "/usr/bin:/bin")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key>
  <array>{args}
  </array>
  <key>WorkingDirectory</key><string>{escape(str(vault))}</string>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>{escape(path)}</string></dict>
  <key>StartCalendarInterval</key>
  <dict><key>Weekday</key><integer>0</integer><key>Hour</key><integer>3</integer><key>Minute</key><integer>0</integer></dict>
  <key>RunAtLoad</key><true/>
</dict>
</plist>
"""


def task_xml(vault: Path, agent: str | None, python: str) -> str:
    args = weekly_args(vault, agent, python)
    cmdline = " ".join(f'"{a}"' for a in args[1:])
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>ILIAS weekly sync and note integration</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>2026-01-04T03:00:00</StartBoundary>
      <ScheduleByWeek><DaysOfWeek><Sunday/></DaysOfWeek><WeeksInterval>1</WeeksInterval></ScheduleByWeek>
    </CalendarTrigger>
    <LogonTrigger><Delay>PT5M</Delay></LogonTrigger>
  </Triggers>
  <Settings>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <ExecutionTimeLimit>PT14H</ExecutionTimeLimit>
  </Settings>
  <Actions>
    <Exec>
      <Command>{escape(args[0])}</Command>
      <Arguments>{escape(cmdline)}</Arguments>
      <WorkingDirectory>{escape(str(vault))}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def system() -> str:
    return {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}.get(platform.system(), "other")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("vault")
    ap.add_argument("agent", nargs="?", choices=["claude", "codex"])
    ap.add_argument("--print", action="store_true", help="only print what would be installed")
    ap.add_argument("--system", choices=["linux", "macos", "windows"], default=None, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    vault = Path(a.vault).resolve()
    if not vault.is_dir():
        print(f"not a folder: {vault}", file=sys.stderr)
        return 2
    sysname = a.system or system()
    python = sys.executable
    if sysname == "linux":
        units = systemd_units(vault, a.agent, python)
        dest = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"
        if a.print:
            for name, text in units.items():
                print(f"# {dest / name}\n{text}")
            return 0
        if not shutil.which("systemctl"):
            print("systemctl not found: this installer needs systemd on Linux", file=sys.stderr)
            return 2
        dest.mkdir(parents=True, exist_ok=True)
        for name, text in units.items():
            (dest / name).write_text(text, encoding="utf-8")
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "--user", "enable", "--now", "ilias-weekly-sync.timer"], check=True)
        subprocess.run(["systemctl", "--user", "list-timers", "ilias-weekly-sync.timer", "--no-pager"])
        return 0
    if sysname == "macos":
        plist = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
        text = launchd_plist(vault, a.agent, python)
        if a.print:
            print(f"# {plist}\n{text}")
            return 0
        plist.parent.mkdir(parents=True, exist_ok=True)
        uid = str(os.getuid())
        subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(plist)], capture_output=True)
        plist.write_text(text, encoding="utf-8")
        subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", str(plist)], check=True)
        print(f"installed {plist}; log: ~/.local/state/ilias-sync/weekly.log")
        return 0
    if sysname == "windows":
        text = task_xml(vault, a.agent, python)
        if a.print:
            print(text)
            return 0
        xml = Path.home() / ".local" / "state" / "ilias-sync" / "weekly_task.xml"
        xml.parent.mkdir(parents=True, exist_ok=True)
        xml.write_text(text, encoding="utf-16")
        subprocess.run(["schtasks", "/Create", "/TN", TASK, "/XML", str(xml), "/F"], check=True)
        print(f'installed task "{TASK}"; log: %USERPROFILE%\\.local\\state\\ilias-sync\\weekly.log')
        return 0
    print(f"unsupported system: {platform.system()}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
