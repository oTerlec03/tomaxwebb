# TomaxWebb

**Kokpit** is a Python application for teams selling across Turkish marketplaces. It brings orders, invoices, catalog updates and campaign decisions into one Turkish-language dashboard.

The integrations cover Trendyol, Hepsiburada, N11, Pazarama, İdefix, Koçtaş and PTTAVM. Each channel has its own combination of APIs, Excel templates and seller-panel workflows.

## Explore the application

| Workflow | Start here |
| --- | --- |
| Review orders, invoices and shipping labels | [HTTP server](src/kokpit_server.py) · [Dashboard](design/dark.html) · [Azure theme](design/azure.html) |
| Match stock codes and prepare listing files | [Master catalog](src/sql_master.py) · [Excel templates](src/urun_excel/) · [Upload tools](scripts/) |
| Calculate prices and synchronize stock | [Cost calculation](src/cost_engine.py) · [Channel updates](src/pazaryeri_fiyat_stok_motoru.py) |
| Evaluate campaigns and coupons | [Campaign engine](src/donem_motor.py) · [Trendyol](src/ty_netto_net.py) · [Hepsiburada](src/hb_netto_servis.py) · [N11](src/n11_sepet_netto.py) |
| Compare shipping volumes and review listings | [Shipment observations](src/desi_gozlem.py) · [Brand monitoring](src/ty_ipr_surekli.py) |

## Run the offline tests

Use Python 3.12 from the repository root. The tests use synthetic inputs and the standard library. They do not require a seller account.

```sh
python -m unittest discover -s tests -v
```

A listing can represent several physical units. For example, the following title describes a pack of five drill bits. The diameter is a measurement and the pack count determines how many units leave inventory.

```python
from tomaxwebb.paket import paket_stok

assert paket_stok("HSS Matkap Ucu 6.7 mm (5 Adet)") == 5
```

## Configure a local installation

Use a dedicated Windows environment for the full application. Some tools depend on Windows, Chrome and a SQL Server ODBC driver. Start with empty local directories and create a dashboard account before starting the server.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
New-Item -ItemType Directory -Force config,data
.\.venv\Scripts\python.exe scripts/kullanici.py ekle operator
.\.venv\Scripts\python.exe -m src.kokpit_server
```

Open [Kokpit on localhost](http://127.0.0.1:8901/). The interface defaults to loopback. Keep it private. The server starts background workers and configured integrations can change real listings, prices and orders. Use separate test accounts and review channel settings before connecting a store.

### Deployment inputs

- **Catalog and costs** use a private MASTER workbook, ERP connection and store-specific pricing rules. Supply your own catalog, rates and SQL settings.
- **Seller integrations** require your own API credentials or an authorized local browser session. Review the [configuration paths](src/config.py) before enabling a channel.
- **Labels and invoices** require local templates, fonts and a publishing destination. Configure `KOKPIT_INVOICE_PATH` and `KOKPIT_INVOICE_BASE_URL` for HTTPS invoice delivery.
- **Brand monitoring** stays inactive without the local review archive. Model weights, review records and customer data are excluded.

Keep private settings in `config/` and runtime files in `data/`. Neither directory belongs in version control.
