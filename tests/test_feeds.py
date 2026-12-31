from decimal import Decimal

import pytest

from watcher.feeds import get_path, parse_csv, parse_json, parse_price, parse_yml

YML = """<?xml version="1.0" encoding="UTF-8"?>
<yml_catalog date="2026-12-01 09:00">
  <shop>
    <offers>
      <offer id="1" available="true">
        <url>https://example.com/p/1</url>
        <price>1290.50</price>
        <currencyId>RUR</currencyId>
        <name>Кофе</name>
        <count>5</count>
      </offer>
      <offer id="2" available="false">
        <price>300</price>
        <name>Чай</name>
      </offer>
      <offer id="3">
        <price>100</price>
        <typePrefix>Сироп</typePrefix>
        <vendor>Ромашка</vendor>
        <model>Ваниль</model>
        <outlets>
          <outlet id="a" instock="2"/>
          <outlet id="b" instock="3"/>
        </outlets>
      </offer>
      <offer id="4" available="true">
        <price>50</price>
        <name>Фильтры</name>
        <count>0</count>
      </offer>
    </offers>
  </shop>
</yml_catalog>
""".encode()


@pytest.mark.parametrize("raw, expected", [
    ("1290", Decimal("1290")),
    ("1 290,50", Decimal("1290.50")),
    ("1290 руб.", Decimal("1290")),
    ("990 ₽", Decimal("990")),
    (1500, Decimal("1500")),
    ("", None),
    (None, None),
    ("по запросу", None),
])
def test_parse_price(raw, expected):
    assert parse_price(raw) == expected


def test_yml_basic():
    items = parse_yml(YML)
    assert set(items) == {"1", "2", "3", "4"}
    coffee = items["1"]
    assert coffee.name == "Кофе"
    assert coffee.price == Decimal("1290.50")
    assert coffee.available and coffee.qty == 5
    assert coffee.url == "https://example.com/p/1"
    assert coffee.currency == "RUR"
    assert not items["2"].available


def test_yml_name_from_vendor_and_stock_from_outlets():
    syrup = parse_yml(YML)["3"]
    assert syrup.name == "Сироп Ромашка Ваниль"
    assert syrup.qty == 5
    assert syrup.available


def test_yml_zero_count_means_not_available():
    assert not parse_yml(YML)["4"].available


def test_yml_only_wanted():
    assert set(parse_yml(YML, {"2", "99"})) == {"2"}


def test_csv_with_mapping_and_cp1251():
    text = "sku;title;price;stock\nA1;Кружка;350 руб.;4\nA2;Тарелка;200;0\n"
    items = parse_csv(text.encode("cp1251"), {"id": "sku", "name": "title", "qty": "stock"}, delimiter=";")
    assert items["A1"].name == "Кружка"
    assert items["A1"].price == Decimal("350")
    assert items["A1"].available and items["A1"].qty == 4
    assert not items["A2"].available


def test_csv_available_column():
    text = "id,price,available\n1,10,нет\n2,20,да\n"
    items = parse_csv(text.encode())
    assert not items["1"].available
    assert items["2"].available


def test_json_nested_fields():
    data = """{"data": {"products": [
        {"article": "X1", "title": "Ручка", "prices": {"retail": 45.9}, "stock": {"total": 12}, "in_stock": true},
        {"article": "X2", "title": "Блокнот", "prices": {"retail": 120}, "stock": {"total": 0}, "in_stock": true}
    ]}}""".encode()
    fields = {"id": "article", "name": "title", "price": "prices.retail", "qty": "stock.total", "available": "in_stock"}
    items = parse_json(data, fields, items_path="data.products")
    assert items["X1"].price == Decimal("45.9")
    assert items["X1"].available and items["X1"].qty == 12
    # остаток 0 важнее флага in_stock
    assert not items["X2"].available


def test_json_dict_of_items():
    data = b'{"items": {"7": {"price": 10, "qty": 1}, "8": {"price": 20, "qty": 0}}}'
    items = parse_json(data, items_path="items")
    assert set(items) == {"7", "8"}
    assert items["7"].price == Decimal("10")


def test_json_without_list_is_error():
    with pytest.raises(ValueError):
        parse_json(b'{"error": "unauthorized"}', items_path="data")


def test_get_path():
    obj = {"a": {"b": [{"c": 1}]}, "x.y": 2}
    assert get_path(obj, "a.b.0.c") == 1
    assert get_path(obj, "x.y") == 2
    assert get_path(obj, "a.nope") is None
