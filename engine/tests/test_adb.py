from revivo.engine.adb import parse_devices, device_status, find_adb, local_adb


def test_parse_devices():
    out = "List of devices attached\nabc123\tdevice\nxyz\tunauthorized\n\n"
    assert parse_devices(out) == [("abc123", "device"), ("xyz", "unauthorized")]


def test_status_no_device():
    assert device_status([]) == (None, "No phone found. Connect USB and turn on USB debugging.")


def test_status_unauthorized():
    serial, msg = device_status([("xyz", "unauthorized")])
    assert serial is None and "Allow USB debugging" in msg


def test_status_offline():
    serial, msg = device_status([("xyz", "offline")])
    assert serial is None and "reconnect" in msg.lower()


def test_status_multiple():
    serial, msg = device_status([("a", "device"), ("b", "device")])
    assert serial is None and "only one phone" in msg.lower()


def test_status_ok():
    assert device_status([("abc", "device")]) == ("abc", "Connected (abc)")


def test_find_adb_local(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: None)
    exe = local_adb(tmp_path)
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    assert find_adb(tmp_path) == str(exe)


def test_parse_devices_long():
    from revivo.engine.adb import parse_devices_long
    text = ("List of devices attached\n"
            "FAKE11T5G              device usb:1-1 product:spes model:Redmi_Note_11T device:evergo transport_id:1\n"
            "192.168.1.5:41235      device product:a model:SM_A525F device:b\n"
            "LOCKED                 unauthorized usb:1-2 transport_id:3\n"
            "* daemon started successfully\n")
    assert parse_devices_long(text) == [
        {"serial": "FAKE11T5G", "state": "device", "model": "Redmi Note 11T"},
        {"serial": "192.168.1.5:41235", "state": "device", "model": "SM A525F"},
        {"serial": "LOCKED", "state": "unauthorized", "model": None},
    ]
