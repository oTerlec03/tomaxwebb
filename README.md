# TomaxWebb

Two standalone Python modules extracted from Kokpit, a marketplace operations application in Türkiye. One interprets package sizes in Turkish product titles. The other compares shipping measurements across marketplaces using order records.

The modules run offline with the Python standard library. This repository contains the two utilities and their tests. The full Kokpit application, seller integrations, business data and production configuration stay private.

## Quick start

Use Python 3.10 or later. From a terminal, run

```sh
git clone https://github.com/oTerlec03/tomaxwebb.git
cd tomaxwebb
python -m unittest discover -s tests -v
```

Run the following examples from the repository root.

## Package sizes · Paket içi adet

A warehouse counts individual items, while a listing may sell packs. For a five-piece pack, 23 individual items cover four complete packs.

```python
from tomaxwebb.paket import paket_fiyat, paket_stok

title = "Vida (5 Adet)"
assert paket_fiyat(title) == 5
assert 23 // (paket_stok(title) or 1) == 4
```

| Product title | Price multiplier | Stock divisor |
| --- | ---: | ---: |
| Vida (5 Adet) | 5 | 5 |
| Vida 5’li | 1 | 5 |
| Kablo (10 m) | 10 | 10 |
| Şerit metre (5 m) | 1 | None |

An apostrophe suffix is only a stock hint. A parenthesized quantity can also affect price. Pass the source catalog title as `sql_ad` to avoid multiplying a roll price twice when it already includes the same length. The stock divisor is limited to 2 through 1000. Validate unusual or ambiguous titles before using the result in a listing.

## Shipment comparisons · Desi uyuşmazlıkları

In Türkiye, carriers use *desi* as a measure of shipping volume. The report compares the latest valid order measurement for each marketplace. It skips items with fewer than two channels. All identifiers below are synthetic.

```python
from tomaxwebb.desi_gozlem import rapor

orders = {
    "DEMO-A": {"desiler": [{"no": "HB-ONE", "desi": 1, "ts": 10}]},
    "DEMO-B": {"desiler": [{"no": "N11-TWO", "desi": 2, "ts": 20}]},
}

def resolve(channel, barcode):
    items = {("hb", "DEMO-A"): "ITEM-1", ("n11", "DEMO-B"): "ITEM-1"}
    return items.get((channel, barcode), False)

report = rapor(orders, resolve)
assert report["cakisan_adet"] == 1
assert report["cakisan"][0]["pzler"] == {"hb": 1.0, "n11": 2.0}
```

- Use a nonempty item ID to group different barcodes. Return `None` to group by barcode or `False` to exclude an uncertain match.
- Supply `ts` as a Unix timestamp in seconds. When timestamps tie, the last observation in the input wins.
- Prefix order numbers with the channel code, such as `HB-` or `N11-`. For numeric order numbers, set `pz` explicitly. The default is `TY`.
- A difference flags an item for review. Packaging, quantity or shipping arrangements can explain a difference. Compare equivalent shipments before drawing conclusions.

## Tests and contributions

The test suite uses synthetic orders and product labels. To report an edge case, include a minimal example, the observed result and the expected result. Please keep customer data, order identifiers and credentials out of issues and test fixtures.
