"""
claude_continue_real.py
Uses COPIES of your real, already-logged-in Chrome profiles, opens claude.ai
in each, and sends "continue" in the most recent chats.

PROFILE NUMBERS = Chrome's own folder numbers:
    0 = "Default",  1 = "Profile 1",  2 = "Profile 2",  ...  9 = "Profile 9"
(Run with --list to see which number is which profile.)

RUN:
    pip install playwright
    python claude_continue_real.py                 -> uses PROFILE_NUMBERS below
    python claude_continue_real.py 1 2 5           -> uses only Profile 1, 2, 5
    python claude_continue_real.py --list          -> shows numbers and names
    python claude_continue_real.py --login         -> opens every profile so you can log in
                                                      to Claude ONCE (saved for later runs)
    python claude_continue_real.py --refresh       -> re-copy from real Chrome (this ERASES
                                                      logins you made in the copies!)
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

# ---------------- SETTINGS ----------------
PROFILE_NUMBERS = [1, 2, 3, 4, 5, 6, 7, 8, 9]   # 0 = Default
CHATS_PER_PROFILE = 1
MESSAGE = "continue, and give me the complete project as a ZIP file again"
DELAY_BETWEEN_CHATS = 4
# Pages that list your chats (tried in order). Chat links look like claude.ai/chat/<id>
LIST_URLS = ["https://claude.ai/chats", "https://claude.ai/new"]
CHROME_DIR = Path(os.environ["LOCALAPPDATA"]) / "Google" / "Chrome" / "User Data"
COPY_DIR = Path(__file__).parent / "chrome_copies"
# ZIPs / files from Claude are saved here with their REAL names (your normal Downloads)
DOWNLOAD_DIR = Path.home() / "Downloads"
AUTO_DOWNLOAD = True       # click the download button on files Claude creates
MAX_WAIT_MINUTES = 30      # how long to wait for Claude to finish each chat
DL_SELECTOR = ('button[aria-label*="ownload" i], a[aria-label*="ownload" i], '
               'a[download]')
STOP_SELECTOR = 'button[aria-label*="Stop" i]'   # visible while Claude is writing
# ------------------------------------------

SKIP_DIRS = {"Cache", "Code Cache", "GPUCache", "DawnCache", "GrShaderCache",
             "ShaderCache", "Media Cache", "CacheStorage", "Crashpad"}


def folder_for(n):
    return "Default" if n == 0 else f"Profile {n}"


def profile_info():
    state = json.loads((CHROME_DIR / "Local State").read_text(encoding="utf-8"))
    return state["profile"]["info_cache"]


def show_list():
    info = profile_info()
    print("\nNumber  Folder       Name / Email")
    for folder, d in info.items():
        num = 0 if folder == "Default" else folder.replace("Profile ", "")
        print(f"{num:<7} {folder:<12} {d.get('name','')}  {d.get('user_name','')}")
    print()


def close_chrome():
    """Close every Chrome process so cookie/login files are not locked."""
    os.system("taskkill /IM chrome.exe >nul 2>&1")      # polite
    time.sleep(5)
    os.system("taskkill /F /IM chrome.exe /T >nul 2>&1")  # force leftovers
    time.sleep(3)


def copy_tree(src, dst):
    failed = []
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs
                   if d not in SKIP_DIRS and not d.startswith("optimization_guide")]
        rel = Path(root).relative_to(src)
        (dst / rel).mkdir(parents=True, exist_ok=True)
        for f in files:
            ok = False
            for _ in range(3):
                try:
                    shutil.copy2(Path(root) / f, dst / rel / f)
                    ok = True
                    break
                except Exception:
                    time.sleep(1)
            if not ok:
                failed.append(str(rel / f))
    return failed


def copy_profile(n):
    folder = folder_for(n)
    dest = COPY_DIR / f"p{n}"
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    shutil.copy2(CHROME_DIR / "Local State", dest / "Local State")
    failed = copy_tree(CHROME_DIR / folder, dest / folder)
    if any(f.endswith("Cookies") for f in failed):
        print("   WARNING: login cookies were locked and NOT copied. "
              "Make sure Chrome is fully closed and run with --refresh.")
    elif failed:
        print(f"   {len(failed)} locked files skipped (logins were copied)")
    # avoid the "Chrome didn't shut down correctly / Restore pages?" bubble
    prefs = dest / folder / "Preferences"
    try:
        data = json.loads(prefs.read_text(encoding="utf-8"))
        data.setdefault("profile", {})["exit_type"] = "Normal"
        data["profile"]["exited_cleanly"] = True
        prefs.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        pass


def attach_download_saver(ctx, label):
    """Save every file Claude produces (ZIPs etc.) under its real name."""
    def on_download(download):
        try:
            DOWNLOAD_DIR.mkdir(exist_ok=True)
            name = download.suggested_filename or "download"
            dest = DOWNLOAD_DIR / name
            i = 1
            while dest.exists():
                dest = DOWNLOAD_DIR / f"{Path(name).stem} ({i}){Path(name).suffix}"
                i += 1
            download.save_as(str(dest))
            print(f"[{label}] saved file: {dest}")
        except Exception as e:
            print(f"[{label}] could not save download: {str(e).splitlines()[0]}")

    def hook(pg):
        pg.on("download", on_download)

    for pg in ctx.pages:
        hook(pg)
    ctx.on("page", hook)


def safe_goto(page, url, timeout=90000):
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=timeout)
    except Exception as e:
        print(f"   (slow load, continuing: {str(e).splitlines()[0]})")


def send_message(page, url):
    safe_goto(page, url)
    box = page.locator('div[contenteditable="true"]').first
    box.wait_for(timeout=60000)
    time.sleep(3)
    try:
        before = page.locator(DL_SELECTOR).count()   # files from older replies
    except Exception:
        before = 0
    box.click()
    page.keyboard.press("Control+A")      # clear any half-typed draft first
    page.keyboard.press("Backspace")
    page.keyboard.type(MESSAGE)
    time.sleep(0.5)
    page.keyboard.press("Enter")
    return before


def wait_and_download(jobs, on_status=None, should_stop=None):
    """Wait until Claude finishes in each chat, then download the NEW files."""
    if not jobs:
        return
    print(f"\nWaiting for Claude to finish (up to {MAX_WAIT_MINUTES} min) "
          f"and downloading new files to {DOWNLOAD_DIR} ...")
    deadline = time.time() + MAX_WAIT_MINUTES * 60
    pending = list(jobs)
    for j in pending:
        j["last"], j["stable"] = j["before"], 0

    while pending and time.time() < deadline and not (should_stop and should_stop()):
        for job in list(pending):
            pg = job["page"]
            try:
                count = pg.locator(DL_SELECTOR).count()
                generating = pg.locator(STOP_SELECTOR).count() > 0
            except Exception:
                pending.remove(job)
                if on_status:
                    on_status(job, "Failed")
                continue
            if count > job["before"] and not generating:
                if count == job["last"]:
                    job["stable"] += 1
                else:
                    job["last"], job["stable"] = count, 0
                if job["stable"] >= 3:          # unchanged for ~15 seconds
                    btns = pg.locator(DL_SELECTOR)
                    for i in range(job["before"], count):
                        try:
                            btns.nth(i).click(timeout=10000)
                            pg.wait_for_timeout(3000)   # lets the save finish
                        except Exception as e:
                            print(f"[{job['name']}] click failed: "
                                  f"{str(e).splitlines()[0]}")
                    print(f"[{job['name']}] downloaded {count - job['before']} file(s)")
                    if on_status:
                        on_status(job, "Downloaded")
                    pending.remove(job)
            else:
                job["last"], job["stable"] = count, 0
        if pending:
            try:
                pending[0]["page"].wait_for_timeout(5000)   # keeps events flowing
            except Exception:
                time.sleep(5)

    for job in pending:
        if on_status:
            on_status(job, "Stopped" if (should_stop and should_stop()) else "No file")
        print(f"[{job['name']}] no downloadable file appeared (maybe this reply "
              f"had no file). Saved a screenshot in the 'debug' folder.")
        try:
            dbg = Path(__file__).parent / "debug"
            dbg.mkdir(exist_ok=True)
            job["page"].screenshot(path=str(dbg / f"{job['name'].replace(' ', '_')}.png"))
        except Exception:
            pass


def launch_profile(p, n):
    """Start Chrome on the saved copy of profile number n."""
    return p.chromium.launch_persistent_context(
        str(COPY_DIR / f"p{n}"),
        channel="chrome",
        headless=False,
        no_viewport=True,
        chromium_sandbox=True,
        ignore_default_args=["--enable-automation"],
        args=[
            f"--profile-directory={folder_for(n)}",
            "--start-maximized",
            "--hide-crash-restore-bubble",
            "--test-type",
            "--disable-blink-features=AutomationControlled",
        ],
    )


def get_chat_links(page):
    """Return chat links, newest first. Raises if none (usually: not logged in)."""
    for list_url in LIST_URLS:
        safe_goto(page, list_url)
        try:
            page.wait_for_selector('a[href*="/chat/"]', timeout=30000)
        except Exception:
            continue
        time.sleep(2)
        links = page.eval_on_selector_all(
            'a[href*="/chat/"]', "els => els.map(e => e.href)")
        links = [u for u in dict.fromkeys(links) if "/chat/" in u]
        if links:
            return links
    raise RuntimeError("no chats")


def main():
    if "--list" in sys.argv:
        show_list()
        return

    cli_numbers = [int(a) for a in sys.argv[1:] if a.isdigit()]
    numbers = cli_numbers or PROFILE_NUMBERS
    info = profile_info()

    valid = []
    for n in numbers:
        if folder_for(n) in info and (CHROME_DIR / folder_for(n)).exists():
            valid.append(n)
        else:
            print(f"Profile {n} does not exist, skipping (use --list).")
    if not valid:
        print("No valid profiles selected.")
        return

    need_copy = "--refresh" in sys.argv or any(
        not (COPY_DIR / f"p{n}").exists() for n in valid
    )
    if need_copy:
        ans = input("\nChrome must be closed to copy your logins.\n"
                    "Press Enter to close ALL Chrome windows automatically "
                    "(save your work first!), or type n to close them yourself: ")
        if ans.strip().lower() == "n":
            input("Close all Chrome windows (also in the system tray), then press Enter...")
        else:
            close_chrome()
        COPY_DIR.mkdir(exist_ok=True)
        for n in valid:
            name = info[folder_for(n)].get("name", "")
            if "--refresh" in sys.argv or not (COPY_DIR / f"p{n}").exists():
                print(f"Copying profile {n} ({name}) ...")
                copy_profile(n)
        print("Copy done.\n")

    with sync_playwright() as p:
        contexts = []
        jobs = []
        for n in valid:
            name = f"Profile {n} - {info[folder_for(n)].get('name','')}"
            try:
                ctx = p.chromium.launch_persistent_context(
                    str(COPY_DIR / f"p{n}"),
                    channel="chrome",
                    headless=False,
                    no_viewport=True,
                    chromium_sandbox=True,
                    ignore_default_args=["--enable-automation"],
                    args=[
                        f"--profile-directory={folder_for(n)}",
                        "--start-maximized",
                        "--hide-crash-restore-bubble",
                        "--test-type",  # hides the unsupported-flag warning bar
                        "--disable-blink-features=AutomationControlled",
                    ],
                )
            except Exception as e:
                print(f"[{name}] could not launch Chrome: {str(e).splitlines()[0]}")
                continue

            contexts.append(ctx)
            attach_download_saver(ctx, name)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            print(f"[{name}] opening claude.ai ...")

            if "--login" in sys.argv:
                safe_goto(page, "https://claude.ai/new")
                continue

            links = []
            try:
                for list_url in LIST_URLS:
                    safe_goto(page, list_url)
                    try:
                        page.wait_for_selector('a[href*="/chat/"]', timeout=30000)
                    except Exception:
                        continue
                    time.sleep(2)
                    links = page.eval_on_selector_all(
                        'a[href*="/chat/"]', "els => els.map(e => e.href)")
                    links = [u for u in dict.fromkeys(links) if "/chat/" in u]
                    if links:
                        break
                if not links:
                    raise RuntimeError("no chats")
                links = links[:CHATS_PER_PROFILE]
                print(f"[{name}] continuing {len(links)} chats")
                for url in links:
                    tab = ctx.new_page()
                    try:
                        before = send_message(tab, url)
                        jobs.append({"page": tab, "name": name, "before": before})
                    except Exception as e:
                        print(f"[{name}] chat failed: {str(e).splitlines()[0]}")
                    time.sleep(DELAY_BETWEEN_CHATS)
            except Exception:
                print(f"[{name}] no chats found - probably not logged in to "
                      f"Claude here. Log in once in this window; it is remembered.")

        if "--login" in sys.argv:
            input("\nLog in to Claude in every window (Continue with Google -> passkey "
                  "works), then press Enter here to save and close...")
        else:
            if AUTO_DOWNLOAD:
                try:
                    wait_and_download(jobs)
                except KeyboardInterrupt:
                    print("\nSkipped waiting.")
            input("\nDone. Press Enter to close all windows...")
        for c in contexts:
            try:
                c.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
