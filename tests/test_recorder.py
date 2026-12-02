"""Flight pause does not stop the window recording."""

from cessna_sim.app.recorder import accepts_frame


def test_pause_still_records_and_only_record_off_stops() -> None:
    assert accepts_frame(recording=True, flight_paused=True)
    assert accepts_frame(recording=True, flight_paused=False)
    assert not accepts_frame(recording=False, flight_paused=True)
    assert not accepts_frame(recording=False, flight_paused=False)
