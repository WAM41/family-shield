# Family Shield

Family Shield is a router-based parental-control dashboard developed as a cybersecurity graduation project. It combines a Flask API with OpenWRT network controls so a parent can review connected devices, pause internet access, apply schedules, and manage domain categories from one interface.

The project now includes a safe local demo mode. On Windows or another non-OpenWRT computer, it uses sample devices and never changes the computer's firewall, DNS configuration, or scheduled tasks. On an OpenWRT router, the same API can use nftables, dnsmasq, DHCP leases, ARP data, and cron.

## Features

- Connected-device dashboard with online, paused, and protected summaries
- Manual device registration with MAC, hostname, and IPv4 validation
- Device search and profile filtering
- Safe network-discovery control with clear demo/OpenWRT reporting
- Child, teen, adult, and unassigned profiles
- Internet pause and resume controls through nftables on OpenWRT
- Daily access schedules through cron on OpenWRT
- Built-in and custom domain categories through dnsmasq
- Activity history with CSV export for reporting
- Responsive card and list views
- Input validation, safe JSON storage, and API security headers
- Windows-friendly demo mode with sanitized sample data

## Run locally on Windows

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in a browser. The dashboard will show three sample devices. Changes are stored under `data/` and do not affect the computer's network configuration.

The **Scan** button is intentionally safe in demo mode: it reports the current sample inventory without scanning the Windows network or running router commands. The **Add Device** form can be used to demonstrate validation and device management locally.

## Run the tests

```powershell
python -m unittest discover -s tests -v
```

The test suite covers the dashboard, device actions, manual registration, input validation, scanning, content rules, scheduling, activity export, and security headers.

## OpenWRT mode

Install Python and Flask on the router, place the project in a suitable directory, and set:

```sh
export FAMILY_SHIELD_MODE=openwrt
export FAMILY_SHIELD_DATA_DIR=/etc/family-shield
python3 app.py
```

OpenWRT mode expects `nft`, `dnsmasq`, `crontab`, `/tmp/dhcp.leases`, and `/proc/net/arp`. It should be tested on a spare router or lab network before it is placed on a home network.

## API examples

```text
GET    /api/health
GET    /api/devices
POST   /api/devices
POST   /api/devices/scan
GET    /api/summary
PATCH  /api/devices/<mac>
DELETE /api/devices/<mac>
POST   /api/devices/<mac>/pause
POST   /api/devices/<mac>/unpause
POST   /api/devices/<mac>/schedule
POST   /api/devices/<mac>/categories
GET    /api/domains
GET    /api/activity
GET    /api/activity/export.csv
```

## Important limitation

This remains an academic prototype. Authentication and authorization should be added before the dashboard is exposed outside a trusted administration network. Demo mode binds only to `127.0.0.1` by default.
