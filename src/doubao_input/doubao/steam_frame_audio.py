"""Capture SteamOS's default microphone through the Flatpak audio socket."""

from __future__ import annotations

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst

from doubao_input.doubao.config import AUDIO_CHANNELS, AUDIO_SAMPLE_RATE


class SteamFrameAudioCapture:
    def __init__(self, on_error) -> None:
        Gst.init(None)
        self._on_error = on_error
        self._pipeline = None
        self._error_handler = None

    def start(self, on_audio_data) -> None:
        if self._pipeline is not None:
            return

        pipeline = Gst.parse_launch(
            'pulsesrc client-name="Doubao Input" ! audioconvert ! audioresample ! '
            f'audio/x-raw,format=S16LE,rate={AUDIO_SAMPLE_RATE},channels={AUDIO_CHANNELS} ! '
            'appsink name=output emit-signals=true sync=false'
        )
        sink = pipeline.get_by_name("output")

        def on_sample(appsink):
            sample = appsink.emit("pull-sample")
            if sample is None:
                return Gst.FlowReturn.EOS
            buffer = sample.get_buffer()
            on_audio_data(buffer.extract_dup(0, buffer.get_size()))
            return Gst.FlowReturn.OK

        sink.connect("new-sample", on_sample)
        bus = pipeline.get_bus()
        bus.add_signal_watch()
        self._error_handler = bus.connect("message::error", self._capture_error)
        self._pipeline = pipeline
        if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            self.stop()
            raise RuntimeError("GStreamer could not start microphone capture")

    def stop(self) -> None:
        pipeline, self._pipeline = self._pipeline, None
        if pipeline is not None:
            bus = pipeline.get_bus()
            bus.disconnect(self._error_handler)
            bus.remove_signal_watch()
            self._error_handler = None
            pipeline.set_state(Gst.State.NULL)

    def _capture_error(self, _bus, message) -> None:
        error, _debug = message.parse_error()
        self._on_error(error)
