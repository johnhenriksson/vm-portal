"""The colour theme: auto (follows the device), light or dark, saved per user account and
set on <html> by the server, so pages don't flash the other theme first."""
import re

from app import users
from tests.test_web import client, csrf, login


def theme_of(page: str) -> str:
    return re.search(r'<html lang="en" data-theme="([a-z]+)"', page).group(1)


def test_auto_until_chosen_and_before_login():
    with client() as c:
        assert theme_of(c.get("/login").text) == "auto"
        login(c)
        page = c.get("/account").text
        assert theme_of(page) == "auto" and 'value="auto" checked' in page


def test_saved_per_user_and_applied_at_once():
    with client() as c:
        login(c)
        users.create("alice", "correct horse battery", "user")
        r = c.post("/account/theme", data={"theme": "dark", "csrf_token": csrf(c, "/account")})
        assert r.status_code == 200 and "Theme saved." in r.text
        assert theme_of(r.text) == "dark" and 'value="dark" checked' in r.text
        assert theme_of(c.get("/").text) == "dark"
    with client() as c:
        login(c, "alice", "correct horse battery")      # someone else's choice isn't theirs
        assert theme_of(c.get("/").text) == "auto"


def test_only_the_three_themes():
    with client() as c:
        login(c)
        token = csrf(c, "/account")
        for bad in ("", "solarized", 'dark" onload="x'):
            r = c.post("/account/theme", data={"theme": bad, "csrf_token": token})
            assert r.status_code == 400 and "Choose auto, light or dark" in r.text
        assert users.by_name("admin")["theme"] == "auto"
        assert c.post("/account/theme", data={"theme": "light"}).status_code == 403      # no CSRF token


def test_stylesheet_has_both_values_for_every_colour():
    from app.config import APP_DIR
    css = (APP_DIR / "static" / "app.css").read_text()
    root = css[css.index(":root {"):css.index("}", css.index(":root {"))]
    colours = [line for line in root.splitlines() if re.search(r"--[a-z-]+: *(#|rgba|light-dark)", line)]
    assert colours and all("light-dark(" in line for line in colours)
    assert ':root[data-theme="dark"] { color-scheme: dark; }' in css
