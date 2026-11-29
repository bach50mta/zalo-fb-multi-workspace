import json
import re
import shutil
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PROFILES_DIR = DATA_DIR / "profiles"
ACCOUNTS_FILE = DATA_DIR / "accounts.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
DEFAULT_ZALO_URL = "https://chat.zalo.me"


def normalize_url(url: str) -> str:
    clean_url = url.strip() or DEFAULT_ZALO_URL
    if not clean_url.startswith(("http://", "https://")):
        clean_url = f"https://{clean_url}"
    return clean_url

def load_accounts() -> list[dict]:
    if not ACCOUNTS_FILE.exists():
        return []
    text = ACCOUNTS_FILE.read_text(encoding="utf-8")
    return json.loads(text)

def save_accounts(accounts: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    text = json.dumps(accounts, ensure_ascii=False, indent=2)
    ACCOUNTS_FILE.write_text(text, encoding="utf-8")

def get_profile_dir(account_id: str) -> Path:
    profile_dir = PROFILES_DIR / account_id
    profile_dir.mkdir(parents=True, exist_ok=True)
    return profile_dir.resolve()

def generate_account_id(name: str, existing_ids: set[str]) -> str:
    """Tự động sinh ID duy nhất từ tên hiển thị (không dấu, viết thường)."""
    normalized = unicodedata.normalize("NFKD", name or "")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_text).strip("_") or "acc"

    if slug not in existing_ids:
        return slug
    counter = 2
    while f"{slug}_{counter}" in existing_ids:
        counter += 1
    return f"{slug}_{counter}"


def add_account(
    account_id: str | None = None,
    name: str = "",
    note: str = "",
    url: str = DEFAULT_ZALO_URL,
) -> dict:
    accounts = load_accounts()
    existing_ids = {acc["id"] for acc in accounts}

    if account_id is None or not account_id.strip():
        clean_id = generate_account_id(name, existing_ids)
    else:
        clean_id = account_id.strip().lower().replace(" ", "_")
        if clean_id in existing_ids:
            raise ValueError(f"Tài khoản {clean_id} đã tồn tại")

    clean_name = name.strip() or clean_id
    new_acc = {
        "id": clean_id,
        "name": clean_name,
        "note": note.strip(),
        "url": normalize_url(url),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    accounts.append(new_acc)
    save_accounts(accounts)
    get_profile_dir(clean_id)
    return new_acc


def update_account(account_id: str, name: str, note: str = "") -> dict:
    """Cập nhật tên hiển thị và ghi chú của tài khoản."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Tên hiển thị không được để trống")

    accounts = load_accounts()
    for acc in accounts:
        if acc["id"] == account_id:
            acc["name"] = clean_name
            acc["note"] = note.strip()
            save_accounts(accounts)
            return acc
    raise ValueError(f"Không tìm thấy tài khoản '{account_id}'")

def delete_account(account_id: str) -> bool:
    accounts = load_accounts()
    remaining = [acc for acc in accounts if acc["id"] != account_id]
    if len(remaining) == len(accounts):
        return False

    save_accounts(remaining)
    profile_dir = PROFILES_DIR/account_id
    if profile_dir.exists():
        shutil.rmtree(profile_dir, ignore_errors=True)
    return True


def load_settings() -> dict:
    defaults = {"sound_enabled": True, "autostart_enabled": True}
    if not SETTINGS_FILE.exists():
        return defaults
    try:
        loaded = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return {**defaults, **loaded}
    except (OSError, json.JSONDecodeError):
        return defaults


def save_settings(settings: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def build_autostart_command() -> str:
    """Tạo lệnh khởi động cho Windows Registry Run."""
    exe = Path(sys.executable).resolve()
    if getattr(sys, "frozen", False):
        return f'"{exe}"'
    app_script = Path(__file__).resolve().parent / "workspace_app.py"
    return f'"{exe}" "{app_script}"'


def set_windows_autostart(
    enabled: bool,
    app_name: str = "MultiAccountWorkspace",
) -> bool:
    """Bật hoặc tắt tự động khởi động cùng Windows (HKCU Run, không cần quyền Admin)."""
    if sys.platform != "win32":
        return False
    import winreg

    run_key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            run_key_path,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, build_autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, app_name)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False

if __name__ == "__main__":
    # tạo sẵn 2 tài khoản mặc định nếu danh sách đang trống
    if not load_accounts():
        add_account("zalo_1", "Zalo Cá nhân", "Tài khoản chính")
        add_account("zalo_2", "Zalo Công việc", "Tài khoản Freelance")
    print("Danh sách tài khoản hiện có: ", load_accounts())