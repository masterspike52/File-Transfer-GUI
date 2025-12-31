import sys
import os
try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QLineEdit, QPushButton, QFileDialog, QListWidget,
        QListWidgetItem, QProgressBar, QTabWidget, QMessageBox,
        QDialog, QFormLayout, QComboBox, QFrame, QGroupBox,
        QScrollArea, QSystemTrayIcon, QMenu, QStatusBar
    )
    from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
    from PyQt6.QtGui import QFont, QAction, QIcon
except Exception as e:
    raise RuntimeError("PyQt6 is required to run the GUI. Install it with 'pip install PyQt6'") from e
from client import FileTransferClient
from datetime import datetime
import json

# Configuration file path
CONFIG_FILE = os.path.expanduser('~/.filetransfer_gui_config.json')


def load_config():
    """Load configuration from file"""
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    return {}


def save_config(config):
    """Save configuration to file"""
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f)


class FileUploadThread(QThread):
    """Thread for file upload with progress reporting"""
    progress = pyqtSignal(int, int)  # uploaded, total
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)
    
    def __init__(self, client, file_path, recipient_code):
        super().__init__()
        self.client = client
        self.file_path = file_path
        self.recipient_code = recipient_code
    
    def run(self):
        try:
            result = self.client.send_file(
                self.file_path,
                self.recipient_code,
                progress_callback=lambda u, t: self.progress.emit(u, t)
            )
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


class FileDownloadThread(QThread):
    """Thread for file download with progress reporting"""
    progress = pyqtSignal(int, int)  # downloaded, total
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)
    
    def __init__(self, client, file_id, save_path):
        super().__init__()
        self.client = client
        self.file_id = file_id
        self.save_path = save_path
    
    def run(self):
        try:
            result = self.client.download_file(
                self.file_id,
                self.save_path,
                progress_callback=lambda d, t: self.progress.emit(d, t)
            )
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


class NotificationThread(QThread):
    """Thread for handling real-time notifications"""
    notification_received = pyqtSignal(dict)
    connection_status = pyqtSignal(bool)
    
    def __init__(self, client):
        super().__init__()
        self.client = client
        self.running = True
    
    def run(self):
        def on_notification(data):
            self.notification_received.emit(data)
        
        self.client.on_notification(on_notification)
        
        try:
            self.client.connect_realtime()
            self.connection_status.emit(True)
        except Exception as e:
            print(f"Connection error: {e}")
            self.connection_status.emit(False)
        
        # Keep thread alive
        while self.running:
            self.msleep(100)
    
    def stop(self):
        self.running = False
        try:
            self.client.disconnect_realtime()
        except:
            pass


class LoginDialog(QDialog):
    """Login/Register dialog"""
    
    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        self.setWindowTitle("Login / Register")
        self.setMinimumWidth(400)
        self.setModal(True)
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        
        # Title
        title = QLabel("File Transfer")
        title.setFont(QFont("Arial", 18, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        
        # Server URL group
        server_group = QGroupBox("Server Configuration")
        server_layout = QFormLayout()
        self.server_input = QLineEdit()
        self.server_input.setPlaceholderText("http://localhost:5000")
        config = load_config()
        self.server_input.setText(config.get('server_url', 'http://localhost:5000'))
        server_layout.addRow("Server URL:", self.server_input)
        server_group.setLayout(server_layout)
        layout.addWidget(server_group)
        
        # Credentials group
        creds_group = QGroupBox("Account Credentials")
        creds_layout = QFormLayout()
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter username")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Enter password")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        creds_layout.addRow("Username:", self.username_input)
        creds_layout.addRow("Password:", self.password_input)
        creds_group.setLayout(creds_layout)
        layout.addWidget(creds_group)
        
        # Buttons
        btn_layout = QHBoxLayout()
        self.login_btn = QPushButton("Login")
        self.login_btn.setMinimumHeight(40)
        self.register_btn = QPushButton("Register")
        self.register_btn.setMinimumHeight(40)
        self.login_btn.clicked.connect(self.do_login)
        self.register_btn.clicked.connect(self.do_register)
        btn_layout.addWidget(self.login_btn)
        btn_layout.addWidget(self.register_btn)
        layout.addLayout(btn_layout)
        
        # Status label
        self.status_label = QLabel()
        self.status_label.setStyleSheet("color: red;")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        
        # Connect enter key
        self.password_input.returnPressed.connect(self.do_login)
    
    def validate_inputs(self):
        """Validate user inputs"""
        server = self.server_input.text().strip()
        username = self.username_input.text().strip()
        password = self.password_input.text()
        
        if not server:
            self.status_label.setText("Server URL is required")
            return None
        if not username:
            self.status_label.setText("Username is required")
            return None
        if not password:
            self.status_label.setText("Password is required")
            return None
        if len(password) < 6:
            self.status_label.setText("Password must be at least 6 characters")
            return None
        
        return server, username, password
    
    def do_login(self):
        """Handle login"""
        inputs = self.validate_inputs()
        if not inputs:
            return
        
        server, username, password = inputs
        
        self.status_label.setText("Logging in...")
        self.status_label.setStyleSheet("color: gray;")
        self.login_btn.setEnabled(False)
        self.register_btn.setEnabled(False)
        QApplication.processEvents()
        
        self.client.server_url = server
        self.client.session.headers.pop('X-API-Key', None)
        
        result = self.client.login(username, password)
        
        self.login_btn.setEnabled(True)
        self.register_btn.setEnabled(True)
        
        if 'api_key' in result:
            config = load_config()
            config['server_url'] = server
            config['api_key'] = result['api_key']
            config['friend_code'] = result['friend_code']
            config['username'] = username
            save_config(config)
            self.accept()
        else:
            self.status_label.setText(result.get('error', 'Login failed'))
            self.status_label.setStyleSheet("color: red;")
    
    def do_register(self):
        """Handle registration"""
        inputs = self.validate_inputs()
        if not inputs:
            return
        
        server, username, password = inputs
        
        self.status_label.setText("Registering...")
        self.status_label.setStyleSheet("color: gray;")
        self.login_btn.setEnabled(False)
        self.register_btn.setEnabled(False)
        QApplication.processEvents()
        
        self.client.server_url = server
        self.client.session.headers.pop('X-API-Key', None)
        
        result = self.client.register(username, password)
        
        self.login_btn.setEnabled(True)
        self.register_btn.setEnabled(True)
        
        if 'api_key' in result:
            config = load_config()
            config['server_url'] = server
            config['api_key'] = result['api_key']
            config['friend_code'] = result['friend_code']
            config['username'] = username
            save_config(config)
            
            QMessageBox.information(
                self,
                "Registration Successful",
                f"Welcome, {username}!\n\n"
                f"Your friend code is:\n{result['friend_code']}\n\n"
                "Share this code with friends so they can send you files!"
            )
            self.accept()
        else:
            self.status_label.setText(result.get('error', 'Registration failed'))
            self.status_label.setStyleSheet("color: red;")


class AddFriendDialog(QDialog):
    """Dialog to add a friend by code"""
    
    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        self.setWindowTitle("Add Friend")
        self.setMinimumWidth(350)
        self.setModal(True)
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        
        # Instructions
        instructions = QLabel(
            "Enter your friend's code to add them.\n"
            "Friend codes look like: XXXX-XXXX-XXXX"
        )
        instructions.setWordWrap(True)
        layout.addWidget(instructions)
        
        # Friend code input
        self.code_input = QLineEdit()
        self.code_input.setPlaceholderText("XXXX-XXXX-XXXX")
        self.code_input.setFont(QFont("Courier", 14))
        self.code_input.setMinimumHeight(40)
        layout.addWidget(self.code_input)
        
        # Buttons
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("Add Friend")
        add_btn.setMinimumHeight(35)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setMinimumHeight(35)
        add_btn.clicked.connect(self.add_friend)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(add_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)
        
        # Status
        self.status_label = QLabel()
        self.status_label.setStyleSheet("color: red;")
        layout.addWidget(self.status_label)
        
        # Enter key
        self.code_input.returnPressed.connect(self.add_friend)
    
    def add_friend(self):
        """Handle adding friend"""
        code = self.code_input.text().strip().upper()
        
        if not code:
            self.status_label.setText("Please enter a friend code")
            return
        
        self.status_label.setText("Adding friend...")
        self.status_label.setStyleSheet("color: gray;")
        QApplication.processEvents()
        
        result = self.client.add_friend(code)
        
        if 'message' in result:
            QMessageBox.information(
                self,
                "Friend Added",
                result['message']
            )
            self.accept()
        else:
            self.status_label.setText(result.get('error', 'Failed to add friend'))
            self.status_label.setStyleSheet("color: red;")
    
class FriendListWidget(QWidget):
    """Widget showing the friends list"""
    friend_selected = pyqtSignal(dict)
    
    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        
        # Header
        header = QHBoxLayout()
        title = QLabel("Friends")
        title.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        header.addWidget(title)
        header.addStretch()
        
        self.add_btn = QPushButton("+")
        self.add_btn.setFixedSize(30, 30)
        self.add_btn.setToolTip("Add a friend")
        self.add_btn.clicked.connect(self.show_add_dialog)
        header.addWidget(self.add_btn)
        layout.addLayout(header)
        
        # Friends list
        self.list_widget = QListWidget()
        self.list_widget.setAlternatingRowColors(True)
        self.list_widget.itemClicked.connect(self.on_item_clicked)
        self.list_widget.itemDoubleClicked.connect(self.on_item_double_clicked)
        layout.addWidget(self.list_widget)
        
        # Refresh button
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)
        layout.addWidget(refresh_btn)
    
    def refresh(self):
        """Refresh the friends list"""
        try:
            result = self.client.list_friends()
            self.list_widget.clear()
            
            friends = result.get('friends', [])
            
            if not friends:
                item = QListWidgetItem("No friends yet")
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list_widget.addItem(item)
                return
            
            for friend in friends:
                status = "🟢" if friend.get('online') else "⚪"
                text = f"{status} {friend['username']}"
                
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, friend)
                item.setToolTip(f"Friend code: {friend['friend_code']}")
                self.list_widget.addItem(item)
                
        except Exception as e:
            print(f"Error refreshing friends: {e}")
    
    def show_add_dialog(self):
        """Show the add friend dialog"""
        dialog = AddFriendDialog(self.client, self)
        if dialog.exec():
            self.refresh()
    
    def on_item_clicked(self, item):
        """Handle single click on friend"""
        friend = item.data(Qt.ItemDataRole.UserRole)
        if friend:
            self.friend_selected.emit(friend)
    
    def on_item_double_clicked(self, item):
        """Handle double click on friend - show details"""
        friend = item.data(Qt.ItemDataRole.UserRole)
        if friend:
            QMessageBox.information(
                self,
                f"Friend: {friend['username']}",
                f"Username: {friend['username']}\n"
                f"Friend Code: {friend['friend_code']}\n"
                f"Status: {'Online' if friend.get('online') else 'Offline'}"
            )


class NotificationWidget(QFrame):
    """Widget displaying a single notification"""
    
    def __init__(self, notification, parent=None):
        super().__init__(parent)
        self.notification = notification
        self.setup_ui()
    
    def setup_ui(self):
        self.setFrameStyle(QFrame.Shape.StyledPanel)
        self.setStyleSheet("""
            NotificationWidget {
                background-color: #f0f8ff;
                border: 1px solid #d0d0d0;
                border-radius: 8px;
                margin: 2px;
            }
            NotificationWidget:hover {
                background-color: #e8f4fd;
            }
        """)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)
        
        # Icon based on type
        type_icons = {
            'file_received': '📥',
            'file_downloaded': '✅',
            'friend_added': '👥'
        }
        icon = type_icons.get(self.notification.get('type'), '🔔')
        
        # Message
        msg_label = QLabel(f"{icon} {self.notification.get('message', '')}")
        msg_label.setWordWrap(True)
        msg_label.setFont(QFont("Arial", 10))
        layout.addWidget(msg_label)
        
        # Timestamp
        timestamp = self.notification.get('timestamp', '')
        if timestamp:
            try:
                # Format timestamp nicely
                dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                formatted = dt.strftime("%Y-%m-%d %H:%M")
            except:
                formatted = timestamp[:19]
            
            time_label = QLabel(formatted)
            time_label.setStyleSheet("color: #888; font-size: 9px;")
            layout.addWidget(time_label)


class SendFileWidget(QWidget):
    """Widget for sending files to friends"""
    file_sent = pyqtSignal(dict)
    
    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        self.selected_file = None
        self.selected_recipient = None
        self.upload_thread = None
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        
        # Title
        title = QLabel("Send File")
        title.setFont(QFont("Arial", 16, QFont.Weight.Bold))
        layout.addWidget(title)
        
        # File selection group
        file_group = QGroupBox("1. Select File")
        file_layout = QVBoxLayout()
        
        # File info row
        file_info_layout = QHBoxLayout()
        self.file_label = QLabel("No file selected")
        self.file_label.setStyleSheet("color: #666;")
        file_info_layout.addWidget(self.file_label, 1)
        
        browse_btn = QPushButton("Browse...")
        browse_btn.setMinimumWidth(100)
        browse_btn.clicked.connect(self.select_file)
        file_info_layout.addWidget(browse_btn)
        file_layout.addLayout(file_info_layout)
        
        # Drag and drop area
        self.drop_area = QLabel("📁 Drag and drop file here")
        self.drop_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_area.setMinimumHeight(100)
        self.drop_area.setStyleSheet("""
            QLabel {
                border: 2px dashed #aaa;
                border-radius: 10px;
                padding: 20px;
                background-color: #fafafa;
                font-size: 14px;
                color: #666;
            }
        """)
        file_layout.addWidget(self.drop_area)
        
        file_group.setLayout(file_layout)
        layout.addWidget(file_group)
        
        # Recipient selection group
        recipient_group = QGroupBox("2. Select Recipient")
        recipient_layout = QVBoxLayout()
        
        self.recipient_combo = QComboBox()
        self.recipient_combo.setMinimumHeight(35)
        self.recipient_combo.currentIndexChanged.connect(self.on_recipient_changed)
        recipient_layout.addWidget(self.recipient_combo)
        
        recipient_group.setLayout(recipient_layout)
        layout.addWidget(recipient_group)
        
        # Progress section
        progress_group = QGroupBox("3. Upload Progress")
        progress_layout = QVBoxLayout()
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimumHeight(25)
        self.progress_bar.setTextVisible(True)
        progress_layout.addWidget(self.progress_bar)
        
        self.progress_label = QLabel("")
        self.progress_label.setStyleSheet("color: #666;")
        progress_layout.addWidget(self.progress_label)
        
        progress_group.setLayout(progress_layout)
        layout.addWidget(progress_group)
        
        # Status
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        
        # Send button
        self.send_btn = QPushButton("📤 Send File")
        self.send_btn.setMinimumHeight(50)
        self.send_btn.setEnabled(False)
        self.send_btn.clicked.connect(self.send_file)
        self.send_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-size: 16px;
                font-weight: bold;
                border: none;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:disabled {
                background-color: #cccccc;
                color: #666666;
            }
            QPushButton:pressed {
                background-color: #3d8b40;
            }
        """)
        layout.addWidget(self.send_btn)
        
        layout.addStretch()
        
        # Enable drag and drop
        self.setAcceptDrops(True)
    
    def dragEnterEvent(self, event):
        """Handle drag enter"""
        if event.mimeData().hasUrls():
            event.accept()
            self.drop_area.setStyleSheet("""
                QLabel {
                    border: 2px dashed #4CAF50;
                    border-radius: 10px;
                    padding: 20px;
                    background-color: #e8f5e9;
                    font-size: 14px;
                    color: #4CAF50;
                }
            """)
        else:
            event.ignore()
    
    def dragLeaveEvent(self, event):
        """Handle drag leave"""
        self.drop_area.setStyleSheet("""
            QLabel {
                border: 2px dashed #aaa;
                border-radius: 10px;
                padding: 20px;
                background-color: #fafafa;
                font-size: 14px;
                color: #666;
            }
        """)
    
    def dropEvent(self, event):
        """Handle file drop"""
        self.drop_area.setStyleSheet("""
            QLabel {
                border: 2px dashed #aaa;
                border-radius: 10px;
                padding: 20px;
                background-color: #fafafa;
                font-size: 14px;
                color: #666;
            }
        """)
        
        urls = event.mimeData().urls()
        if urls:
            file_path = urls[0].toLocalFile()
            if os.path.isfile(file_path):
                self.set_selected_file(file_path)
    
    def refresh_recipients(self):
        """Refresh the recipients dropdown"""
        self.recipient_combo.clear()
        self.recipient_combo.addItem("-- Select a friend --", None)
        
        try:
            result = self.client.list_friends()
            
            for friend in result.get('friends', []):
                status = "🟢" if friend.get('online') else "⚪"
                self.recipient_combo.addItem(
                    f"{status} {friend['username']}",
                    friend['friend_code']
                )
        except Exception as e:
            print(f"Error loading friends: {e}")
        
        self.update_send_button()
    
    def select_file(self):
        """Open file selection dialog"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select File to Send",
            "",
            "All Files (*.*)"
        )
        if file_path:
            self.set_selected_file(file_path)
    
    def set_selected_file(self, file_path):
        """Set the selected file"""
        self.selected_file = file_path
        filename = os.path.basename(file_path)
        size = os.path.getsize(file_path)
        size_str = self.format_size(size)
        
        self.file_label.setText(f"📄 {filename} ({size_str})")
        self.file_label.setStyleSheet("color: #333; font-weight: bold;")
        self.drop_area.setText(f"📄 {filename}\n{size_str}")
        
        self.update_send_button()
    
    def format_size(self, size):
        """Format file size for display"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"
    
    def on_recipient_changed(self, index):
        """Handle recipient selection change"""
        if index > 0:
            self.selected_recipient = self.recipient_combo.currentData()
        else:
            self.selected_recipient = None
        self.update_send_button()
    
    def update_send_button(self):
        """Update send button state"""
        enabled = bool(self.selected_file and self.selected_recipient)
        self.send_btn.setEnabled(enabled)
    
    def send_file(self):
        """Start file upload"""
        if not self.selected_file or not self.selected_recipient:
            return
        
        self.send_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Starting upload...")
        self.status_label.setText("")
        
        self.upload_thread = FileUploadThread(
            self.client,
            self.selected_file,
            self.selected_recipient
        )
        self.upload_thread.progress.connect(self.on_upload_progress)
        self.upload_thread.finished.connect(self.on_upload_finished)
        self.upload_thread.error.connect(self.on_upload_error)
        self.upload_thread.start()
    
    def on_upload_progress(self, uploaded, total):
        """Handle upload progress update"""
        if total > 0:
            percent = int((uploaded / total) * 100)
            self.progress_bar.setValue(percent)
            self.progress_label.setText(
                f"{self.format_size(uploaded)} / {self.format_size(total)} ({percent}%)"
            )
    
    def on_upload_finished(self, result):
        """Handle upload completion"""
        self.send_btn.setEnabled(True)
        
        if 'message' in result:
            self.progress_bar.setValue(100)
            self.progress_label.setText("Upload complete!")
            self.status_label.setText(f"✅ {result['message']}")
            self.status_label.setStyleSheet("color: green; font-weight: bold;")
            
            # Reset file selection
            self.selected_file = None
            self.file_label.setText("No file selected")
            self.file_label.setStyleSheet("color: #666;")
            self.drop_area.setText("📁 Drag and drop file here")
            self.update_send_button()
            
            self.file_sent.emit(result)
        else:
            self.status_label.setText(f"❌ {result.get('error', 'Upload failed')}")
            self.status_label.setStyleSheet("color: red;")
    
    def on_upload_error(self, error):
        """Handle upload error"""
        self.send_btn.setEnabled(True)
        self.progress_label.setText("Upload failed")
        self.status_label.setText(f"❌ Error: {error}")
        self.status_label.setStyleSheet("color: red;")
    
class InboxWidget(QWidget):
    """Widget showing received files"""
    
    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        self.download_thread = None
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        
        # Title
        title = QLabel("Inbox")
        title.setFont(QFont("Arial", 16, QFont.Weight.Bold))
        layout.addWidget(title)
        
        # File list
        self.list_widget = QListWidget()
        self.list_widget.setAlternatingRowColors(True)
        self.list_widget.itemDoubleClicked.connect(self.download_selected)
        layout.addWidget(self.list_widget)
        
        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        
        # Buttons
        btn_layout = QHBoxLayout()
        
        refresh_btn = QPushButton("🔄 Refresh")
        refresh_btn.clicked.connect(self.refresh)
        btn_layout.addWidget(refresh_btn)
        
        download_btn = QPushButton("📥 Download Selected")
        download_btn.clicked.connect(self.download_selected)
        btn_layout.addWidget(download_btn)
        
        layout.addLayout(btn_layout)
        
        # Status
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
    
    def refresh(self):
        """Refresh inbox"""
        try:
            result = self.client.get_inbox()
            self.list_widget.clear()
            
            files = result.get('files', [])
            
            if not files:
                item = QListWidgetItem("📭 No files in inbox")
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list_widget.addItem(item)
                return
            
            for file in files:
                status = "✅" if file.get('downloaded') else "📥"
                size = self.format_size(file.get('file_size', 0))
                text = f"{status} {file['filename']} ({size}) from {file['from_username']}"
                
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, file)
                
                # Show sent time in tooltip
                sent_at = file.get('sent_at', '')[:19]
                item.setToolTip(f"Sent: {sent_at}\nFile ID: {file['file_id']}")
                
                self.list_widget.addItem(item)
                
        except Exception as e:
            self.status_label.setText(f"Error: {e}")
            self.status_label.setStyleSheet("color: red;")
    
    def format_size(self, size):
        """Format file size"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"
    
    def download_selected(self):
        """Download the selected file"""
        item = self.list_widget.currentItem()
        if not item:
            self.status_label.setText("Please select a file to download")
            return
        
        file_data = item.data(Qt.ItemDataRole.UserRole)
        if not file_data:
            return
        
        # Ask where to save
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save File As",
            file_data['filename'],
            "All Files (*.*)"
        )
        
        if not save_path:
            return
        
        self.status_label.setText("Downloading...")
        self.status_label.setStyleSheet("color: gray;")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        
        self.download_thread = FileDownloadThread(
            self.client,
            file_data['file_id'],
            save_path
        )
        self.download_thread.progress.connect(self.on_download_progress)
        self.download_thread.finished.connect(self.on_download_finished)
        self.download_thread.error.connect(self.on_download_error)
        self.download_thread.start()
    
    def on_download_progress(self, downloaded, total):
        """Handle download progress"""
        if total > 0:
            percent = int((downloaded / total) * 100)
            self.progress_bar.setValue(percent)
    
    def on_download_finished(self, result):
        """Handle download completion"""
        self.progress_bar.setVisible(False)
        
        if result.get('success'):
            self.status_label.setText(f"✅ Downloaded to: {result['saved_to']}")
            self.status_label.setStyleSheet("color: green;")
            self.refresh()
        else:
            self.status_label.setText(f"❌ {result.get('error', 'Download failed')}")
            self.status_label.setStyleSheet("color: red;")
    
    def on_download_error(self, error):
        """Handle download error"""
        self.progress_bar.setVisible(False)
        self.status_label.setText(f"❌ Error: {error}")
        self.status_label.setStyleSheet("color: red;")


class SentFilesWidget(QWidget):
    """Widget showing sent files"""
    
    def __init__(self, client, parent=None):
        super().__init__(parent)
        self.client = client
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        
        # Title
        title = QLabel("Sent Files")
        title.setFont(QFont("Arial", 16, QFont.Weight.Bold))
        layout.addWidget(title)
        
        # File list
        self.list_widget = QListWidget()
        self.list_widget.setAlternatingRowColors(True)
        layout.addWidget(self.list_widget)
        
        # Refresh button
        refresh_btn = QPushButton("🔄 Refresh")
        refresh_btn.clicked.connect(self.refresh)
        layout.addWidget(refresh_btn)
    
    def refresh(self):
        """Refresh sent files list"""
        try:
            result = self.client.get_sent_files()
            self.list_widget.clear()
            
            files = result.get('files', [])
            
            if not files:
                item = QListWidgetItem("📭 No sent files")
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list_widget.addItem(item)
                return
            
            for file in files:
                status = "✅" if file.get('downloaded') else "⏳"
                size = self.format_size(file.get('file_size', 0))
                status_text = "Downloaded" if file.get('downloaded') else "Pending"
                text = f"{status} {file['filename']} ({size}) → {file['to_username']} [{status_text}]"
                
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, file)
                
                sent_at = file.get('sent_at', '')[:19]
                item.setToolTip(f"Sent: {sent_at}")
                
                self.list_widget.addItem(item)
                
        except Exception as e:
            print(f"Error refreshing sent files: {e}")
    
    def format_size(self, size):
        """Format file size"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"


class MainWindow(QMainWindow):
    """Main application window"""
    
    def __init__(self):
        super().__init__()
        self.client = None
        self.notification_thread = None
        self.notification_count = 0
        self.setup_ui()
        self.setup_tray()
        self.check_login()
    
    def setup_ui(self):
        """Setup the user interface"""
        self.setWindowTitle("File Transfer")
        self.setMinimumSize(1000, 700)
        
        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setSpacing(10)
        
        # Left panel - User info and friends
        left_panel = QWidget()
        left_panel.setFixedWidth(280)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        
        # User info group
        self.user_group = QGroupBox("My Account")
        user_layout = QVBoxLayout()
        user_layout.setSpacing(8)
        
        self.username_label = QLabel("Not logged in")
        self.username_label.setFont(QFont("Arial", 11, QFont.Weight.Bold))
        user_layout.addWidget(self.username_label)
        
        self.friend_code_label = QLabel("")
        self.friend_code_label.setFont(QFont("Courier", 10))
        self.friend_code_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        user_layout.addWidget(self.friend_code_label)
        
        self.connection_label = QLabel("⚪ Disconnected")
        user_layout.addWidget(self.connection_label)
        
        copy_btn = QPushButton("📋 Copy Friend Code")
        copy_btn.clicked.connect(self.copy_friend_code)
        user_layout.addWidget(copy_btn)
        
        self.user_group.setLayout(user_layout)
        left_layout.addWidget(self.user_group)
        
        # Friends list placeholder
        self.friends_container = QWidget()
        self.friends_layout = QVBoxLayout(self.friends_container)
        self.friends_layout.setContentsMargins(0, 0, 0, 0)
        self.friends_widget = None
        left_layout.addWidget(self.friends_container, 1)
        
        main_layout.addWidget(left_panel)
        
        # Right panel - Tabs
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        
        # Placeholder tabs (will be replaced after login)
        self.send_widget = None
        self.inbox_widget = None
        self.sent_widget = None
        
        self.tabs.addTab(QWidget(), "📤 Send")
        self.tabs.addTab(QWidget(), "📥 Inbox")
        self.tabs.addTab(QWidget(), "📋 Sent")
        
        # Notifications tab
        self.notifications_scroll = QScrollArea()
        self.notifications_scroll.setWidgetResizable(True)
        self.notifications_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.notifications_container = QWidget()
        self.notifications_layout = QVBoxLayout(self.notifications_container)
        self.notifications_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.notifications_scroll.setWidget(self.notifications_container)
        self.tabs.addTab(self.notifications_scroll, "🔔 Notifications")
        
        main_layout.addWidget(self.tabs, 1)
        
        # Menu bar
        self.setup_menu()
        
        # Status bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
    
    def setup_menu(self):
        """Setup menu bar"""
        menubar = self.menuBar()
        
        # File menu
        file_menu = menubar.addMenu("File")
        
        refresh_action = QAction("Refresh All", self)
        refresh_action.setShortcut("F5")
        refresh_action.triggered.connect(self.refresh_all)
        file_menu.addAction(refresh_action)
        
        file_menu.addSeparator()
        
        logout_action = QAction("Logout", self)
        logout_action.triggered.connect(self.logout)
        file_menu.addAction(logout_action)
        
        exit_action = QAction("Exit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        # Help menu
        help_menu = menubar.addMenu("Help")
        
        about_action = QAction("About", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)
    
    def setup_tray(self):
        """Setup system tray icon"""
        self.tray_icon = QSystemTrayIcon(self)
        
        # Tray menu
        tray_menu = QMenu()
        
        show_action = QAction("Show Window", self)
        show_action.triggered.connect(self.show_and_activate)
        tray_menu.addAction(show_action)
        
        tray_menu.addSeparator()
        
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.quit_app)
        tray_menu.addAction(quit_action)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.on_tray_activated)
        self.tray_icon.setToolTip("File Transfer")
        self.tray_icon.show()
    
    def show_and_activate(self):
        """Show and activate window"""
        self.show()
        self.activateWindow()
        self.raise_()
    
    def on_tray_activated(self, reason):
        """Handle tray icon activation"""
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_and_activate()
    
    def check_login(self):
        """Check if user is already logged in"""
        config = load_config()
        
        if 'api_key' in config and 'server_url' in config:
            self.client = FileTransferClient(
                config['server_url'],
                config['api_key']
            )
            self.setup_authenticated_ui(config)
        else:
            self.show_login_dialog()
    
    def show_login_dialog(self):
        """Show login dialog"""
        config = load_config()
        self.client = FileTransferClient(
            config.get('server_url', 'http://localhost:5000')
        )
        
        dialog = LoginDialog(self.client, self)
        if dialog.exec():
            config = load_config()
            self.setup_authenticated_ui(config)
        else:
            self.quit_app()
    
    def setup_authenticated_ui(self, config):
        """Setup UI after authentication"""
        # Update user info
        self.username_label.setText(f"👤 {config.get('username', 'User')}")
        self.friend_code_label.setText(f"🔑 {config.get('friend_code', '')}")
        
        # Setup friends widget
        if self.friends_widget:
            self.friends_widget.deleteLater()
        self.friends_widget = FriendListWidget(self.client)
        self.friends_layout.addWidget(self.friends_widget)
        self.friends_widget.refresh()
        
        # Setup send widget
        self.send_widget = SendFileWidget(self.client)
        self.send_widget.file_sent.connect(self.on_file_sent)
        self.tabs.removeTab(0)
        self.tabs.insertTab(0, self.send_widget, "📤 Send")
        self.send_widget.refresh_recipients()
        
        # Setup inbox widget
        self.inbox_widget = InboxWidget(self.client)
        self.tabs.removeTab(1)
        self.tabs.insertTab(1, self.inbox_widget, "📥 Inbox")
        self.inbox_widget.refresh()
        
        # Setup sent widget
        self.sent_widget = SentFilesWidget(self.client)
        self.tabs.removeTab(2)
        self.tabs.insertTab(2, self.sent_widget, "📋 Sent")
        self.sent_widget.refresh()
        
        self.tabs.setCurrentIndex(0)
        
        # Start notification listener
        self.start_notifications()
        
        # Setup refresh timer
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.periodic_refresh)
        self.refresh_timer.start(60000)  # Refresh every 60 seconds
        
        self.status_bar.showMessage("Connected", 3000)
    
    def start_notifications(self):
        """Start real-time notification listener"""
        if self.notification_thread:
            self.notification_thread.stop()
            self.notification_thread.wait()
        
        self.notification_thread = NotificationThread(self.client)
        self.notification_thread.notification_received.connect(self.on_notification)
        self.notification_thread.connection_status.connect(self.on_connection_status)
        self.notification_thread.start()
    
    def on_notification(self, data):
        """Handle incoming notification"""
        # Add to notifications panel
        notif_widget = NotificationWidget(data)
        self.notifications_layout.insertWidget(0, notif_widget)
        
        # Update notification count
        self.notification_count += 1
        self.tabs.setTabText(3, f"🔔 Notifications ({self.notification_count})")
        
        # Show system notification
        message = data.get('message', 'New notification')
        self.tray_icon.showMessage(
            "File Transfer",
            message,
            QSystemTrayIcon.MessageIcon.Information,
            5000
        )
        
        # Auto-refresh relevant tabs
        notif_type = data.get('type')
        if notif_type == 'file_received':
            if self.inbox_widget:
                self.inbox_widget.refresh()
        elif notif_type == 'file_downloaded':
            if self.sent_widget:
                self.sent_widget.refresh()
        elif notif_type == 'friend_added':
            if self.friends_widget:
                self.friends_widget.refresh()
            if self.send_widget:
                self.send_widget.refresh_recipients()
        
        self.status_bar.showMessage(message, 5000)
    
    def on_connection_status(self, connected):
        """Handle connection status change"""
        if connected:
            self.connection_label.setText("🟢 Connected")
            self.connection_label.setStyleSheet("color: green;")
        else:
            self.connection_label.setText("🔴 Disconnected")
            self.connection_label.setStyleSheet("color: red;")
    
    def on_file_sent(self, result):
        """Handle file sent event"""
        if self.sent_widget:
            self.sent_widget.refresh()
    
    def periodic_refresh(self):
        """Periodic data refresh"""
        if self.friends_widget:
            self.friends_widget.refresh()
        if self.send_widget:
            self.send_widget.refresh_recipients()
    
    def refresh_all(self):
        """Refresh all data"""
        if self.friends_widget:
            self.friends_widget.refresh()
        if self.send_widget:
            self.send_widget.refresh_recipients()
        if self.inbox_widget:
            self.inbox_widget.refresh()
        if self.sent_widget:
            self.sent_widget.refresh()
        self.status_bar.showMessage("Refreshed", 2000)
    
    def copy_friend_code(self):
        """Copy friend code to clipboard"""
        config = load_config()
        code = config.get('friend_code', '')
        if code:
            clipboard = QApplication.clipboard()
            clipboard.setText(code)
            self.status_bar.showMessage("Friend code copied to clipboard!", 3000)
    
    def logout(self):
        """Logout current user"""
        reply = QMessageBox.question(
            self,
            "Logout",
            "Are you sure you want to logout?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            # Stop notifications
            if self.notification_thread:
                self.notification_thread.stop()
                self.notification_thread.wait()
                self.notification_thread = None
            
            # Clear config
            config = load_config()
            config.pop('api_key', None)
            config.pop('friend_code', None)
            config.pop('username', None)
            save_config(config)
            
            # Reset UI
            self.username_label.setText("Not logged in")
            self.friend_code_label.setText("")
            self.connection_label.setText("⚪ Disconnected")
            self.connection_label.setStyleSheet("")
            
            # Show login dialog
            self.show_login_dialog()
    
    def show_about(self):
        """Show about dialog"""
        QMessageBox.about(
            self,
            "About File Transfer",
            "<h2>File Transfer Tool</h2>"
            "<p>Version 1.0</p>"
            "<p>A secure file transfer application using friend codes.</p>"
            "<h3>Features:</h3>"
            "<ul>"
            "<li>Send files to friends using unique friend codes</li>"
            "<li>Real-time notifications</li>"
            "<li>Drag and drop support</li>"
            "<li>Upload/download progress tracking</li>"
            "<li>System tray integration</li>"
            "</ul>"
        )
    
    def quit_app(self):
        """Quit the application"""
        if self.notification_thread:
            self.notification_thread.stop()
            self.notification_thread.wait()
        QApplication.quit()
    
    def closeEvent(self, event):
        """Handle window close"""
        # Minimize to tray instead of closing
        event.ignore()
        self.hide()
        self.tray_icon.showMessage(
            "File Transfer",
            "Application minimized to tray. Double-click to restore.",
            QSystemTrayIcon.MessageIcon.Information,
            2000
        )


def main():
    """Main entry point"""
    app = QApplication(sys.argv)
    app.setApplicationName("File Transfer")
    app.setStyle("Fusion")
    
    # Set stylesheet
    app.setStyleSheet("""
        QMainWindow {
            background-color: #f5f5f5;
        }
        QGroupBox {
            font-weight: bold;
            border: 1px solid #ccc;
            border-radius: 8px;
            margin-top: 12px;
            padding-top: 12px;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 8px;
        }
        QListWidget {
            border: 1px solid #ccc;
            border-radius: 5px;
            background-color: white;
        }
        QListWidget::item {
            padding: 8px;
        }
        QListWidget::item:selected {
            background-color: #0078d4;
            color: white;
        }
        QTabWidget::pane {
            border: 1px solid #ccc;
            border-radius: 5px;
            background-color: white;
        }
        QTabBar::tab {
            padding: 8px 16px;
            margin-right: 2px;
        }
        QTabBar::tab:selected {
            background-color: white;
            border-bottom: 2px solid #0078d4;
        }
        QPushButton {
            padding: 8px 16px;
            border-radius: 5px;
            background-color: #e0e0e0;
            border: 1px solid #ccc;
        }
        QPushButton:hover {
            background-color: #d0d0d0;
        }
        QPushButton:pressed {
            background-color: #c0c0c0;
        }
        QProgressBar {
            border: 1px solid #ccc;
            border-radius: 5px;
            text-align: center;
        }
        QProgressBar::chunk {
            background-color: #4CAF50;
            border-radius: 4px;
        }
        QComboBox {
            padding: 8px;
            border: 1px solid #ccc;
            border-radius: 5px;
            background-color: white;
        }
        QLineEdit {
            padding: 8px;
            border: 1px solid #ccc;
            border-radius: 5px;
        }
        QLineEdit:focus {
            border-color: #0078d4;
        }
    """)
    
    # Prevent app from quitting when last window is closed
    app.setQuitOnLastWindowClosed(False)
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())


if __name__ == '__main__':
    main()