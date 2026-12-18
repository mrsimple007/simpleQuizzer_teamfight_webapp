"""Answer writes run after the reply, in order per (user, quiz), and readers wait for them."""
import asyncio

import library_api as lib


def test_writes_run_in_order_and_settle():
    async def scenario():
        done = []

        def work(n, delay):
            async def w():
                await asyncio.sleep(delay)
                done.append(n)
            return w
        lib._queue_write((1, "q"), work(1, 0.05))      # slow first write
        lib._queue_write((1, "q"), work(2, 0.0))       # must still run after it
        lib._queue_write((2, "q"), work(9, 0.0))       # another user: independent
        assert done == []                               # nothing waited for by the caller
        await lib._settled((1, "q"))
        assert done[-2:] == [1, 2] and 9 in done
        assert (1, "q") not in lib._writes
    asyncio.run(scenario())


def test_failed_write_does_not_block_the_next():
    async def scenario():
        done = []

        async def boom():
            raise RuntimeError("db down")

        async def ok():
            done.append("ok")
        lib._queue_write((3, "q"), boom)
        lib._queue_write((3, "q"), ok)
        await lib._settled_user(3)
        assert done == ["ok"]
    asyncio.run(scenario())


def test_settled_without_writes_returns():
    asyncio.run(lib._settled((99, "none")))
