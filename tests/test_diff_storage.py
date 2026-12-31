from decimal import Decimal

from watcher import diff
from watcher.diff import compare, small_move
from watcher.feeds import Item
from watcher.storage import Snapshot, Storage


def item(id="1", price="100", available=True, qty=5, name="Товар"):
    return Item(id=id, name=name, price=Decimal(price) if price is not None else None,
                available=available, qty=qty)


def kinds(changes):
    return [c.kind for c in changes]


def test_new_item_is_baseline():
    assert compare({}, {"1": item()}) == []


def test_nothing_changed():
    assert compare({"1": Snapshot(item())}, {"1": item()}) == []


def test_price_down_and_up():
    old = {"1": Snapshot(item(price="100")), "2": Snapshot(item(id="2", price="100"))}
    ch = compare(old, {"1": item(price="90"), "2": item(id="2", price="120")})
    assert kinds(ch) == [diff.PRICE_DOWN, diff.PRICE_UP]
    assert ch[0].percent == Decimal("-10")
    assert ch[0].old == Decimal("100") and ch[0].new == Decimal("90")


def test_stock_changes():
    old = {"1": Snapshot(item(available=False, qty=0)), "2": Snapshot(item(id="2"))}
    ch = compare(old, {"1": item(qty=3), "2": item(id="2", available=False, qty=0)})
    assert kinds(ch) == [diff.BACK_IN_STOCK, diff.OUT_OF_STOCK]


def test_qty_only_when_both_known():
    old = {"1": Snapshot(item(qty=5)), "2": Snapshot(item(id="2", qty=None))}
    ch = compare(old, {"1": item(qty=2), "2": item(id="2", qty=7)})
    assert kinds(ch) == [diff.QTY]
    assert (ch[0].old, ch[0].new) == (5, 2)


def test_gone_once_then_returned():
    old = {"1": Snapshot(item())}
    assert kinds(compare(old, {"1": None})) == [diff.GONE]
    # второй раз подряд не пишем
    assert compare({"1": Snapshot(item(), in_feed=False)}, {"1": None}) == []
    assert kinds(compare({"1": Snapshot(item(), in_feed=False)}, {"1": item()})) == [diff.RETURNED]


def test_threshold():
    old = {"1": Snapshot(item(price="1000"))}
    assert compare(old, {"1": item(price="1020")}, min_percent=3) == []
    assert kinds(compare(old, {"1": item(price="1050")}, min_percent=3)) == [diff.PRICE_UP]


def test_small_move():
    assert small_move(Decimal("100"), Decimal("101"), 2)
    assert not small_move(Decimal("100"), Decimal("105"), 2)
    assert not small_move(Decimal("100"), Decimal("101"), 0)
    assert not small_move(Decimal("0"), Decimal("10"), 5)


def test_zero_old_price_has_no_percent():
    ch = compare({"1": Snapshot(item(price="0"))}, {"1": item(price="50")})
    assert kinds(ch) == [diff.PRICE_UP]
    assert ch[0].percent is None


def test_storage_roundtrip(tmp_path):
    store = Storage(tmp_path / "w.db")
    store.save({"1": item(price="99.90"), "2": item(id="2", price=None, available=False, qty=None)})
    state = store.load_state()
    assert state["1"].item.price == Decimal("99.90")
    assert state["1"].in_feed
    assert state["2"].item.price is None and not state["2"].item.available
    store.close()


def test_storage_history_only_on_change(tmp_path):
    store = Storage(tmp_path / "w.db")
    store.save({"1": item(price="100")}, ts="2026-12-01T09:00:00+00:00")
    store.save({"1": item(price="100")}, ts="2026-12-02T09:00:00+00:00")
    store.save({"1": item(price="90")}, ts="2026-12-03T09:00:00+00:00")
    store.save({"1": None}, ts="2026-12-04T09:00:00+00:00")
    store.save({"1": None}, ts="2026-12-05T09:00:00+00:00")
    rows = store.history("1")
    assert [r[0][:10] for r in rows] == ["2026-12-04", "2026-12-03", "2026-12-01"]
    assert rows[0][4] == 0
    assert rows[1][1] == "90"
    # товар пропал, но последнее известное о нём осталось
    assert not store.load_state()["1"].in_feed
    assert store.load_state()["1"].item.price == Decimal("90")
    store.close()
