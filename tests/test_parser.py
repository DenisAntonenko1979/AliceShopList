from alice_shopping.parser import parse_local


def test_single_item_simple():
    res = parse_local("добавь в список покупок хлеб")
    assert res.intent == "add"
    assert len(res.items) == 1
    assert res.items[0].name == "Хлеб"
    assert res.items[0].quantity == 1.0
    assert res.items[0].unit == "шт"
    assert res.items[0].category == "bakery"
    assert res.items[0].explicit_qty is False


def test_multi_item_with_weights_and_units():
    res = parse_local("добавь хлеб, два литра молока 3.2% и полкило фарша")
    assert res.intent == "add"
    assert len(res.items) == 3

    bread, milk, meat = res.items
    assert bread.name == "Хлеб"
    assert bread.category == "bakery"

    assert milk.name == "Молоко"
    assert milk.quantity == 2.0
    assert milk.unit == "л"
    assert milk.note == "3.2%"
    assert milk.category == "dairy"
    assert milk.explicit_qty is True
    assert milk.explicit_unit is True

    assert meat.name == "Фарш"
    assert meat.quantity == 500.0
    assert meat.unit == "г"
    assert meat.category == "meat"


def test_glued_and_tail_units():
    res = parse_local("сыр 300г, яблоки 1.5 кг и десяток яиц")
    assert res.intent == "add"
    assert len(res.items) == 3
    assert (res.items[0].name, res.items[0].quantity, res.items[0].unit) == ("Сыр", 300.0, "г")
    assert (res.items[1].name, res.items[1].quantity, res.items[1].unit) == ("Яблоки", 1.5, "кг")
    assert (res.items[2].name, res.items[2].quantity, res.items[2].unit) == ("Яйца", 10.0, "шт")


def test_commands_detection():
    assert parse_local("что в списке").intent == "list"
    assert parse_local("убери хлеб и молоко").intent == "remove"
    assert len(parse_local("убери хлеб и молоко").items) == 2
    assert parse_local("купили молоко").intent == "check"
    assert parse_local("очисти купленное").intent == "clear_checked"
    assert parse_local("очисти весь список").intent == "clear_all"
    assert parse_local("хватит").intent == "exit"

    upd = parse_local("исправь молоко на 2 литра")
    assert upd.intent == "update"
    assert len(upd.items) == 1
    assert upd.items[0].name == "Молоко"
    assert upd.items[0].quantity == 2.0
    assert upd.items[0].unit == "л"
