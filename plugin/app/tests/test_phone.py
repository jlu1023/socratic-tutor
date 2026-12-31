"""Phone photos: the second listener is off until a phone is paired, and then takes photos and nothing else."""
import http.client
import json
import os
import socket
import time

import pytest

from conftest import HEADER
from studydesk import phone as phone_mod
from studydesk.server import GENERAL_NOTE, build_tabs, general_options

JPG = b"\xff\xd8\xff\xe0 photo"


def ask(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        res = conn.getresponse()
        return res.status, dict(res.getheaders()), res.read()
    finally:
        conn.close()


@pytest.fixture()
def paired(running, client):
    running.desk.phone.port = 0      # any free port
    status, _, body = client.post("/api/phone/pair", headers=HEADER)
    assert status == 200
    return running.desk, client, running.desk.phone, json.loads(body)["links"]


def send(phone, body=JPG, key=None):
    return ask(phone.port, "POST", "/photo", body, {"X-Phone-Key": phone.key if key is None else key})


def test_off_until_paired(running, client):
    running.desk.start_phone()
    assert client.get_json("/api/phone") == {"paired": False, "on": False}
    assert client.post("/api/phone/pair")[0] == 403      # the app's own header is needed
    assert not running.desk.phone.on


def test_a_photo_reaches_the_open_chat_once(paired):
    desk, client, phone, links = paired
    assert all(link["url"].endswith(f":{phone.port}/p/{phone.key}") for link in links)
    status, headers, page = ask(phone.port, "GET", f"/p/{phone.key}")
    assert status == 200 and b"Take photo" in page and headers["Referrer-Policy"] == "no-referrer"
    assert send(phone)[0] == 200
    photos = json.loads(client.post("/api/phone/take", headers=HEADER)[2])["photos"]
    assert len(photos) == 1 and client.get(f"/api/phone/photo/{photos[0]['name']}")[2] == JPG
    assert photos[0]["path"] in desk.chat_text({"text": "marked?", "images": [photos[0]["path"]]})
    assert json.loads(client.post("/api/phone/take", headers=HEADER)[2])["photos"] == []


def test_the_phone_side_accepts_nothing_else(paired):
    desk, _, phone, _ = paired
    assert ask(phone.port, "GET", "/p/wrong")[0] == 404
    assert send(phone, key="")[0] == 403 and send(phone, key="wrong")[0] == 403
    assert send(phone, body=b"<html>")[0] == 415
    for path in ("/", "/api/config", "/api/note?name=Limit", "/api/chat/XX201", "/app.js", "/p/", "/photo/../api"):
        assert ask(phone.port, "GET", path)[0] == 404, path
        assert ask(phone.port, "POST", path, b"{}", {**HEADER, "X-Phone-Key": phone.key})[0] == 404, path
    assert phone.take() == [] and list(desk.uploads.iterdir()) == []


def test_limits(paired, monkeypatch):
    desk, _, phone, _ = paired
    monkeypatch.setattr(phone_mod, "MAX_BYTES", 100)
    assert send(phone, body=JPG * 50)[0] == 413
    monkeypatch.setattr(phone_mod, "MAX_WAITING", 1)
    assert [send(phone)[0], send(phone)[0]] == [200, 429]
    assert len(list(desk.uploads.iterdir())) == 1


def test_connections_are_limited_and_given_back(paired):
    _, _, phone, _ = paired
    held = [socket.create_connection(("127.0.0.1", phone.port), timeout=10) for _ in range(phone_mod.MAX_CONNECTIONS)]
    time.sleep(0.5)
    with pytest.raises((OSError, http.client.HTTPException)):
        ask(phone.port, "GET", "/icon.png")
    for s in held:
        s.close()
    for _ in range(40):
        try:
            assert ask(phone.port, "GET", "/icon.png")[0] == 200
            return
        except (OSError, http.client.HTTPException):
            time.sleep(0.1)
    raise AssertionError("the slots were not given back")


def test_unpairing_kills_the_old_link(paired):
    _, client, phone, _ = paired
    old, port = phone.key, phone.port
    client.post("/api/phone/unpair", headers=HEADER)
    assert not phone.on and not phone.store.exists()
    with pytest.raises(OSError):
        ask(port, "GET", f"/p/{old}")
    client.post("/api/phone/pair", headers=HEADER)
    assert phone.key != old and ask(phone.port, "GET", f"/p/{old}")[0] == 404


def test_only_phone_photos_are_served_back(running, client):
    (running.desk.uploads / "file-1-notes.pdf").write_bytes(b"x")
    for name in ("file-1-notes.pdf", "..%5Csettings.json", "..%2Fsettings.json", "working-1-phone.jpg"):
        assert client.get(f"/api/phone/photo/{name}")[0] == 404


def test_photos_older_than_a_week_are_cleared(paired):
    desk, _, phone, _ = paired
    old = desk.uploads / "working-1-phone.jpg"
    old.write_bytes(JPG)
    os.utime(old, (time.time() - 8 * 86400,) * 2)
    assert send(phone)[0] == 200
    assert not old.exists() and len(list(desk.uploads.iterdir())) == 1


def test_a_taken_port_is_a_message_not_a_crash(running, client):
    with socket.socket() as s:
        s.bind(("0.0.0.0", 0))
        s.listen()
        running.desk.phone.port = s.getsockname()[1]
        assert client.post("/api/phone/pair", headers=HEADER)[0] == 503
        running.desk.start_phone()      # paired, but the port is still taken: Study Desk carries on
    assert client.get("/api/health")[0] == 200


# ---------- the General tab
def test_general_can_have_its_own_model():
    assert general_options({"model": "opus", "effort": "medium"}) == {"model": "opus", "effort": "medium"}
    assert general_options({"model": "nonsense", "effort": "medium"}) == general_options("x") == {}
    assert build_tabs(["XX201"], {"model": "opus", "effort": ""})[-1]["model"] == "opus"
    assert "model" not in build_tabs(["XX201"])[-1]


def test_only_general_is_told_to_flag_questions(running):
    running.desk.refresh_layout()
    general, course = running.desk.tutor.command("General"), running.desk.tutor.command("XX201")
    assert any(GENERAL_NOTE in a for a in general) and not any(GENERAL_NOTE in a for a in course)
    assert not set('"%\n') & set(GENERAL_NOTE)      # it travels on a command line
