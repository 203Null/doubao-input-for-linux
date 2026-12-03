"""Steam Frame dictation panel operated with the desktop pointer."""

from gi.repository import Gdk, Gtk

from doubao_input.doubao.app_state import LoginStatus, RecordingState


class SteamFrameWindow(Gtk.ApplicationWindow):
    def __init__(self, app, state, transcription, show_login):
        super().__init__(application=app, title="豆包语音输入 · Steam Frame")
        self.set_default_size(570, 400)
        self._state = state
        self._transcription = transcription
        self._recording_state = RecordingState.IDLE

        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        for side in ("start", "end", "top", "bottom"):
            layout.set_property(f"margin-{side}", 20)
        self.set_child(layout)

        account = Gtk.Box(spacing=10)
        self._account = Gtk.Label(xalign=0, hexpand=True)
        account.append(self._account)
        self._login = Gtk.Button(label="登录豆包")
        self._login.set_size_request(-1, 42)
        self._login.connect("clicked", lambda _: show_login())
        account.append(self._login)
        layout.append(account)

        text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
        text.set_top_margin(10)
        text.set_bottom_margin(10)
        text.set_left_margin(12)
        text.set_right_margin(12)
        self._text = text
        self._buffer = text.get_buffer()
        self._buffer.connect("changed", lambda _: self._update_copy_button())
        scroll = Gtk.ScrolledWindow(vexpand=True, has_frame=True, child=text)
        layout.append(scroll)

        self._status = Gtk.Label(xalign=0, wrap=True)
        layout.append(self._status)
        actions = Gtk.Box(spacing=10, homogeneous=True)
        self._record = Gtk.Button(label="开始录音")
        self._record.add_css_class("suggested-action")
        self._record.connect("clicked", lambda _: transcription.handle_toggle())
        self._cancel = Gtk.Button(label="取消")
        self._cancel.connect("clicked", self._cancel_recording)
        self._copy = Gtk.Button(label="复制文字")
        self._copy.connect("clicked", self._copy_text)
        for button in (self._record, self._cancel, self._copy):
            button.set_size_request(-1, 48)
            actions.append(button)
        layout.append(actions)

        state.connect("login-status-changed", self._refresh_account)
        state.connect("recording-state-changed", self._refresh_recording)
        state.connect("transcription-text-changed", self._show_transcription)
        state.connect("error-message-changed", self._show_error)
        self._refresh_account()
        self._refresh_recording()
        self._status.set_text("用手柄点按开始录音，说完后点结束。")

    def _refresh_account(self, *_args):
        logged_in = self._state.login_status is LoginStatus.LOGGED_IN
        self._account.set_text("已登录豆包" if logged_in else "请先登录豆包")
        self._login.set_label("重新登录" if logged_in else "登录豆包")

    def _refresh_recording(self, *_args):
        previous = self._recording_state
        state = self._recording_state = self._state.recording_state
        idle = state is RecordingState.IDLE
        stopping = state is RecordingState.STOPPING
        self._record.set_label("开始录音" if idle else "正在识别…" if stopping else "结束录音")
        self._record.set_sensitive(not stopping)
        self._login.set_sensitive(idle)
        self._cancel.set_sensitive(not idle)
        self._text.set_editable(idle)
        self._update_copy_button()

        if state is RecordingState.STARTING:
            self._buffer.set_text("")
            self._status.set_text("正在连接豆包…")
        elif state is RecordingState.RECORDING:
            self._status.set_text("正在聆听…")
        elif stopping:
            self._status.set_text("正在收尾…")
        elif self._state.error_message:
            self._status.set_text(self._state.error_message)
        elif previous is not RecordingState.IDLE:
            self._status.set_text("可编辑或复制文字" if self._get_text().strip() else "未识别到文字")

    def _show_transcription(self, _state, text):
        if self._recording_state is not RecordingState.IDLE:
            self._buffer.set_text(text)

    def _show_error(self, _state, message):
        if message:
            self._status.set_text(message)

    def _cancel_recording(self, _button):
        self._transcription.handle_cancel()
        self._buffer.set_text("")
        self._status.set_text("已取消")

    def _get_text(self):
        return self._buffer.get_text(*self._buffer.get_bounds(), True)

    def _update_copy_button(self):
        self._copy.set_sensitive(
            self._recording_state is RecordingState.IDLE and bool(self._get_text().strip())
        )

    def _copy_text(self, _button):
        content = Gdk.ContentProvider.new_for_value(self._get_text())
        if self.get_clipboard().set_content(content):
            self._status.set_text("已复制，可切换到其它窗口粘贴")
        else:
            self._status.set_text("复制失败，请重试")
