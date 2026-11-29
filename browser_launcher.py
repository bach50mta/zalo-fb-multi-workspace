import os
import subprocess
from pathlib import Path
from config_manager import get_profile_dir, load_accounts

ZALO_WEB_URL = "https://chat.zalo.me"

def find_browser_executable() -> Path:
    """Tự động tìm Chrome hoặc Edge đã cài trên windows"""
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
        Path(local_app_data) / "Google/Chrome/Application/chrome.exe",
        Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
        Path("C:/Program Files/Microsoft/Edge/Application/msedge.exe"),
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("Không tìm thấy Google Chrome hoặc Edge trên máy!")

def launch_account(account_id: str, target_url: str | None = None) -> subprocess.Popen:
    """Mở cửa sổ ứng dụng độc lập cho account_id chỉ định."""
    browser_exe = find_browser_executable()
    profile_dir = get_profile_dir(account_id)
    if target_url is None:
        acc_map = {acc["id"]: acc for acc in load_accounts()}
        target_url = acc_map.get(account_id, {}).get("url") or ZALO_WEB_URL

    cmd =[
        str(browser_exe),
        f"--user-data-dir={profile_dir}",
        f"--app={target_url}",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    print(f"Đang mở {target_url} cho tài khoản: {account_id}...")
    return subprocess.Popen(cmd)

def launch_all_accounts() -> int:
    """Mở cùng lúc tất cả tài khoản zalo đang có trong dánh sách"""
    accounts = load_accounts()
    for acc in accounts:
        launch_account(acc["id"])
    return len(accounts)

if __name__ == "__main__":
    count = launch_all_accounts()
    print(f"Đã bật {count} cửa sổ Zalo độc lập")