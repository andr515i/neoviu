import webbrowser

import pytest


@pytest.fixture(autouse=True)
def no_real_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never let a test open the developer's browser.

    Login flows call webbrowser.open; a test that forgets to mock it would
    otherwise open (and steal focus to) a real tab on every run. Tests that
    check the call still patch webbrowser themselves, which overrides this.
    """

    def refuse(url: str, *args: object, **kwargs: object) -> bool:
        return False

    for name in ("open", "open_new", "open_new_tab"):
        monkeypatch.setattr(webbrowser, name, refuse)
