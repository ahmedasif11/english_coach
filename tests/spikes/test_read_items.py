from spikes.read_items import load_s2_items, load_s5_items


def test_s2_item_counts_and_offsets() -> None:
    items = load_s2_items()
    assert len(items) == 40
    planted = [i for i in items if i.label == "planted"]
    controls = [i for i in items if i.label == "control"]
    assert len(planted) == 32
    assert len(controls) == 8
    for item in planted:
        assert item.error is not None
        assert item.text[item.error.start : item.error.end] == item.error.original


def test_s5_item_counts_and_carrier() -> None:
    items = load_s5_items()
    assert len(items) == 30
    assert len({i.id for i in items}) == 30
    for item in items:
        assert item.carrier == f"I say {item.word} again."
