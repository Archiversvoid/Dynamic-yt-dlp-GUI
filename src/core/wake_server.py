"""The "show yourself" listener for the single-instance check on macOS/Linux (and Windows when
single_instance.PREFER_QLOCALSERVER is switched on): a QLocalServer. A second launch connects (see
single_instance.claim_or_wake_qt), sends one line and exits; this copy then brings its window forward."""
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer

from src.core.single_instance import _server_name


class WakeServer(QObject):
    wake = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)      # only this user's processes may connect
        self._server.newConnection.connect(self._on_connection)
        name = _server_name()
        QLocalServer.removeServer(name)                  # a socket file left behind by a crash would block listen()
        self.listening = self._server.listen(name)

    def _on_connection(self):
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            sock.readyRead.connect(lambda s=sock: self._on_data(s))
            if sock.bytesAvailable():
                self._on_data(sock)

    def _on_data(self, sock):
        sock.readAll()
        self.wake.emit()
        sock.disconnectFromServer()
