# DEAD-PING

**Metal Edition · Local Wi-Fi Discovery · v2.0.0**

DEAD-PING is a compact Linux command-line utility for discovering devices on a local Wi-Fi network. It checks only the first **24 usable IPv4 addresses** in the selected `/24` network by default.

It is designed for small home networks and authorized lab environments—not large enterprise networks.

## Features

- Four evidence sources: ICMP, ARP, TCP connection checks, and the Linux neighbour table.
- Optional hostname lookup through Avahi.
- Colourful terminal output and a `toilet` metal-style banner.
- Focused 24-host scan range.
- Optional JSON report export.
- No third-party Python packages.

## Requirements

- Linux (Kali Linux or Debian-based distributions recommended).
- Python 3.10 or newer.
- `toilet` for the full banner.
- `iproute2`, `iputils-ping`, `iputils-arping`, and `avahi-utils`.
- `sudo` access for ARP and neighbour-table operations.

Install the requirements on Kali/Debian:

```bash
chmod +x setup.sh
./setup.sh
```

`requirements.txt` documents the runtime requirements. There are no pip packages to install because the Python code uses the standard library.

## Run

```bash
sudo python3 deadping.py
```

DEAD-PING detects wireless interfaces and asks which one to use. It derives the local `/24` network from that interface and checks the first 24 usable addresses.

For example, if the selected network is `192.168.1.0/24`, the scan range is `192.168.1.1` through `192.168.1.24`.

## JSON report

At the end of the scan:

- Press **Enter** to finish without saving.
- Press **s** to save a timestamped JSON report in the current directory.

The report includes scan metadata, host results, observed MAC addresses, open TCP ports, hostname information, and neighbour states.

## Understanding the results

A device is marked as having online evidence when at least one of these is observed:

- ICMP echo reply.
- ARP reply with a MAC address.
- Successful TCP connection to one of the configured ports.
- A neighbour-table MAC entry.

A device may be online without replying to ping. Conversely, UDP silence does **not** prove that a UDP port is open; the UDP result is included only as a limited reachability hint.

## Project layout

```text
DEAD-PING/
├── deadping.py
├── requirements.txt
├── setup.sh
├── README.md
├── LICENSE
└── .gitignore
```

## Safety and scope

Use DEAD-PING only on a Wi-Fi network you own or have explicit permission to assess. The default scan is deliberately limited to 24 addresses in one local `/24` network. It is not intended for scanning public or third-party networks.

## Contributing

Bug reports, documentation improvements, and carefully tested changes are welcome. Please explain the issue, the environment, and how a change was tested.

## License

Released under the MIT License. See [LICENSE](LICENSE).
