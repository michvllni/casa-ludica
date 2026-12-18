from casa_ludica.security import RateLimiter


def test_rate_limit_ends_after_the_window_and_on_reset():
    now = 0.0
    limiter = RateLimiter(attempts=2, window=10, clock=lambda: now)
    assert [limiter.try_acquire("a") for _ in range(3)] == [True, True, False]
    assert limiter.try_acquire("b")
    now = 10.0
    assert [limiter.try_acquire("a") for _ in range(3)] == [True, True, False]
    limiter.reset("a")
    assert limiter.try_acquire("a")


def test_the_rate_limiter_forgets_old_addresses():
    now = [0.0]
    limiter = RateLimiter(attempts=1, window=10, clock=lambda: now[0])
    for address in range(100):
        limiter.try_acquire(address)
    now[0] = 20
    limiter.try_acquire("new")
    assert list(limiter._used) == ["new"]  # noqa: SLF001
