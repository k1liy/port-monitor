# port-monitor

watches ports on a machine and tells you when something changes. set a baseline of what's open now, then run it again later (or leave it running) and it'll flag anything new or anything that closed.

useful for catching rogue services, backdoors, or just knowing when something on your box changes.

## what it does

- scans a host for open TCP ports
- saves the results as a baseline
- on future runs, compares current state against the baseline
- flags new ports and closed ports
- daemon mode: runs on a loop and watches continuously
- can send alerts to a discord webhook when changes happen

## install

just python 3. no exotic deps.

```
pip3 install colorama
```

or:

```
pip3 install -r requirements.txt
```

if you want discord webhook alerts, also install requests:

```
pip3 install requests
```

## usage

first run — set your baseline:

```
python3 port_monitor.py --baseline
```

this scans localhost ports 1-1024 and saves what's open.

check for changes later:

```
python3 port_monitor.py
```

it'll tell you if anything new opened or anything closed since the baseline.

scan a remote host you own:

```
python3 port_monitor.py -H 10.0.0.5 --baseline
python3 port_monitor.py -H 10.0.0.5
```

scan all ports (takes longer but thorough):

```
python3 port_monitor.py -p 1-65535 -t 0.3 --baseline
```

run in daemon mode (checks every 5 minutes):

```
python3 port_monitor.py --daemon -i 300
```

daemon mode with discord alerts:

```
python3 port_monitor.py --daemon -i 300 --webhook "https://discord.com/api/webhooks/your/webhook"
```

reset the baseline:

```
python3 port_monitor.py --reset
```

## example output

```
scanning 127.0.0.1 ports 1-1024...
scan done in 4.2s — 3 open ports found

open ports:
     22  ssh
     80  http
    443  https

comparing against baseline from 2024-01-15T14:30:00

new ports opened:
  +    80  http
  +   443  https

ports closed since last scan:
  -  3306  mysql
```

## how it works

baselines are stored in `~/.port_monitor/baseline.json`. it's just a JSON file with timestamps and port lists, keyed by host. you can look at it manually if you want.

the scan uses raw TCP connect — so it's not stealthy and it's not using SYN scanning. this is meant for monitoring your own shit, not for being sneaky.

## all options

```
-H, --host       host to scan (default: 127.0.0.1)
-p, --ports      port range (default: 1-1024)
-t, --timeout    timeout per port in seconds (default: 0.5)
--baseline       save current state as the baseline
--reset          delete saved baseline for this host
--daemon         run continuously, checking on a loop
-i, --interval   seconds between scans in daemon mode (default: 300)
--webhook        discord webhook URL for alerts
-v, --verbose    show more details
```

## tips

- scanning all 65535 ports on localhost takes about 30 seconds with the default timeout
- lower the timeout with `-t 0.2` for local scans, it's fine. for remote hosts keep it around 0.5-1.0
- the daemon mode is great for running in a tmux session on a server
- discord webhooks are free to set up — just right click a channel > integrations > webhooks
