"""Show the serial output from a Pico without changing its firmware."""

import argparse
import glob
import os
import select
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", nargs="?", help="Pico port, e.g. /dev/cu.usbmodem1401")
    parser.add_argument("--seconds", type=float, help="Stop after this many seconds")
    parser.add_argument("--changes", action="store_true", help="Show only changes after the initial reading")
    parser.add_argument("--live", action="store_true", help="Show changes and repeat the current value each second")
    parser.add_argument("--gp26", action="store_true", help="Show GP26 events from the RAM test")
    args = parser.parse_args()

    port = args.port
    if not port:
        ports = sorted(glob.glob("/dev/cu.usbmodem*"))
        if len(ports) != 1:
            parser.error("Specify the Pico port explicitly. Found: " + ", ".join(ports))
        port = ports[0]

    try:
        fd = os.open(port, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            pending = b""
            previous = None
            last_shown = 0.0
            if args.gp26:
                print("Подключено к Pico. Ожидаю первый сигнал GP26…", flush=True)
            elif args.changes or args.live:
                print("Номер замера | Значение", flush=True)
            deadline = None if args.seconds is None else time.monotonic() + args.seconds
            while True:
                timeout = None if deadline is None else max(0, deadline - time.monotonic())
                if timeout == 0 or not select.select([fd], [], [], timeout)[0]:
                    break
                chunk = os.read(fd, 8192)
                if not chunk:
                    break
                if args.changes or args.live or args.gp26:
                    lines = (pending + chunk).split(b"\n")
                    pending = lines.pop()
                    for line in lines:
                        fields = line.strip().split(b",")
                        if len(fields) != 2 or not all(field.isdigit() for field in fields):
                            continue
                        count, value = map(int, fields)
                        if args.gp26:
                            if previous is None:
                                print(f"GP26 готов, начальный уровень {value}", flush=True)
                            elif value != previous:
                                print(f"{count / 1000:.3f} с | GP26 {previous} → {value}", flush=True)
                            previous = value
                            continue
                        now = time.monotonic()
                        if previous is None and not args.live:
                            previous = value
                            continue
                        if value != previous or (args.live and now - last_shown >= 1):
                            print(f"{count:12d} | {value}", flush=True)
                            previous = value
                            last_shown = now
                    continue
                sys.stdout.buffer.write(chunk)
                sys.stdout.buffer.flush()
        finally:
            os.close(fd)
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        print(f"{port}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
