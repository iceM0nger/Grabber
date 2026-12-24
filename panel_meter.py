"""Publish a normalized audio level to Grabber Live on the session bus."""
from gi.repository import Gio, GLib

PATH = "/io/github/snippy/Grabber/Meter"
INTERFACE = "io.github.snippy.Grabber.Meter"
INFO = Gio.DBusNodeInfo.new_for_xml(f"""
<node><interface name="{INTERFACE}">
  <property name="Level" type="d" access="read"/>
</interface></node>""")


class PanelMeter:
    def __init__(self, connection):
        self.bus = connection
        self.value = 0.0
        self.handle = connection.register_object(PATH, INFO.interfaces[0], None, self.read, None)

    def read(self, *args):
        return GLib.Variant("d", self.value)

    def update(self, level):
        level = round(level, 2)
        if level == self.value:
            return
        self.value = level
        self.bus.emit_signal(None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                             GLib.Variant("(sa{sv}as)", (INTERFACE, {"Level": self.read()}, [])))

    def close(self):
        self.update(0.)
        self.bus.unregister_object(self.handle)
