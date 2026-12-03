"""BRUXEON for Android: encrypt and decrypt files and text with a password."""

import os
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.textinput import TextInput

import logic

try:  # only available inside the packaged Android app
    from android.permissions import Permission, request_permissions
except ImportError:
    request_permissions = None

VERSION = "0.2.0"
BG = (0.06, 0.07, 0.12, 1)
CYAN = (0.0, 0.9, 1.0, 1)
VIOLET = (0.49, 0.30, 1.0, 1)
MAGENTA = (1.0, 0.18, 0.53, 1)
INK = (0.90, 0.92, 0.96, 1)
DIM = (0.67, 0.70, 0.80, 1)
RED = (1.0, 0.45, 0.45, 1)
GREEN = (0.71, 1.0, 0.23, 1)


def default_start_dir() -> str:
    for path in ("/storage/emulated/0/Download", os.path.expanduser("~")):
        if os.path.isdir(path):
            return path
    return "/"


def button(text, callback, color=VIOLET):
    btn = Button(text=text, size_hint_y=None, height=dp(56), font_size=sp(18),
                 background_normal="", background_color=color, color=(1, 1, 1, 1))
    btn.bind(on_release=callback)
    return btn


def label(text="", size=18, color=INK, height=None):
    lbl = Label(text=text, font_size=sp(size), color=color, halign="center", valign="middle")
    lbl.bind(size=lambda inst, s: setattr(inst, "text_size", (s[0], None)))
    if height is not None:
        lbl.size_hint_y = None
        lbl.height = dp(height)
    return lbl


def secret_input(hint):
    return TextInput(hint_text=hint, password=True, multiline=False,
                     size_hint_y=None, height=dp(48), write_tab=False)


def run_in_background(work, done):
    """Run work() on a thread, then call done(result, error) on the UI thread."""
    def target():
        try:
            result, error = work(), None
        except Exception as exc:  # reported to the user, never hidden
            result, error = None, exc
        Clock.schedule_once(lambda _dt: done(result, error))

    threading.Thread(target=target, daemon=True).start()


class HomeScreen(Screen):
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        box = BoxLayout(orientation="vertical", padding=dp(24), spacing=dp(14))
        box.add_widget(label("BRUXEON", size=46, color=CYAN))
        box.add_widget(label("Encrypt anything. Trust nothing.", size=18, color=MAGENTA, height=30))
        box.add_widget(label(f"v{VERSION}  |  by Veda Nishanth", size=14, color=DIM, height=26))
        box.add_widget(button("Encrypt a file", lambda *_: app.open_files("encrypt")))
        box.add_widget(button("Decrypt a file", lambda *_: app.open_files("decrypt")))
        box.add_widget(button("Text and quotes", lambda *_: app.open_text()))
        box.add_widget(label("Not yet independently audited.", size=13, color=DIM, height=24))
        self.add_widget(box)


class FileScreen(Screen):
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.mode = "encrypt"
        box = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        self.heading = label(size=22, color=CYAN, height=40)
        self.chooser = FileChooserListView(path=default_start_dir())
        self.password = secret_input("Password")
        self.confirm = secret_input("Repeat password")
        self.status = label(height=44, size=15)
        self.run_button = button("Run", self.run)
        row = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(10))
        row.add_widget(button("Back", lambda *_: app.go_home(), MAGENTA))
        row.add_widget(self.run_button)
        for widget in (self.heading, self.chooser, self.password, self.confirm, self.status, row):
            box.add_widget(widget)
        self.add_widget(box)

    def set_mode(self, mode):
        self.mode = mode
        encrypting = mode == "encrypt"
        self.heading.text = "Encrypt a file" if encrypting else "Decrypt a file"
        self.run_button.text = "Encrypt" if encrypting else "Decrypt"
        self.chooser.filters = [] if encrypting else ["*.bxn"]
        self.confirm.disabled = not encrypting
        self.confirm.opacity = 1 if encrypting else 0
        self.confirm.height = dp(48) if encrypting else 0
        self.show("Choose a file, then enter a password.")
        self.clear_passwords()

    def show(self, text, error=False):
        self.status.text = text
        self.status.color = RED if error else INK

    def clear_passwords(self):
        self.password.text = ""
        self.confirm.text = ""

    def run(self, *_):
        selection = self.chooser.selection
        if not selection:
            return self.show("Choose a file first.", error=True)
        path, password, mode = selection[0], self.password.text, self.mode
        if not password:
            return self.show("Enter a password.", error=True)
        if mode == "encrypt" and password != self.confirm.text:
            return self.show("The two passwords do not match.", error=True)
        self.show("Working... large files can take a while.")

        def work():
            if mode == "encrypt":
                return logic.encrypt_file(path, password)
            return logic.decrypt_file(path, password)

        def done(result, error):
            if error:
                self.show(logic.friendly_error(error), error=True)
                return
            self.show(f"Saved: {result}", error=False)
            self.clear_passwords()
            self.chooser.path = self.chooser.path  # refresh the file list

        run_in_background(work, done)


class TextScreen(Screen):
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        box = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        box.add_widget(label("Text and quotes", size=22, color=CYAN, height=40))
        self.source = TextInput(hint_text="Type text to encrypt, or paste a BRUXEON block to open it.",
                                size_hint_y=0.32)
        self.password = secret_input("Password")
        self.confirm = secret_input("Repeat password (for encrypting)")
        self.output = TextInput(hint_text="The result appears here.", readonly=True, size_hint_y=0.32)
        self.status = label(height=40, size=15)
        row = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(8))
        row.add_widget(button("Encrypt", self.encrypt))
        row.add_widget(button("Decrypt", self.decrypt))
        row.add_widget(button("Copy", self.copy, MAGENTA))
        row.add_widget(button("Back", lambda *_: app.go_home(), MAGENTA))
        for widget in (self.source, self.password, self.confirm, self.output, self.status, row):
            box.add_widget(widget)
        self.add_widget(box)

    def show(self, text, error=False):
        self.status.text = text
        self.status.color = RED if error else INK

    def encrypt(self, *_):
        text, password = self.source.text, self.password.text
        if not text.strip():
            return self.show("Type some text first.", error=True)
        if not password:
            return self.show("Enter a password.", error=True)
        if password != self.confirm.text:
            return self.show("The two passwords do not match.", error=True)
        self.show("Encrypting...")
        run_in_background(lambda: logic.encrypt_message(text, password),
                          lambda r, e: self.finish(r, e, "Encrypted. Copy the block and share it."))

    def decrypt(self, *_):
        armored, password = self.source.text, self.password.text
        if not armored.strip() or not password:
            return self.show("Paste a BRUXEON block and enter its password.", error=True)
        self.show("Decrypting...")
        run_in_background(lambda: logic.decrypt_message(armored, password),
                          lambda r, e: self.finish(r, e, "Decrypted."))

    def finish(self, result, error, ok_text):
        if error:
            return self.show(logic.friendly_error(error), error=True)
        self.output.text = result
        self.show(ok_text)
        self.password.text = ""
        self.confirm.text = ""

    def copy(self, *_):
        if not self.output.text:
            return self.show("Nothing to copy yet.", error=True)
        Clipboard.copy(self.output.text)
        self.show("Copied to the clipboard.")


class BruxeonApp(App):
    title = "BRUXEON"

    def build(self):
        Window.clearcolor = BG
        Window.bind(on_keyboard=self._on_key)
        if request_permissions is not None:
            request_permissions([Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE])
        self.sm = ScreenManager()
        self.home = HomeScreen(self, name="home")
        self.files = FileScreen(self, name="files")
        self.text = TextScreen(self, name="text")
        for screen in (self.home, self.files, self.text):
            self.sm.add_widget(screen)
        return self.sm

    def open_files(self, mode):
        self.files.set_mode(mode)
        self.sm.current = "files"

    def open_text(self):
        self.sm.current = "text"

    def go_home(self):
        self.sm.current = "home"

    def _on_key(self, _window, key, *_):
        if key == 27 and self.sm.current != "home":  # Android back button
            self.go_home()
            return True
        return False


if __name__ == "__main__":
    BruxeonApp().run()
