from break_it.noise import bury, noise_lines


def test_noise_is_deterministic():
    assert noise_lines(50) == noise_lines(50)


def test_bury_puts_the_real_lines_in_the_middle():
    out = bury("PANIC disk full\nsecond line", n=100).splitlines()
    assert len(out) == 102
    assert out[50] == "PANIC disk full" and out[51] == "second line"
    assert "INFO" in out[0] and "INFO" in out[-1]
