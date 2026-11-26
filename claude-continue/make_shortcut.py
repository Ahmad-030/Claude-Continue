"""
make_shortcut.py  -  creates a Desktop icon that runs claude_continue_real.py

Put these 4 files in the SAME folder (for example your claudee folder):
    claude_continue_real.py
    Run Claude Continue.bat
    claude_continue.ico
    make_shortcut.py
Then run once:   python make_shortcut.py
A "Claude Continue" icon appears on your Desktop. Double-click it to run.
"""
import subprocess
import sys
from pathlib import Path

here = Path(__file__).parent.resolve()
bat = here / "Run Claude Continue.bat"
ico = here / "claude_continue.ico"

for f in (bat, ico, here / "claude_continue_real.py"):
    if not f.exists():
        sys.exit(f"Missing file: {f.name} (keep all 4 files in the same folder)")

ps = f'''
$desktop = [Environment]::GetFolderPath("Desktop")
$lnk = Join-Path $desktop "Claude Continue.lnk"
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = "{bat}"
$s.WorkingDirectory = "{here}"
$s.IconLocation = "{ico},0"
$s.Description = "Continue all Claude chats in every Chrome profile"
$s.Save()
Write-Output $lnk
'''
r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                   capture_output=True, text=True)
if r.returncode == 0:
    print("Shortcut created:", r.stdout.strip())
else:
    print("Could not create shortcut:", r.stderr.strip())
