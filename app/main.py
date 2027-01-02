import sys, io, os, threading, traceback, sqlite3, base64
from pathlib import Path
from datetime import datetime

import requests
import mss
from PIL import Image, ImageOps, ImageEnhance
from PySide6.QtCore import Qt, QRect, QPoint, Signal, QObject, QTimer
from PySide6.QtGui import QAction, QPixmap, QImage, QPainter, QPen, QColor, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QTextEdit,
    QVBoxLayout, QHBoxLayout, QSystemTrayIcon, QMenu, QMessageBox,
    QLineEdit, QDialog, QFormLayout, QCheckBox, QFileDialog, QStatusBar, QStyle, QListWidget, QDialogButtonBox, QComboBox
)
from PySide6.QtCore import QSettings
import keyboard
import keyring
import winreg

APP_NAME = "ALAMIN SCREEN TEXT COPIER"
API_URL = "https://lipistudio.ai.studio/api/v1/extract"
KEYRING_SERVICE = "AlaminScreenTextCopier"
KEYRING_USER = "LIPICLEAR_API_KEY"
ORG = "AlaminTools"
APP_ID = "ScreenTextCopier"

def app_data_dir():
    p = Path(os.environ.get("APPDATA", str(Path.home()))) / "AlaminScreenTextCopier"
    p.mkdir(parents=True, exist_ok=True)
    return p

def autostart_set(enabled: bool):
    run_key = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            exe = sys.executable
            # Packaged exe starts itself; development mode starts python + script.
            if getattr(sys, "frozen", False):
                command = f'"{exe}" --background'
            else:
                command = f'"{exe}" "{Path(__file__).resolve()}" --background'
            winreg.SetValueEx(k, "AlaminScreenTextCopier", 0, winreg.REG_SZ, command)
        else:
            try: winreg.DeleteValue(k, "AlaminScreenTextCopier")
            except FileNotFoundError: pass

def is_autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
            winreg.QueryValueEx(k, "AlaminScreenTextCopier")
            return True
    except OSError:
        return False

class Signals(QObject):
    hotkey = Signal()
    voice = Signal()
    voice_text = Signal(str)
    ocr_done = Signal(str)
    ocr_error = Signal(str)

class RegionOverlay(QWidget):
    selected = Signal(QImage)
    cancelled = Signal()

    def __init__(self, desktop_pixmap, desktop_origin):
        super().__init__()
        self.desktop_pixmap = desktop_pixmap
        self.desktop_origin = desktop_origin
        self.start = QPoint()
        self.end = QPoint()
        self.dragging = False
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(desktop_pixmap.rect().translated(desktop_origin))
        self.show()
        self.activateWindow()
        self.setFocus()

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.desktop_pixmap)
        p.fillRect(self.rect(), QColor(0, 0, 0, 95))
        if self.dragging:
            r = QRect(self.start, self.end).normalized()
            p.drawPixmap(r, self.desktop_pixmap, r)
            p.setPen(QPen(QColor(255, 210, 0), 2))
            p.drawRect(r)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start = event.position().toPoint()
            self.end = self.start
            self.dragging = True
            self.update()

    def mouseMoveEvent(self, event):
        if self.dragging:
            self.end = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.dragging:
            self.end = event.position().toPoint()
            r = QRect(self.start, self.end).normalized()
            self.dragging = False
            if r.width() > 5 and r.height() > 5:
                self.selected.emit(self.desktop_pixmap.copy(r).toImage())
            else:
                self.cancelled.emit()
            self.close()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            self.close()

class SettingsDialog(QDialog):
    def __init__(self, parent, api_key, auto_start, cleanup_mode="exact", language_mode="en", accuracy_mode="fast"):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(430)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.key_edit = QLineEdit(api_key)
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("Paste your LipiClear API key")
        form.addRow("LipiClear API Key:", self.key_edit)
        self.cleanup_combo = QComboBox()
        for label, value in [("Exact — হুবহু উদ্ধার", "exact"), ("Handwriting — হিজিবিজি পরিষ্কার", "handwriting"), ("Formatted — ফরম্যাটেড নোট", "formatted"), ("Table — টেবিল/রসিদ", "table")]:
            self.cleanup_combo.addItem(label, value)
        idx = self.cleanup_combo.findData(cleanup_mode)
        self.cleanup_combo.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow("Cleanup Mode:", self.cleanup_combo)
        self.language_combo = QComboBox()
        for label, value in [("English", "en"), ("বাংলা + English (Mixed)", "mixed"), ("বাংলা", "bn")]:
            self.language_combo.addItem(label, value)
        idx = self.language_combo.findData(language_mode)
        self.language_combo.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow("Language:", self.language_combo)
        self.accuracy_combo = QComboBox()
        for label, value in [("Fast — দ্রুত", "fast"), ("Deep — নিখুঁত বিশ্লেষণ", "deep")]:
            self.accuracy_combo.addItem(label, value)
        idx = self.accuracy_combo.findData(accuracy_mode)
        self.accuracy_combo.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow("Accuracy Mode:", self.accuracy_combo)
        layout.addLayout(form)
        self.start_check = QCheckBox("Start automatically when Windows starts")
        self.start_check.setChecked(auto_start)
        layout.addWidget(self.start_check)
        note = QLabel("Your API key is stored in Windows Credential Manager on this PC.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#667085")
        layout.addWidget(note)
        buttons = QHBoxLayout()
        save = QPushButton("Save")
        cancel = QPushButton("Cancel")
        save.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        buttons.addStretch(1); buttons.addWidget(cancel); buttons.addWidget(save)
        layout.addLayout(buttons)

def make_logo(size=128):
    pix = QPixmap(size, size); pix.fill(Qt.GlobalColor.transparent)
    pr = QPainter(pix); pr.setRenderHint(QPainter.RenderHint.Antialiasing)
    pr.setBrush(QColor("#1565c0")); pr.setPen(Qt.PenStyle.NoPen)
    pr.drawRoundedRect(4,4,size-8,size-8,24,24)
    pr.setBrush(QColor("#ffffff"))
    for i,w in enumerate((0.62,0.62,0.42)):
        pr.drawRoundedRect(int(size*0.19), int(size*(0.28+i*0.18)), int(size*w), int(size*0.09), 6,6)
    pr.setBrush(QColor("#ffc107")); pr.drawEllipse(int(size*0.68), int(size*0.68), int(size*0.2), int(size*0.2))
    pr.end(); return pix

class MainWindow(QMainWindow):
    def __init__(self, start_background=False):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(520, 420)
        self.resize(900, 680)
        self.setWindowIcon(QIcon(make_logo()))
        self.settings = QSettings(ORG, APP_ID)
        self.signals = Signals()
        self.signals.hotkey.connect(self.capture_region)
        self.signals.voice.connect(lambda: self.voice_typing())
        self.signals.voice_text.connect(self.on_voice_text)
        self.signals.ocr_done.connect(self.on_ocr_done)
        self.signals.ocr_error.connect(self.on_ocr_error)
        self.current_image = None
        self.overlay = None
        self.db_path = app_data_dir() / "history.sqlite3"
        self.init_history()
        self.busy = False
        self.build_ui()
        self.build_tray()
        self.register_hotkey()
        if start_background:
            QTimer.singleShot(500, self.hide)
            self.statusBar().showMessage("Running in background. Press Alt+Q to capture a screen area.")
        else:
            self.statusBar().showMessage("Ready — press Alt+Q to capture text from any app.")

    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        title = QLabel(APP_NAME)
        title.setStyleSheet("font-size:22px;font-weight:700;color:#172b4d")
        self.setStyleSheet("""
            QMainWindow { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #e3f2fd, stop:1 #f3e5f5); }
            QPushButton { background:#1565c0; color:white; border:none; border-radius:10px; padding:12px 18px; font-size:15px; font-weight:700; }
            QPushButton:hover { background:#1e88e5; }
            QPushButton:disabled { background:#90a4ae; }
            QTextEdit { background:white; border:2px solid #90caf9; border-radius:10px; font-size:15px; padding:8px; }
        """)
        subtitle = QLabel("Capture any screen area • English OCR • Copy and paste anywhere")
        subtitle.setStyleSheet("color:#667085")
        head = QHBoxLayout(); logo_lbl = QLabel(); logo_lbl.setPixmap(make_logo(56)); head.addWidget(logo_lbl); head.addWidget(title); head.addStretch(1)
        layout.addLayout(head); layout.addWidget(subtitle)
        self.apply_theme(self.settings.value("theme", "light"))
        actions = QHBoxLayout()
        self.capture_btn = QPushButton("📸 Capture screen  (Alt+Q)")
        self.capture_btn.clicked.connect(self.capture_region)
        paste_btn = QPushButton("Paste screenshot  (Ctrl+V)")
        paste_btn.clicked.connect(self.paste_image)
        open_btn = QPushButton("Open image")
        open_btn.clicked.connect(self.open_image)
        self.theme_btn = QPushButton("🌙 Dark")
        self.theme_btn.clicked.connect(self.toggle_theme)
        settings_btn = QPushButton("Settings")
        settings_btn.clicked.connect(self.open_settings)
        actions.addWidget(self.capture_btn); actions.addWidget(paste_btn); actions.addWidget(open_btn); actions.addStretch(1); actions.addWidget(self.theme_btn); actions.addWidget(settings_btn)
        layout.addLayout(actions)
        self.preview = QLabel("No screenshot selected")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(105)
        self.preview.setMaximumHeight(150)
        self.preview.setStyleSheet("background:#f2f4f7;border:1px dashed #98a2b3;border-radius:8px;color:#667085")
        layout.addWidget(self.preview)
        self.result = QTextEdit()
        self.result.setPlaceholderText("OCR result will appear here. You can edit it, then press Ctrl+C to copy and Ctrl+V to paste into another app.")
        self.result.setAcceptRichText(False)
        layout.addWidget(self.result, 1)
        bottom = QHBoxLayout()
        run_btn = QPushButton("🔍 Extract text")
        run_btn.clicked.connect(self.run_ocr)
        voice_btn = QPushButton("🎤 Voice typing")
        voice_btn.clicked.connect(self.voice_typing)
        self.voice_lang_btn = QPushButton("EN")
        self.voice_lang_btn.setToolTip("Voice language: English / বাংলা")
        self.voice_lang_btn.clicked.connect(self.toggle_voice_lang)
        copy_btn = QPushButton("📋 Copy")
        copy_btn.clicked.connect(self.copy_result)
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self.clear_all)
        self.enhance_check = QCheckBox("Improve image")
        self.enhance_check.setToolTip("Apply contrast and sharpening before OCR.")
        history_btn = QPushButton("History")
        history_btn.clicked.connect(self.show_history)
        bottom.addWidget(run_btn); bottom.addWidget(voice_btn); bottom.addWidget(self.voice_lang_btn); bottom.addWidget(copy_btn); bottom.addWidget(clear_btn)
        bottom.addWidget(self.enhance_check); bottom.addWidget(history_btn); bottom.addStretch(1)
        layout.addLayout(bottom)
        self.setStatusBar(QStatusBar())
        self.voice_lang_btn.setText("বাংলা" if self.settings.value("voiceLang","en-US")=="bn-BD" else "EN")

    def build_tray(self):
        self.tray = QSystemTrayIcon(self)
        self.tray.setToolTip(APP_NAME)
        self.tray.setIcon(QApplication.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        menu = QMenu()
        show_action = QAction("Open ALAMIN SCREEN TEXT COPIER", self)
        show_action.triggered.connect(self.show_window)
        capture_action = QAction("Capture screen (Alt+Q)", self)
        capture_action.triggered.connect(self.capture_region)
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.quit_app)
        menu.addAction(show_action); menu.addAction(capture_action); menu.addSeparator(); menu.addAction(exit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.show_window() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def register_hotkey(self):
        try:
            keyboard.add_hotkey("alt+q", lambda: self.signals.hotkey.emit(), suppress=False, trigger_on_release=True)
            keyboard.add_hotkey("alt+v", lambda: self.signals.voice.emit(), suppress=False, trigger_on_release=True)
        except Exception as e:
            self.statusBar().showMessage(f"Global shortcut could not be registered: {e}")

    def api_key(self):
        try: return keyring.get_password(KEYRING_SERVICE, KEYRING_USER) or ""
        except Exception: return ""

    def save_api_key(self, key):
        if key.strip():
            keyring.set_password(KEYRING_SERVICE, KEYRING_USER, key.strip())
        else:
            try: keyring.delete_password(KEYRING_SERVICE, KEYRING_USER)
            except Exception: pass

    def open_settings(self):
        dlg = SettingsDialog(self, self.api_key(), is_autostart_enabled(),
                             self.settings.value("cleanupMode", "exact"),
                             self.settings.value("languageMode", "en"),
                             self.settings.value("accuracyMode", "fast"))
        if dlg.exec():
            try:
                self.save_api_key(dlg.key_edit.text())
                self.settings.setValue("cleanupMode", dlg.cleanup_combo.currentData())
                self.settings.setValue("languageMode", dlg.language_combo.currentData())
                self.settings.setValue("accuracyMode", dlg.accuracy_combo.currentData())
                autostart_set(dlg.start_check.isChecked())
                self.statusBar().showMessage("Settings saved.")
            except Exception as e:
                QMessageBox.critical(self, "Settings error", str(e))

    def apply_theme(self, theme):
        self.theme = theme; self.settings.setValue("theme", theme)
        if theme == "dark":
            self.setStyleSheet("""
                QMainWindow { background:#121212; } QLabel { color:#eeeeee; }
                QPushButton { background:#1e88e5; color:white; border:none; border-radius:10px; padding:12px 18px; font-size:15px; font-weight:700; }
                QPushButton:hover { background:#42a5f5; } QPushButton:disabled { background:#616161; }
                QTextEdit { background:#1e1e1e; color:#eeeeee; border:2px solid #1e88e5; border-radius:10px; font-size:15px; padding:8px; }
                QCheckBox { color:#eeeeee; } QStatusBar { color:#eeeeee; }
            """)
            if hasattr(self, "theme_btn"): self.theme_btn.setText("☀️ Light")
        else:
            self.setStyleSheet("""
                QMainWindow { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #e3f2fd, stop:1 #f3e5f5); }
                QPushButton { background:#1565c0; color:white; border:none; border-radius:10px; padding:12px 18px; font-size:15px; font-weight:700; }
                QPushButton:hover { background:#1e88e5; } QPushButton:disabled { background:#90a4ae; }
                QTextEdit { background:white; border:2px solid #90caf9; border-radius:10px; font-size:15px; padding:8px; }
            """)
            if hasattr(self, "theme_btn"): self.theme_btn.setText("🌙 Dark")
    def toggle_theme(self):
        self.apply_theme("light" if getattr(self, "theme", "light") == "dark" else "dark")

    def capture_region(self):
        if self.busy: return
        self._was_visible = self.isVisible()
        self.hide()
        QApplication.processEvents()
        QTimer.singleShot(250, self._begin_overlay)

    def _begin_overlay(self):
        try:
            with mss.mss() as sct:
                mon = sct.monitors[0]
                shot = sct.grab(mon)
                img = Image.frombytes("RGB", shot.size, shot.rgb)
            qimg = QImage(img.tobytes("raw", "RGB"), img.width, img.height, img.width*3, QImage.Format.Format_RGB888).copy()
            pix = QPixmap.fromImage(qimg)
            origin = QPoint(mon["left"], mon["top"])
            self.overlay = RegionOverlay(pix, origin)
            self.overlay.selected.connect(self.on_region_selected)
            self.overlay.cancelled.connect(self.on_capture_cancelled)
        except Exception as e:
            self.show_window()
            QMessageBox.critical(self, "Capture error", str(e))

    def on_region_selected(self, qimg):
        self.current_image = qimg
        pix = QPixmap.fromImage(qimg).scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.preview.setPixmap(pix)
        # Show the app window again right after capture so it never
        # looks like the app disappeared. OCR + auto-copy still run.
        self.show_window()
        self.statusBar().showMessage("Screen area captured. Starting OCR…")
        self.run_ocr()

    def on_capture_cancelled(self):
        self.show_window()
        self.statusBar().showMessage("Capture cancelled.")

    def paste_image(self):
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()
        if mime.hasImage():
            self.current_image = clipboard.image()
            self.preview.setPixmap(QPixmap.fromImage(self.current_image).scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.statusBar().showMessage("Screenshot pasted. Starting OCR…")
            self.run_ocr()
        else:
            QMessageBox.information(self, "Clipboard", "No image found. Take a screenshot with Win+Shift+S, then return and press Ctrl+V.")

    def open_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open screenshot", "", "Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)")
        if path:
            img = QImage(path)
            if img.isNull():
                QMessageBox.warning(self, "Image", "Could not open this image.")
                return
            self.current_image = img
            self.preview.setPixmap(QPixmap.fromImage(img).scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.statusBar().showMessage("Image loaded. Starting OCR…")
            self.run_ocr()

    def init_history(self):
        with sqlite3.connect(self.db_path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL, text TEXT NOT NULL)")
            db.commit()

    def show_history(self):
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute("SELECT id, created, text FROM history ORDER BY id DESC LIMIT 100").fetchall()
        dlg = QDialog(self)
        dlg.setWindowTitle("OCR History")
        dlg.resize(650, 420)
        layout = QVBoxLayout(dlg)
        listing = QListWidget()
        for row_id, created, text_value in rows:
            preview = " ".join(text_value.split())[:100] or "(No text)"
            listing.addItem(f"{created} — {preview}")
        layout.addWidget(listing)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dlg.reject)
        buttons.accepted.connect(dlg.accept)
        layout.addWidget(buttons)
        def load_selected():
            index = listing.currentRow()
            if 0 <= index < len(rows):
                self.result.setPlainText(rows[index][2])
                dlg.accept()
        listing.itemDoubleClicked.connect(lambda _: load_selected())
        open_btn = QPushButton("Load selected")
        open_btn.clicked.connect(load_selected)
        layout.addWidget(open_btn)
        dlg.exec()

    def image_bytes(self):
        image = self.current_image
        if image.isNull(): raise ValueError("Selected image is empty.")
        qimg = image.convertToFormat(QImage.Format.Format_RGBA8888)
        ptr = qimg.bits()
        raw = bytes(ptr)
        pil = Image.frombytes("RGBA", (qimg.width(), qimg.height()), raw, "raw", "RGBA", qimg.bytesPerLine()).convert("RGB")
        if self.enhance_check.isChecked():
            pil = ImageOps.autocontrast(pil)
            pil = ImageEnhance.Sharpness(pil).enhance(1.35)
            pil = ImageEnhance.Contrast(pil).enhance(1.12)
        # Free API image size cap: keep upload safely below 1 MB.
        for quality in (90, 82, 74, 66, 58, 50):
            buf = io.BytesIO()
            pil.save(buf, format="JPEG", quality=quality, optimize=True)
            if buf.tell() <= 450_000:
                return buf.getvalue()
        pil.thumbnail((1600, 1600))
        buf = io.BytesIO()
        pil.save(buf, format="JPEG", quality=48, optimize=True)
        if buf.tell() > 450_000:
            raise ValueError("Image is too large for the free API after compression. Select a smaller screen area.")
        return buf.getvalue()

    def run_ocr(self):
        if self.current_image is None or self.current_image.isNull():
            QMessageBox.information(self, "No screenshot", "First capture a screen area, paste a screenshot, or open an image.")
            return
        key = self.api_key()
        if not key:
            self.show_window()
            QMessageBox.information(self, "API key needed", "Open Settings and enter your LipiClear API Key first.")
            self.open_settings()
            key = self.api_key()
            if not key: return
        if self.busy: return
        self.busy = True
        self.capture_btn.setEnabled(False)
        self.statusBar().showMessage("Uploading screenshot to LipiClear…")
        try:
            payload = self.image_bytes()
        except Exception as e:
            self.busy = False
            self.capture_btn.setEnabled(True)
            QMessageBox.warning(self, "Image preparation error", str(e))
            return
        threading.Thread(target=self._ocr_worker, args=(payload, key), daemon=True).start()

    def _ocr_worker(self, payload, key):
        try:
            response = requests.post(
                API_URL,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "accuracyMode": self.settings.value("accuracyMode", "fast"),
                    "cleanupMode": self.settings.value("cleanupMode", "exact"),
                    "languageMode": self.settings.value("languageMode", "en"),
                    "images": [{
                        "fileName": "screen.jpg",
                        "mimeType": "image/jpeg",
                        "data": base64.b64encode(payload).decode("ascii"),
                    }],
                },
                timeout=(15, 90)
            )
            response.raise_for_status()
            data = response.json()
            if isinstance(data, dict) and data.get("error"):
                err = data["error"]
                msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
                raise RuntimeError(str(msg))
            results = (data.get("results") or []) if isinstance(data, dict) else []
            parts = [str(x.get("cleanedText") or x.get("text") or "") for x in results if isinstance(x, dict)]
            text = chr(10).join(parts).strip()
            if not text: text = ""
            self._retried = False
            self.signals.ocr_done.emit(text)
        except Exception as e:
            if not getattr(self, "_retried", False):
                self._retried = True
                self._ocr_worker(payload, key)
                return
            self._retried = False
            self.signals.ocr_error.emit(str(e) + "\n\nServer is slow right now. Wait a few seconds and try again, or select a smaller area.")

    def on_ocr_done(self, text):
        self.busy = False
        self.capture_btn.setEnabled(True)
        self.result.setPlainText(text)
        if text:
            with sqlite3.connect(self.db_path) as db:
                db.execute("INSERT INTO history (created, text) VALUES (?, ?)", (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), text))
                db.commit()
        if text:
            QApplication.clipboard().setText(text)
            self.statusBar().showMessage("Copied automatically. Paste anywhere with Ctrl+V.")
            if not self.isVisible():
                self.tray.showMessage(APP_NAME, "Text copied — paste with Ctrl+V.", QSystemTrayIcon.MessageIcon.Information, 2000)
        else:
            self.statusBar().showMessage("OCR finished. No text detected.")
            if self.isVisible(): QMessageBox.information(self, "No text detected", "No readable English text was detected. Try a sharper or larger selection.")

    def on_ocr_error(self, error):
        self.busy = False
        self.capture_btn.setEnabled(True)
        self.statusBar().showMessage("OCR failed.")
        if not self.isVisible():
            self.tray.showMessage(APP_NAME, "OCR failed — open the app to see the error.", QSystemTrayIcon.MessageIcon.Warning, 3000)
            return
        QMessageBox.critical(self, "OCR error", f"{error}\\n\\nCheck internet connection, API key, and LipiClear credit balance.")

    def toggle_voice_lang(self):
        cur = self.settings.value("voiceLang", "en-US")
        nxt = "bn-BD" if cur == "en-US" else "en-US"
        self.settings.setValue("voiceLang", nxt)
        self.voice_lang_btn.setText("বাংলা" if nxt == "bn-BD" else "EN")
        self.statusBar().showMessage("Voice language: " + ("বাংলা" if nxt == "bn-BD" else "English"))

    def voice_typing(self, focus_result=True):
        # In-app speech-to-text (Windows Win+H dictation does not see
        # this Qt text box as a text field, so we record + recognise
        # ourselves and write the words into the box automatically).
        if getattr(self, "_listening", False):
            self.statusBar().showMessage("Already listening — speak now…")
            return
        self._listening = True
        self.show_window(); self.result.setFocus()
        self.statusBar().showMessage("🎤 Listening… speak now, words will appear in the box.")
        threading.Thread(target=self._voice_worker, daemon=True).start()

    def _voice_worker(self):
        try:
            import speech_recognition as sr
            r = sr.Recognizer(); r.pause_threshold = 1.2
            with sr.Microphone() as source:
                r.adjust_for_ambient_noise(source, duration=0.4)
                audio = r.listen(source, timeout=10, phrase_time_limit=30)
            # English only, and no spaces at all in the result.
            text = r.recognize_google(audio, language=self.settings.value("voiceLang", "en-US")).replace(" ", "")
            self.signals.voice_text.emit(text)
        except Exception as e:
            self.signals.voice_text.emit("")
            self.signals.ocr_error.emit(f"Voice typing: {e}")
        finally:
            self._listening = False

    def on_voice_text(self, text):
        if text:
            cur = self.result.toPlainText()
            self.result.setPlainText((cur + text) if cur else text)
            QApplication.clipboard().setText(self.result.toPlainText())
            self.statusBar().showMessage("Voice text written + copied. Paste anywhere with Ctrl+V.")
        else:
            self.statusBar().showMessage("Voice typing: nothing heard, try again.")

    def copy_result(self):
        text = self.result.toPlainText()
        if not text:
            self.statusBar().showMessage("There is no text to copy.")
            return
        QApplication.clipboard().setText(text)
        self.statusBar().showMessage("Text copied. Paste it anywhere with Ctrl+V.")

    def clear_all(self):
        self.result.clear()
        self.current_image = None
        self.preview.clear()
        self.preview.setText("No screenshot selected")
        self.statusBar().showMessage("Cleared.")

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.tray.showMessage(APP_NAME, "Still running in the system tray. Choose Exit from the tray menu to close completely.", QSystemTrayIcon.MessageIcon.Information, 2500)

    def quit_app(self):
        try: keyboard.unhook_all_hotkeys()
        except Exception: pass
        self.tray.hide()
        QApplication.quit()

def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    start_background = "--background" in sys.argv
    window = MainWindow(start_background=start_background)
    if not start_background:
        window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
