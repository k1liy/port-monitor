#!/usr/bin/env python3

import argparse
import sys
import os
import json
import socket
import time
from datetime import datetime

try:
    from colorama import Fore, Style, init
    init()
except ImportError:
    class Fore:
        RED = GREEN = YELLOW = CYAN = WHITE = MAGENTA = RESET = ''
    class Style:
        BRIGHT = RESET_ALL = ''

BASELINE_DIR = os.path.expanduser('~/.port_monitor')
BASELINE_FILE = os.path.join(BASELINE_DIR, 'baseline.json')


def ensure_dir():
    os.makedirs(BASELINE_DIR, exist_ok=True)


def scan_ports(host, port_range, timeout=0.5):
    """scan a range of ports on the target host"""
    open_ports = []

    for port in range(port_range[0], port_range[1] + 1):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((host, port))
            if result == 0:
                service = get_service_name(port)
                open_ports.append({
                    'port': port,
                    'service': service
                })
            sock.close()
        except (socket.error, OSError):
            pass

    return open_ports


def get_service_name(port):
    """try to get the service name for a port number"""
    try:
        return socket.getservbyport(port)
    except OSError:
        common = {
            21: 'ftp', 22: 'ssh', 23: 'telnet', 25: 'smtp',
            53: 'dns', 80: 'http', 110: 'pop3', 143: 'imap',
            443: 'https', 445: 'smb', 993: 'imaps', 995: 'pop3s',
            1433: 'mssql', 1521: 'oracle', 2049: 'nfs', 3306: 'mysql',
            3389: 'rdp', 5432: 'postgresql', 5900: 'vnc', 6379: 'redis',
            8080: 'http-alt', 8443: 'https-alt', 8888: 'http-alt',
            9090: 'http-alt', 27017: 'mongodb', 6443: 'kubernetes',
        }
        return common.get(port, 'unknown')


def load_baseline(host):
    """load the saved baseline for a specific host"""
    ensure_dir()
    if not os.path.exists(BASELINE_FILE):
        return None

    with open(BASELINE_FILE, 'r') as f:
        data = json.load(f)

    return data.get(host)


def save_baseline(host, ports):
    """save current port state as the baseline"""
    ensure_dir()
    data = {}
    if os.path.exists(BASELINE_FILE):
        with open(BASELINE_FILE, 'r') as f:
            data = json.load(f)

    data[host] = {
        'timestamp': datetime.now().isoformat(),
        'ports': ports
    }

    with open(BASELINE_FILE, 'w') as f:
        json.dump(data, f, indent=2)


def diff_ports(old_ports, new_ports):
    """compare two port lists and find what changed"""
    old_set = set(p['port'] for p in old_ports)
    new_set = set(p['port'] for p in new_ports)

    opened = new_set - old_set
    closed = old_set - new_set

    opened_details = [p for p in new_ports if p['port'] in opened]
    closed_details = [p for p in old_ports if p['port'] in closed]

    return opened_details, closed_details


def send_webhook(url, message):
    """send an alert to a discord webhook"""
    try:
        import requests
        payload = {"content": message}
        requests.post(url, json=payload, timeout=10)
    except ImportError:
        print(f"{Fore.YELLOW}install requests to use webhook alerts: pip3 install requests{Style.RESET_ALL}")
    except Exception as e:
        print(f"{Fore.RED}webhook failed: {e}{Style.RESET_ALL}")


def print_ports(ports, label="open ports"):
    """print a list of ports"""
    if not ports:
        print(f"  {Fore.YELLOW}none{Style.RESET_ALL}")
        return

    for p in sorted(ports, key=lambda x: x['port']):
        print(f"  {Fore.CYAN}{p['port']:>5}{Style.RESET_ALL}  {p['service']}")


def print_diff(opened, closed):
    """print the diff between old and new scan"""
    if not opened and not closed:
        print(f"\n{Fore.GREEN}no changes since last baseline. everything looks the same.{Style.RESET_ALL}")
        return

    if opened:
        print(f"\n{Fore.RED}{Style.BRIGHT}new ports opened:{Style.RESET_ALL}")
        for p in opened:
            print(f"  {Fore.RED}+ {p['port']:>5}  {p['service']}{Style.RESET_ALL}")

    if closed:
        print(f"\n{Fore.GREEN}{Style.BRIGHT}ports closed since last scan:{Style.RESET_ALL}")
        for p in closed:
            print(f"  {Fore.GREEN}- {p['port']:>5}  {p['service']}{Style.RESET_ALL}")

    print()


def daemon_mode(host, port_range, interval, timeout, webhook=None):
    """run continuously, checking for changes on a loop"""
    print(f"{Fore.CYAN}running in daemon mode. checking every {interval}s. ctrl+c to stop.{Style.RESET_ALL}\n")

    baseline = load_baseline(host)
    if not baseline:
        print(f"no baseline found for {host}, creating one now...")
        ports = scan_ports(host, port_range, timeout)
        save_baseline(host, ports)
        print(f"baseline set with {len(ports)} open ports")
        baseline = {'ports': ports}

    while True:
        try:
            time.sleep(interval)
            now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            print(f"[{now}] scanning {host}...", end='', flush=True)

            current = scan_ports(host, port_range, timeout)
            opened, closed = diff_ports(baseline['ports'], current)

            if opened or closed:
                print(f" {Fore.RED}CHANGES DETECTED{Style.RESET_ALL}")
                print_diff(opened, closed)

                # build alert message
                msg_parts = [f"port change detected on {host} at {now}"]
                if opened:
                    msg_parts.append("NEW PORTS: " + ", ".join(f"{p['port']}/{p['service']}" for p in opened))
                if closed:
                    msg_parts.append("CLOSED PORTS: " + ", ".join(f"{p['port']}/{p['service']}" for p in closed))
                alert_msg = "\n".join(msg_parts)

                if webhook:
                    send_webhook(webhook, alert_msg)

                # update baseline
                save_baseline(host, current)
                baseline = {'ports': current}
            else:
                print(f" {Fore.GREEN}no changes{Style.RESET_ALL}")

        except KeyboardInterrupt:
            print(f"\n{Fore.CYAN}stopped.{Style.RESET_ALL}")
            break


def main():
    parser = argparse.ArgumentParser(
        description="monitor ports on a host and alert when things change"
    )
    parser.add_argument('-H', '--host', default='127.0.0.1', help='host to scan (default: 127.0.0.1)')
    parser.add_argument('-p', '--ports', default='1-1024', help='port range to scan (default: 1-1024)')
    parser.add_argument('-t', '--timeout', type=float, default=0.5, help='timeout per port in seconds (default: 0.5)')
    parser.add_argument('--baseline', action='store_true', help='set current state as the baseline')
    parser.add_argument('--reset', action='store_true', help='delete saved baseline')
    parser.add_argument('--daemon', action='store_true', help='run continuously')
    parser.add_argument('-i', '--interval', type=int, default=300, help='seconds between scans in daemon mode (default: 300)')
    parser.add_argument('--webhook', help='discord webhook URL for alerts')
    parser.add_argument('-v', '--verbose', action='store_true', help='show more details')

    args = parser.parse_args()

    # parse port range
    try:
        if '-' in args.ports:
            parts = args.ports.split('-')
            port_range = (int(parts[0]), int(parts[1]))
        else:
            p = int(args.ports)
            port_range = (p, p)
    except ValueError:
        print(f"{Fore.RED}invalid port range: {args.ports}{Style.RESET_ALL}")
        print("use format like: 1-1024 or 80 or 1-65535")
        sys.exit(1)

    if args.reset:
        ensure_dir()
        if os.path.exists(BASELINE_FILE):
            data = {}
            with open(BASELINE_FILE, 'r') as f:
                data = json.load(f)
            if args.host in data:
                del data[args.host]
                with open(BASELINE_FILE, 'w') as f:
                    json.dump(data, f, indent=2)
                print(f"baseline for {args.host} deleted")
            else:
                print(f"no baseline found for {args.host}")
        else:
            print("no baseline file exists")
        return

    if args.daemon:
        daemon_mode(args.host, port_range, args.interval, args.timeout, args.webhook)
        return

    print(f"\n{Fore.CYAN}scanning {args.host} ports {port_range[0]}-{port_range[1]}...{Style.RESET_ALL}")
    started = datetime.now()
    ports = scan_ports(args.host, port_range, args.timeout)
    elapsed = (datetime.now() - started).total_seconds()

    print(f"scan done in {elapsed:.1f}s — {len(ports)} open ports found\n")

    if args.baseline:
        save_baseline(args.host, ports)
        print(f"{Fore.GREEN}baseline saved for {args.host}{Style.RESET_ALL}")
        print(f"\n{Style.BRIGHT}current open ports:{Style.RESET_ALL}")
        print_ports(ports)
        print()
        return

    # check against baseline
    baseline = load_baseline(args.host)

    print(f"{Style.BRIGHT}open ports:{Style.RESET_ALL}")
    print_ports(ports)

    if baseline:
        print(f"\n{Fore.CYAN}comparing against baseline from {baseline['timestamp']}{Style.RESET_ALL}")
        opened, closed = diff_ports(baseline['ports'], ports)
        print_diff(opened, closed)
    else:
        print(f"\n{Fore.YELLOW}no baseline set yet. run with --baseline to save current state.{Style.RESET_ALL}")
        print(f"then run again later to see what changed.\n")


if __name__ == '__main__':
    main()
