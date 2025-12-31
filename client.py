import requests
try:
    import socketio
except Exception as e:
    raise RuntimeError("python-socketio is required. Install it with 'pip install python-socketio'") from e
import os
import threading
from typing import Callable, Optional


class ProgressFileWrapper:
    """Wrapper to track file upload progress"""
    
    def __init__(self, file_obj, total_size, callback):
        self.file_obj = file_obj
        self.total_size = total_size
        self.callback = callback
        self.uploaded = 0
    
    def read(self, size=-1):
        data = self.file_obj.read(size)
        self.uploaded += len(data)
        self.callback(self.uploaded, self.total_size)
        return data
    
    def seek(self, offset, whence=0):
        return self.file_obj.seek(offset, whence)
    
    def tell(self):
        return self.file_obj.tell()


class FileTransferClient:
    """Client for the file transfer service"""
    
    def __init__(self, server_url, api_key=None):
        self.server_url = server_url.rstrip('/')
        self.api_key = api_key
        self.session = requests.Session()
        if api_key:
            self.session.headers['X-API-Key'] = api_key
        
        # Socket.IO client for real-time notifications
        self.sio = socketio.Client()
        self._notification_callbacks = []
        self._connected = False
        self._setup_socket_handlers()
    
    def _setup_socket_handlers(self):
        """Setup WebSocket event handlers"""
        
        @self.sio.event
        def connect():
            self._connected = True
            if self.api_key:
                self.sio.emit('authenticate', {'api_key': self.api_key})
        
        @self.sio.event
        def disconnect():
            self._connected = False
        
        @self.sio.event
        def authenticated(data):
            if data.get('status') == 'success':
                print(f"WebSocket authenticated as {data.get('username')}")
        
        @self.sio.event
        def notification(data):
            for callback in self._notification_callbacks:
                try:
                    callback(data)
                except Exception as e:
                    print(f"Notification callback error: {e}")
    
    def connect_realtime(self):
        """Connect to WebSocket for real-time notifications"""
        if not self._connected:
            try:
                self.sio.connect(self.server_url, transports=['websocket', 'polling'])
            except Exception as e:
                print(f"WebSocket connection error: {e}")
    
    def disconnect_realtime(self):
        """Disconnect WebSocket"""
        if self._connected:
            self.sio.disconnect()
    
    def on_notification(self, callback: Callable):
        """Register a callback for notifications
        
        Args:
            callback: Function that takes a notification dict as argument
        """
        self._notification_callbacks.append(callback)
    
    def remove_notification_callback(self, callback: Callable):
        """Remove a notification callback"""
        if callback in self._notification_callbacks:
            self._notification_callbacks.remove(callback)
    
    def mark_notification_read(self, notification_id):
        """Mark a notification as read
        
        Args:
            notification_id: ID of the notification to mark as read
        """
        if self._connected:
            self.sio.emit('mark_read', {'notification_id': notification_id})
    
    def register(self, username, password):
        """Register a new account
        
        Args:
            username: Desired username
            password: Password for the account
            
        Returns:
            dict with api_key and friend_code on success, or error message
        """
        response = self.session.post(
            f'{self.server_url}/register',
            json={'username': username, 'password': password}
        )
        data = response.json()
        if response.status_code == 201:
            self.api_key = data['api_key']
            self.session.headers['X-API-Key'] = self.api_key
        return data
    
    def login(self, username, password):
        """Login to existing account
        
        Args:
            username: Username
            password: Password
            
        Returns:
            dict with api_key and friend_code on success, or error message
        """
        response = self.session.post(
            f'{self.server_url}/login',
            json={'username': username, 'password': password}
        )
        data = response.json()
        if response.status_code == 200:
            self.api_key = data['api_key']
            self.session.headers['X-API-Key'] = self.api_key
        return data
    
    def add_friend(self, friend_code):
        """Add a friend by their friend code
        
        Args:
            friend_code: Friend code in format XXXX-XXXX-XXXX
            
        Returns:
            dict with success message or error
        """
        response = self.session.post(
            f'{self.server_url}/friends/add',
            json={'friend_code': friend_code}
        )
        return response.json()
    
    def remove_friend(self, friend_code):
        """Remove a friend
        
        Args:
            friend_code: Friend code of person to remove
            
        Returns:
            dict with success message or error
        """
        response = self.session.post(
            f'{self.server_url}/friends/remove',
            json={'friend_code': friend_code}
        )
        return response.json()
    
    def list_friends(self):
        """List all friends
        
        Returns:
            dict with 'friends' list containing username, friend_code, online status
        """
        response = self.session.get(f'{self.server_url}/friends')
        return response.json()
    
    def send_file(self, file_path, recipient_code, progress_callback=None):
        """Send a file to a friend
        
        Args:
            file_path: Path to the file to send
            recipient_code: Friend code of the recipient
            progress_callback: Optional callback function(uploaded_bytes, total_bytes)
            
        Returns:
            dict with file_id and success message, or error
        """
        if not os.path.exists(file_path):
            return {'error': f'File not found: {file_path}'}
        
        file_size = os.path.getsize(file_path)
        
        with open(file_path, 'rb') as f:
            if progress_callback:
                wrapped = ProgressFileWrapper(f, file_size, progress_callback)
                files = {'file': (os.path.basename(file_path), wrapped)}
            else:
                files = {'file': (os.path.basename(file_path), f)}
            
            data = {'recipient_code': recipient_code}
            response = self.session.post(
                f'{self.server_url}/upload',
                files=files,
                data=data
            )
        return response.json()
    
    def get_inbox(self):
        """Get files sent to you
        
        Returns:
            dict with 'files' list
        """
        response = self.session.get(f'{self.server_url}/files/inbox')
        return response.json()
    
    def get_sent_files(self):
        """Get files you've sent
        
        Returns:
            dict with 'files' list
        """
        response = self.session.get(f'{self.server_url}/files/sent')
        return response.json()
    
    def download_file(self, file_id, save_path=None, progress_callback=None):
        """Download a file
        
        Args:
            file_id: ID of the file to download
            save_path: Optional path to save file (defaults to original filename)
            progress_callback: Optional callback function(downloaded_bytes, total_bytes)
            
        Returns:
            dict with 'success' and 'saved_to' on success, or error
        """
        response = self.session.get(
            f'{self.server_url}/download/{file_id}',
            stream=True
        )
        
        if response.status_code == 200:
            # Get filename from content-disposition header
            content_disp = response.headers.get('content-disposition', '')
            if 'filename=' in content_disp:
                filename = content_disp.split('filename=')[-1].strip('"')
            else:
                filename = file_id
            
            save_path = save_path or filename
            total_size = int(response.headers.get('content-length', 0))
            downloaded = 0
            
            with open(save_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_callback and total_size:
                        progress_callback(downloaded, total_size)
            
            return {'success': True, 'saved_to': save_path}
        
        return response.json()
    
    def get_notifications(self):
        """Get all notifications
        
        Returns:
            dict with 'notifications' list
        """
        response = self.session.get(f'{self.server_url}/notifications')
        return response.json()
    
    def get_unread_count(self):
        """Get count of unread notifications
        
        Returns:
            int count of unread notifications
        """
        result = self.get_notifications()
        notifications = result.get('notifications', [])
        return sum(1 for n in notifications if not n.get('read'))


# Example usage
if __name__ == '__main__':
    # Demo usage
    client = FileTransferClient('http://localhost:5000')
    
    # Register a new user
    result = client.register('testuser', 'password123')
    print(f"Register result: {result}")
    
    if 'friend_code' in result:
        print(f"Your friend code: {result['friend_code']}")
        
        # Connect to real-time notifications
        def on_notif(data):
            print(f"Notification: {data}")
        
        client.on_notification(on_notif)
        client.connect_realtime()
        
        # Keep running to receive notifications
        import time
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            client.disconnect_realtime()