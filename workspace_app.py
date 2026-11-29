"""
Zalo Multi-Account Manager - Unified Desktop App (PySide6 + QtWebEngine).

Giao diện 1 cửa sổ duy nhất:
- Bên trái: Sidebar danh sách tài khoản Zalo + nút Thêm / Xóa / Tải lại.
- Bên phải: QStackedWidget chứa các cửa sổ Zalo Web với QWebEngineProfile riêng biệt.
"""

from __future__ import annotations

import os
import re
import sys
import time
import winsound
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QIcon, QMouseEvent
from PySide6.QtWebEngineCore import (
    QWebEngineNotification,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from config_manager import (
    DATA_DIR,
    DEFAULT_ZALO_URL,
    add_account,
    delete_account,
    load_accounts,
    load_settings,
    save_settings,
    set_windows_autostart,
    update_account,
)

UNREAD_DOM_JS = """
(() => {
    let domUnread = 0;
    const els = document.querySelectorAll('.conv-unread, .unread-count');
    for (const el of els) {
        const txt = (el.textContent || '').trim();
        if (/^\\d+\\+?$/.test(txt)) {
            domUnread += parseInt(txt, 10) || 1;
        }
    }
    return { title: document.title || '', domUnread };
})();
"""

ZALO_URL = QUrl(DEFAULT_ZALO_URL)
PLATFORM_PRESETS: list[tuple[str, str]] = [
    ("Zalo Web", "https://chat.zalo.me"),
    ("Facebook", "https://www.facebook.com"),
    ("Messenger", "https://www.messenger.com"),
    ("Tammi", "https://tammi.vn"),
    ("Telegram Web", "https://web.telegram.org"),
    ("Shopee Kênh Người Bán", "https://banhang.shopee.vn"),
    ("TikTok Shop Seller", "https://seller-vn.tiktok.com"),
    ("Tùy chỉnh (tự nhập URL)", ""),
]
QT_PROFILES_DIR = DATA_DIR / "qt_profiles"
CHROME_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def extract_unread_count(title: str) -> int:
    """Tách số tin nhắn chưa đọc từ tiêu đề tab Zalo Web (vd: '(3) Zalo' -> 3)."""
    match = re.search(r"\((\d+)\)", title)
    return int(match.group(1)) if match else 0


def play_notification_sound() -> None:
    """Phát âm thanh thông báo nhẹ của Windows không làm đơ giao diện."""
    try:
        winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)
    except RuntimeError:
        pass


def get_app_icon_path() -> Path:
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base_dir / "app_icon.ico"


class NotificationToast(QWidget):
    """Popup thông báo nổi góc dưới-phải màn hình (luôn hiển thị ổn định trên Windows)."""

    def __init__(self, title: str, message: str, on_click) -> None:
        super().__init__(None)
        self._on_click = on_click
        self.setWindowFlags(
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedWidth(340)
        self.setStyleSheet(
            """
            QWidget {
                background-color: #0f172a;
                color: #f8fafc;
                border: 1px solid #334155;
                border-left: 5px solid #0284c7;
                border-radius: 8px;
            }
            QLabel#toastTitle {
                font-size: 13px;
                font-weight: bold;
                color: #38bdf8;
                border: none;
            }
            QLabel#toastBody {
                font-size: 12px;
                color: #e2e8f0;
                border: none;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)

        title_lbl = QLabel(title)
        title_lbl.setObjectName("toastTitle")
        title_lbl.setWordWrap(True)
        layout.addWidget(title_lbl)

        body_lbl = QLabel(message)
        body_lbl.setObjectName("toastBody")
        body_lbl.setWordWrap(True)
        layout.addWidget(body_lbl)

        self.adjustSize()
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            x = geo.right() - self.width() - 16
            y = geo.bottom() - self.height() - 16
            self.move(x, y)

        QTimer.singleShot(5000, self.close)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if callable(self._on_click):
            self._on_click()
        self.close()
        super().mousePressEvent(event)


class ZaloWebPage(QWebEnginePage):
    """Custom page to open external links (clicked inside Zalo) in the system browser."""

    def createWindow(self, _window_type: QWebEnginePage.WebWindowType) -> QWebEnginePage:
        helper_page = QWebEnginePage(self.profile(), self)

        def open_external(url: QUrl) -> None:
            if url.isValid() and url.scheme() in {"http", "https"}:
                QDesktopServices.openUrl(url)
            helper_page.deleteLater()

        helper_page.urlChanged.connect(open_external)
        return helper_page


class AddAccountDialog(QDialog):
    """Dialog nhập thông tin tài khoản mới (Zalo, Facebook hoặc trang web bất kỳ)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Thêm tài khoản mới")
        self.setMinimumWidth(400)

        layout = QFormLayout(self)

        self.platform_combo = QComboBox()
        for label, _url in PLATFORM_PRESETS:
            self.platform_combo.addItem(label)
        self.platform_combo.currentIndexChanged.connect(self.on_platform_changed)

        self.url_input = QLineEdit(PLATFORM_PRESETS[0][1])
        self.url_input.setPlaceholderText("https://...")

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("vd: Facebook Bán Hàng")
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("vd: Page Shop / CSKH")

        layout.addRow("Nền tảng:", self.platform_combo)
        layout.addRow("Đường dẫn (URL):", self.url_input)
        layout.addRow("Tên hiển thị:", self.name_input)
        layout.addRow("Ghi chú:", self.note_input)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def on_platform_changed(self, index: int) -> None:
        _label, preset_url = PLATFORM_PRESETS[index]
        if preset_url:
            self.url_input.setText(preset_url)
        else:
            self.url_input.clear()
            self.url_input.setFocus()

    def get_values(self) -> tuple[str, str, str]:
        return (
            self.name_input.text(),
            self.note_input.text(),
            self.url_input.text(),
        )


class EditAccountDialog(QDialog):
    """Dialog sửa tên hiển thị và ghi chú của tài khoản."""

    def __init__(self, current_name: str, current_note: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sửa thông tin tài khoản")
        self.setMinimumWidth(360)

        layout = QFormLayout(self)
        self.name_input = QLineEdit(current_name)
        self.note_input = QLineEdit(current_note)

        layout.addRow("Tên hiển thị:", self.name_input)
        layout.addRow("Ghi chú:", self.note_input)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def get_values(self) -> tuple[str, str]:
        return self.name_input.text(), self.note_input.text()


class ZaloUnifiedWindow(QMainWindow):
    """Cửa sổ chính: Sidebar tài khoản bên trái + Webview bên phải."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Multi-Account Workspace Manager")
        self.resize(1280, 800)

        self.views_by_id: dict[str, QWebEngineView] = {}
        self.profiles_by_id: dict[str, QWebEngineProfile] = {}
        self.accounts_by_id: dict[str, dict] = {}
        self.unread_by_id: dict[str, int] = {}
        self.last_title_by_id: dict[str, str] = {}
        self.account_names_by_id: dict[str, str] = {}
        self.last_web_notif_at: dict[str, float] = {}
        self.last_notified_account_id: str | None = None
        self.active_toast: NotificationToast | None = None
        self._force_quit = False
        self._notified_minimize = False
        self.sidebar_collapsed = False
        self.settings = load_settings()
        self.sound_enabled = bool(self.settings.get("sound_enabled", True))
        self.autostart_enabled = bool(self.settings.get("autostart_enabled", True))
        set_windows_autostart(self.autostart_enabled)

        self._setup_tray_icon()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # --- Bên trái: Sidebar ---
        self.sidebar = QWidget()
        self.sidebar.setFixedWidth(240)
        self.sidebar.setStyleSheet(
            """
            QWidget { background-color: #1e293b; color: #f8fafc; }
            QListWidget {
                background-color: #1e293b;
                border: none;
                outline: none;
                font-size: 13px;
            }
            QListWidget::item {
                padding: 12px 10px;
                border-radius: 6px;
                margin: 3px 6px;
            }
            QListWidget::item:selected {
                background-color: #0284c7;
                color: #ffffff;
                font-weight: bold;
            }
            QListWidget::item:hover:!selected {
                background-color: #334155;
            }
            QPushButton {
                background-color: #334155;
                border: none;
                border-radius: 6px;
                padding: 8px 10px;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #475569; }
            QPushButton#addBtn { background-color: #0284c7; font-weight: bold; }
            QPushButton#addBtn:hover { background-color: #0369a1; }
            QPushButton#delBtn { background-color: #991b1b; }
            QPushButton#delBtn:hover { background-color: #b91c1c; }
            """
        )
        side_layout = QVBoxLayout(self.sidebar)
        side_layout.setContentsMargins(6, 12, 6, 12)
        side_layout.setSpacing(8)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(4, 0, 4, 0)
        self.title_lbl = QLabel("Accounts")
        self.title_lbl.setStyleSheet("font-size: 15px; font-weight: bold;")
        header_row.addWidget(self.title_lbl, stretch=1)

        self.toggle_btn = QPushButton("«")
        self.toggle_btn.setFixedWidth(34)
        self.toggle_btn.setToolTip("Thu gọn / Mở rộng thanh bên")
        self.toggle_btn.clicked.connect(self.toggle_sidebar)
        header_row.addWidget(self.toggle_btn)
        side_layout.addLayout(header_row)

        self.account_list = QListWidget()
        self.account_list.currentRowChanged.connect(self.on_select_account)
        side_layout.addWidget(self.account_list, stretch=1)

        self.add_btn = QPushButton("+ Thêm tài khoản")
        self.add_btn.setObjectName("addBtn")
        self.add_btn.setToolTip("Thêm tài khoản Zalo mới")
        self.add_btn.clicked.connect(self.on_add_account)
        side_layout.addWidget(self.add_btn)

        self.reload_btn = QPushButton("Tải lại trang hiện tại")
        self.reload_btn.setToolTip("Tải lại trang đang mở")
        self.reload_btn.clicked.connect(self.on_reload_current)
        side_layout.addWidget(self.reload_btn)

        self.edit_btn = QPushButton("Sửa tên tài khoản")
        self.edit_btn.setToolTip("Đổi tên hiển thị / ghi chú của tài khoản đang chọn")
        self.edit_btn.clicked.connect(self.on_edit_account)
        side_layout.addWidget(self.edit_btn)

        self.sound_btn = QPushButton(self._sound_btn_label())
        self.sound_btn.setToolTip("Bật / Tắt âm thanh thông báo")
        self.sound_btn.clicked.connect(self.toggle_sound)
        side_layout.addWidget(self.sound_btn)

        self.autostart_btn = QPushButton(self._autostart_btn_label())
        self.autostart_btn.setToolTip("Bật / Tắt tự khởi động cùng Windows")
        self.autostart_btn.clicked.connect(self.toggle_autostart)
        side_layout.addWidget(self.autostart_btn)

        self.del_btn = QPushButton("Xóa tài khoản")
        self.del_btn.setObjectName("delBtn")
        self.del_btn.setToolTip("Xóa tài khoản đang chọn")
        self.del_btn.clicked.connect(self.on_delete_account)
        side_layout.addWidget(self.del_btn)

        # --- Bên phải: Vùng hiển thị Web + Màn hình chào mừng ---
        self.stack = QStackedWidget()
        self.welcome_widget = self._create_welcome_widget()
        self.stack.addWidget(self.welcome_widget)

        main_layout.addWidget(self.sidebar)
        main_layout.addWidget(self.stack, stretch=1)

        self.load_all_accounts()

        # Quét định kỳ mỗi 4s (không ép reflow) kể cả khi đang mở tab hoặc ẩn Tray
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll_account_titles)
        self.poll_timer.start(4000)

    def _setup_tray_icon(self) -> None:
        """Tạo System Tray Icon để hiển thị biểu tượng dưới khay hệ thống Windows."""
        icon_path = get_app_icon_path()
        if icon_path.exists():
            icon = QIcon(str(icon_path))
        else:
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxInformation)
        self.setWindowIcon(icon)

        self.tray_icon = QSystemTrayIcon(icon, self)
        self.tray_icon.setToolTip("Multi-Account Workspace Manager")

        tray_menu = QMenu(self)
        open_action = QAction("Mở Workspace Manager", self)
        open_action.triggered.connect(self.bring_to_front)
        quit_action = QAction("Thoát hẳn", self)
        quit_action.triggered.connect(self.quit_app)
        tray_menu.addAction(open_action)
        tray_menu.addSeparator()
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.messageClicked.connect(self.on_popup_clicked)
        self.tray_icon.activated.connect(self.on_tray_activated)
        self.tray_icon.show()

    def bring_to_front(self) -> None:
        if self.isMaximized():
            self.showMaximized()
        else:
            self.show()
        self.activateWindow()
        self.raise_()

    def quit_app(self) -> None:
        self._force_quit = True
        self.tray_icon.hide()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Khi bấm nút X, ẩn app xuống khay hệ thống (System Tray) thay vì thoát hẳn."""
        if not self._force_quit and self.tray_icon.isVisible():
            event.ignore()
            self.hide()
            if not self._notified_minimize:
                self._notified_minimize = True
                self.show_popup_notification(
                    self.last_notified_account_id or "zalo_1",
                    "Workspace Manager đang chạy ngầm",
                    "Bấm vào biểu tượng dưới khay hệ thống (góc phải Taskbar) để mở lại.",
                    play_sound=False,
                )
            return
        super().closeEvent(event)

    def on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in {
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        }:
            self.bring_to_front()

    def on_popup_clicked(self) -> None:
        """Khi bấm vào thông báo popup, bật cửa sổ và chuyển đúng tới nick Zalo đó."""
        self.bring_to_front()
        if self.last_notified_account_id:
            self.select_account_by_id(self.last_notified_account_id)

    def select_account_by_id(self, account_id: str) -> None:
        for i in range(self.account_list.count()):
            if self.account_list.item(i).data(Qt.ItemDataRole.UserRole) == account_id:
                self.account_list.setCurrentRow(i)
                break

    def _create_welcome_widget(self) -> QWidget:
        """Màn hình chào mừng khi chưa có tài khoản nào được thêm."""
        widget = QWidget()
        widget.setStyleSheet("background-color: #f8fafc; color: #0f172a;")
        layout = QVBoxLayout(widget)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(14)

        title = QLabel("Chào mừng tới ứng dụng Multi-Account Workspace")
        title.setStyleSheet("font-size: 24px; font-weight: bold; color: #0284c7;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel(
            "Quản lý nhiều tài khoản Zalo, Facebook, Messenger, Shopee...\n"
            'Hãy nhấn vào "+ Thêm tài khoản" ở thanh bên trái để bắt đầu sử dụng ứng dụng.'
        )
        subtitle.setStyleSheet("font-size: 14px; color: #475569;")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)

        cta_btn = QPushButton("+ Thêm tài khoản ngay")
        cta_btn.setFixedWidth(220)
        cta_btn.setStyleSheet(
            "QPushButton { background-color: #0284c7; color: #ffffff; font-size: 14px; "
            "font-weight: bold; padding: 12px 18px; border-radius: 8px; border: none; }"
            "QPushButton:hover { background-color: #0369a1; }"
        )
        cta_btn.clicked.connect(self.on_add_account)
        layout.addWidget(cta_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        return widget

    def _sound_btn_label(self) -> str:
        if self.sidebar_collapsed:
            return "🔊" if self.sound_enabled else "🔇"
        return "🔊 Âm thanh: BẬT" if self.sound_enabled else "🔇 Âm thanh: TẮT"

    def toggle_sound(self) -> None:
        self.sound_enabled = not self.sound_enabled
        self.settings["sound_enabled"] = self.sound_enabled
        save_settings(self.settings)
        self.sound_btn.setText(self._sound_btn_label())

    def _autostart_btn_label(self) -> str:
        if self.sidebar_collapsed:
            return "🚀"
        return "🚀 Khởi động Win: BẬT" if self.autostart_enabled else "🚀 Khởi động Win: TẮT"

    def toggle_autostart(self) -> None:
        self.autostart_enabled = not self.autostart_enabled
        self.settings["autostart_enabled"] = self.autostart_enabled
        save_settings(self.settings)
        set_windows_autostart(self.autostart_enabled)
        self.autostart_btn.setText(self._autostart_btn_label())

    def show_popup_notification(
        self,
        account_id: str,
        title: str,
        message: str,
        play_sound: bool = True,
    ) -> None:
        print(f"[WORKSPACE POPUP] {title} | {message}")
        self.last_notified_account_id = account_id

        if play_sound and self.sound_enabled:
            play_notification_sound()

        # Hiển thị 1 Popup nổi duy nhất ở góc dưới-phải màn hình
        if self.active_toast is not None:
            try:
                self.active_toast.close()
            except RuntimeError:
                pass
        self.active_toast = NotificationToast(title, message, self.on_popup_clicked)
        self.active_toast.show()

    def format_account_label(self, acc: dict, unread: int = 0) -> str:
        """Tạo nhãn hiển thị cho item trên Sidebar kèm (N) bên cạnh tên hoặc ava."""
        name = acc.get("name") or acc["id"]
        if self.sidebar_collapsed:
            words = name.split()
            short = "".join(w[0].upper() for w in words[:2]) or acc["id"][:2].upper()
            return f"{short} ({unread})" if unread > 0 else short

        name_with_badge = f"{name} ({unread})" if unread > 0 else name
        return f"{name_with_badge}\n({acc['note']})" if acc.get("note") else name_with_badge

    def refresh_sidebar_labels(self) -> None:
        for i in range(self.account_list.count()):
            item = self.account_list.item(i)
            acc_id = item.data(Qt.ItemDataRole.UserRole)
            acc = self.accounts_by_id.get(acc_id)
            if acc is not None:
                unread = self.unread_by_id.get(acc_id, 0)
                new_text = self.format_account_label(acc, unread)
                if item.text() != new_text:
                    item.setText(new_text)

    def toggle_sidebar(self) -> None:
        """Thu gọn hoặc mở rộng thanh Sidebar bên trái."""
        self.sidebar_collapsed = not self.sidebar_collapsed
        if self.sidebar_collapsed:
            self.sidebar.setFixedWidth(68)
            self.title_lbl.hide()
            self.toggle_btn.setText("»")
            self.add_btn.setText("+")
            self.reload_btn.setText("↻")
            self.edit_btn.setText("✎")
            self.del_btn.setText("✕")
        else:
            self.sidebar.setFixedWidth(240)
            self.title_lbl.show()
            self.toggle_btn.setText("«")
            self.add_btn.setText("+ Thêm tài khoản")
            self.reload_btn.setText("Tải lại trang hiện tại")
            self.edit_btn.setText("Sửa tên tài khoản")
            self.del_btn.setText("Xóa tài khoản")
        self.sound_btn.setText(self._sound_btn_label())
        self.autostart_btn.setText(self._autostart_btn_label())
        self.refresh_sidebar_labels()

    def on_web_notification(
        self,
        account_id: str,
        account_name: str,
        notification: QWebEngineNotification,
    ) -> None:
        """Nhận thông báo gốc từ Zalo Web (tên người gửi + nội dung tin nhắn)."""
        self.last_web_notif_at[account_id] = time.monotonic()
        sender_title = notification.title() or "Tin nhắn mới"
        body = notification.message() or "Bạn có tin nhắn Zalo mới"
        self.show_popup_notification(account_id, f"[{account_name}] {sender_title}", body)
        notification.close()

    def poll_account_titles(self) -> None:
        """Kiểm tra tiêu đề tab & badge DOM định kỳ (chỉ chạy JS nhẹ trên Zalo)."""
        for acc_id, view in list(self.views_by_id.items()):
            acc_name = self.account_names_by_id.get(acc_id, acc_id)
            host = view.url().host().lower()
            if "zalo.me" in host:
                view.page().runJavaScript(
                    UNREAD_DOM_JS,
                    lambda res, aid=acc_id, aname=acc_name: self._handle_poll_result(
                        aid, aname, res
                    ),
                )
            else:
                title = view.title()
                if title and title != self.last_title_by_id.get(acc_id):
                    self._process_unread_update(acc_id, acc_name, title, dom_unread=0)

    def _handle_poll_result(self, account_id: str, account_name: str, result) -> None:
        if not isinstance(result, dict):
            return
        title = str(result.get("title") or "")
        dom_unread = int(result.get("domUnread") or 0)
        self._process_unread_update(account_id, account_name, title, dom_unread)

    def on_title_changed(self, account_id: str, account_name: str, title: str) -> None:
        self._process_unread_update(account_id, account_name, title, dom_unread=0)

    def _process_unread_update(
        self,
        account_id: str,
        account_name: str,
        title: str,
        dom_unread: int = 0,
    ) -> None:
        """Cập nhật badge (N) cạnh tên/ava và luôn hiện popup + tiếng khi có tin mới."""
        prev_title = self.last_title_by_id.get(account_id, "")
        self.last_title_by_id[account_id] = title

        title_unread = extract_unread_count(title)
        unread = max(title_unread, dom_unread)
        prev_unread = self.unread_by_id.get(account_id, 0)
        self.unread_by_id[account_id] = unread
        self.refresh_sidebar_labels()

        # Luôn hiện popup (kèm tiếng) khi có tin mới bất kể app đang mở hay đang ẩn
        just_notified = (time.monotonic() - self.last_web_notif_at.get(account_id, 0.0)) < 2.0

        title_lower = title.lower()
        prev_lower = prev_title.lower()
        has_new_hint = (
            ("tin nhắn mới" in title_lower and "tin nhắn mới" not in prev_lower)
            or ("new message" in title_lower and "new message" not in prev_lower)
        )

        if (unread > prev_unread or has_new_hint) and not just_notified:
            msg_text = (
                f"Bạn có {unread} tin nhắn chưa đọc."
                if unread > 0
                else "Bạn vừa nhận được tin nhắn mới."
            )
            self.show_popup_notification(
                account_id,
                f"[{account_name}] Tin nhắn mới",
                msg_text,
            )

    def create_webview_for_account(
        self,
        account_id: str,
        account_name: str,
        account_url: str = DEFAULT_ZALO_URL,
        load_delay_ms: int = 0,
    ) -> QWebEngineView:
        """Tạo QWebEngineView với thư mục Profile riêng cho từng tài khoản."""
        profile_path = QT_PROFILES_DIR / account_id
        profile_path.mkdir(parents=True, exist_ok=True)

        profile = QWebEngineProfile(f"zalo_profile_{account_id}", self)
        profile.setPersistentStoragePath(str(profile_path / "storage"))
        profile.setCachePath(str(profile_path / "cache"))
        profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        profile.setHttpUserAgent(CHROME_USER_AGENT)
        profile.setNotificationPresenter(
            lambda notif, aid=account_id, aname=account_name: self.on_web_notification(
                aid, aname, notif
            )
        )

        settings = profile.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)

        view = QWebEngineView()
        page = ZaloWebPage(profile, view)
        page.featurePermissionRequested.connect(
            lambda origin, feature, p=page: (
                p.setFeaturePermission(
                    origin,
                    feature,
                    QWebEnginePage.PermissionPolicy.PermissionGrantedByUser,
                )
                if feature == QWebEnginePage.Feature.Notifications
                else None
            )
        )
        view.setPage(page)
        page.loadFinished.connect(
            lambda ok, p=page: (
                p.runJavaScript(
                    "if (window.Notification && Notification.permission === 'default') { Notification.requestPermission(); }"
                )
                if ok
                else None
            )
        )
        view.titleChanged.connect(
            lambda title, aid=account_id, aname=account_name: self.on_title_changed(
                aid, aname, title
            )
        )
        target_url = QUrl(account_url or DEFAULT_ZALO_URL)
        if load_delay_ms > 0:
            QTimer.singleShot(load_delay_ms, lambda v=view, u=target_url: v.load(u))
        else:
            view.load(target_url)

        self.profiles_by_id[account_id] = profile
        self.views_by_id[account_id] = view
        return view

    def load_all_accounts(self) -> None:
        self.account_list.clear()
        accounts = load_accounts()
        self.accounts_by_id = {acc["id"]: acc for acc in accounts}
        new_view_count = 0
        for acc in accounts:
            acc_id = acc["id"]
            unread = self.unread_by_id.get(acc_id, 0)
            item = QListWidgetItem(self.format_account_label(acc, unread))
            item.setToolTip(f"{acc['name']} ({acc['note']})" if acc.get("note") else acc["name"])
            item.setData(Qt.ItemDataRole.UserRole, acc_id)
            self.account_list.addItem(item)

            if acc_id not in self.views_by_id:
                acc_url = acc.get("url") or DEFAULT_ZALO_URL
                acc_name = acc["name"] or acc_id
                self.account_names_by_id[acc_id] = acc_name
                view = self.create_webview_for_account(
                    acc_id,
                    acc_name,
                    acc_url,
                    load_delay_ms=new_view_count * 400,
                )
                self.stack.addWidget(view)
                new_view_count += 1

        if self.account_list.count() > 0:
            self.account_list.setCurrentRow(0)
        else:
            self.stack.setCurrentWidget(self.welcome_widget)

    def on_select_account(self, row: int) -> None:
        if row < 0:
            return
        item = self.account_list.item(row)
        acc_id = item.data(Qt.ItemDataRole.UserRole)
        view = self.views_by_id.get(acc_id)
        if view is not None:
            self.stack.setCurrentWidget(view)

    def on_add_account(self) -> None:
        dialog = AddAccountDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        name, note, url = dialog.get_values()
        if not name.strip():
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập Tên hiển thị cho tài khoản!")
            return
        try:
            new_acc = add_account(name=name, note=note, url=url)
        except ValueError as exc:
            QMessageBox.warning(self, "Lỗi", str(exc))
            return

        self.load_all_accounts()
        # Tự động chọn tài khoản vừa thêm
        for i in range(self.account_list.count()):
            if self.account_list.item(i).data(Qt.ItemDataRole.UserRole) == new_acc["id"]:
                self.account_list.setCurrentRow(i)
                break

    def on_edit_account(self) -> None:
        item = self.account_list.currentItem()
        if item is None:
            return
        acc_id = item.data(Qt.ItemDataRole.UserRole)
        acc = next((a for a in load_accounts() if a["id"] == acc_id), None)
        if acc is None:
            return

        dialog = EditAccountDialog(acc.get("name", ""), acc.get("note", ""), self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        new_name, new_note = dialog.get_values()
        try:
            updated = update_account(acc_id, new_name, new_note)
        except ValueError as exc:
            QMessageBox.warning(self, "Lỗi", str(exc))
            return

        self.account_names_by_id[acc_id] = updated["name"]
        self.accounts_by_id[acc_id] = updated
        item.setToolTip(
            f"{updated['name']} ({updated['note']})" if updated.get("note") else updated["name"]
        )
        self.refresh_sidebar_labels()

    def on_reload_current(self) -> None:
        current = self.stack.currentWidget()
        if isinstance(current, QWebEngineView):
            current.reload()

    def on_delete_account(self) -> None:
        item = self.account_list.currentItem()
        if item is None:
            return
        acc_id = item.data(Qt.ItemDataRole.UserRole)
        reply = QMessageBox.question(
            self,
            "Xác nhận xóa",
            f"Bạn có chắc muốn xóa tài khoản '{acc_id}'?",
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        view = self.views_by_id.pop(acc_id, None)
        if view is not None:
            self.stack.removeWidget(view)
            view.deleteLater()
        profile = self.profiles_by_id.pop(acc_id, None)
        if profile is not None:
            profile.deleteLater()

        delete_account(acc_id)
        self.load_all_accounts()


def main() -> None:
    existing_flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    anti_flicker_flags = "--disable-features=CalculateNativeWinOcclusion --disable-gpu-compositing"
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f"{existing_flags} {anti_flicker_flags}".strip()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    window = ZaloUnifiedWindow()
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
