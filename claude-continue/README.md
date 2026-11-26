# Claude Continue

A small Windows desktop tool that opens your Chrome profiles, goes to the latest Claude chat in each one, sends a message (for example "continue"), waits for Claude to finish and downloads any file it creates (like a ZIP) under its real name.

Built with Python, Playwright and Tkinter.

## Features
- Desktop window listing every Chrome profile by **email or name**, with live status
- Pick which profiles to run with a checkbox
- Sends your own message in the latest chat of each profile
- Waits for Claude to finish, then downloads new files automatically
- Saves files with their real names to your Downloads folder (or any folder you choose)
- Command-line mode too (`claude_continue_real.py`)

## Requirements
- Windows, Google Chrome, Python 3.10+
- `pip install -r requirements.txt`

## Quick start
1. Put all files in one folder and run `pip install -r requirements.txt`.
2. Start the window: `python claude_continue_app.py` (or double-click `Run Claude Continue.bat`).
3. Tick your profiles and click **Log in to profiles**. Log in to Claude once in each window, then click **Done logging in**.
4. Click **Run selected profiles**.

Optional: `python make_shortcut.py` creates a desktop icon.

## Command line
```
python claude_continue_real.py --list        # show profile numbers
python claude_continue_real.py 1 2 5         # run only those profiles
python claude_continue_real.py --login       # one-time login
```
Profile numbers are Chrome's own: 0 = Default, 1 = "Profile 1", and so on.

## How it works
Newer Chrome versions block automation of your real profiles, so the tool works on **copies** of them (in `chrome_copies/`). Chrome's cookie encryption means a copied profile cannot keep your Claude login, so you log in once per profile; the login is then saved in the copy.

## Important
- **Never commit or share `chrome_copies/`.** It contains your browser data and logins. It is already in `.gitignore`.
- This tool automates the claude.ai website. That may go against Anthropic's terms for the consumer product, which generally allow automated access only through the API. Use it at your own risk and keep your usage sensible. This project is not affiliated with or endorsed by Anthropic.
- Tested on Windows with Chrome. Claude's page layout can change, which may require updating the selectors in `claude_continue_real.py`.

## License
MIT
