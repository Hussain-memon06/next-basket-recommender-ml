"""Check the dashboard script against a live API, without browser credentials on disk."""

import sys
from pathlib import Path


def exercise_ui(key, *, synthetic=False):
    from streamlit.testing.v1 import AppTest

    if not __debug__:
        raise RuntimeError("Dashboard assertions require a standard Python interpreter")
    ui = AppTest.from_file(str(Path.cwd() / "app" / "streamlit_app.py"), default_timeout=30).run()
    assert not ui.exception and not ui.selectbox
    ui.text_input[0].set_value("incorrect")
    ui.button[0].click().run()
    assert ui.error and not ui.selectbox
    ui.text_input[0].set_value(key)
    ui.button[0].click().run()
    assert not ui.exception and not ui.error and len(ui.selectbox) == 2
    # First two shoppers have opposite outcomes in each of the two known fixtures.
    for i in range(2):
        if i:
            ui.selectbox[0].select_index(i).run()
        ui.toggle[0].set_value(True).run()
        returned = i == (0 if synthetic else 1)
        assert not ui.exception and not ui.error
        assert bool(ui.success) == returned and bool(ui.info) != returned
    ui.selectbox[1].select("baseline").run()
    assert not ui.exception and not ui.error and not ui.toggle[0].disabled
    if not synthetic:
        ui.radio[0].set_value("Model comparison").run()
        assert len(ui.dataframe) >= 1 and ui.metric[1].value == "1,705" and not ui.exception
    ui.radio[0].set_value("Data & method").run()
    assert not ui.exception and ui.title[0].value == "Data & method"
    ui.radio[0].set_value("Service status").run()
    assert len(ui.metric) == 3 and not ui.exception
    ui.button[0].click().run()
    assert len(ui.text_input) == 1 and not ui.selectbox and "access" not in ui.session_state
    print("Dashboard login, shopper change, ranking, both outcomes, monitoring and lock passed")


if __name__ == "__main__":
    exercise_ui(sys.stdin.read(), synthetic="--synthetic" in sys.argv)
