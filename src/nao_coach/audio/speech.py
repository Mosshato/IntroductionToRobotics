"""NAO's voice, with the speech engine built into Windows (SAPI)."""

import logging
import threading
from collections import deque

import pythoncom
import win32com.client

from nao_coach.core.interfaces import Speaker, Urgency

log = logging.getLogger(__name__)

ASYNC, PURGE = 1, 2  # SpeechVoiceSpeakFlags


class WindowsSpeaker(Speaker):
    """Speaks in its own thread; say() returns at once."""

    def __init__(self, rate: int = 0):
        self._rate = rate
        self._changed = threading.Condition()  # guards the attributes below
        self._waiting = deque()
        self._speaking = False
        self._interrupt = False
        self._closing = False
        self._thread = threading.Thread(target=self._run, name="speech", daemon=True)
        self._thread.start()

    def say(self, text, urgency=Urgency.NORMAL):
        with self._changed:
            if urgency is Urgency.LOW and (self._speaking or self._waiting):
                return
            if urgency is Urgency.HIGH:
                self._waiting.clear()
                self._interrupt = self._speaking
            self._waiting.append(text)
            self._changed.notify()

    def close(self):
        with self._changed:
            self._closing = True
            self._changed.notify()
        self._thread.join(timeout=5)

    def _run(self):
        pythoncom.CoInitialize()
        try:
            voice = win32com.client.Dispatch("SAPI.SpVoice")
            voice.Rate = self._rate
            while True:
                with self._changed:
                    self._speaking = False
                    self._changed.wait_for(lambda: self._waiting or self._closing)
                    if self._closing:
                        return
                    text = self._waiting.popleft()
                    self._speaking, self._interrupt = True, False
                voice.Speak(text, ASYNC)
                while not voice.WaitUntilDone(20):
                    if self._interrupt or self._closing:
                        voice.Speak("", ASYNC | PURGE)
                        break
        except Exception:
            log.exception("speech stopped working; messages stay on the screen")
        finally:
            pythoncom.CoUninitialize()
