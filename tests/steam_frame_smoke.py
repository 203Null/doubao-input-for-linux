"""Run inside the Flatpak with a display and a PulseAudio test source."""

import json
import threading
import time
from unittest.mock import patch

from websockets.exceptions import ConnectionClosed
from websockets.sync.server import serve

from doubao_input.app import DoubaoInputApp
from doubao_input.doubao.app_state import RecordingState
from doubao_input.doubao.login_window import LoginWindow
from doubao_input.doubao.params_store import ASRParams, ParamsStore
from gi.repository import GLib


def wait_for(predicate, label):
    context = GLib.MainContext.default()
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        while context.pending():
            context.iteration(False)
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError(label)


def mock_asr(connection):
    try:
        pcm = connection.recv(timeout=5)
        assert isinstance(pcm, bytes) and len(pcm) > 0 and len(pcm) % 2 == 0
        connection.send(json.dumps({"event": "result", "result": {"Text": "语音转写测试"}}))
        for _ in connection:
            pass
    except ConnectionClosed:
        pass


app = DoubaoInputApp()
assert app.register(None)
with patch.object(ParamsStore, "has_saved", return_value=True):
    app.activate()
window = app.get_active_window()
assert window.get_title() == "豆包语音输入 · Steam Frame"

login = LoginWindow(app.app_state)
assert LoginWindow.is_available()
login._setup()
assert login.is_active
login.destroy()

with serve(mock_asr, "127.0.0.1", 0) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"ws://127.0.0.1:{server.socket.getsockname()[1]}"
    params = ASRParams({}, "test-device", "test-web")
    with patch("doubao_input.doubao.asr_client.WSS_BASE_URL", address), patch.object(
        ParamsStore, "load", return_value=params
    ):
        window._record.emit("clicked")
        wait_for(lambda: window._get_text() == "语音转写测试", "audio did not reach the mock ASR")
        window._record.emit("clicked")
        wait_for(lambda: app.app_state.recording_state is RecordingState.IDLE, "stop did not finish")
        assert window._get_text() == "语音转写测试"

        window._buffer.set_text("已编辑的中文")
        window._copy.emit("clicked")
        received = []
        clipboard = window.get_clipboard()
        clipboard.read_text_async(None, lambda obj, result: received.append(obj.read_text_finish(result)))
        wait_for(lambda: received == ["已编辑的中文"], "clipboard did not return the edited text")

        old_client = app._tm.asr_client
        window._record.emit("clicked")
        window._cancel.emit("clicked")
        old_client.on_result("已取消的结果")
        wait_for(lambda: not old_client._thread.is_alive(), "cancel left a WebSocket alive")
        assert app.app_state.recording_state is RecordingState.IDLE
        assert not window._get_text() and not window._copy.get_sensitive()

window.close()
print("Steam Frame GTK, WebKit, PulseAudio, WebSocket, cancellation and clipboard smoke test passed")
