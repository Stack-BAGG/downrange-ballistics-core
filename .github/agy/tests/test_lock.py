import pytest

from agy_poller.lock import AlreadyRunning, single_instance


def test_second_holder_is_refused(tmp_path):
    p = tmp_path / "poller.lock"
    with single_instance(p):
        with pytest.raises(AlreadyRunning):
            with single_instance(p):
                pass


def test_lock_released_after_use(tmp_path):
    p = tmp_path / "poller.lock"
    with single_instance(p):
        pass
    with single_instance(p):
        pass
